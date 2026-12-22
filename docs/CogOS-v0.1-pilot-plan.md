# CogOS v0.1 pilot implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal** · Deliver a reproducible local pilot that separates tactic selection from the contribution of source evidence.

**Architecture** · A Python controller owns SQLite checkpoints, permissions and budgets. An isolated simulator and evaluator hold the hidden parameters. Stateless model requests see only approved data. Analysis reads sealed results.

**Tech stack** · Python 3.12, unittest, SQLite, NumPy and local llama.cpp. Use deterministic fixtures before inference.

**Spec** · `output/CogOS-v0.1-rev3.md` and overriding `output/CogOS-v0.1-amendment.md`. Keep the three downloads together. All paths below are relative to a new project root.

## Global constraints

- Keep the model frozen. No external inference, network tools, arbitrary code execution, desktop access, new OS or project integrations.
- Run five disposable development pairs. Use at least three matched seeds. Freeze model, grammar, templates, token counts, seed allocation and compute ceiling before calibration.
- Use only T1 and T3 for the 30-pair screen per candidate. Run T0 and T2 diagnostics after condition lock on separate calibration data. Never collect confirmatory data here.
- Use the amendment's recovery, isolation, compression and budget rules. Fail closed if a required limit is unset. No paid resources. The proposed 120-hour limit covers calibration through formal work.
- Use Python package `cogos` and `tests` with empty package initializers. Run commands from the project root. Keep generated data and model weights out of Git. Commit only named files in a project checkout. In an unversioned workspace keep a per-task checksum record instead.

## Review focus

1. A repeated formula across phases must never reopen another run's state (task 2).
2. A crash between dispatch and commit must never buy a second prediction (task 3).
3. Empty selector evidence must remain empty after a previous informed session (task 4).
4. A tokenizer boundary must not silently break matched prompt lengths (task 5).
5. An observed gain below ten points can be statistically positive (task 7).

## File map and execution order

Tasks 1–3 build the world, allocation and durable controller. Tasks 4–5 add isolated experimental arms and inference. Tasks 6–7 run development and produce the pilot analysis. The named module owns the listed interfaces. Add each test to the corresponding test module.

### Task 1 · Simulator, arithmetic and exhaustive scoring

**Create** `cogos/world.py` and `tests/test_world.py`  
**Consumes** · No project dependencies  
**Produces** · `output(params: tuple[int,...], x: int, y: int) -> int, solve(probe, family: str) -> tuple, evaluate(tree, x: int, y: int) -> int, score(predictions: list, truth: list) -> float`

- [ ] Write `test_world` and boundary cases. Check assert recovered == params for all 252 triples and 1,512 quadruples using exactly three or four probes. Check all 49 outputs per rule, a missing answer scoring zero, overflow, negative powers, zero divisors and malformed trees.
- [ ] Run `python -m unittest tests.test_world -v` and confirm failure at the missing interface or behavior.
- [ ] Implement both modulo-seven families and the nine operations in §6.5. Bound expressions to 128 nodes and depth 16. Use integer arithmetic and explicit dispatch. Return exact discovery only on 49/49.
- [ ] Run `python -m unittest tests.test_world -v` and `python -m unittest discover -v`. Require all tests to pass before advancing.
- [ ] Record the checkpoint for `cogos/world.py` and `tests/test_world.py`. Include package initializers with task 1.

### Task 2 · Matched allocation and sealing

**Create** `cogos/allocation.py` and `tests/test_allocation.py`  
**Consumes** · world.output  
**Produces** · `allocate(phase: str, seed: int, count: int, family: str, budgets: dict) -> list[dict], seal(record: dict) -> str`

- [ ] Write `test_partitions` and boundary cases. Check assert len(pool) == 29 and len(test) == len(restart) == 10. Check disjointness, protected four probes, deterministic replay, unique phase IDs despite repeated formulas and changed hash after tampering.
- [ ] Run `python -m unittest tests.test_allocation -v` and confirm failure at the missing interface or behavior.
- [ ] Derive independent seed streams by SHA-256 of phase, seed, pair and role. Draw distinct parameter tuples within pairs. Store the amendment §3 fields in canonical UTF-8 JSON with sorted keys. Persist a separate protected digest.
- [ ] Run `python -m unittest tests.test_allocation -v` and `python -m unittest discover -v`. Require all tests to pass before advancing.
- [ ] Record the checkpoint for `cogos/allocation.py` and `tests/test_allocation.py`. Include package initializers with task 1.

### Task 3 · Durable session controller

**Create** `cogos/controller.py` and `tests/test_controller.py`  
**Consumes** · allocation.seal and world.output  
**Produces** · `reserve(db, run: str, request: str, limits: dict) -> dict, commit_turn(db, receipt: dict) -> None, recover(db, run: str) -> dict`

- [ ] Write `test_recovery` and boundary cases. Check assert replay == original and remaining_after_replay == remaining_before_replay. Interrupt before and after commit, corrupt a manifest, send an invalid request, cancel, exhaust probes and expire the watchdog. Assert terminal states cannot dispatch.
- [ ] Run `python -m unittest tests.test_controller -v` and confirm failure at the missing interface or behavior.
- [ ] Use SQLite transactions and unique run/request keys. Reserve before dispatch, checkpoint immutable receipts and balances together and enforce amendment §3. Charge unresolved attempts once. Keep the original deadline. Separate a completed probe phase from prediction termination.
- [ ] Run `python -m unittest tests.test_controller -v` and `python -m unittest discover -v`. Require all tests to pass before advancing.
- [ ] Record the checkpoint for `cogos/controller.py` and `tests/test_controller.py`. Include package initializers with task 1.

### Task 4 · Restart isolation and blind selection

**Create** `cogos/arms.py` and `tests/test_arms.py`  
**Consumes** · controller.commit_turn and allocation.seal  
**Produces** · `restart_view(snapshot: dict, arm: str) -> dict, selector_view(snapshot: dict, arm: str) -> dict, render(ids: list[str]) -> str`

- [ ] Write `test_views` and boundary cases. Check assert selector_view(source, "T0") == selector_view(other, "T0") even after T2. Check exact R1–R3 field sets, catalog rejection before sealing, all 92 valid subsets, AC and BCD expert outputs and T1 fallback on duplicate or unknown IDs.
- [ ] Run `python -m unittest tests.test_arms -v` and confirm failure at the missing interface or behavior.
- [ ] Use explicit field allowlists. Seal predictions then observations, hypothesis and rule before catalog access. Render frozen sentences in ID order. Keep target input free of IDs, raw selection history and source artifacts. Record selection quality independently.
- [ ] Run `python -m unittest tests.test_arms -v` and `python -m unittest discover -v`. Require all tests to pass before advancing.
- [ ] Record the checkpoint for `cogos/arms.py` and `tests/test_arms.py`. Include package initializers with task 1.

### Task 5 · Local model adapter and matching

**Create** `cogos/inference.py` and `tests/test_inference.py`  
**Consumes** · arms.render and controller.reserve  
**Produces** · `format_request(view: dict, seed: int) -> dict, token_count(text: str) -> int, infer(request: dict) -> dict`

- [ ] Write `test_limits` and boundary cases. Check assert len(set(formatted_lengths)) == 1 across transfer notes for a fixed base prompt. Simulate a tokenizer merging boundary characters, an overlength prompt and a timeout. Assert zero silent truncations and no state reused.
- [ ] Run `python -m unittest tests.test_inference -v` and confirm failure at the missing interface or behavior.
- [ ] Use a fresh chat context per session with an offline local llama.cpp backend and its tokenizer. Validate after chat formatting. Record all §6.5 metadata and separate restored-state tokens from full input. Profile a 4-bit 3–4B model first on 8 GiB. Keep an inference fixture for tests.
- [ ] Run `python -m unittest tests.test_inference -v` and `python -m unittest discover -v`. Require all tests to pass before advancing.
- [ ] Record the checkpoint for `cogos/inference.py` and `tests/test_inference.py`. Include package initializers with task 1.

### Task 6 · Disposable development and calibration runner

**Create** `cogos/pilot.py` and `tests/test_pilot.py`  
**Consumes** · allocation.allocate, arms views, inference.infer, controller.recover  
**Produces** · `schedule(phase: str, config: dict) -> list[dict], run_phase(config: dict) -> dict`

- [ ] Write `test_schedule` and boundary cases. Check assert sessions_per_pair == 30 for a full diagnostic with three seeds. Assert only T1 and T3 enter difficulty selection. Reject formal mode, unset caps and diagnostic execution before lock on calibration data.
- [ ] Run `python -m unittest tests.test_pilot -v` and confirm failure at the missing interface or behavior.
- [ ] Expose python -m cogos.pilot with --config and --phase. Run five development pairs through fixtures then the fixed model. Verify all arm hashes and timing. Freeze a configuration before calibration. Run the ordered §6.2 screens, independent padding and timing checks and the matched diagnostic. Archive all failures. Stop if no condition qualifies or the budget fails.
- [ ] Run `python -m unittest tests.test_pilot -v` and `python -m unittest discover -v`. Require all tests to pass before advancing.
- [ ] Record the checkpoint for `cogos/pilot.py` and `tests/test_pilot.py`. Include package initializers with task 1.

### Task 7 · Paired analysis, power and pilot report

**Create** `cogos/analysis.py` and `tests/test_analysis.py`  
**Consumes** · pilot.run_phase receipts and sealed allocations  
**Produces** · `summarize(rows: list[dict]) -> dict, simulate(config: dict) -> dict, report(summary: dict) -> str`

- [ ] Write `test_analysis` and boundary cases. Check assert positive and not magnitude for gain 0.08 and interval [0.01,0.15]. Check 400 to 100 tokens yields 75% savings, zero denominators are undefined, identical seeds do not inflate N, 100 × 3 × 8 × 2 minutes gives 80 hours and an over-budget study is infeasible.
- [ ] Run `python -m unittest tests.test_analysis -v` and confirm failure at the missing interface or behavior.
- [ ] Average seeds within pair. Use 10,000 whole-pair bootstrap draws. On fresh power data run at least 10,000 simulations per scenario and size using the §6.6 criteria. Report detection, magnitude, joint and null rates plus compute forecasts. Generate pilot-report.md with amendment §5 checks. Stop for formal approval.
- [ ] Run `python -m unittest tests.test_analysis -v` and `python -m unittest discover -v`. Require all tests to pass before advancing.
- [ ] Record the checkpoint for `cogos/analysis.py` and `tests/test_analysis.py`. Include package initializers with task 1.

**Execution order for real data** · Complete all seven modules and their fixture tests before any model calibration. Use the runner and analysis together to assess each gate before launching the next phase. Keep simulated fixtures out of all measured results.
