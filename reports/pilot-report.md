# CogOS v0.1 pilot report

**Calibration remains paused.** The original report treated the repeated tree `"A"` as evidence that the models had failed to infer a rule. One original 7B replay actually stated its target formula correctly in prose. On the same three targets, changing the final format made 7B emit operation arrays in every complete answer. The revised 7B expert sessions scored 2/30, and the expert replays with all reference readings scored 6/30. The comparison shows how strongly the rule field depends on the readout. It leaves the models’ general reasoning ability unresolved.

## Reading the original rule field

All 18 original final answers contained the structured rule `"A"`. None of their written hypotheses identified the first input as the rule. The grammar allowed nested arithmetic arrays, but once the decoder opened a quote at the root of `rule`, it could only complete `"A"` or `"B"`. The final turn supplied no worked example. It also required all ten predictions before the hypothesis and tree. The test inputs first appeared on that final turn, after tool use had ended. The repeated `A` is a format-confounded observation. The original prediction scores still measure the outputs actually submitted.

The 7B reference replays show the distinction directly. On target 1 the prose gave `(2A − 3B + 4) mod 7`. The offset was correct and both slopes were wrong. On target 3 it gave `(2A − B + 3) mod 7`, which agrees with the target on **all 49 inputs**. That answer also submitted the tree `"A"` and scored only **3/10** on its earlier predictions. [Original 7B responses, readings and coefficients](7b-control-preflight.json)

## Paired final-format rerun

The revised final turn requests a hypothesis, then a rule, then ten predictions. Its worked example encodes the absolute difference between the inputs as `["abs",["sub","A","B"]]`. This illustrates nesting without revealing the target family. Each model used its original weights, chat template, temperature, sampling seeds, notes, targets and held-out inputs. Both changes were made together, so this comparison cannot attribute a difference to field order or the example individually. The calculator was still unavailable once the held-out inputs appeared.

| Model | Final format | Generic advice | Expert advice | Expert replay with readings | Complete answers | Exact trees among complete answers |
|---|---|---:|---:|---:|---:|---:|
| 3B | Predictions first | 5/30 | 5/30 | 6/30 | 9/9 | 0/9 |
| 3B | Hypothesis first | 1/30 | 3/30 | 3/30 | 6/9 | 0/6 |
| 7B | Predictions first | 3/30 | 3/30 | 3/30 | 9/9 | 0/9 |
| 7B | Hypothesis first | 2/30 | 2/30 | 6/30 | 6/9 | 0/6 |

Each score counts correct predictions out of 30 scheduled. With the revised format, each model completed one of three generic answers, two of three expert answers and all three replays. The other three autonomous answers per model reached the 512-token cap while generating the rule and supplied no predictions. All twelve autonomous exploration transcripts matched their originals through the last tool turn. [Rerun records, raw answers and stop reasons](hypothesis-first-preflight.json)

Five of the six complete 3B answers still gave `"A"` literally. Its one operation array also evaluated to the first input on all 49 grid points. All six complete 7B answers gave operation arrays. One generic answer copied the worked absolute-difference example exactly. Two reference replays gave `["sub","A","B"]`, even though both hypotheses described wrapping modulo seven and named the correct offset. No revised tree matched its target across the full grid. The 7B replay gained three correct predictions over the original, whereas the 3B replay lost three. These are exploratory observations on three reused targets with one seed each.

The revised 3B controls and replays took 15 minutes 35 seconds and 1 minute 6 seconds, respectively. The 7B controls and replays took 25 minutes 51 seconds and 2 minutes 49 seconds. The reruns used development compute and charged zero hours to calibration.

## What happened during exploration

Each model received the same three linear targets, matched seeds, note text, arm order and ten held-out inputs per target. The original 3B expert sessions each missed at least one of the three reference readings. The original 7B expert sessions each spent all three probes on the same input, `(1,0)`. The controller accepted all 7B tool requests. During the separate reference replays, each model received the expert note and all three correct readings in a fresh final turn. A scripted solver given those readings scored 30/30. [Original 3B records](constrained-control-preflight.json) · [Original 7B records](7b-control-preflight.json)

The original 7B controls took 15 minutes 36 seconds of development compute including setup. The replays took a further 2 minutes 25 seconds. The 7B server reached 7.69 GiB peak resident memory on two CPU threads in an environment capped at 8 GiB. This was a CPU-only measurement on this host.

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

Run these commands from the repository root. The first checks the paired comparison against the published raw answers and target coefficients. The second verifies all 120 published scores from the earlier development phase.

```sh
python -m reports.check_final_format
python -m cogos.report reports/published-development
```

The incomplete difficulty allocation has SHA-256 `5403ab3c557b1daba493d35e5d3829add5baf94642c40dfb2895ed23def5f889`. The control records include their configuration and allocation hashes. The revised software passed 78 tests, including a regression test for final field order and the worked example. The scripted fixture completed all 150 sessions. [Original post-merge CI](https://github.com/iam-dev/CogOS/actions/runs/51115028046) · [Final-format change and CI](https://github.com/iam-dev/CogOS/pull/2/checks)

Evidence for calibration would require a candidate that can predict held-out outputs with the expert readings on fresh development targets. The prespecified 30-pair difficulty screen, padding check, timing calibration, independent diagnostic and power analysis follow that decision. Formal approval remains pending. [Protocol and decision criteria](../docs/CogOS-v0.1-amendment.md)
