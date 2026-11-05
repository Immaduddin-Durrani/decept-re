# Duplicate episode attempts

Approved by the coordinator on 5 November 2026; publication authorized the same day.
This policy does not authorize dispatch, change registered ownership, alter a
runtime ledger, or restart an active or interrupted episode.

For duplicate executions of the same frozen episode identity, select the
earliest valid, verifiable attempt as the primary observation, regardless of
success, failure, runner, speed, or score. Do not select a later attempt merely
because it has a more favorable outcome.

Validate episode/config/model/trial identity, frozen settings, authorization,
result and evidence integrity, and applicable execution requirements. A missing
or corrupted result is not a valid observation. An infrastructure interruption
must remain disclosed; it must not be silently replaced by a fresh successful
attempt. A reviewed checkpoint continuation belongs to its original attempt,
with its original start and consumed budgets, rather than a new independent
trial. Document any qualification waiver and recovery limitations.

Determine chronology from verified execution-start evidence, accounting for
clock offsets or uncertainty. Git commit, upload, export and completion times
alone do not establish which execution started first. Use a later completion
of the earlier valid attempt rather than automatically selecting whichever
runner finished first.

If both attempts are valid and chronology genuinely cannot be established,
document that uncertainty and use this fixed tie-break order:

1. Immad: worker-01.
2. Third / 5080 runner: worker-03.
3. Hamza: worker-02.

If validity itself is unresolved, flag the episode for review; runner priority
does not establish validity. Preserve every original attempt and its results,
checkpoints, transcripts, accounting, timestamps and provenance. Mark excluded
attempts as duplicates in a separate analysis/reconciliation record without
rewriting historical evidence. Record the selected attempt, excluded attempts,
comparison evidence and selection reason. Exclude duplicates from primary
episode counts and analysis; retain them for disclosed sensitivity analysis.

Registered assignments continue to govern who may launch work. Reconcile
cross-runner state before dispatching an ID with existing execution evidence.
