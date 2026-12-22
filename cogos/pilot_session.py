"""One session with replayable requests, no direct access from the model to the evaluator."""

import json
import subprocess
import sys
import time

from . import arms, controller, inference
from .allocation import seal
from .pilot_deadline import ComputeLimitExceeded, remaining, watchdog
from .pilot_protocol import FINAL, TOOLS, machine_view
from .world import evaluate


WATCHDOG_REASONS = {"watchdog expired", "session watchdog expired"}


class PhaseInterrupted(RuntimeError):
    """Stop the allocation without manufacturing a score or launching another arm."""


def worker(payload, timeout):
    if timeout <= 0:
        raise TimeoutError("deadline reached")
    try:
        proc = subprocess.run([sys.executable, "-m", "cogos.pilot_worker"],
                              input=json.dumps(payload), text=True, capture_output=True,
                              timeout=timeout, check=True)
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("worker reached its deadline") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip().splitlines()
        diagnosis = detail[-1][:1000] if detail else f"exit status {exc.returncode}"
        raise RuntimeError(f"{payload['operation']} worker failed: {diagnosis}") from exc
    try:
        return json.loads(proc.stdout)
    except ValueError as exc:
        raise RuntimeError(f"{payload['operation']} worker returned invalid JSON") from exc


def action(raw, machine, probes_left, timeout):
    value = json.loads(raw)
    if type(value) is not dict:
        raise ValueError("one JSON object required")
    if set(value) == {"finish"} and value["finish"] is True:
        return {"finish": True}
    if set(value) == {"probe"}:
        point = value["probe"]
        if (not probes_left or type(point) is not list or len(point) != 2 or
                any(type(n) is not int for n in point) or point not in machine["pool"]):
            raise ValueError("probe unavailable")
        result = worker(dict(operation="probe", machine=machine, point=point), timeout)
        return {"observation": [*point, result]}
    if set(value) == {"calculate"}:
        calc = value["calculate"]
        if type(calc) is not dict or set(calc) != {"tree", "A", "B"}:
            raise ValueError("invalid calculation")
        return {"result": evaluate(calc["tree"], calc["A"], calc["B"])}
    raise ValueError("unknown tool request")


def first_view(base, pool, probes):
    return {**base, "action": TOOLS, "available_inputs": pool if probes else [],
            "probes_left": probes, "observations": [], "history": []}


def session(db, config, manifest, pair, seed, arm, source, notes, selections, deadline):
    is_selector = arm in {"select-T0", "select-T2"}
    is_restart = arm.startswith("R")
    is_source = arm == "source"
    run = f"{pair['pair_id']}/{seed}/{arm}"
    machine = pair["source" if is_source or is_restart else "target"]
    digest = None if source is None else source["digest"]
    base, restored, note = {}, None, None
    if is_selector:
        base = arms.selector_view(source, arm[-2:])
    elif is_restart:
        restored = arms.restart_view(source, arm)
        base = machine_view(restored=restored)
    elif is_source:
        base = machine_view()
    else:
        raw_note = (selections[arm]["note"] if arm in {"T0", "T2"}
                    else arms.render(arms.expert_ids(pair["family"])) if arm == "T3"
                    else arms.GENERIC_NOTE)
        note = raw_note if arm == "T1_unpadded" else notes[raw_note]
        base = machine_view(note=note)

    probes = (0 if is_selector or is_restart else
              pair["budgets"]["source_probes" if is_source else "target_probes"])
    limits = {"calls": 1 if is_selector else config["calls"], "tokens": config["tokens"],
              "probes": probes, "seconds": config["seconds"]}
    binding = {"phase_digest": manifest, "allocation_digest": seal(pair), "arm": arm, "seed": seed,
               "source_digest": digest, "note_digest": seal({"note": note}) if note else None}
    state = controller.start_run(db, run, binding, seal(binding), limits, digest)
    # A fresh session is already live, even if its first disk commit was slow.
    # Only an open interruption or an outstanding dispatch needs recovery.
    if state.get("interruption_pending") or any(t["state"] == "reserved" for t in state["turns"].values()):
        state = controller.recover(db, run)
    if state["status"] == "failed" or state.get("reason") == "final answer missing":
        raise PhaseInterrupted(f"{run}: {state['reason']}")
    if state["status"] in {"quarantined", "cancelled"}:
        raise ValueError(f"{run} is {state['status']}")
    # Covers a crash before interrupt_run and checkpoints from older runners.
    for key, turn in state["turns"].items():
        if turn["state"] == "missing" and turn.get("reason") not in WATCHDOG_REASONS:
            reason = f"{key} consumed without a durable receipt: {turn.get('reason', 'unknown cause')}"
            controller.stop_run(db, run, "failed", reason)
            raise PhaseInterrupted(f"{run}: {reason}")
    started = state["deadline"] - limits["seconds"]
    history, observations = [], []
    probes_left = probes
    phase_view = first_view(base, machine["pool"], probes)
    partition = "restart" if is_restart else "test"
    raw, input_tokens, restored_tokens = "", 0, 0
    inputs_total, outputs_total, elapsed = 0, 0, 0.0
    final_finished = None
    go_final = is_selector
    dispatch_deadline = min(deadline, state["deadline"])
    try:
        if state["status"] == "active" and note and arm != "T1_unpadded":
            with watchdog(dispatch_deadline):
                inference.verify_notes(phase_view, notes)
        for index in range(limits["calls"]):
            final = go_final or index == limits["calls"] - 1
            if is_selector:
                view = base
            elif final:
                view = dict(base, action=FINAL, observations=observations, history=history,
                            test_inputs=machine[partition])
            else:
                view = dict(phase_view, observations=observations, history=history, probes_left=probes_left)
            key = f"turn-{index}"
            old = state["turns"].get(key)
            if old:
                receipt = old["receipt"] or {}
                # Context pressure may have forced final prediction before the call limit.
                final = old["limits"]["final"]
            else:
                if state["status"] != "active":
                    break
                omitted = 0
                context_forced_final = False
                with watchdog(dispatch_deadline):
                    try:
                        formatted = inference.format_request(view, seed, restored_state=restored)
                    except inference.ContextLimitExceeded:
                        if is_selector:
                            raise
                        # Preserve every observation, the note, the restored state and the
                        # test order. Switch to final prediction and remove only as many
                        # oldest tool-history entries as the tokenizer requires.
                        context_forced_final = True
                        final = True
                        while True:
                            view = dict(base, action=FINAL, observations=observations,
                                        history=history[omitted:], test_inputs=machine[partition])
                            try:
                                formatted = inference.format_request(view, seed, restored_state=restored)
                                break
                            except inference.ContextLimitExceeded:
                                if omitted == len(history):
                                    raise
                                omitted += 1
                remaining(dispatch_deadline)
                maximum = formatted["prompt_tokens"] + formatted["max_output_tokens"]
                reservation = controller.reserve(db, run, key, {
                    "tokens": maximum, "probe": bool(probes_left and not final), "final": final})
                if not reservation["dispatch"]:
                    raise ValueError("unexpected duplicate dispatch")
                with watchdog(dispatch_deadline):
                    available = remaining(dispatch_deadline)
                    if is_restart:
                        # Fresh interpreter, no model- or controller-side session history.
                        public_config = {k: config[k] for k in ("backend", "context_size", "max_output_tokens",
                                         "seconds", "temperature", "endpoint", "metadata") if k in config}
                        result = worker(dict(operation="inference", config=public_config, view=view,
                                             seed=seed, prompt=formatted["prompt"], deadline=dispatch_deadline), available)
                    else:
                        result = inference.infer(formatted, timeout_seconds=available)
                receipt = dict(run=run, request=key, response=result["text"], final=final,
                               tokens=result["input_tokens"] + result["output_tokens"], status="completed",
                               prompt=formatted["prompt"], input_tokens=result["input_tokens"],
                               output_tokens=result["output_tokens"], restored_tokens=formatted["restored_tokens"],
                               elapsed_seconds=result["elapsed_seconds"], timings=result.get("timings", {}),
                               stop_type=result.get("stop_type"),
                               finished=time.time(), probe_used=False, history_entries_omitted=omitted,
                               context_forced_final=context_forced_final)
                if not final:
                    try:
                        outcome = action(result["text"], machine, probes_left,
                                         min(deadline, state["deadline"]) - time.time())
                    except (ValueError, RecursionError, OverflowError) as exc:
                        outcome = {"error": str(exc)}
                        receipt.update(status="rejected", reason=str(exc))
                    receipt.update(outcome=outcome, observation=outcome.get("observation"),
                                   probe_used="observation" in outcome)
                controller.commit_turn(db, receipt)
            if not receipt:
                # An interrupted reserved probe remains spent even if its answer is lost.
                if not final and probes_left:
                    probes_left -= 1
                history.append({"error": "missing response"})
                continue
            inputs_total += receipt["input_tokens"]
            outputs_total += receipt["output_tokens"]
            elapsed += receipt["elapsed_seconds"]
            if final:
                raw = receipt["response"]
                final_finished = receipt["finished"]
                input_tokens = receipt["input_tokens"]
                restored_tokens = receipt["restored_tokens"]
                break
            outcome = receipt["outcome"]
            if "observation" in outcome:
                observations.append(outcome["observation"])
                probes_left -= 1
            history.append({"request": receipt["response"], "outcome": outcome})
            go_final = outcome.get("finish", False)
    except Exception as exc:
        if isinstance(exc, ComputeLimitExceeded) or time.time() >= deadline:
            controller.stop_run(db, run, "expired", "machine-hour cap exhausted")
            raise ComputeLimitExceeded("machine-hour cap exhausted") from exc
        actual_watchdog = time.time() >= state["deadline"] and isinstance(
            exc, (TimeoutError, controller.ControllerError))
        if actual_watchdog:
            controller.stop_run(db, run, "expired", "session watchdog expired")
        else:
            diagnosis = f"{type(exc).__name__}: {exc}"
            terminal = isinstance(exc, (inference.ContextLimitExceeded, controller.ControllerError))
            controller.interrupt_run(db, run, diagnosis, terminal=terminal)
            raise PhaseInterrupted(f"{run}: {diagnosis}") from exc
    except KeyboardInterrupt:
        controller.cancel_run(db, run)
        raise
    state = controller.inspect_run(db, run)
    status = state["status"]
    if status in {"quarantined", "cancelled"}:
        raise ValueError(f"{run} is {status}")
    ended = final_finished if final_finished is not None else min(state["ended"], state["deadline"])
    wall = max(0, ended - started)
    lost = [turn for turn in state["turns"].values() if turn["state"] == "missing"]
    row = dict(phase=pair["phase"], pair_id=pair["pair_id"], seed=seed, arm=arm,
               family=pair["family"], backend=config["backend"], mode=config["backend"],
               manifest_digest=manifest, snapshot_digest=digest, status=status,
               reason=state.get("reason"),
               infrastructure_interruptions=len(state.get("infrastructure_events", [])),
               timeout=status == "expired", watchdog_seconds=limits["seconds"], input_tokens=input_tokens,
               restore_tokens=restored_tokens, total_input_tokens=inputs_total, total_output_tokens=outputs_total,
               elapsed_seconds=wall, inference_seconds=elapsed, remaining=state["remaining"],
               missing_turns=len(lost),
               infrastructure_missing_turns=sum(t.get("reason") not in WATCHDOG_REASONS for t in lost),
               rejected_turns=sum(t["state"] == "rejected" for t in state["turns"].values()))
    if note is not None:
        import hashlib
        row["note_hash"] = hashlib.sha256(note.encode()).hexdigest()
    if is_selector:
        selection = arms.validate_selection(raw)
        quality = arms.selection_quality(selection["ids"], pair["family"])
        selection.update(quality, family_correct=quality["correct_family"])
        row["selector_input_tokens"] = input_tokens
        return row, selection
    try:
        submitted = json.loads(raw)
    except (ValueError, RecursionError):
        submitted = {}
    if not isinstance(submitted, dict):
        submitted = {}
    predictions = submitted.get("predictions")
    malformed = bool(raw.strip()) and type(predictions) is not list
    predictions = predictions if type(predictions) is list else []
    rule, hypothesis = submitted.get("rule"), submitted.get("hypothesis")
    hypothesis = hypothesis if type(hypothesis) is str else ""
    if is_source:
        arms.seal_predictions(db, run, predictions)
        snapshot = arms.seal_source(db, run, observations, hypothesis, rule)
        row["snapshot_digest"] = snapshot["digest"]
    try:
        result = worker(dict(operation="score", machine=machine, predictions=predictions,
                             rule=rule, partition=partition), min(30, remaining(deadline)))
    except Exception as exc:
        if isinstance(exc, ComputeLimitExceeded) or time.time() >= deadline:
            raise ComputeLimitExceeded("machine-hour cap exhausted") from exc
        diagnosis = f"scoring: {type(exc).__name__}: {exc}"
        controller.interrupt_run(db, run, diagnosis, scoring=True)
        raise PhaseInterrupted(f"{run}: {diagnosis}") from exc
    count = len(machine[partition])
    invalid = count if malformed else sum(type(x) is not int or not 0 <= x <= 6 for x in predictions[:count])
    missing = 0 if malformed else max(0, count - len(predictions))
    if row["timeout"]:
        answer_status = "timeout"
    elif invalid == count:
        answer_status = "invalid"
    elif missing == count:
        answer_status = "missing"
    elif missing or invalid or len(predictions) != count:
        answer_status = "partial"
    else:
        answer_status = "valid"
    row.update(result, predictions=predictions, test_count=count, answer_status=answer_status,
               invalid_count=invalid, missing_count=missing, timeout_count=count if row["timeout"] else 0,
               partition_digest=seal({"pool": machine["pool"], "test": machine[partition]}))
    if arm in selections:
        row["selection"] = selections[arm]
    return row, None
