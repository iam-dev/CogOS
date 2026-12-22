"""Sequential, sealed pilot. Run with python -m cogos.pilot --help."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import threading
import tempfile
import time

from . import arms, inference
from .allocation import allocate, seal, save_manifest, read_manifest
from .pilot_deadline import ComputeLimitExceeded, watchdog
from .pilot_protocol import machine_view
from .pilot_session import PhaseInterrupted, first_view, session
from .pilot_worker import configure


FULL = ["R1", "R2", "R3", "T0", "T1", "T2", "T3"]
ARMS = {"development": FULL, "diagnostic": FULL, "timing": FULL, "difficulty": ["T1", "T3"],
        "padding": ["T1_padded", "T1_unpadded"], "power": ["T1", "T2"]}
COUNT_KEYS = {"padding": "padding_pairs", "timing": "timing_pairs",
              "diagnostic": "diagnostic_pairs", "power": "power_pairs"}
PROBES = {"linear": (6, 3), "interaction": (8, 4)}


def validate(config, phase):
    if phase not in ARMS:
        raise ValueError(f"unsupported pilot phase {phase!r}")
    if config.get("backend") not in {"fixture", "model"}:
        raise ValueError("specify fixture or model backend")
    for key in ["compute_hours", "seconds", "calls", "tokens", "max_output_tokens", "context_size",
                "seed_count", *COUNT_KEYS.values()]:
        val = config.get(key)
        if type(val) not in ((float, int) if key in {"compute_hours", "seconds"} else (int,)) or not math.isfinite(val) or val <= 0:
            raise ValueError(f"{key} must have a positive finite bound")
    if type(config.get("master_seed")) is not int or config["seed_count"] < 3:
        raise ValueError("provide a master seed and at least three matched seeds")
    if not config.get("run_dir") or config.get("temperature") is None:
        raise ValueError("run_dir and temperature required")
    if config["max_output_tokens"] >= config["context_size"] or config["calls"] < 2:
        raise ValueError("insufficient context or call budget")


def _pairs(phase, c, family, batch, model_hash, prompt_hash):
    count = 5 if phase == "development" else 30 if phase == "difficulty" else c[COUNT_KEYS[phase]]
    source, target = PROBES[family]
    limits = {k: c[k] for k in ("calls", "tokens", "seconds", "max_output_tokens", "context_size")}
    limits.update(probes=source, source_probes=source, target_probes=target)
    seed = int(seal({"master": c["master_seed"], "phase": phase, "family": family, "batch": batch})[:15], 16)
    return allocate(phase, seed, count, family, limits, sampling_seeds=list(range(c["seed_count"])),
                    model_hash=model_hash, prompt_hash=prompt_hash, arms=ARMS[phase],
                    tool_permissions=["probe", "calculate"])


def _sessions(pair, seed):
    order = pair["arm_order"][str(seed)]
    selectors = ["select-" + a for a in order if a in {"T0", "T2"}]
    return (["source", *selectors] if selectors or any(a.startswith("R") for a in order) else []) + order


def schedule(phase: str, config: dict) -> list[dict]:
    """Preview allocations; real execution binds measured adapter and template hashes."""
    validate(config, phase)
    pairs = _pairs(phase, config, config.get("family", "linear"), config.get("timing_batch", 0),
                   "0" * 64, "0" * 64)
    return [{"pair_id": p["pair_id"], "seed": seed, "arm": a} for p in pairs
            for seed in p["sampling_seeds"] for a in _sessions(p, seed)]


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w") as out:
            json.dump(value, out, sort_keys=True, ensure_ascii=False, allow_nan=False)
            out.flush()
            os.fsync(out.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _seal(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    dig = path.parent / ".digests" / (path.name + ".sha256")
    dig.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not dig.exists():
        raise ValueError(f"missing protected digest at {dig}")
    # The publisher compares exact bytes of each existing file. If only the
    # digest survived an interruption, only its original payload can complete it.
    return save_manifest(value, path, dig)


def _read(path):
    if not path.is_file():
        raise ValueError(f"missing phase prerequisite {path}")
    return read_manifest(path, path.parent / ".digests" / (path.name + ".sha256"))


HEARTBEAT_SECONDS = 15


def _abandoned_seconds(lease, now):
    end = min(now, lease["deadline"])
    if "heartbeat" in lease:
        end = min(end, lease["heartbeat"] + lease["heartbeat_interval"])
    return max(0, end - lease["start"])


@contextmanager
def _clock(root, cfg, phase):
    """Lock the run directory and checkpoint elapsed time while its worker is alive."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / "runner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        clock = root / "machine-time.json"
        data = json.loads(clock.read_text()) if clock.exists() else {"used": {}, "active": None}
        now = time.time()
        cap = cfg["compute_hours"] * 3600
        if data["active"]:
            lease = data["active"]
            data["used"][lease["phase"]] += _abandoned_seconds(lease, now)
            data["active"] = None
        used = sum(v for k, v in data["used"].items() if k != "development")
        remaining = cap - (used if phase != "development" else data["used"].get("development", 0))
        data["used"].setdefault(phase, 0)
        if remaining <= 0:
            _write(clock, data)
            raise ValueError("machine-hour cap exhausted")
        deadline = now + remaining
        interval = HEARTBEAT_SECONDS
        data["active"] = {"start": now, "phase": phase, "deadline": deadline,
                          "heartbeat": now, "heartbeat_interval": interval}
        _write(clock, data)
        stopped = threading.Event()

        def pulse():
            while not stopped.wait(interval):
                data["active"]["heartbeat"] = time.time()
                _write(clock, data)

        thread = threading.Thread(target=pulse, name="compute-lease", daemon=True)
        thread.start()
        try:
            yield deadline
        finally:
            stopped.set()
            thread.join()
            data["used"][phase] += max(0, min(time.time(), deadline) - now)
            data["active"] = None
            _write(clock, data)


def _fingerprint(c):
    sources = {}
    for path in sorted(Path(__file__).parent.glob("*.py")):
        sources[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"config": {k: v for k, v in c.items() if k not in
            {"run_dir", "phase", "family", "timing_batch"}}, "source_sha256": sources}


def _prepare(cfg):
    if cfg["backend"] == "model":
        p = Path(cfg["model_path"])
        if not p.is_file():
            raise ValueError(f"frozen local GGUF missing at {p}")
        with p.open("rb") as file:
            actual = hashlib.file_digest(file, "sha256").hexdigest()
        if actual != cfg["metadata"]["model_sha256"]:
            raise ValueError("local GGUF checksum differs from configured model")
        cfg["metadata"] = dict(cfg["metadata"])
        if cfg["metadata"]["cpu"] == "auto":
            info = Path("/proc/cpuinfo").read_text()
            cfg["metadata"]["cpu"] = next((s.split(":", 1)[1].strip() for s in info.splitlines()
                                          if s.startswith("model name")), platform.machine())
    configure(cfg)
    adapter = inference.adapter_manifest()
    notes = inference.prepare_notes(first_view(machine_view(note=arms.GENERIC_NOTE), [[0, 0]], 3))
    return adapter, notes


def _validate_result(folder, manifest, result, phase, backend, freeze):
    from .analysis import allocation_issues
    digest = seal(manifest)
    if (manifest["phase"] != phase or manifest["freeze"] != freeze
            or result["manifest_digest"] != digest or result["phase"] != phase
            or result["backend"] != backend or result["family"] != manifest["family"]):
        raise ValueError(f"mismatched allocation or configuration in {folder}")
    rows = result["rows"]
    if any(row.get("manifest_digest") != digest or row.get("backend") != backend for row in rows):
        raise ValueError(f"mismatched session binding in {folder}")
    issues = allocation_issues(rows, manifest)
    if issues:
        _seal(folder / "incomplete.json", {"manifest_digest": digest, "sessions": issues})
        raise PhaseInterrupted(f"incomplete allocated sessions in {folder}")
    return result


def _completed(folder, phase, backend, freeze):
    return _validate_result(folder, _read(folder / "manifest.json"),
                            _read(folder / "results.json"), phase, backend, freeze)


def _one(root, phase, family, batch, cfg, adapter, notes, freeze, deadline, stage=None):
    sub = ("difficulty/" + family if phase == "difficulty" else
           f"timing/batch-{batch}" if phase == "timing" else phase)
    folder = root / sub
    pairs = _pairs(phase, cfg, family, batch, adapter["model_sha256"], freeze)
    manifest = {"version": 1, "phase": phase, "batch": batch, "family": family, "freeze": freeze,
                "sessions": [{"pair_id": p["pair_id"], "seed": s, "execution_order": _sessions(p, s)}
                             for p in pairs for s in p["sampling_seeds"]], "pairs": pairs}
    digest = _seal(folder / "manifest.json", manifest)
    result_path = folder / "results.json"
    if result_path.exists():
        return _validate_result(folder, manifest, _read(result_path), phase, cfg["backend"], freeze)
    db = root / "checkpoints.sqlite"
    rows = []
    total = sum(len(s["execution_order"]) for s in manifest["sessions"])
    for p in pairs:
        for seed in p["sampling_seeds"]:
            selections, source_digest = {}, None
            for a in _sessions(p, seed):
                if time.time() >= deadline:
                    raise ValueError("machine-hour cap exhausted")
                source = None
                if source_digest is not None:
                    source = arms.load_source(db, f"{p['pair_id']}/{seed}/source", source_digest)
                try:
                    row, selection = session(db, cfg, digest, p, seed, a, source, notes, selections, deadline)
                except PhaseInterrupted as exc:
                    _write(folder / "progress.json", {"completed_sessions": len(rows),
                           "total_sessions": total, "status": "interrupted", "reason": str(exc),
                           "interrupted_session": {"pair_id": p["pair_id"], "seed": seed, "arm": a}})
                    raise
                if a == "source":
                    source_digest = row["snapshot_digest"]
                if selection is not None:
                    selections[a[-2:]] = selection
                    row["selection_receipt"] = selection
                if stage:
                    row.update(timing_batch=batch, timing_stage=stage)
                rows.append(row)
                _write(folder / "progress.json", {"completed_sessions": len(rows),
                       "total_sessions": total,
                       "last": {k: row[k] for k in ("pair_id", "seed", "arm", "status")}})
    result = {"phase": phase, "family": family, "backend": cfg["backend"],
              "manifest_digest": digest, "rows": rows}
    _seal(result_path, result)
    return _validate_result(folder, manifest, result, phase, cfg["backend"], freeze)


def _gate(folder, result, measure, **kwargs):
    manifest = _read(folder / "manifest.json")
    if result["manifest_digest"] != seal(manifest):
        raise ValueError(f"mismatched result and manifest in {folder}")
    gate = measure(result["rows"], manifest=manifest, **kwargs)
    if gate["incomplete"]:
        _seal(folder / "incomplete.json", gate)
        raise ValueError(f"incomplete allocated sessions in {folder}")
    return gate


def _run(cfg, phase, root, deadline):
    from . import analysis
    if phase != "development":
        locked = seal(_read(root / "configuration.json"))
        development = _completed(root / "development", "development", cfg["backend"], locked)
        if phase != "difficulty":
            condition = _read(root / "condition.json")
            family = condition["family"]
            for screen in condition["screens"]:
                completed = _completed(root / "difficulty" / screen["family"], "difficulty", cfg["backend"], locked)
                if completed["manifest_digest"] != screen["manifest_digest"]:
                    raise ValueError("condition lock refers to a different difficulty screen")
        if phase == "power":
            _completed(root / "diagnostic", "diagnostic", cfg["backend"], locked)
    adapter, notes = _prepare(cfg)
    frozen = {**_fingerprint(cfg), "adapter": adapter, "notes": notes,
              "note_tokens": inference.token_count(next(iter(notes.values())))}
    checksum = _seal(root / "configuration.json", frozen)
    if phase == "development":
        return _one(root, phase, "linear", 0, cfg, adapter, notes, checksum, deadline)
    if any(r["status"] != "completed" for r in development["rows"]):
        raise ValueError("development contains failed, missing or interrupted sessions; review before calibration")
    if phase == "difficulty":
        screens = []
        for fam in ("linear", "interaction"):
            result = _one(root, phase, fam, 0, cfg, adapter, notes, checksum, deadline)
            gate = _gate(root / phase / fam, result, analysis.difficulty_gate)
            screens.append(dict(family=fam, gate=gate, manifest_digest=result["manifest_digest"]))
            if gate["eligible"]:
                _seal(root / "condition.json", {"family": fam, "configuration_digest": checksum,
                                                "screens": screens})
                break
        outcome = {"phase": phase, "screens": screens, "qualified": screens[-1]["gate"]["eligible"]}
        _seal(root / "difficulty" / "decision.json", outcome)
        return outcome
    if condition["configuration_digest"] != checksum:
        raise ValueError("condition lock belongs to a different configuration")
    if phase == "padding":
        result = _one(root, phase, family, 0, cfg, adapter, notes, checksum, deadline)
        gate = _gate(root / phase, result, analysis.padding_gate)
        _seal(root / "padding" / "decision.json", gate)
        return {**result, "gate": gate}
    _completed(root / "padding", "padding", cfg["backend"], checksum)
    if not _read(root / "padding" / "decision.json")["equivalent"]:
        raise ValueError("padding equivalence unresolved")
    if phase == "timing":
        seconds = cfg["seconds"]
        for batch, stage in enumerate(("pilot", "pilot", "verify", "verify")):
            if batch == 1 and gate["resolved"]:
                continue
            if batch == 3 and gate["resolved"]:
                break
            if batch == 1:
                seconds *= 2
            elif batch == 2:
                if not gate["resolved"]:
                    break
                seconds = gate["proposed_seconds"]
            elif batch == 3:
                seconds *= 2
            adjusted = dict(cfg, seconds=seconds)
            configure(adjusted)
            result = _one(root, phase, family, batch, adjusted, adapter, notes, checksum, deadline, stage)
            gate = _gate(root / phase / f"batch-{batch}", result, analysis.timing_gate,
                         verification=stage == "verify")
            if stage == "verify" and gate["resolved"]:
                break
        decision = {"resolved": stage == "verify" and gate["resolved"], "seconds": seconds,
                    "gate": gate, "batch": result["rows"][0]["timing_batch"]}
        _seal(root / "timing" / "decision.json", decision)
        return {"phase": phase, **decision}
    timing = _read(root / "timing" / "decision.json")
    if not timing["resolved"]:
        raise ValueError("timing verification unresolved")
    _completed(root / "timing" / f"batch-{timing['batch']}", "timing", cfg["backend"], checksum)
    cfg = dict(cfg, seconds=timing["seconds"])
    configure(cfg)
    return _one(root, phase, family, 0, cfg, adapter, notes, checksum, deadline)


def run_phase(config: dict) -> dict:
    cfg = dict(config)
    phase = cfg.get("phase")
    validate(cfg, phase)
    root = Path(cfg["run_dir"])
    # POSIX timers belong to the process main thread. A library caller can be
    # running on a worker thread or already own a timer of its own.
    if (threading.current_thread() is not threading.main_thread()
            or signal.getitimer(signal.ITIMER_REAL)[0]):
        result = subprocess.run([sys.executable, "-m", "cogos.pilot_worker"],
                                input=json.dumps({"operation": "phase", "config": cfg}),
                                text=True, capture_output=True)
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or "pilot phase process failed")
        return json.loads(result.stdout)
    with _clock(root, cfg, phase) as deadline:
        with watchdog(deadline, ComputeLimitExceeded, 'machine-hour cap exhausted'):
            return _run(cfg, phase, root, deadline)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--phase", choices=list(ARMS), required=True)
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text())
    try:
        result = run_phase(dict(cfg, phase=args.phase))
    except (ValueError, RuntimeError, OSError) as exc:
        parser.exit(2, f"pilot stopped: {exc}\n")
    print(json.dumps({**{k: v for k, v in result.items() if k != "rows"},
                      "sessions": len(result.get("rows", [])), "run_dir": cfg["run_dir"]}, indent=2))


if __name__ == "__main__":
    main()
