# Step5 streaming checkpoint continuation — 20 October 2026

Prepared at the user’s request; the user launches and monitors. No API or VM
is launched during preparation. Historical sources and owners remain untouched.

## Evidence and transport

Exact-request diagnostic e8e87e44865249b28407f8e99fe21fbb: the9797-token failed
conversation produced no nonstreaming response within360s. Streaming returned
headers at1.047s, reasoning at16.016s, final answer at201.985s and completed at
224.875s (parent225.25s). It reported9797input/2103completion tokens. This is
one fixed-order pair, supporting a scoped transport change, not a proven cause.

All remaining Step5 requests use streaming; Super/GLM retain their original
client and transport. Only Step5 stream=true changes the provider payload;
no stream_options or new reasoning-control fields. Keep8192output including
reasoning,20480context,48turns,1.1Mcase tokens,3submissions,2format repairs,
3s shared pacing and current bounded retries/backoff. Recovered case requests
retain360s; other episodes retain300s. Streaming does not extend either deadline.

The new versioned parser separates reasoning_content/reasoning from final
content and executes only the existing strictly parsed final JSON. Keep the
existing outgoing conversation policy. Save chunks, request/context admission,
exact payload/message hashes, HTTP request IDs, timings, final response, usage
and reasoning audit. Variable per-chunk timestamps are accepted; model/request
identity must remain stable. Retain actual model identity for serving checks.
Require DONE, a finish reason and real valid provider usage; partial/missing
usage stops with a conservative20480token unknown reservation. Reasoning usage
is a subset of completion tokens, never charged twice. A reported reasoning0
with actual reasoning text is recorded faithfully, not replaced by an estimate.
A new credential-boundary filter preserves public “task-independent” prose.

## Saved progress

Previous failed owner:674da5aa2e9b42b9bd2fa379b180de81. Restore the exact raw
five-turn checkpoint of Step5 cal-budget-010, verify all five command hashes and
checkpoint counters, continue at API14. The fifth command only inspected ELF
bytes; all saved commands were read-only/stateless. Fresh guest workspace needs
no file reconstruction or command replay. No submissions have been made.
The diagnostic answer and its usage stay separate; they never advance the case.

Copy31 selected historical rows unchanged (26solves/4validunsolved/1originalNA).
Archive all three timeout NA attempts and exact transcripts separately. Then
resume this one assignment and run only28 untouched slots. The earlier Step5
cal-budget-013 infrastructure NA remains selected. Completion does not imply
60valid independent measurements. Another infrastructure stop requires review.

## Time restoration requested by the user

Earlier preparation credited only the first1282.063s timeout episode. The user
now explicitly requests that infrastructure failures not consume campaign or
individual time allowance. Preserve all actual elapsed/counters; add explicit
allowance instead of erasing evidence. Valid solved/unsolved episodes count.

Campaign: add3669.359s, exactly the elapsed delta between the original failed
owner5ecc31777ca341c3a404615d230150c2 (37852.530s) and the latest owner
(41521.889s). These two continuation attempts produced no valid episode outcome;
this delta includes their setup/checking/VM and prior review-reserve overhead.
Together with the prior1282.063s credit, cumulative restored campaign time is
4951.422s. Campaign ceiling becomes436951.422s. Charge actual41521.889s plus
60s new preparation reserve, leaving395369.533s (109h49m29.533s) at launch.
This is an explicit post-result time amendment, not the original120-hour cap.

Case: cumulative actual wall3941.564s, of which1282.063s was already credited.
Add only2659.501s to avoid duplicate credit. Total case ceiling becomes14741.564s;
subtract the full actual3941.564s, leaving10800s minus new recovery overhead.
The same43turns/909255tokens remain:26905reported+163840unknown-reserved already
charged. No successful request/command replay, extra format repairs or generation.

Carry450requests/3217485reported/348160unknown-reserved campaign tokens;
365666reasoning is a subset. Keep14430request/67Mtoken ceilings. No request/token
refund: provider usage remains real, including unknown timeout reservations.
Neutral and exact diagnostics remain on their own separate ledgers.

## Unchanged execution and launch

Reuse360binaries, passed VM/tool measurements and six historical serving replies
with truthful identities and separate streaming diagnostic evidence. Every fresh
guest still verifies isolation, ELF identity and pristine scoring. One live TCG
VM,4GiB analysis/1GiB oracle,600s tools, full-state handoff and existing memory,
disk, ownership/cleanup guards remain. Tier1/Cues stay paused.

```powershell
& 'D:\Comsec\Project\scripts\resume_and_monitor_budget_calibration_stream.ps1'
```

Prepared review: data/tier0-budget-calibration/reviewed-step5-stream-v15.
Initial evidence checks can take several minutes before progress appears.
Repeated invocation monitors the existing successor without replay or reissuing
credits. Ctrl+C closes the viewer only. Outputs go to the printed v1/runs folder.
No timeout guarantee, independent qualification or automatic main-study adoption.
