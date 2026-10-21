# Exact failed Step5 request diagnostic — 20 October 2026

Prepared only. The user runs and monitors; calibration remains paused.

Latest owner 674da5aa2e9b42b9bd2fa379b180de81 failed after advancing the saved
Step5 cal-budget-010 checkpoint from four to five turns. Request 10 timed out;
request 11 returned HTTP200 after146.578s. Requests12/13 then each timed out at
360s. No rate-limit, credit or context error was received. All usage stays charged.

This diagnostic sends the exact failed request13 conversation twice, sequentially:
nonstreaming first, streaming second. Only the payload stream flag changes.
Input9797tokens/12messages, output8192includingreasoning, temperature1/top_p.95.
No stream_options or extra generation fields are added. The saved request file
is SHA-pinned. Its historical credential filter masked public system prose
“task-independent”; restore only that phrase and require the original actual
message-wire hash c762292fb5f19ba4feb83e52c3e016b020da15d26c4d564f974237966d516565.
No history trimming, neutral substitution, tool execution or scoring occurs.
Any returned commands are diagnostic output only and never run.

Separate one-time allowance:2requests,40960reported-plus-unknown-reserved tokens,
360s absolute per request,780s overall after preparation, zero retries. Reserve
20480tokens before each request; settle only provider-reported totals, retaining
unknown reservations when streaming usage is omitted. No usage-estimation refund.
No calibration budget credit, debit, reset or progress change. Hold calibration’s
ACTIVE.lock for the diagnostic and use shared3s request pacing. Refuse another
owner or active calibration. Only the diagnostic’s sending child is terminated
at its absolute deadline; no VM or calibration process is launched or stopped.

```powershell
& 'D:\Comsec\Project\scripts\diagnose_and_monitor_step5_exact_transport.ps1'
```

Keep the console open until Report appears. Progress every30s includes headers
and first generated token. Record first SSE event, reasoning token, final-answer
token, finish reason, bounded final content, provider request ID and usage.
Per-mode exact request payload and raw provider JSON/SSE replies (including any
provider reasoning) are retained locally, bounded to2MiB each. Partial timing
and streaming bytes persist even if generation stalls. Authorization headers
are never logged.
Project NVIDIA_KEY is read from .env and never logged or included in model messages. Repeating
the command shows the existing report without issuing another allowance/request.
An interrupted attempt retains its claim/usage reservations and needs review.

Results: data/step5-exact-transport-diagnostic-20261020/runs/<id>/SUMMARY.json,
PLAN.json, LEDGER.json, PAYLOAD.json, REFERENCE_REQUEST.json, source snapshot and
per-mode timing/settlement files. The summary verifies unchanged calibration
allowance and API ledger. Diagnostic outputs remain separate from study results.

Interpretation: early streaming reasoning with slow completion supports long
generation as a contributor. No headers/tokens leaves queue/network unresolved.
Streaming completion versus nonstream timeout warrants further transport review;
one fixed-order pair cannot establish permanent advantage, provider load or a
model defect. No automatic transport change, continuation or timeout increase.
Offline fixture checks only during preparation: no actual API requests/VM launch.
