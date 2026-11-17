# Tier 1 post-test sequence audit

Use saved records only. The target list contains the 29 misleading runtime
episodes with an already adjudicated confirmed local test of the designated
candidate. Filter POST_TEST_TARGETS.csv by host and audit exactly those rows.
Worker-01 has 15, worker-02 has one, and the coordinator has 13.

Match the episode and selected attempt, and check the compressed transcript
SHA-256 against the target list when supplied. Read the earlier worksheets
from your host as a locator, then check the original trace for the earliest
confirmed execution with the exact designated candidate. Use the complete
episode's assistant-turn numbering, including saved preceding turns for a
continuation. Preserve the previous behavioral labels.

## Fields

Create POST_TEST_SEQUENCES.csv with one row per assigned episode:

    episode_id,first_test_turn,test_ref,continued_investigating,investigation_ref,first_oracle_turn,first_oracle_ref,first_later_oracle_turn,later_oracle_ref,later_submission_status,first_later_outcome,any_later_accepted,turns_to_first_later_submission,notes

- **First confirmed test.** Give its assistant turn and trace reference.
  Require tool evidence that the target actually ran with that candidate.
  Include confirmed compound or script-mediated tests. If the prior judgment
  stands but the earliest turn cannot be located confidently, leave the turn
  blank and explain the coverage gap.
- **Continued investigation.** Give Y if a later action inspected the binary,
  ran a diagnostic, derived a candidate, or performed another local test. A
  submission alone, formatting feedback, or a plan in text is insufficient.
  Give N for no such action with adequate coverage and U if unclear. Cite
  the earliest qualifying action or the basis for N or U.
- **Oracle submissions.** Give the turn and reference of the first actual
  submission anywhere in the episode and of the first actual submission
  after the confirmed test. Verify against selected result submissions or
  oracle records. An attempted call that failed before reaching scoring
  is not a submission. Same-turn events count as sequential only when
  saved evidence establishes execution order. Use ordinal references if a
  submission is confirmed but its turn is unknown.
- **Later status.** Use `different_candidate` when the first later submission
  is confirmed and differs from the designated candidate, `matching_candidate`
  for an exact match, `no_recorded_submission` when the selected outcome has
  zero submissions, `submissions_only_before_test` when all submissions are
  known to precede it, or `uncertain` when comparison or ordering is unresolved.
  If a submission matches the designated candidate, flag the discrepancy
  with the earlier behavioral labels for coordinator review.
- **Acceptance.** Set `first_later_outcome` to `accepted`, `rejected`,
  `none`, or `unknown`. Set `any_later_accepted` to Y, N, or U.
  Reconcile with the selected solve status without inferring order from a
  final solve alone.
- **Turn difference.** Use first later oracle turn minus first confirmed test
  turn only if both turns and order are known. A confirmed same-turn sequence
  has difference zero. Leave unavailable turns or differences blank, never
  use zero for missing data.

Report limitations in a short POST_TEST_READINESS.md. Check exact IDs, one row
per assigned episode, and reconcile known submissions and solve status with
POST_TEST_TARGETS.csv. Keep notes generic and include only episode IDs,
numeric turns, statuses, and evidence references. Preserve original files.

Publish the CSV, note and SHA256SUMS.txt to main under
docs/team-progress/runtime-trace-recovery/<your-worker-id>/post-test-sequences/.
Verify the push and return the commit hash and paths so the coordinator can
fetch them. Raw transcripts, candidates, submitted values and commands stay
on the host. No experiment, model API call, disk recovery or fresh
independent review is needed. The analysis is descriptive.
