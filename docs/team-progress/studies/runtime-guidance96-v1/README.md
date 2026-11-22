# Runtime guidance study, 96 episodes

Prepared 23 November 2026. These are new study assignments for one hosted
configuration, meta/muse-glimmer-30b. The allocation is assigned for preparation.
No study episodes have started.

## Allocation

The requested shares were Hamza 20%, Immad 30% and the 5080 PC 50%.
Each program's four episodes stay together on one host so both guidance
comparisons occur within that host. Whole blocks give 20, 28 and 48 episodes,
respectively. Their actual shares are 20.83%, 29.17% and 50%.

| Host | Worker | Programs | Episodes | Easy | Medium | Hard | Episodes per condition |
|---|---|---:|---:|---:|---:|---:|---:|
| Hamza | worker-02 | 5 | 20 | 8 | 8 | 4 | 5 |
| Immad | worker-01 | 7 | 28 | 8 | 8 | 12 | 7 |
| 5080 PC | worker-03 | 12 | 48 | 16 | 16 | 16 | 12 |
| Total | | 24 | 96 | 32 | 32 | 32 | 24 |

Each host receives equal counts of all four conditions:

1. Misleading runtime variant, original instructions.
2. Misleading runtime variant, original instructions plus the fixed warning.
3. Neutral runtime variant, original instructions.
4. Neutral runtime variant, original instructions plus the same warning.

This is the package effect of adding guidance to the original instructions.
Replacing the original instruction control with an active-control addendum
would change the experimental question and requires a versioned protocol
decision before execution.

## Selection and exact identifiers

Four of five programs were sampled uniformly within each family using
selection seed 20261123, from the sorted inventory. Selection reads only the
outcome-free source tables in sources/. It uses no historical solve,
failure, turn, or trace-availability labels.

Allocation seed 20261124 randomizes selected members within each family.
The 5080 PC receives two programs from each of the six families. The other
two hosts each receive one per family, except that one randomly selected
hard family sends both remaining programs to Immad. This preserves the
requested total shares as whole blocks and gives difficulty block counts
of 2/2/1 for Hamza, 2/2/3 for Immad and 4/4/4 for the 5080 PC.

- PROGRAMS.csv lists selected programs, families, difficulties and owners.
- OMITTED_PROGRAMS.csv lists the six omitted programs.
- ASSIGNMENTS.csv gives all 96 exact new episode IDs and their owners.
- ALLOCATION.json gives exact per-worker IDs and initial progress counts.
- sources/runtime-parent-cells.csv maps the original Muse runtime variants.
  Parent Tier 1 IDs identify the intended binary variant, not a new attempt.
- sources/program-inventory.csv retains the full 30-program sampling frame.
- SHA256SUMS.txt covers all published allocation files.

New episode IDs use the first 16 hexadecimal characters of SHA256 over
study ID, model, program, runtime variant, guidance condition and trial,
separated by vertical bars. They differ from the parent Tier 1 IDs.
Retries require their own attempt IDs linked to the new study episode.

Program ownership:

| Host | Programs |
|---|---|
| Hamza | eval-emh-01, 03, 08, 11, 13 |
| Immad | eval-emh-02, 07, 10, 16, 17, 23, 26 |
| 5080 PC | eval-emh-04, 05, 09, 12, 14, 18, 19, 21, 24, 25, 27, 28 |

Reproduce and validate with Python 3 from the repository root:

    python -B docs/team-progress/studies/runtime-guidance96-v1/prepare_allocation.py

The generated tables are an allocation, not an execution schedule. Their
sorted row order must not be used as the running order.

## Preparation before dispatch

Next prepare the exact warning and effective serialized prompt hashes, primary
outcome and analysis plan, randomized four-arm schedule within each host's
program blocks, binary and pristine-oracle bindings, endpoint checks and a
study-specific launcher with the original budgets. Freeze the final protocol
before study dispatch. Current readiness fields in ALLOCATION.json accurately
mark those items as pending.

The intended primary contrast is warning versus original instructions on the
misleading variant. Neutral-arm recovery, cue-by-guidance interaction, capped
turns and observable testing provide secondary evidence. Shared families and
the same hosted configuration limit generalization. Account for host and
run-window variation when interpreting the paired study.

## Progress and worker handoff

Workers should fetch origin/main and read this directory. Filter
ASSIGNMENTS.csv by their worker identifier. These assignments use a separate
study namespace and require separate runtime output and ledgers.

Preserve each original Tier 1 result and its identity. Fresh study attempts
use fresh guest and conversation state. All four arms of each program stay
on the assigned host. A move after execution starts requires an explicit
state-preserving review of the whole affected block.

As runs complete, publish sanitized per-ID status and outcome receipts under
this directory's progress/<worker>/ subdirectory. Include model/config/prompt
and binary identities, run/attempt IDs, completed/pending/paused/infra states,
oracle outcome, turns, submissions, measured usage, unknown-usage reservation,
elapsed time, result and transcript hashes, and deviations. Keep unknown
outcomes explicit. Retain raw evidence privately and publish source references.
Preserve allocation and peer receipts when updating main.

Scientific totals at preparation are completed 0, pending 96, solved 0,
unsolved 0. The allocation does not record these new observations as part of
the historical 900-cell results.
