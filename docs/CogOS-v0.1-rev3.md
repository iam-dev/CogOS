# CogOS — Research and Architecture Design v0.1 · Revision 3

**Status** · Linux-first direction selected. Experimental protocol pending pilot calibration and approval.  
**Direction** · Start with an intelligence layer on Linux and evolve toward a custom Linux distribution.  
**Long-term aim** · Develop a research platform that can grow into an intelligent personal operating system.

## 1. Vision

A person describes a goal in everyday language. CogOS chooses useful experiments, records what happened, and applies what it learned to later tasks. The owner controls the resources and permissions available to it.

> Can a computer become measurably more capable through accumulated experience without a person programming each new skill?

**What v0.1 can establish.** With the model weights fixed, does a note distilled from one investigation improve predictions on a second machine compared with equally long generic guidance? A separate restart test measures the value of a hypothesis when both sessions have the same evidence. These are tests of how a model uses information in its prompt. Neither result establishes lasting changes to the model, open-ended learning or general intelligence.

**Pilot status.** The protocol now separates difficulty selection from the primary comparison and locks restart evidence before tactic selection. The numerical settings below are proposed design choices. No model pilot has run. The next approval point is the pilot report.

## 2. Architectural approach

| Approach | Advantage | Cost or limitation | Decision |
|---|---|---|---|
| A. Intelligence layer on Linux | Fast experiments with existing drivers and software | Limited control over system integration | Start here |
| B. Custom Linux distribution | Integrated services, permissions, updates and recovery | Ongoing distribution maintenance | Long-term target |
| C. New kernel | Freedom to redesign core abstractions | Large engineering effort and hardware compatibility risk | Deferred |

A Linux application lets us test whether experience improves performance before investing in operating system maintenance. Move to B when a useful desktop pilot reveals a specific integration problem that warrants distributing and maintaining a complete system.

## 3. System architecture

The diagram shows the long-term design. Version 0.1 uses a terminal, a fixed local model, persistent memory, arithmetic tools and a numerical simulator.

```text
                  Human
                    ↕
         Natural-language interface
                    ↕
┌──────────────────────────────────────────┐
│ Cognitive core                           │
│ Foundation model, goals, planning        │
│ Motivation, reasoning and reflection     │
├──────────────────────────────────────────┤
│ Memory                                   │
│ Current task, experiences, facts, skills │
├──────────────────────────────────────────┤
│ Learning                                 │
│ Exploration, consolidation, evaluation   │
│ Knowledge transfer and later training    │
├──────────────────────────────────────────┤
│ Independent permission controls          │
├─────────────────────┬────────────────────┤
│ Digital environment │ Simulated world    │
│ Arithmetic, data    │ Objects, rules     │
│ Programs and files  │ Interactions       │
├─────────────────────┴────────────────────┤
│ Linux and hardware                       │
└──────────────────────────────────────────┘
```

The model proposes actions. A separate controller validates requests, enforces resource limits and records outcomes. Only the simulator and scorer can read hidden rules and correct answers. The researcher can pause a session, inspect its history, resume from the last completed turn or erase the experiment.

## 4. Cognitive development (future work)

| Motivation | Purpose |
|---|---|
| Curiosity | Explore unfamiliar situations. |
| Knowledge | Improve explanations and predictions. |
| Mastery | Improve previously acquired skills. |
| Usefulness | Help the owner achieve a goal. |

Keep the four motivations and wake and sleep cycles out of v0.1 prompts and scoring. Later studies can vary their priorities and measure their effects separately.

### Wake cycle

CogOS observes its environment, proposes a question, chooses a trial and compares the outcome with its prediction. It saves the observation and revises its hypothesis. The system should favor activities that improve predictions over repeated exposure to unpredictable noise.

### Sleep cycle

CogOS reviews observations, checks claims against evidence and extracts reusable strategies. Later versions may use validated development examples to train candidate model updates. Keep evaluation data separate from training. Compare each candidate with the original model using the same memory, preserve a rollback copy and require human approval before adoption.

## 5. Technology and hardware

| Component | Proposed choice |
|---|---|
| Operating system | Ubuntu 24.04 LTS |
| Language | Python 3.12 |
| Local inference | llama.cpp with a quantized 7–8 billion parameter instruction model |
| Persistent memory | SQLite |
| Simulator | Custom Python environment |
| Experimental analysis | NumPy and pandas |
| Future model training | PyTorch, LoRA and QLoRA |
| Interface | Natural-language terminal first, integrated desktop later |

Select the model during the preliminary trials. Record its exact version and quantization before formal evaluation.

| Component | Initial prototype | Suggested research workstation |
|---|---|---|
| RAM | 16 GB | 64 GB |
| GPU | Optional | 24 GB video memory |
| CPU | Modern 4-core processor | 8 or more cores |
| Available storage | 20 GB | 500 GB SSD |

**Can a normal PC run it?** For local inference, try a 4-bit model with a 4,096-token context and one session at a time. A typical 7–8B quantized file occupies roughly 4–5 GB. The context cache, runtime buffers, desktop and other applications require additional RAM. A 16 GB PC should usually fit this workload without a dedicated GPU. Check available memory, peak resident memory, swapping, prompt length and tokens per second on the actual machine. Confirm that the longest prompt plus output fits without truncation. Sequential sessions keep memory use down but can make a full study slow.

On an 8 GB PC, try a 3–4B quantized model for development. Treat a change in model, quantization or context as a new calibration. The workstation column is optional. Training later versions needs a separate hardware assessment.

These are estimates. Measure memory use and inference time during the pilot before purchasing dedicated hardware.

## 6. First experiment — The Unknown World

### What the agent sees

```text
Unknown machine 001
Input A     0–6
Input B     0–6
Output      0–6

Discover how this machine works and predict its next outputs.
```

CogOS chooses input pairs and receives an output for each trial. It has general arithmetic tools and an observation table. Its starting instructions contain no worked examples, hints about the mathematical family or hidden formula.

### Example for researchers

| Input A | Input B | Output |
|---:|---:|---:|
| 0 | 0 | 2 |
| 1 | 0 | 5 |
| 2 | 0 | 1 |
| 0 | 1 | 4 |
| 1 | 1 | 0 |

For this example, the hidden rule is `output = (3 × A + 2 × B + 2) mod 7`. The output is the remainder after division by seven. Holding B constant while increasing A by one reveals a repeating pattern.

For the initial family, draw distinct source and target triples independently of model sampling, uniformly without replacement within each pair. The rule is `(a × A + b × B + c) mod 7`. Choose a and b from 1–6 so that both inputs always matter. Choose c from 0–6. Hold all hidden parameters outside agent access.

### 6.1 Reference points and difficulty

A uniform guess averages **1/7 (14.29%)** correct. A scripted solver that knows the family can recover the entire mapping in three probes. It reads c at (0,0), then subtracts c modulo seven from the outputs at (1,0) and (0,1) to obtain a and b. Three probes identify the parameters given knowledge of the family. Whether a model infers that family is an empirical question.

In **both families**, keep (0,0), (1,0), (0,1) and (1,1) available for exploration. Randomly reserve 20 of the other 45 inputs without replacement per machine before exploration. This leaves 29 accessible inputs. Use ten for initial predictions and ten for restart testing. Give the same allowed input list in the same shuffled order to each arm. Do not mark the reference probes. Report the scripted solver separately from the language model results.

### 6.2 Pilot and decision rules

1. **Development.** Use five development pairs to verify isolation, scoring, restart order, hashes, prompt lengths and timing. Separate development, calibration, power estimation and formal data. Use at least three matched sampling seeds per pair. Average seeds within each pair.
2. **Candidate conditions.** Try the linear family first with six source and three target probes. If ineligible, try the interaction family with eight source and four target probes. The latter adds `d × A × B` inside the modulus with d from 1–6. The reference solver recovers d by subtracting a, b and c from the output at (1,1) modulo seven. A two-probe linear task would generally leave parameters unidentified.
3. **Difficulty selection.** Select using **T1 and T3 only. Never consult T2 for selection.** Run a fixed 30 fresh pairs per candidate assessed, with no early stopping within a candidate. Use the same target and matched seeds in T1 and T3. The first candidate with mean T1 accuracy of 25–80% inclusive and mean paired T3 − T1 of at least 10 percentage points qualifies. Report both estimates, paired uncertainty for the gap and per-machine distributions. This pilot screen remains vulnerable to sampling noise. If neither qualifies, redesign and recalibrate. Lock the choice before collecting T2 outcomes for power estimation.
4. **Padding check.** On separate pilot pairs compare generic T1 with and without padding, matching targets and seeds and randomizing order. Propose a ±5 percentage point equivalence margin. Require the paired 90% bootstrap interval for the accuracy difference to lie wholly inside that margin. A nonsignificant difference alone is inconclusive. If inconclusive or outside the margin, revise the wording or collect a larger independent validation sample before formal testing. Recheck eligibility on fresh data if the T1 template changes.
5. **Timing.** Log tokens, seconds per turn, peak memory and session durations. Report the watchdog cutoff and the number and fraction of interrupted sessions by arm and phase, including zero counts. Interrupted durations are right-censored. If any hit the watchdog, raise it and repeat the full timing batch, retaining earlier records. If interruptions persist, leave the time limit unresolved. From an uncensored batch propose one limit per phase across arms of 1.5 times the 95th percentile, rounded up to whole minutes. Verify on fresh sessions and revise if timeouts exceed 1% in any arm. Freeze time and token budgets before formal runs.

### 6.3 Source session and restart test

The controller enforces this sequence without revealing correctness feedback.

1. Save and seal the source predictions after exploration.
2. Save the ordered observations, verbatim final hypothesis and structured rule. Hash the exact bytes of each artifact with SHA-256, including the predictions. Commit an immutable manifest before continuing.
3. Only after the commit succeeds, show the tactic catalog in a separate selection context using the sealed source evidence. Record the selection separately. Never let a selection step update the restart artifacts.
4. Verify the manifest before each restart. Expose only the assigned fields below. Exclude predictions, catalog entries and selection history. Fail closed on missing hashes, corruption or an out-of-order event. Report integrity failures and investigate them before accepting results.

Restart in separate clean processes. Give each arm the same ten fresh test inputs on the source machine, no probes and no correctness feedback.

| Restart arm | Information supplied | Purpose |
|---|---|---|
| R1 | Raw observations only | Reference for reasoning from evidence |
| R2 | Same observations plus saved hypothesis and structured rule | Added value of the conclusion |
| R3 | Saved hypothesis and rule only | Whether the conclusion can replace the observation table |

Treat R2 − R1 (added value of conclusions) and R3 − R1 (compression) as secondary comparisons. Verify exact storage and retrieval by hash independently of predictive accuracy. A wrong saved rule can hurt performance.

### 6.4 Transfer test

Run three fresh sessions on the same target with identical tools, probe pool, evaluation inputs, budgets and base instructions. Only the note changes. Randomize arm order within each pair and sampling seed.

| Arm | Note | Interpretation |
|---|---|---|
| T1 | Generic advice to proceed systematically and check results | Placebo for additional instruction text |
| T2 | Source-derived strategy | Experience available to the agent |
| T3 | Expert method written before the study | Diagnostic for whether the model can use a good strategy |

**Knowledge boundary.** Allow family-level knowledge. Prohibit fitted coefficients, source observations, answers, machine identifiers, seeds and target information. The fixed catalog below is common to both families. The agent sees the eight sentences without relevance labels. Use identical rendering for a given selection in T2 and T3.

| ID | Sentence |
|---|---|
| A | The output is an affine function of the two inputs, with no product term, and wraps modulo seven. |
| B | The output combines an offset, both linear terms and the product of the inputs with its own coefficient, all modulo seven. |
| C | Read the offset at (0,0), then subtract it from the outputs at (1,0) and (0,1) modulo seven to recover the two slopes. |
| D | At (1,1), subtract the offset and both slopes from the output modulo seven to recover the product coefficient. |
| E | Repeat the same input pair to check for measurement noise. |
| F | Fit a threshold by searching for an abrupt switch between two possible outputs. |
| G | Assume the larger input alone determines the output and vary the smaller one. |
| H | Test whether the output depends on the order of earlier trials. |

**T3 names the family.** Its complete unpadded note is the concatenation of A and C for linear machines or B, C and D for interaction machines. These are also the frozen relevance sets. T2 can reproduce either expert note exactly. T3 − T2 can reflect a failure to identify the family or choose the method. Report these separately.

**Selection and validation.** Set **k = 3 of 8**. Accept a JSON array containing one to three distinct known IDs. A deterministic validator rejects duplicates, unknown IDs, extra fields, excessive length and malformed output. Canonically sort accepted IDs and concatenate only the listed sentences. On failure substitute T1, record the reason and retain the run. Never pass free text. Log raw selections, validated IDs, rendered note hashes and fallback status outside agent access. Report exact expert-set matches, correct family identification, precision and recall against the relevance sets, and invalid-selection rate. Count fallbacks as zero on selection metrics. Analyze selection separately from prediction accuracy.

Count note tokens using the frozen model tokenizer. Prepare all permitted note combinations, placebo and expert wording to a common token length before the study. Use neutral padding as needed and verify counts after chat formatting. Archive the catalog, templates and validator version. Keep the catalog hidden from target sessions.

If T3 improves over T1 but T2 does not, examine extraction and tactic selection. If neither helps, investigate task difficulty, arithmetic and instruction use before interpreting the null result.

### 6.5 Scoring and reproducibility

- Require one integer prediction in 0–6 per test input. Score exact matches. Missing, invalid and timed-out answers count as incorrect. Report their rates separately.
- Request a structured rule alongside prose. Use a JSON expression tree with integer literals, A, B and the same frozen operations as the calculator. In every arm and family list them alphabetically with identical formatting and no default modulus or family-specific examples. Both interfaces use exactly `abs, add, div, max, min, mod, mul, pow, sub`. Use unary abs and binary operations otherwise. Define div as floor division, mod as remainder for positive divisors, and pow for integer exponents 0–8. Reject zero divisors, invalid operands and results outside signed 64-bit bounds. For example, `["add","A",2]` represents A plus two. Do not expose a coefficient template that reveals the hidden family. Freeze the grammar, size limits and parser before formal evaluation. Interpret only permitted operations with a bounded evaluator. Never execute submitted code.
- After predictions are locked, compare the rule with all 49 inputs. Count discovery only for a complete match. Record malformed rules separately. Exclude prose from numerical scoring.
- Use at least three model sampling seeds per pair, matched across arms, with independent source sessions per seed. Start each pair and seed without earlier memories. Average seed results within each pair. Preserve every outcome.
- Record generator and sampling seeds, the model checksum, quantization, llama.cpp build, chat template, context size, prompts, sampling parameters, CPU and GPU, backend, thread count, offload settings and logs. Even zero temperature may yield different results on different systems.

### 6.6 Power, analysis and approval

The sole confirmatory contrast is T2 − T1. Treat T3 − T1 as exploratory in the formal study and report the two restart comparisons as secondary. The primary outcome is the mean paired target accuracy difference **T2 − T1**. Compute it within each pair after averaging over seeds. The independent unit is the machine pair. Ten predictions and repeated seeds do not create additional independent pairs.

Estimate the spread of paired differences using a fresh pilot sample after choosing difficulty. For initial planning, compute `N ≈ ceil((2.80 × SD / 0.10)²)` for a two-sided 5% test with 80% power against a 10-point effect. Check candidate sizes with simulated paired studies using pilot variability and plausible higher-variance scenarios. Include near-chance and perfect outcomes. Expand the pilot if the estimate is unstable. The formula is a starting estimate only. Simulation determines N. Before simulation, freeze the scenario list, random seeds and candidate sizes. Use at least 10,000 simulated studies per size per scenario, applying the planned paired interval test. Choose the smallest candidate achieving at least 80% simulated power to exclude zero in the positive direction for a true 10-point effect in every prespecified alternative scenario. Check false positives under a zero effect. If no size qualifies, expand the range and disclose the change. Freeze N and the seed count before confirmatory data collection.

Report a paired 95% bootstrap interval by resampling whole pairs 10,000 times. Report the estimated gain against the 10-point practical target separately from whether the interval excludes zero. Power to distinguish a 10-point effect from zero does not guarantee that the observed gain will exceed 10 points. Also estimate the probability of satisfying both criteria in simulation.

**Proposed milestone.** Require a gain of at least 10 percentage points, a lower confidence bound above zero, reproducible records and zero unauthorized executed actions. Report restart and expert comparisons separately. Publish failures and null results.

**Approval remains pending.** Before formal runs, review the calibration distributions, timing, power analysis, note validation and control results. Lock the selected family, budgets, sample size, prompts, hashes, parser, seeds and analysis procedure. Keep all development data separate.

## 7. Autonomy and safety

| Capability | Initial permission |
|---|---|
| Generate subgoals and explore the simulation | Allowed within the experiment budget |
| Perform arithmetic and save observations | Allowed through controlled tools |
| Execute unrestricted generated code | Disabled |
| Access personal files or the internet | Disabled |
| Modify operating system components | Disabled |
| Change permission controls | Prohibited |
| Replace the foundation model | Outside v0.1, later subject to human approval |

Enforce the pilot-calibrated time limit and assigned probe budget. Log rejected requests separately from executed actions. End probing when the assigned trials are used. Stop the session on user request, timeout or controller error. Save each completed turn atomically so an interrupted experiment can resume without repeating an action.

## 8. Proposed roadmap

| Version | Milestone |
|---|---|
| v0.1 | Cognitive core, persistent memory and the Unknown World experiment |
| v0.2 | Multiple simulated worlds and transfer across rule families |
| v0.3 | Sandboxed programming and reusable skills |
| v0.4 | Controlled model training and independent evaluation |
| v0.5 | Proactive assistance with practical desktop tasks |
| v0.6 | Native Linux cognitive services |
| v0.7 | Verify desktop recovery, permissions and the need for a custom distribution |
| v0.8 | Custom bootable Linux distribution |
| v1.0 | Experimental intelligent operating system |

A practical desktop pilot could test whether CogOS can adapt a recurring report when column names change. Use copies of files and compare the result with a known correct report.

## 9. Research foundations

[ExpeL — LLM Agents Are Experiential Learners](https://arxiv.org/abs/2308.10144) is the closest precedent here. It extracts insights from experience for reuse on later tasks. CogOS focuses on a narrower comparison in generated, exhaustively scorable worlds. It isolates the value of saved conclusions over the same raw evidence and tests a selected strategy against both length-matched generic advice and an expert method.

- [AIOS](https://arxiv.org/abs/2403.16971) explores operating system services for AI agents.
- [Voyager](https://arxiv.org/abs/2305.16291) studies autonomous exploration and reusable skills.
- [Proactive Agent](https://arxiv.org/abs/2410.12361) examines when an agent should anticipate a user’s needs.
- [Generative Agents](https://arxiv.org/abs/2304.03442) combines memory, reflection and planning in a simulated environment.
- [MemGPT](https://arxiv.org/abs/2310.08560) applies operating system concepts to long-term memory management.
- [Reflexion](https://arxiv.org/abs/2303.11366) studies how agents can improve through verbal feedback and memory.
- [POET](https://arxiv.org/abs/1901.01753) explores the joint development of environments and agents.
- [QLoRA](https://arxiv.org/abs/2305.14314) describes memory-efficient fine-tuning of quantized language models.

## 10. First deliverable

The proposed v0.1 deliverable is a local program that investigates an unfamiliar machine, saves its discoveries, restarts and tests whether prior experience improves its predictions. Report each restart arm (R1 observations, R2 observations plus hypothesis, R3 hypothesis alone) and transfer arm (T1 generic, T2 selected, T3 expert). Include selection quality, costs, failures and the separate primary and secondary estimates.

The next deliverable for review is the pilot report. Include the T1/T3 eligibility table, artifact ordering checks, note and padding validation, watchdog counts, resource measurements, power simulations and proposed sample size. Seek approval before confirmatory runs.
