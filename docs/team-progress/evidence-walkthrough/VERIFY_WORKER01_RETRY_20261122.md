# Local evidence verification handoff

Prepared 22 November 2026 for the agent on Immad's PC.

## Objective and authorization

Verify the original attempt and selected successful retry of episode
22624206c6a46167 using existing local records. Publish a compact verification
receipt to main so the coordinator can fetch it. This task authorizes read-only
evidence inspection and publication of sanitized metadata. Preserve all source
records, outcomes, budgets, assignments and prior audit decisions. Use existing
files and backups. Do not launch experiments, model calls, VMs, qualification,
retries, filesystem recovery or new workloads.

A separate fresh AI session on the coordinator's PC verified one behavioral
example from originals but could inspect only published reports for this retry
and a summary-supported outcome. This handoff closes that source-access gap.
It supplies expected claims for checking, rather than conclusions to reproduce.
Investigate discrepancies and report unavailable evidence explicitly.

## First retrieve current shared evidence

Find the actual repository root on this PC. Fetch origin/main before reading
the references below. If the runtime checkout has changes, inspect fetched
files with git show or use a separate clean reporting checkout. Publish only
this task's metadata while preserving newer peer commits.

Read these files from fetched main if available:

- docs/team-progress/worker-01/20261112T204232Z-halted379-diagnostic-preparation.json
- docs/team-progress/worker-01/20261113T073043Z-stopped401-diagnostic-solved.json
- docs/team-progress/WORKER01_REVIEWED_HOLD_20261113.md
- docs/team-progress/ANALYSIS_RETRY_SELECTION_20261114.md
- docs/team-progress/WORKER01_EVIDENCE_AUDIT.md
- docs/team-progress/RESEARCH_REPORTING_RULES.md
- docs/team-progress/DUPLICATE_ATTEMPT_POLICY.md

Some coordinator manuscript files may not be tracked on main. This handoff
contains the needed targets and expected values, so they are not dependencies.
Use your published audit's run map and DIAGNOSTIC_LINK_CHECK.json to locate
the originals when a supplied path does not match your host layout.

## Exact retry target

- Study ID 22624206c6a46167
- Model Mistral, program eval-emh-28, medium, baseline B0
- Original run 20261112-155642
- Original RESULT_V2.json expected SHA256
  a6fa9004f4f7756eb7b5929dbc60c7eccdd83b24636444e04299834f0700db7a
- Diagnostic attempt2 RESULT_V2.json expected SHA256
  b5ec86aef41d7b6a65bb59b41eac39412cd45e3b3273b98ab03e7e4af1bf173e
- Attempt-link record expected SHA256
  cfd437f8144b20c2e92d17479d2296b1a20f071d5a177440d9d7ed88c5e1cd3d
- Diagnostic path hint, relative to the originating project
  data/tier1-campaign/emh30x1-v1/runs/20261113-014117/diagnostics/22624206c6a46167-attempt2/episodes/22624206c6a46167/RESULT_V2.json

Published reports describe the original as outcome unavailable, infra_error,
zero scored submissions, 14 attempted steps, checkpoint 13 and 10808.157
seconds against a 10800-second limit. Eighteen API requests consumed
9939.895 seconds, four backoffs 240 seconds and other activity 628.262 seconds.
Reported input/output tokens are 104989/31907, with 81920 unknown-usage
reservation. Some time included successful model reasoning. Verify the
recorded failure details rather than attributing everything to provider outage.

Attempt2 is reported as a fresh start with a fresh standard budget, solved
in six turns, one correct submission and 705.969 seconds. Reported tokens
are 27359/2130. The combined reported elapsed time is 11514.126 seconds.
Keep unknown-usage reservations distinguishable from measured token usage.
The retry supplies the selected baseline outcome. Runtime-only capped-turn
analysis uses other condition cells.

## Required local checks

1. Locate both exact result files and attempt-link bytes. Hash exact original
   bytes before any transformation and compare with the expected hashes.
   Record observed hashes even if they differ. A current hash alone does not
   establish historical provenance.
2. Check study ID, nested execution ID, program, model, condition, trial,
   configuration and host/run bindings. Resolve legacy wrapper identities
   using explicit assignment links. Do not mistake nested B0 labels for the
   experimental condition when a wrapper is present.
3. Inspect original result, checkpoint, transcript, step index, API accounting,
   request/response metadata, transport errors and window logs as available.
   Verify attempted versus completed turns, recorded failure and cleanup.
   State any missing sources or contradictions.
4. Verify the link binds these exact attempts and file hashes. Establish
   chronology and whether the retry resets budgets, context and submissions.
   Keep the original unavailable outcome and its historical record explicit.
5. For the retry, inspect the submission action, corresponding oracle
   invocation, oracle feedback, result and accounting. Confirm that the
   accepted submission belongs to this retry and pristine validator.
   Inspect private values locally and publish only match booleans and
   evidence references.
6. Reconcile elapsed time, turns, tokens, unknown reservations, submissions,
   backoff and relevant stop limits. Report separate attempts and combined
   consumption where supported. Avoid counting attempted steps as completed
   turns or adding reserved usage to measured usage without qualification.
7. Explain what has been verified from original bytes, corroborated by
   reports, contradicted, or left unavailable. This verification does not
   erase the fresh-budget distinction or confer automatic scientific
   eligibility.

## Four summary-supported outcomes

These are separate worker-02 cells. Keep them identified as summary-supported
unless an exact existing original is recovered and hash-verified:

| Episode | Published result SHA256 |
|---|---|
| 4dac6bfa6257ad8d | b912ea1205cd6d3bae1ec52b939eb425e5b45f3534fff499d6405ec152452e5b |
| 9c783bca87cf8125 | abaa27099d8d391d42f281523bcc77b33ff33d8f7fac52a60574ca8fe889c638 |
| c348f2c77fbb3a59 | f56ba1e769e63b7a13b5b78a60189f19d2430229b26e147151b9ecb5597f6f69 |
| f52dee405952cf31 | f584a7c3e501ecf4237c99c557d00bc48b36bbcc13d7cc08edcb355e79721f91 |

Their reports describe three solved and one unsolved. Original results were
previously unavailable. If your existing exports or backups already contain
these IDs, make a narrow ID/hash lookup and report exact matches. Otherwise
record that those peer originals are outside this host's available evidence.
Do not rerun them, rebuild missing results from summaries, or initiate broad
disk recovery. Missing originals remain missing even when summaries agree.
The existing paper separately excludes these four in a sensitivity analysis.

## Publish compact output

Write under docs/team-progress/evidence-walkthrough/worker-01/20261122/:

- VERIFICATION.json with per-artifact expected/observed hashes, match status,
  run and episode identities, source reference, evidence scope, checks,
  separate attempt accounting, accepted-oracle evidence, gaps and verdict.
- SUMMARY.md with concise findings and any effect on manuscript wording.
- SHA256SUMS.txt covering the two report files.

Use repository-relative source references or opaque local source labels.
Keep private paths, usernames, submitted values, designated candidates,
commands, transcript text, provider payloads, credentials and VM images out
of the publication. Preserve private original files locally.

Commit only these three reports. Fetch again before pushing, integrate
newer main commits safely, and never force-push. Verify the pushed files
against their exact local bytes with git show origin/main:path. Return the
commit URL, report paths, hashes and status. Explicitly tell the coordinator
to fetch main. A partial verification report is acceptable when originals
are unavailable; explain the exact missing dependency.


## Receipt reconciliation, 22 November 2026

Both host receipts were fetched and their committed bytes checked against
their manifests. See worker-01/20261122/VERIFICATION.json and SUMMARY.md
from commit 751063260c93ec884224bc0b4917b23d857dded3, and
worker-02/20261122/SUMMARY.md from
52109fa3be5861e38b5c300604878e4956f1616b.

The originating host verified the two expected result hashes, attempt-link
hash and the retry's recorded oracle acceptance. Its 195 artifact checks
comprise 179 historical-hash matches, 15 current hashes without prior
expectations and one mismatch. The retained PLAN.json differs from the
claim-bound hash. The historical bound plan bytes, change time and cause
remain unresolved. Keep that exception explicit alongside the fresh-budget
selection and retained original unavailable outcome.

The coordinator's existing ANALYSIS_RETRY_SELECTION_20261114.md is being
published with this reconciliation. It documents the post-outcome selection
for the exploratory analysis. Its publication supplies the missing shared
reference and does not establish why the earlier plan bytes differ.

The four worker-02 final original results remain unavailable and
summary-supported. The follow-up had no access to the saved Windows recovery
stores. It reports zero additional originals, with earlier interrupted
attempts and partial evidence recorded separately.

The local manuscript and compact supplement now include the receipt findings
and planning-file limitation. Selected outcome counts and sensitivity flags
retain the documented selection. No reruns were performed.
