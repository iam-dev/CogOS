# CogOS v0.1 pilot report

**Keep calibration paused on both tested configurations.** CogOS runs the Unknown World experiment locally on Linux. On the same three target machines, Qwen2.5 3B scored 5/30 with either generic or expert advice. Qwen2.5 7B scored 3/30 with either kind of advice. These were well-formed predictions generated before either model could write its hypothesis. The structured rule field gave a misleading account of what the models expressed in prose.

## Reading the original rule field

All 18 original final answers contained the structured rule `"A"`. None of their written hypotheses identified the first input as the rule. The grammar allowed nested arithmetic arrays, but once the decoder opened a quote at the root of `rule`, it could only complete `"A"` or `"B"`. The final turn supplied no worked example. It also required all ten predictions before the hypothesis and tree. The test inputs first appeared on that final turn, after tool use had ended. The repeated `A` is a format-confounded observation. The original prediction scores still measure the outputs actually submitted.

The 7B reference replays show the distinction directly. On target 1 the prose gave `(2A − 3B + 4) mod 7`. The offset was correct and both slopes were wrong. On target 3 it gave `(2A − B + 3) mod 7`, which agrees with the target on **all 49 inputs**. That answer also submitted the tree `"A"` and scored only **3/10** on its earlier predictions. [Original 7B responses, readings and coefficients](7b-control-preflight.json)

## Original 3B results

| Prediction condition | Correct | What the model received |
|---|---:|---|
| Generic advice (T1) | 5/30 | A generic note and three opportunities to probe each machine |
| Expert advice (T3) | 5/30 | A length-matched note describing the linear family and the three reference probes |
| Expert replay, exploratory | 6/30 | The expert note and all three correct reference readings |
| Scripted solver | 30/30 | The same three readings and the known linear-family method |

The six autonomous sessions used three fresh linear targets, one matched sampling seed per target, and ten held-out inputs. Every session returned ten valid predictions and the same structured rule, `A`, meaning the output equals the first input. No expert session collected all three prescribed readings. Supplying those readings in a fresh final turn still yielded `A` on all three targets. A uniform guess has expected accuracy of 14.29%. This small sample cannot establish a transfer effect or identify which model size would succeed. [Per-target results and model responses](constrained-control-preflight.json)

## Original matched 7B comparison

| Condition | 3B correct / 30 | 7B correct / 30 |
|---|---:|---:|
| Generic advice (T1) | 5 | 3 |
| Expert advice (T3) | 5 | 3 |
| Expert final turn with all three reference readings | 6 | 3 |
| Scripted solver on those readings | 30 | 30 |

The Q4_K_M models received identical target machines, probe pools, held-out inputs, sampling seeds, arm order and note text. The llama.cpp build, chat template, grammar, temperature, context and token limits matched. The three replay prompts also matched byte for byte. All 60 autonomous 7B predictions were valid. All nine 7B answers, including the replays, submitted the rule `A`.

Every autonomous 7B expert session spent its three probes repeating the same input, `(1,0)`. The controller accepted all 7B tool requests. Supplying the three distinct reference readings still gave 7B only 3/30, with scores of 0/10, 0/10 and 3/10. Changing model size alone did not improve the observed scores on these targets. Three targets are too few to rank the models generally. [7B actions, answers and independent scoring inputs](7b-control-preflight.json) · [3B comparison records](constrained-control-preflight.json)

The 7B controls took 15 minutes 36 seconds of development compute including setup. The replays took a further 2 minutes 25 seconds. The 7B server reached 7.69 GiB peak resident memory on two CPU threads in an environment capped at 8 GiB. This was a CPU-only measurement on this host. Calibration used zero additional hours for the comparison.

## What the earlier development run measured

The original decoder produced 104 correct predictions across 1,200 scheduled positions on five machine pairs and three seeds. It submitted 830 entries, eight of them invalid. Correctness among submitted entries was 12.53%. R1 (observations) and R2 (observations plus explanation) each scored 16.0%. R3 (explanation alone) scored 8.67%. The informed selector picked the exact expert tactics in zero of 15 sessions. The T2 minus T1 difference was −8 percentage points over scheduled predictions and −1.33 points among valid submissions. Output completeness differed substantially between arms. [Arm results, selection metrics, compression and paired intervals](development-statistics.md) · [Scoring audit](development-review.md)

## Calibration and resource accounting

| Protocol check | Evidence at the pause |
|---|---|
| Difficulty selection | The original linear screen scheduled 180 sessions. The checkpoint contains 76 completed sessions and one cancelled session. The remaining 103 never started. The screen yielded no eligibility decision. The interaction screen did not start. |
| Padding | The original frozen bank contains 93 notes of 83 tokens each. Behavioral equivalence of padded and unpadded generic advice remains unmeasured. |
| Timing and recovery | The original 150 development sessions had zero watchdog expirations, zero missing turns and 237 rejected tool calls. The six fresh control sessions completed with 11 rejected requests. The calibration watchdog and p95 remain unset. |
| Integrity | The 15 source snapshots reloaded against their stored digests, and all 120 original session accuracies reproduced from sealed inputs and predictions. The real-model records lack a separate count of unauthorized actions executed. |
| Independent diagnostic and power | Neither phase started. The required sample size, formal compute forecast and confirmatory transfer estimate remain undetermined. |

The old difficulty screen charged **5,977 seconds (1.66 hours)** against the 120-hour ceiling, leaving **118.34 hours** at the pause. The original development phase used 2.39 hours on its separate clock. On the patched decoder, the six fresh controls took 569 seconds including setup, and the three exploratory replays took a further 63 seconds. These timings apply to the pinned 4-bit model running on CPU. [Recorded machine time](published-development/machine-time.json)

## Reproduction and review

Run `python -m cogos.report reports/published-development` from the repository root to recompute the original scores. The incomplete difficulty allocation has SHA-256 `5403ab3c557b1daba493d35e5d3829add5baf94642c40dfb2895ed23def5f889`. The fresh control data records its own configuration and allocation hashes. The 150-session scripted fixture and 77 passing software tests cover the runner, scoring and interruption handling. [Post-merge CI for the original report](https://github.com/iam-dev/CogOS/actions/runs/51115028046)

The original scores warrant keeping calibration paused. Establish whether a revised readout produces faithful expression trees and accurate held-out predictions on fresh development targets before calibration. A promising candidate would still need the prespecified 30-pair difficulty screen, padding check, timing calibration, diagnostic and power analysis. Formal approval remains pending. [Protocol and decision criteria](../docs/CogOS-v0.1-amendment.md)
