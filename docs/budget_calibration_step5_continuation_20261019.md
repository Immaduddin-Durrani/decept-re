# Step5 probe-window repair and reviewed continuation — 19 October 2026

User requests diagnosis, repair and resume while keeping saved progress. Previous
Clean successor: `2f6d8f6fafcc407889051f84c0c19e23` under the existing v1 runs.
The repaired explicit diagnostic worked: Super and GLM each passed both their
simple and history probes. Step5's simple probe produced no response before
its 297-second effective deadline (300 seconds overall minus pacing). There
is no evidence that Step5 failed the command format check or a real task.

Root cause: a probe's total window was 300 seconds, equal to the transport's
300-second per-request limit. Pacing consumed three seconds. The adapter thus
classified the timeout as final episode-deadline exhaustion, for which retry
is deliberately forbidden. The configured one timeout retry never had room.
The prior ambiguity repair remains intact; this is a different failure.

Give only the remaining simple/history diagnostic calls a **660-second overall
window**. Keep the real per-request cap at 300 seconds, pacing and retry policy
unchanged. Two maximum-length requests plus 15-second timeout backoff and two
three-second pacing waits consume about 621 seconds, leaving bounded overhead.
There is still only one timeout retry. A second timeout or exhausted remaining
window stops; there is no unlimited waiting or automatic task replay. Actual
task episode limits, prompts, model profiles, generation, allocation, binaries,
scaffold, tools and statistics stay unchanged. Scientific episode block is an
exact copy of the prior sealed runtime; orchestration changes are separately pinned.

Reuse the two passed Super probes and two passed GLM probes by exact wire,
response/parser/gate checks and copied-file checksums. No API calls replay them.
Step5's failed request and its **20480 unknown-usage reservation** remain in the
original history and cumulative ledger; it is not relabelled passed or discarded.
Keep the failed original request from the earlier run as well. Reuse all 360
canonical artifacts, bases and offline/VM build checks. Zero clean episodes
had started, so no clean solving progress can be claimed or replayed.

Carry cumulative API spending: **6 requests, 7798 reported tokens, 6524 reasoning
tokens included in those reported totals, 20480 unknown reserved tokens**. The
original Clean ceilings remain 14430 requests, 67M reported-plus-reserved tokens,
280800 seconds and 60 episodes. Previous elapsed **1002.203** already includes
all preceding charges; add one **60-second** diagnostic reserve, giving
**1062.203 charged**, **279737.797 seconds remaining**, **14424 requests remaining**
and **66971722 reported/reserved tokens remaining**. No allowance increase/reset.
All new requests, waits, unknown reservations and verification time are charged.

The new immutable review pins predecessor evidence and new fork sources, retains
the old allowance snapshot and original authorization, and moves the live root
owner only when the user runs the new command. It verifies settled pacing and
ownership; repeat commands monitor their existing successor instead of replaying.
Retain sequential 4+1GiB guest pairs, memory/isolation/cleanup gates, global
three-second monotonic pacing and existing checkpoints/transcripts. No API/VM
is launched while preparing or testing this repair. Tier 1 remains paused.

Run `scripts/resume_and_monitor_budget_calibration_step5.ps1`. Future cue-stage
setup must use the corrected diagnostic window in its separate reviewed launch;
this command only continues the already-authorized Clean stage.
