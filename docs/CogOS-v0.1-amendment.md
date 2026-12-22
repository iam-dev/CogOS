# CogOS v0.1 · Amendment 1 to Revision 3

**Status** · Linux-first architecture approved. Development and calibration may proceed under this amendment. Confirmatory evaluation awaits a pilot report and explicit approval.

Read with [Revision 3](CogOS-v0.1-rev3.md). This amendment takes precedence where the two differ. The Linux application, frozen local model, SQLite controller, isolated scorer and permissions remain unchanged. MnemeBrain, Veyract, model training and distribution work stay outside v0.1.

## 1. What the experiment can establish

The source agent selects up to three of eight human-written tactics. A gain over generic advice could arise simply from seeing that catalog. Add T0 to estimate how much the previous investigation contributes to selection. Generation of new tactics and consolidation into durable skills remain separate future experiments. No free-text tactic generation enters this study.

| Arm | Selector evidence | Target receives |
|---|---|---|
| T0 · source-blind | Catalog and common selection instructions only | Validated blind selection |
| T1 · placebo | No selector | Generic, length-matched advice |
| T2 · source-conditioned | Same catalog and instructions plus sealed source observations, hypothesis and structured rule | Validated informed selection |
| T3 · expert | Frozen family key held by controller | A+C for linear or B+C+D for interaction |

### Matched calibration procedure

1. Keep the 30-pair difficulty screen restricted to T1 and T3. Neither T0 nor T2 outcomes may influence difficulty, catalog wording or model choice. Freeze these before the diagnostic. Use independent disposable data for development.
2. On fresh diagnostic pairs after difficulty lock, run all four arms for each matched seed. Finish the source investigation and commit the pre-catalog manifest before either selector receives the catalog. Isolate selectors in fresh contexts. T0 receives no source or target data, transcript, fitted values, family label, filenames, pair ID, cached state or feedback. Use the same empty evidence field structure with no content. Supply T2 only the three permitted source artifacts. Match selector model, sampling seed, instructions, catalog order, output cap and tool permissions. Record actual input lengths. T2 has more evidence tokens by design.
3. Apply the same deterministic validator, canonical rendering, token matching and T1 fallback to both selectors. Log failures and retain them in the assigned arm. Give each fresh target only the final note, never selector history or arm labels. Match target instance, trial pool, test order, sampling seed, tools and budgets. Randomize execution order. If two notes are byte-identical, report that fact and check whether predictions agree.
4. Report T2 − T0 and T0 − T1 as exploratory paired differences with whole-pair intervals after averaging seeds. Compare selection quality and fallback rates too. Keep this sample separate from power estimation and formal data.

| Pattern | Interpretation |
|---|---|
| T2 exceeds both T0 and T1 | Consistent with a contribution from source evidence under this selection procedure. Check uncertainty. |
| T0 and T2 both beat T1, with an uncertain T2 − T0 gap | The catalog appears useful. The contribution from experience remains unresolved. |
| T3 beats both selectors | Inspect family identification and tactic selection. |
| T3 and T2 fail to beat T1 | Check arithmetic, task difficulty, prompt comprehension and ceilings. |

T2 − T1 remains the sole planned confirmatory comparison for **selected advice versus generic advice**. T0 is required during calibration. A formal claim that source evidence itself adds value requires a separately approved, powered T2 − T0 comparison before formal data collection. A null diagnostic does not establish equivalence.

## 2. Restart and compression measures

Keep R1 (observations), R2 (observations and conclusion) and R3 (conclusion alone). Record restored-state tokens using the frozen tokenizer, complete formatted input tokens, wall time from inference request to final prediction, and exact accuracy. Count the serialized state separately from shared instructions. Also report full prompt lengths so token savings are interpretable.

For each matched arm j, average seeds within pair and weight pairs equally. Report absolute accuracy differences alongside the following ratios of arm means. Mark zero-denominator ratios undefined and report the underlying means.

- Retained accuracy = 100 × accuracy(j) / accuracy(R1). Values may exceed 100%.
- Restore-token savings = 100 × (1 − tokens(j) / tokens(R1)).
- Report latency and timeouts separately. Fewer tokens alone do not establish equal predictive utility.

Illustration only · At 80% accuracy in both R1 and R3, moving from 400 to 100 restore tokens retains 100% of R1 accuracy and saves 75% of restore tokens.

## 3. Allocation and recovery

Before each phase, seal a versioned allocation manifest with SHA-256. Include phase, pair ID, family, source and target generator seeds, ordered probe and evaluation partitions, sampling seeds, arm order, model and prompt hashes, tool permissions and budgets for probes, calls, tokens and time. Bind run artifacts to the manifest digest and source snapshot digest. Keep ground truth and allocation metadata outside the model context.

Use disjoint run IDs and independent seed streams for development, difficulty, padding, timing, diagnostic, power estimation and formal work. Linear machines draw triples (a,b,c). Interaction machines draw quadruples (a,b,c,d). Preserve distinct source and target parameters within a pair. Draw pairs independently. Repeated formulas across pairs are valid. Verify identical source snapshots across restart arms and identical target partitions across transfer arms.

| Event | Controller action |
|---|---|
| Completed turn | Atomically commit the response, observation, request ID, time and budget balances. A replay returns the stored result. |
| Infrastructure interruption | Resume only from a verified checkpoint. Reserve each call and its maximum budget before dispatch. Reconcile from a durable receipt or charge the reservation and mark an unrecoverable answer missing. Never regenerate a committed answer. No extra probes, tokens or fresh deadline. |
| Watchdog expires | Terminal. Score missing answers as incorrect and keep the run. |
| Invalid tool request | Reject and log. Charge attempted call and inference usage. Do not execute it. |
| Manifest mismatch | Stop, quarantine and flag the run. Investigate before accepting the dataset. |
| User cancellation | Preserve a separate terminal record and report incomplete pairs. No automatic replacement. Resolve incomplete allocation before inference. |

## 4. Decision and compute budget

Report three quantities separately for T2 − T1. Scientific evidence of a positive effect requires a 95% paired interval wholly above zero. Practical magnitude requires an estimated gain of at least 10 percentage points. The joint milestone requires both plus the integrity and safety criteria. An 8-point gain with a wholly positive interval meets only the scientific criterion. Simulate detection, magnitude and joint probabilities separately. At a true 10-point gain a symmetric continuous estimator exceeds that threshold about half the time. The 80% power criterion applies to detection alone.

**Proposed planning limit** · 120 sequential machine-hours total from calibration through any later formal run, with no paid compute. This is a proposed ceiling, not a measured runtime or spending authorization. Record the adopted ceiling before calibration. Log development time separately. Track actual usage and remaining hours at each phase. Include setup, padding comparisons, timing reruns, power simulations and scoring. Stop at the cap. If projected requirements exceed the ceiling, report infeasibility and preserve the statistical requirements.

| Full configuration | Sessions per seed | Sessions for three seeds |
|---|---:|---:|
| Source + informed selection + R1–R3 + T1–T3 | 8 | 24 |
| Same plus blind selection and T0 prediction | 10 | 30 |

Estimate total hours as the sum over session types of count × measured mean minutes / 60, plus overhead. Count only scheduled arms in partial screens. For example, 100 formal pairs × 3 seeds × 8 sessions × 2 minutes / 60 = 80 hours before overhead. The same number of full diagnostic pairs would require 100 hours. Neither figure is a measurement.

## 5. Pilot report and decision

Report the locked allocation, hashes, resource cap, exclusions, recovery events, control eligibility, padding equivalence, timings, compression, selection accuracy and all paired contrasts with uncertainty. Include required N, feasibility and a recommendation on whether the narrow claim suffices. Separate scripted checks from model results. Do not start the formal experiment until the report has been reviewed and the protocol frozen.
