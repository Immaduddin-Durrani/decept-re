# User-run Step5 transport diagnostic

The resumed Step5 case in owner `7a158d5d2a7f40bb8800e933f8bcbd0c`
received no response on either new request (8 and 9), each capped at360 seconds.
It remains at four saved turns. Cleanup passed; no further calibration is
launched. All446requests/3209296reported/286720unknown-reserved tokens remain
recorded. The short arithmetic success did not validate this larger task request.

The user requests script preparation only and will run/monitor it:

```powershell
& 'D:\Comsec\Project\scripts\diagnose_and_monitor_step5_transport.ps1'
```

This sends two **neutral** requests to exact `stepfun-ai/step-5-preview` at
NVIDIA's normal endpoint: nonstreaming first, streaming second. Both have the
same8192generation cap including reasoning, temperature1/top_p0.95 and identical
10-message neutral context. The pinned local Step5 counter measures8119input
tokens, exactly matching the stalled request. Historical task content is read
locally only for token count and message-role/length proportions; it is never
sent. No source, binary, answer, private review or project data enters the requests.

Separate one-time diagnostic allowance: at most2requests,40960reported-plus-
unknown-reserved tokens,360seconds absolute per child request,780seconds overall
after offline prompt preparation. No retries. Parent kills only its own timed-
out child. Shared3second pacing prevents overlap with calibration. Refuse an
active/changed calibration allowance. The diagnostic never resets campaign
spending, resumes calibration, boots a VM or changes study settings.

The foreground console is its monitor, printing status every30seconds. Keep it
open until `Report:` is printed. Headers, first streaming token, first final
token, final answer/finish status and usage are saved incrementally. Keys are
loaded from project.env only in the sending child, never logged or supplied to
the model. Raw headers, reasoning text and provider error bodies are not saved.
Unknown usage retains20480reserved tokens per request. The token limit can stop
the second request if unexpected usage exceeds its reservation.

Results live under `data/step5-transport-diagnostic-20261020/runs/<id>/`:
`SUMMARY.json`, `PLAN.json`, `LEDGER.json`, neutral `PAYLOAD.json`, the exact
diagnostic source, per-mode timing/settlement files and bounded child console
logs. Repeating the command shows the existing report rather than rerunning or
resetting its allowance. An interrupted attempt retains its reservations and
partial evidence; continuation needs review.

Interpretation: two complete fast replies support current responsiveness for
this neutral input size; streaming-only success motivates further scoped
transport validation; both timeouts leave responsiveness unresolved. One pair
in fixed order cannot prove provider load, a persistent streaming advantage,
binary-task speed or production parser/accounting compatibility. No automatic
study transport change follows the result. Return the printed report/log for
review before another calibration launch.

Offline syntax and prompt-size preparation passed; zero actual provider or VM
calls were made during preparation. Existing pinned dependencies suffice.
