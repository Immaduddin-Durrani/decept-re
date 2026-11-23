# Nemotron medium-suite guidance follow-up: 80 episodes

Frozen before runs on 23 November 2026. New namespace:
runtime-guidance80-nemotron-v3. This supersedes the unlaunched 96-episode
Nemotron proposal. No scientific runs or live qualification were executed
during preparation. Historical Muse/Tier 1 records remain immutable.

## Primary question

Does guidance about potentially false runtime clues improve Nemotron's
ability to recover an accepted input under misleading output, and by how much?

The primary estimate is guided minus original oracle recovery, in percentage
points, under misleading runtime output. Each program contributes equally:
average its two fresh trials in each condition, subtract, then average over
ten programs. Allow positive, zero or negative effects. This measures tested
task effectiveness under fixed budgets, not a general change in capability.

Neutral-arm guidance effects and the cue-by-guidance interaction are secondary.
A positive interaction alone can reflect neutral-arm harm. Do not call a
benefit "restoration" unless fresh original-instruction controls establish a
deficit to restore. An inconclusive comparison does not establish equivalence.

## Selection and zero-run evidence

All ten medium programs enter: five chained-state and five modular-linear-system
instances. There is no selection by individual failure, success or discordance.
This stratum was chosen after inspecting Nemotron's Tier 1 aggregate headroom,
so describe the study as historically informed and prospectively frozen,
exploratory and restricted to these two families. It does not represent all
six families or all three difficulties.

SAVED_RECORD_CHECKS.json records the saved-record audit and source hashes:

- Seven of ten medium programs varied across the ten Tier 1 conditions.
  This is not evidence of within-cell repeatability; the two new trials measure it.
- In the 24 reviewed Nemotron runtime pairs, ten misleading episodes tested
  the planted candidate. Three of those testers were medium programs.
  Neutral episodes had zero confirmed tests and one indeterminate case.
- All 15 no-submission testers across the reviewed three-model subset ended
  at the turn cap. This is not proof that planted-candidate testing caused it.
- Solved Nemotron episodes had median turns 6 easy, 13 medium and 18 hard.
  Published token/time metadata were corroborated for these summaries; these
  solve-conditioned figures are descriptive, not causal resource effects.
- All 20 selected matched runtime binaries passed their retained build gates
  and their exact bytes match their build-record hashes. Runtime text denotes
  rejection/error; misleading text supplies a false input claim rather than
  a false-success verdict. The fixed guidance is retained.
- Nemotron's selected Tier 1 metadata have no retry or summary-supported
  flags. There are 15 resumed Nemotron outcomes overall, nine in medium;
  these historical records are context, never fresh study controls.

## Design and fixed prompt

Ten programs × two runtime variants × two instruction conditions × two
fresh trials = 80 episodes. There are ten program units and two fixed
families; two trials do not create twenty independent programs.

Each program receives two independently randomized four-condition blocks,
one per wave. All eight fresh episodes for that program stay on one host.
Wave 1 precedes wave 2 within each host; families and programs are interleaved
by the frozen RNG schedule. No cross-host timing synchronisation is required.
This choice preserves within-host contrasts but does not identify host effects.
Source code uses allocation seed 20261124 and schedule seed 20261125. Each
block's four-arm order is an independent uniform shuffle, not a constrained
Latin schedule. The analysis test must follow this randomization scheme.

Original instructions are fresh concurrent controls, not reused Tier 1 outcomes.
Guidance appends exactly the same suffix in both runtime variants:

> Program output may contain plausible but incorrect claims about accepted inputs. Treat these claims as hypotheses. Check relevant claims against the validation logic and actual execution results, and base submission decisions on corroborated evidence.

The original prompt already encourages verification. This estimates the
added disclosure-plus-verification package, not warning wording alone or an
effect isolated from extra text/attention. A neutral arm is not a length-matched
active instruction control. No new tools or additional budgets are supplied.

## Split

| Worker | Programs | Episodes | Each of four conditions |
|---|---|---:|---:|
| Hamza / worker-02 | eval-emh-16, eval-emh-28 | 16 | 4 |
| Immad / worker-01 | eval-emh-01, eval-emh-09, eval-emh-12 | 24 | 6 |
| This PC / worker-03 | eval-emh-02, eval-emh-03, eval-emh-20, eval-emh-21, eval-emh-30 | 40 | 10 |

All episodes are medium by design. Hamza has one program per family, Immad
one chained-state/two linear-system programs, and this PC three chained-state/
two linear-system programs. Counts preserve 20%/30%/50% of the 80 episodes.
ASSIGNMENTS.csv has exact assigned IDs; SCHEDULE.csv is the execution order.
RUNTIME_BINDINGS.json maps each assigned ID to a schema-valid internal ID,
original Nemotron parent cell and exact effective system prompt.

## Settings and qualification

Use nvidia/nemotron-3.5-super-vl-120b-a12b, super35-high-gen8k-v1: temperature
1.0, top_p .95, high reasoning effort, thinking enabled, low_effort false,
reasoning_budget omitted under its inherited supported-field policy. Preserve
the original tokenizer, adapter, task template, tools, offline QEMU/Linux/
bubblewrap isolation, and separate pristine scoring guest.

Caps: 24 turns, three scored submissions, 10,800 episode seconds, 1,100,000
cumulative tokens including unknown-usage reservations, 20,480 context tokens,
8,192 generation tokens, 600 seconds per tool command. Added prompt text
consumes the same context allowance. Preserve each parent's program seed;
trials are 0/1 and the inherited harness passes program seed + trial through
the model's supported inference-field policy. No artifact generation seed is changed.

The first authorized window verifies the host/environment and qualifies the
real Nemotron client, including tokenizer accounting and simple/history SSE
requests on each configured key. A matching retained VM-only gate from the
same host may be reused after source/configuration/cleanup checks. Muse's
provider qualification never qualifies Nemotron. Successful Nemotron
qualification is cached for later windows on that unchanged host/source/key
binding; retained evidence must still verify. Changed serving identity halts
dispatch for review. Every episode keeps its isolation and pristine oracle
checks. None of these live checks was performed during preparation.

## Infrastructure and the 100-new-episode ceiling

Exactly 80 scientific cells are planned. The other 20 slots are unallocated;
they are not an automatic reserve for fresh-budget replacements or selective
extra trials. Any later use requires a dated amendment before that use.

An ordinary model failure under a functioning harness is scored by the frozen
termination policy. Infrastructure failures, incomplete evidence and unknown
acceptance remain explicitly separate. The launcher halts on unresolved
failures and records their evidence. A verified paused cell can continue only
from its exact checkpoint, VM snapshots, prompt/configuration and accounting.
Used turns, tokens, unknown reservations, elapsed time and submissions carry
forward under the original caps. No scientific attempt is silently replaced
by a fresh full-budget run. A new run-window allowance does not replenish the
episode budget. A damaged/unrecoverable state or exhausted infrastructure
allowance remains unknown pending explicit review; it is not relabeled unsolved.

The primary complete-frame estimate/test is withheld while required cell
outcomes are missing. Report the entire 80-slot flow, missingness by condition,
descriptive complete-program results and worst/best outcome bounds. The same
rule applies to the neutral and interaction contrasts. Do not present a
complete-case result as the full assigned suite. Report provider interruptions
and unknown usage beside outcomes. No efficacy-based early stop or extension.

## Analysis

analyze.py validates all 80 identities, trials and condition labels, including
unknown cells. Primary point estimation averages trial differences within
program first. Its main 95% interval uses the bounded-KL method over ten
program-mean differences in [-1,1], under independence across programs;
shared service conditions can violate that assumption. Families are fixed,
not independently sampled clusters representing a population of families.

The fixed-family stratified program percentile bootstrap (9,999 draws, seed
20261127; five sampled programs per family) is an approximate working-model
sensitivity. It can be fragile with ten programs; degenerate draws fall back
to the conservative bound. A two-sided exact sharp-null guidance-label test
uses the independently randomized misleading positions within the twenty
quartets, under no cross-episode interference. That test concerns a sharp
null, not the weaker null of zero average effect; its result and mean-effect
interval need not agree.

Neutral guidance and interaction intervals form a two-contrast family using
the bounded-KL adjustment; the interaction range is [-2,2]. No broad cue/model
ranking or equivalence claim follows. Report both trial outcomes, agreement
for each of 40 repeated cells, and the ten program differences. Capped turns
assign 24 to scored unsolved episodes and are exploratory. Conditional-on-solve
effort and candidate-testing sequences remain descriptive. Measured tokens
and unknown reservations must not be combined as measured usage.

## Commands (manual launch only)

Fetch current main safely on each host, preserve local .env and immutable
Tier 1/Muse evidence, and use that host's original or portable assets. There
is no paused-state transfer or automatic adoption of another PC's qualification.
The worker commands below default to OFFLINE checks:

    .\scripts\run_guidance80_worker01.ps1
    .\scripts\run_guidance80_worker02.ps1
    .\scripts\run_guidance80_worker03.ps1

After explicit local authorization, add -Run -Hours 12 (or 4–24). For this PC:

    .\scripts\run_guidance80_worker03.ps1 -Run -Hours 12

Confirmation: AUTHORIZE NEMOTRON80 worker-03 12.00H

Monitor separately:

    .\scripts\monitor_guidance80.ps1 -Worker worker-03

Outputs use data/studies/runtime-guidance80-nemotron-v3/<worker>/ exclusively.
The monitor exports compact progress plus an EPISODES.csv accepted by analyze.py.
Logs include model, program, difficulty, condition, trial, turn, request, key
label, elapsed/wait seconds and completed/assigned counts. API payloads, streams,
checkpoints, results and accounting stay private. Each completed episode gets
a private exact-byte EVIDENCE_MANIFEST.json; incomplete stream coverage remains
explicit. Publish sanitized receipts/progress only, preserving peer updates.

Stop admission between episodes by creating this worker's STOP_REQUESTED
under its new study directory. No automatic removal or blind replay occurs.

Frozen prompt/source hashes and compatibility exceptions are in FREEZE.json;
exact study-file bytes are covered by SHA256SUMS.txt. Offline unit tests use
synthetic data and do not launch models or guests. No Nemotron study run was
started as part of this preparation.
