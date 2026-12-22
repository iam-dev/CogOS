# Development verification

Qwen2.5-3B-Instruct Q4_K_M completed 150 development sessions across five disposable machine pairs and three matched seeds. All 150 sessions reached a committed final turn. A completed session can contain an invalid or incomplete answer. Missing predictions count as incorrect.

| Arm | Mean exact accuracy | Missing predictions | Mean seconds per session |
|---|---:|---:|---:|
| source | 6.7% | 20 / 150 | 118.6 |
| R1 | 16.0% | 0 / 150 | 32.6 |
| R2 | 16.0% | 0 / 150 | 22.0 |
| R3 | 8.7% | 30 / 150 | 21.2 |
| T0 | 0.7% | 140 / 150 | 91.1 |
| T1 | 11.3% | 0 / 150 | 101.2 |
| T2 | 3.3% | 100 / 150 | 98.4 |
| T3 | 6.7% | 80 / 150 | 73.6 |

These development observations cover a small disposable sample. The high number of missing predictions in several arms matters for interpreting the scores. Formal inference requires a qualified calibration and pilot review.

The scripted backend also completed 150 development sessions. The release suite checks every reference machine, controller recovery, information isolation and inference limits.

## Independent verification

A second reviewer recomputed all 120 scored sessions from the sealed machine parameters and evaluation inputs. Each published accuracy matched. The remaining 30 sessions were tactic selections.

All 120 scored sessions had absent or malformed rule expressions. In 37 sessions the scorer received no usable prediction array. Of these, 24 responses were invalid JSON, ten returned a top-level array, and three omitted the required predictions list. Together these accounted for 370 missing predictions out of 1,200. The controller logged 237 rejected tool turns and zero missing turns or timeouts. This identifies a model-output formatting problem even when the inference call completes.

The blind selector chose the interaction-family expert tactics in all 15 linear-world trials. The informed selector chose them ten times. Where both selectors produced identical notes, the ten corresponding target prediction arrays matched. These results warrant checking model suitability before interpreting any experience-transfer effect.
