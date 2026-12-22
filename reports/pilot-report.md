# CogOS v0.1 pilot report

**Keep calibration paused on Qwen2.5 3B.** CogOS runs the Unknown World experiment locally on Linux. Constraining the model’s output fixed the missing predictions on three fresh machines. The model still scored 5/30 with generic advice and 5/30 with expert advice. The evidence supports shipping the experimental software for review and withholding the formal transfer experiment on this configuration.

## What the model did

| Prediction condition | Correct | What the model received |
|---|---:|---|
| Generic advice (T1) | 5/30 | A generic note and three opportunities to probe each machine |
| Expert advice (T3) | 5/30 | A length-matched note describing the linear family and the three reference probes |
| Expert replay, exploratory | 6/30 | The expert note and all three correct reference readings |
| Scripted solver | 30/30 | The same three readings and the known linear-family method |

The six autonomous sessions used three fresh linear targets, one matched sampling seed per target, and ten held-out inputs. Every session returned ten valid predictions and the same structured rule, `A`, meaning the output equals the first input. No expert session collected all three prescribed readings. Supplying those readings in a fresh final turn still yielded `A` on all three targets. A uniform guess has expected accuracy of 14.29%. This small sample cannot establish a transfer effect or identify which model size would succeed. [Per-target results and model responses](https://github.com/iam-dev/CogOS/blob/dfdd59a50496d82cd8fa77c071b91ffd8ad8520c/reports/constrained-control-preflight.json)

## What the earlier development run measured

The original decoder produced 104 correct predictions across 1,200 scheduled positions on five machine pairs and three seeds. It submitted 830 entries, eight of them invalid. Correctness among submitted entries was 12.53%. R1 (observations) and R2 (observations plus explanation) each scored 16.0%. R3 (explanation alone) scored 8.67%. The informed selector picked the exact expert tactics in zero of 15 sessions. The T2 minus T1 difference was −8 percentage points over scheduled predictions and −1.33 points among valid submissions. Output completeness differed substantially between arms. [Arm results, selection metrics, compression and paired intervals](https://github.com/iam-dev/CogOS/blob/dfdd59a50496d82cd8fa77c071b91ffd8ad8520c/reports/development-statistics.md) · [Scoring audit](https://github.com/iam-dev/CogOS/blob/dfdd59a50496d82cd8fa77c071b91ffd8ad8520c/reports/development-review.md)

## Calibration and resource accounting

| Protocol check | Evidence at the pause |
|---|---|
| Difficulty selection | The original linear screen scheduled 180 sessions. The checkpoint contains 76 completed sessions and one cancelled session. The remaining 103 never started. The screen yielded no eligibility decision. The interaction screen did not start. |
| Padding | The original frozen bank contains 93 notes of 83 tokens each. Behavioral equivalence of padded and unpadded generic advice remains unmeasured. |
| Timing and recovery | The original 150 development sessions had zero watchdog expirations, zero missing turns and 237 rejected tool calls. The six fresh control sessions completed with 11 rejected requests. The calibration watchdog and p95 remain unset. |
| Integrity | The 15 source snapshots reloaded against their stored digests, and all 120 original session accuracies reproduced from sealed inputs and predictions. The real-model records lack a separate count of unauthorized actions executed. |
| Independent diagnostic and power | Neither phase started. The required sample size, formal compute forecast and confirmatory transfer estimate remain undetermined. |

The old difficulty screen charged **5,977 seconds (1.66 hours)** against the 120-hour ceiling, leaving **118.34 hours** at the pause. The original development phase used 2.39 hours on its separate clock. On the patched decoder, the six fresh controls took 569 seconds including setup, and the three exploratory replays took a further 63 seconds. These timings apply to the pinned 4-bit model running on CPU. [Recorded machine time](https://github.com/iam-dev/CogOS/blob/dfdd59a50496d82cd8fa77c071b91ffd8ad8520c/reports/published-development/machine-time.json)

## Reproduction and review

Run `python -m cogos.report reports/published-development` from the review branch to recompute the original scores. The incomplete difficulty allocation has SHA-256 `5403ab3c557b1daba493d35e5d3829add5baf94642c40dfb2895ed23def5f889`. The fresh control data records its own configuration and allocation hashes. The 150-session scripted fixture and 75 passing software tests cover the runner, scoring and interruption handling. [Review branch and CI](https://github.com/iam-dev/CogOS/pull/1)

The first question for a revised model or prompt is whether it can produce a correct rule when it receives sufficient reference readings on fresh development targets. A promising candidate would still need the prespecified 30-pair difficulty screen, padding check, timing calibration, diagnostic and power analysis. Formal approval remains pending. [Protocol and decision criteria](https://github.com/iam-dev/CogOS/blob/dfdd59a50496d82cd8fa77c071b91ffd8ad8520c/docs/CogOS-v0.1-amendment.md)
