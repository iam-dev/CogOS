# Development scoring audit

The v0.1.0 report scores ten scheduled predictions per scored session and assigns zero to missing or invalid values. To assess the effect of output format, the table below also uses only valid, in-range integer predictions as the denominator. This second measure is descriptive. Completeness differed by arm.

| Arm | Correct | Submitted entries | Valid entries | Correct / scheduled | Correct / valid |
|---|---:|---:|---:|---:|---:|
| source | 10 | 130 | 130 | 6.67% | 7.69% |
| R1 | 24 | 150 | 150 | 16.00% | 16.00% |
| R2 | 24 | 150 | 147 | 16.00% | 16.33% |
| R3 | 13 | 120 | 115 | 8.67% | 11.30% |
| T0 | 1 | 10 | 10 | 0.67% | 10.00% |
| T1 | 17 | 150 | 150 | 11.33% | 11.33% |
| T2 | 5 | 50 | 50 | 3.33% | 10.00% |
| T3 | 10 | 70 | 70 | 6.67% | 14.29% |
| All | 104 | 830 | 822 | 8.67% | 12.65% |

Across the scored sessions, 104 of 830 submitted entries were correct (12.53%). Eight submitted entries were invalid. Among the 822 valid entries, 12.65% were correct. The uniform-guess reference is 14.29%. These outcomes share machine pairs and sampling seeds.

The T2 versus T1 difference was −8 percentage points over scheduled predictions and −1.33 points among valid submissions. The output failures complicate interpretation of the apparent difference. All submitted rules were absent or malformed.

The original linear calibration was paused after 76 of 180 sessions. The recorded difficulty-phase compute charge was 5,977 seconds, including startup. No completed eligibility decision exists for that screen. New decoding and failure semantics require a fresh development allocation before evaluating a new configuration.

Recreate the development statistics from the included records with `python -m cogos.report reports/published-development`.

## Fresh controls with constrained decoding

**Recommendation. Keep calibration paused on the 3B configuration.** On three fresh target machines, both the generic and expert sessions produced 30 valid predictions and got five right (16.7%). The uniform-guess reference is 14.3%. These three machines and one sampling seed per machine give a development check. The protocol’s eligibility decision requires 30 pairs and three matched seeds per pair.

| Linear target | Generic advice, correct / 10 | Expert advice, correct / 10 | Expert final turn with reference readings, correct / 10 |
|---|---:|---:|---:|
| 1 | 1 | 2 | 2 |
| 2 | 3 | 2 | 2 |
| 3 | 1 | 1 | 2 |
| **Total** | **5 / 30** | **5 / 30** | **6 / 30** |

Each autonomous session had the same target, test inputs and sampling seed as its counterpart. The three pairs and the six-session order were saved before inference. All six sessions completed. The controller rejected 11 tool requests. All six final answers reported the rule `A`, meaning the output equals the first input. That rule matched just 7 of the 49 input combinations on each machine.

The expert note specified three probe coordinates. None of the three expert sessions collected all three. To test whether probe choice explained the low scores, an exploratory replay supplied the three correct simulator readings in a fresh final turn for each target, keeping the expert note, sampling seed and test order. All three replays again reported `A`. With exactly the same readings, the scripted reference solver got 30 of 30 predictions right. The final grammar forced predictions before the hypothesis and allowed only `"A"` or `"B"` as root strings in the rule field. The low prediction scores stand. The repeated `A` cannot diagnose what the model inferred from those observations. [Pilot report](pilot-report.md)

The six sessions used 9 minutes 29 seconds of development compute including setup. The three replays took a further 63 seconds. These runs used the pinned 4-bit Qwen2.5 3B on CPU. The historical screen remains paused at 76 of 180 sessions. Difficulty eligibility, the transfer effect and the required sample size remain undetermined. A candidate model or prompt should first show on fresh development targets that it can use the expert note and recover the rule before committing calibration hours.

The machine-readable records include the allocated inputs, hidden coefficients for independent rescoring, model predictions, accepted and rejected actions, rule scores, and the exploratory replays. [Download the records](constrained-control-preflight.json)
