# CogOS v0.1

CogOS is a Linux research application for testing whether a local language model can use the results of one investigation to do better on another. It runs the **Unknown World** experiment. A model probes a simulated machine, predicts unseen outputs and saves its explanation. Fresh sessions receive different combinations of its observations, explanation and selected advice.

## Run locally

Use Python 3.12 or later and run these commands from the checkout.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
python -m unittest discover -v
python -m cogos.pilot --config configs/fixture.json --phase development
```

The fixture uses a scripted investigator to exercise the controller, simulator and analysis. Its scores are for software verification. Run the model backend for research measurements.

### Local model

On Linux x86_64 the following command fetches a pinned llama.cpp binary and a 4-bit Qwen2.5 3B model, verifies both checksums and starts an inference server on your loopback interface. Allow approximately 2.2 GB of free disk space. Keep this terminal open during inference.

```sh
./scripts/start-local-model.sh
```

From another terminal, activate the Python environment and run:

```sh
python -m cogos.pilot --config configs/local.json --phase development
```

The configuration records the model, backend, seed allocation and resource limits. Set CPU metadata for the machine actually running inference. Keep research output outside the checkout's tracked files. Use fresh run directories for new configurations.

## What the arms measure

| Arm | What the model receives |
|---|---|
| R1 | Raw observations from its source investigation |
| R2 | The same observations plus its saved conclusion |
| R3 | Its saved conclusion alone |
| T0 | Tactics chosen from a fixed catalog by a selector blinded to the source |
| T1 | Generic advice |
| T2 | Tactics selected using the sealed source evidence |
| T3 | Expert-selected tactics from the same catalog |

Probe pools, hidden test inputs and seeds are matched across the relevant arms. T2 versus T1 tests the predictive value of selected advice over generic advice. T2 versus T0 is the diagnostic for the additional contribution from seeing the source evidence. Confirmatory evaluation requires review of pilot results.

## Design and evidence

Calibration is paused. When asked to write a hypothesis and rule before predicting, Qwen2.5 3B scored 1/30 with generic advice and 3/30 with expert advice. Qwen2.5 7B scored 2/30 in both conditions on the same three targets. Three of six autonomous answers per model hit the token limit. The pilot report compares both formats and distinguishes the models’ written hypotheses, submitted rules and predictions. [Pilot report](reports/pilot-report.md)

- [Research protocol](docs/CogOS-v0.1-rev3.md)
- [Protocol amendment and approval boundary](docs/CogOS-v0.1-amendment.md)
- [Engineering implementation plan](docs/CogOS-v0.1-pilot-plan.md)
- [Hardware smoke measurement](reports/hardware-smoke.json)

The local model uses its own upstream terms. Review them when redistributing model files. The launcher obtains the model from its published GGUF repository. [Qwen2.5-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct) · [Quantized weights](https://huggingface.co/bartowski/Qwen2.5-3B-Instruct-GGUF)

[Local-model development report](reports/development.md) · [Scored session records](reports/development-results.json)

Generate the tables and whole-pair intervals from a completed phase with `python -m cogos.report runs/model`. The reader verifies each saved result against its allocation and configuration before computing the report. The phase runner writes progress to `progress.json` and saves per-turn receipts in SQLite. See the [development statistics](reports/development-statistics.md).

### Reproduce the published development report

From a clean checkout, run `python -m cogos.report reports/published-development`.
The directory contains the original configuration, machine allocation, result rows and their recorded SHA-256 digests. The clock snapshot includes elapsed time through the pause in the first calibration screen. These development records use the original unconstrained decoder.

### Testing the constrained decoder

CogOS applies a llama.cpp grammar to tool actions, catalog selections, and final predictions. The controller still checks permissions, arithmetic limits and the requested input pool. See the [scoring audit](reports/development-review.md) and [local-model format check](reports/constrained-format-smoke.json).

Start fresh development runs in a new `run_dir`. The configuration fingerprint includes the decoder, and old results retain their original fingerprint. If inference infrastructure fails, check `progress.json` for the session and error, then inspect its checkpoint before resuming. Uncertain dispatched turns remain charged. Use the sealed manifest when analyzing a phase so missing allocations and infrastructure failures are visible.

A backend outage before dispatch can resume within the session's original deadline. A lost dispatched tool or final turn makes the phase incomplete. The runner stops at that session on restart and keeps the original charge. If the original deadline passes during an outage, preserve the run directory and record the interruption. The current protocol has no replacement-pair rule. Any fresh allocation needs its own directory, independent seeds and an accounting of the hours already spent.

The final answer is scored as one JSON document. If generation reaches the token cap before the closing brace, the row records an invalid answer regardless of which fields were complete.
