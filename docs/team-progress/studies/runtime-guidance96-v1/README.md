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

Validate the frozen study with the assigned worker ID from the repository root:

    python -B -m portable.tier1_windows.guidance96 --worker worker-03

The original allocation generator is retained as provenance. After the freeze it
refuses to overwrite the allocation.

The generated tables are an allocation, not an execution schedule. Their
sorted row order must not be used as the running order.

## Preparation before dispatch

The protocol is frozen in PROTOCOL.json and ANALYSIS_PLAN.md. PROMPTS.json
records the exact system/task templates and warning. PARENT_SETTINGS.json
pins inherited scientific settings. RUNTIME_BINDINGS.json binds each assigned
ID to its canonical internal runtime cell and parent binary. SCHEDULE.csv is
the fixed four-arm order for each worker. FREEZE.json pins the package and
reused execution sources. Code hashes normalize CRLF to LF across Windows
checkouts; original execution evidence hashes use exact file bytes.
The freeze explicitly lists two reviewed main/local pause-helper variants.
Their differences concern historical continuation bindings and reserved
submission accounting on resumed attempts; fresh study execution is the same.
Automatic continuation is disabled, and each host records its actual source
hashes. Existing Tier 1 recovery sources are not overwritten by this package.

The launchers default to offline checks and require an explicit -Run switch
plus typed authorization before any study dispatch. No provider or VM
availability checks have been started as part of preparation. Those physical
checks occur on the assigned host when explicitly launched. The schedule is
not the sorted ASSIGNMENTS.csv row order.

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


## Worker commands

Run the applicable script after fetching main and updating the runtime
checkout safely. These commands perform offline preparation checks only.

    .\scripts\run_guidance96_worker01.ps1
    .\scripts\run_guidance96_worker02.ps1
    .\scripts\run_guidance96_worker03.ps1

Use -Mode original for an originating-host configuration, or -Mode portable
for installed portable assets. Auto chooses portable when INSTALL.json
exists. The portable environment is data/portable-windows/venv; the
originating environment is .venv. The offline verifier reports the mode.

A future authorized launch adds -Run -Hours 24 to the applicable command.
The exact confirmation includes the worker identifier and 24.00H. Stop
requests go in data/studies/runtime-guidance96-v1/<worker>/STOP_REQUESTED
and stop admission between episodes. The launcher never removes that
marker automatically. A later launch skips completed slots and continues
the frozen order. Preserve and review unresolved attempts before resuming.

Run the offline test suite with:

    python -B -m unittest discover -s tests -p test_guidance96.py

Run the offline analysis after exporting all 96 assigned outcome statuses:

    python docs/team-progress/studies/runtime-guidance96-v1/analyze_guidance.py outcomes.csv --out analysis.json

The ordinary four-arm bootstrap intervals are approximate. Bounded-KL
sensitivity, degenerate-distribution handling and the exact sharp-null
test respecting the balanced schedule are specified in ANALYSIS_PLAN.md.
The first launch on each host requires VM and Muse-only streaming checks, including
simple/history probes on each configured credential. Those checks remain
unexecuted during preparation. All interpretation remains
exploratory. This package contains preparation artifacts and empty templates,
with zero study episodes executed.

## Qualification reuse and monitoring

Successful VM/Muse qualification is retained per host and reused in later
windows with the same bound sources and configuration. Evidence integrity
is checked each time; changes block dispatch for review. Ordinary episode
isolation and oracle controls still run. Preserve HOST_QUALIFICATION.json
and its referenced original qualification run. See the dated operational
amendment under amendments/.

Monitor in a separate PowerShell window with:

    .\scripts\monitor_guidance96.ps1 -Worker worker-03

This read-only monitor exports compact PROGRESS.json and EPISODES.csv under
data/studies/runtime-guidance96-v1/<worker>/progress-export/. It does not
launch or modify study attempts. Change the worker identifier on other PCs.

## Qualification 403 recovery and compact logs

Update fresh keys in the local .env without publishing it. Use the normal
launch command to qualify all configured keys. A retained passed VM check
is reused only when its host, VM source hashes, configuration and cleanup
match; it is not reported as newly performed. Fresh keys receive their own
provider checks. Full successful qualification is then reused across windows.

If intentionally using only the primary key, add -PrimaryOnly to the
worker launcher. This explicitly disables backup qualification AND failover
for that process; it does not edit .env. A denied backup is never silently
treated as qualified. No credentials are printed.

Console and monitor report elapsed seconds, assigned episode ID, program,
difficulty, condition, turn, request count/wait, and progress within the
worker split. Detailed events remain in the original PROGRESS.jsonl.
The all-pending ledger may migrate once from the exact predecessor freeze
while preserving its original bytes. Unresolved/completed attempts cannot
use this prelaunch migration.
