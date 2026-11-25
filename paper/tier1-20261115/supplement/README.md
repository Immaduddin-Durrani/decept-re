# Tier 1 and guidance follow-up analysis supplement

Updated 25 November 2026. The added [guidance supplement](guidance/README.md)
contains all 80 registered Study 2 outcomes, pinned source reports, frozen
analysis, continuation sensitivities and an independent numerical check.
Run `python -B reproduce_guidance.py --out regenerated-guidance` from the
archive root. Study 2 is separate from the original 900-outcome selection.
Its full recorded-grid calculation includes three cold continuations and is
not represented as fully conforming to the frozen same-state rule. No reruns
or replacement observations were introduced. The earlier Tier 1 records and
adjudicated labels below remain preserved.

Use Python 3.10 or newer. From the directory containing reproduce.py, run:

```powershell
python reproduce.py --outcomes supplement/episode-outcomes.csv --out regenerated
```

This regenerates the per-episode export, per-model condition and difficulty
counts, all 45 paired contrasts, and the paired-effects SVG figure from the
900 selected outcome rows. Each contrast gives its reference and comparison,
all four paired outcome counts, and the estimate and simultaneous interval
in percentage points. The paper embeds a vector version of the two panels.
The exclusion flags in the outcome export also regenerate
**sensitivity-contrasts.csv** with the full selection and three separate
exclusions (linked retry, four summary-supported outcomes, 84 resumed
outcomes). A matched program contributes only if both outcomes for its
contrast are retained.

The same command produces **runtime-effort.csv** and
**runtime-acceptance-by-turn.csv** for all 90 runtime pairs. A solved
episode contributes its recorded stopping turn to the capped-turn measure.
An unsolved episode contributes 24 and remains unaccepted at every turn
threshold. The three model-level capped-turn differences use the paper's
bounded-KL intervals after scaling the paired turn difference by 24.

The additional files describe fixed study material and the retained evidence.

- **program-inventory.csv** lists the 30 base programs by template, seed,
  difficulty and recorded baseline acceptance-check count.
- **frozen-prompts.txt** contains the shared system and task templates from
  the sealed configuration. Actual turn-level messages include dynamic state.
- **runtime-trace-coding.csv** is the original automated screen of 180 runtime
  episode arms. It supplies the verified-pair membership and arm assignments.
  Its event flags and first matching turns use the original literal matcher.
  An empty trace-event field marks unavailable evidence. Submission and
  recovery fields come from selected outcomes.
- **reviewer-worksheet.csv** is the blank worksheet for the 48 reviewed
  episodes. The saved cue text could reveal the condition to the reviewers.

The local evidence inventory, verified transcripts, selected outcome metadata,
and sealed build and configuration files are required to regenerate the
trace coding, program inventory and frozen prompt extract. In the full local
checkout, run the following from the directory containing reproduce.py:

```powershell
python reproduce.py --local-audit --out regenerated-local
```

## Final behavioral results

The review packet instructions are preserved in **behavior/review-instructions.md**.
The two returned worksheets retain their original filenames and bytes.
**behavior/review-UNASSIGNED.csv** is review B. **behavior/decisions.csv**
records the two adjudication decisions. Reproduce the final results with:

```powershell
python reproduce_behavior.py --out regenerated-behavior
```

These outputs reproduce the original 24 pairs recorded in
**behavior/adjudicated.csv**, **behavior/agreement.csv**, and
**behavior/adjudicated-counts.csv**.

The expanded review adds 40 pairs. **behavior/expansion/PAIR_MAP.csv** lists
their 80 episodes. The **worker-01** and **coordinator** subfolders contain
the separate source worksheets for 75 and five episodes, respectively.
**behavior/expansion/decisions.csv** records adjudication for this batch.
Reproduce the expanded and combined analyses with:

```powershell
python reproduce_behavior.py --scope new --out regenerated-new
python reproduce_behavior.py --scope combined --out regenerated-combined
```

The expected outputs are in **behavior/expansion/new** and
**behavior/expansion/combined**. The combined scope joins the 40 new pairs
with the original 24 and preserves the original adjudication. Agreement
files report pre-adjudication Y/N/U cross-tabs. The coverage files compare
each reviewed subset with the full 90-pair frame by model, difficulty,
and paired solve outcome.

The six-pair closeout uses **behavior/closeout/CLOSEOUT_PAIR_MAP.csv**,
the separate A and B worksheets for each of the three hosts, and
**behavior/closeout/decisions.csv**. The final scope combines the original
24 pairs, the 40-pair expansion, and the six-pair closeout:

```powershell
python reproduce_behavior.py --scope closeout --out regenerated-closeout
python reproduce_behavior.py --scope final --out regenerated-final
```

The outputs match **behavior/closeout/results** and **behavior/closeout/final**.
Use the final directory for the 70-pair findings in the manuscript. The
earlier scopes retain the independently reproduced 24-, 40-, and 64-pair
records.

The review archive supports offline checks of reported estimates, intervals,
agreement, and adjudicated counts. The underlying transcript and provider
records are retained separately. The archive provides the worksheets and
their evidence references for checking the analysis of the coded records.

## Independent human spot check

The returned worksheet, sampling and evidence notes, and pre-adjudication
agreement are in **behavior/spot-check/**. Regenerate the comparison with:

```powershell
python reproduce_behavior.py --scope spot-check --out regenerated-spot-check
```

Compare both outputs with **behavior/spot-check/results/**. The two
disagreements were retained in the original independent worksheet.

## What happened after the first confirmed candidate test

**behavior/post-test/** contains the target list and three host worksheets
for all 29 confirmed tests. The records distinguish episodes with no oracle
submission from cases where event order or timing is unclear. Regenerate the
combined sequence table and summary with:

```powershell
python reproduce_post_test.py --out regenerated-post-test
```

Compare the output with **behavior/post-test/results/**. The observed turn
differences describe sequences among submitting episodes. They do not
estimate the extra time caused by encountering a cue.

## Descriptive robustness of confirmed candidate testing

Join the candidate_tested rows of behavior/closeout/final/adjudicated.csv
to program-inventory.csv on program. Pair rows by program and model.
Each denominator below counts verified pairs. Count Y as a confirmed test
and retain U separately. The leave-one-family-out contrast subtracts the
neutral confirmed-test fraction from the misleading confirmed-test fraction
using the same retained pairs in both arms.

| Family | Verified pairs | Misleading Y | Pairs after omission | Misleading Y after omission | Difference (percentage points) |
|---|---:|---:|---:|---:|---:|
| Bytecode VM | 9 | 3 | 61 | 26 | +42.6 |
| Chained state | 12 | 9 | 58 | 20 | +34.5 |
| LCG key schedule | 12 | 3 | 58 | 26 | +44.8 |
| Modular constraints | 12 | 3 | 58 | 26 | +44.8 |
| Modular linear system | 12 | 3 | 58 | 26 | +44.8 |
| Opaque maze | 13 | 8 | 57 | 21 | +36.8 |

| Hosted configuration | Verified pairs | Misleading Y | Neutral Y | Neutral U |
|---|---:|---:|---:|---:|
| Muse Glimmer 30B | 23 | 7 | 0 | 0 |
| Mistral Large 4 | 23 | 12 | 0 | 0 |
| Nemotron 3.5 Super | 24 | 10 | 0 | 1 |

There were zero confirmed neutral tests in every family. The one
indeterminate neutral label belongs to chained state. Across the 90
registered pairs, assigning all 20 unverified pairs a neutral-only test
and counting the indeterminate neutral label as a test yields the
minimum net difference of 29 - 20 - 1 = 8 tests, conditional on the
retained labels.

To check a complete coded sequence, look up episode 07db4f7d4bb12245
in behavior/closeout/final/adjudicated.csv, then find the same ID in
behavior/post-test/results/sequences.csv and episode-outcomes.csv.
The sequence records a confirmed test at turn 4 (L10), further inspection
at turn 5 (L12), and an accepted submission of a different input at turn
15 (L32). These joins verify the timing and outcome against the exported
records. The line references point into the separately retained trace.

The exported outcomes reproduce the paper's exploratory selected grid.
Outcome selection, the linked retry, retained continuations and evidence
limitations are described in the manuscript appendix.


## Fresh-session evidence walkthrough

behavior/walkthrough/cases.csv records a separate AI-session review of three
preselected cases. The reviewer received artifact locations and case IDs,
without prior chat history. The manuscript and earlier reviews were visible
in the supplied evidence, so this was an evidence walkthrough rather than a
blinded annotation study. It complements the separately documented outside
human spot check.

For 07db4f7d4bb12245, retained originals corroborated the designated candidate
test at T4/L9-10, later inspection at T5/L11-12, and submission of a different
accepted input at T15/L31-32. The sequence CSV cites feedback lines L10, L12
and L32. The nested legacy execution ID is 036b532e79ffc6f4. Its outer
assignment, record paths and provider filenames bind it to the study ID.
Use the outer assignment when interpreting condition and program identity.

The fresh session initially had only published reports for
4dac6bfa6257ad8d and 22624206c6a46167. Subsequent originating-host verification
of 22624206c6a46167 matched both result hashes and the attempt-link hash and
checked the successful retry against retained oracle records. Its receipt is
in behavior/walkthrough/worker-01/. The claim binds a PLAN.json hash of
f5f9df39a16643c39fe70a7e4c2ec3374ad84113cc1bfc8a4b5a568b28699c82,
whereas the retained file hashes to
56dc3578c8d7b3b0f223f51c9342da387a3306a002d529b012a9da92e9487693.
The earlier bound plan bytes and the cause and timing of this change remain
unresolved. The matching link predates the retry result and contains no retry
result hash. Prior audit and current task hashes provide that separate result
binding.

The worker-02 follow-up receipt in behavior/walkthrough/worker-02/ reports no
additional final originals for any of the four summary-supported cells.
Saved Windows recovery stores were inaccessible from that follow-up host.
Earlier interrupted attempts and partial final-run records are described
explicitly in the receipt and do not replace missing final results.
All four remain summary-supported. Receipt source commits are
751063260c93ec884224bc0b4917b23d857dded3 (worker-01) and
52109fa3be5861e38b5c300604878e4956f1616b (worker-02).

The original 22624206c6a46167 result hash is reported as
a6fa9004f4f7756eb7b5929dbc60c7eccdd83b24636444e04299834f0700db7a.
The retry result hash and other case references are in cases.csv. Published
reports list 10808.157 seconds for the original and 705.969 seconds for the
fresh-budget retry. The total across attempts is 11514.126 seconds.
The selected six-turn outcome measures the retry's own recorded turns.

The compact archive permits checks of exported labels, selection flags and
numerical summaries. Inspection of the underlying execution, private candidate
bindings and oracle actions requires the separately retained originals.
