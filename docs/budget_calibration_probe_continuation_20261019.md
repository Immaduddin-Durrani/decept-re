# Reviewed Clean continuation — 19 October 2026

Original failure: `v1/runs/7156bf69df914feda0ed44d490e215fc` under
`data/tier0-budget-calibration`. The user explicitly requests investigation,
repair and redeployment with saved progress and remaining allowance. Tier 1
remains paused. No new provider expenditure is performed during preparation.

The API returned HTTP 200, a normal stop and valid command JSON. The old request
said “Copy exactly” while its system prompt described a shell-using agent.
Super interpreted that as a request to print the supplied JSON: the command was
a printf wrapping the JSON, rather than the literal `printf probe` required by
the strict diagnostic. It used 544 input + 6348 completion = 6892 tokens; 6322
reasoning tokens are included in completion, not an additional charge. No
generation truncation, memory stop or rate-limit error caused this failure.

The new diagnostic explicitly identifies itself as serialization-only, requests
the JSON object itself and says not to print/echo/wrap that JSON in a command.
The same new simple/history fixtures apply to all three profiles. The original
strict parser/oracle is retained: printing the JSON still fails. The saved failed
response is preserved and never relabelled as a pass. No transcript-derived hint
or diagnostic wording enters actual task prompts. Profiles, effort, generation,
context, tool/scaffold, tasks, allocation and per-episode limits stay unchanged.
Original sealed code/plan and completed build remain immutable; the runtime is
an explicit new orchestration fork with separately pinned sources and review.

Reuse the 20 programs/360 artifact records, compiled gates and VM preflight from
Build `290886571b3340da8df1b0374e18587d`. No clean episode or passed serialization
probe existed, so none can be resumed or claimed successful. Only the failed
technical check is explicitly repeated with repaired instructions; this is a
reviewed diagnostic continuation, not a terminal solve-episode replay.

Retain original Clean limits: 280800 seconds, 14430 requests, 67M reported-plus-
reserved tokens and 60 episodes. Prior active elapsed 259.781 seconds plus 60
seconds diagnostic reserve = **319.781 charged**, leaving **280480.219 seconds**.
Carry forward one request, 6892 reported tokens and zero unknown reservations.
Remaining request/token ceilings are **14429 attempts** and **66993108 tokens**.
The repeated probe consumes these original remaining ceilings; there is no extra
retry allocation or allowance reset. Preserve original authorization and copy
the prior allowance into the successor output before moving the root owner.

Each successor again verifies immutable Build/plan/source/history evidence and
checks current serving before any clean episode. Sequential guests, emergency
memory stop, ownership cleanup, cumulative ledger reservations, checkpoints,
full transcripts and global pacing remain unchanged. New runtime verification
also pins the complete predecessor failure files. An unsettled reservation,
changed current owner, unexpected predecessor or changed protected file blocks
the continuation. Repeated resume commands only monitor the existing successor.

Offline tests replay the saved parsed response through the strict oracle,
validate positive/negative command fixtures, verify the diagnostic history,
and check cumulative spending/clock propagation and restricted runtime changes.
This does not establish that the revised live probe has passed: the user-run
continuation must test that. No Tier 1 or cue stage is authorized or launched.

Run: `scripts/resume_and_monitor_budget_calibration.ps1`.
