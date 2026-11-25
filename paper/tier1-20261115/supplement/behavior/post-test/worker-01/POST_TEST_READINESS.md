# Worker-01 post-test sequence audit

Audited the 15 worker-01 rows in `POST_TEST_TARGETS.csv` from handoff commit `60c83cc`. All 15 compressed transcripts matched the target hashes, and all 15 original result files matched the selected-result hashes in the reconciliation index. Episode, program, model, turn count, submission count, and solve status agreed with the handoff.

- All 15 episodes had a confirmed local test followed by further investigation.
- Six episodes had one recorded oracle submission each. All six submissions followed the local test, used a different candidate, and were accepted. The first later submission occurred 4 to 15 assistant turns after the test.
- Nine episodes had zero recorded submissions. Their submission turns and turn differences are blank. No episode had a recorded submission only before the test or an unresolved submission order.

Trace references use original one-based line numbers and count all assistant records as turns, including the retained prefix for continuation episode `8233df972dde5326`. Oracle references tie the scoring feedback to the selected result's submission ordinal. Format feedback and empty assistant records do not establish a tool action. No discrepancy with the prior behavioral labels was found. This audit records observable events in the selected traces.
