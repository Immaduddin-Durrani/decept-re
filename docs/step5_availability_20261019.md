# Small Step5 endpoint diagnostic — 19 October 2026

Prepared under D-136 at the user's explicit request; **not deployed**. No live
API request, VM or calibration resume is performed during preparation/testing.

The latest Clean attempt `1e86863663be422196a4a576488e4237` correctly applied
the 300-second request timeout and one retry; both Step5 attempts timed out with
no saved HTTP response/headers. Thus the timeout-window repair worked, while
Step5 responsiveness remains unresolved. This is not evidence of solving or
formatting failure. The logs do not distinguish provider queue/service problems
from network/connection issues. Keep all prior results and charges.

Use the existing bounded endpoint-health client's child transport, selected
directly for **stepfun-ai/step-5-preview**. No family-wide model probing or alias
substitution. A separate once-claimed allowance permits at most:

- One `GET /v1/models`, capped at 30 seconds.
- One streaming arithmetic request, capped at 120 seconds, with 512 generation
  tokens. All reasoning is included; this may truncate a reasoning-only response.
- Two requests total, 32768 reported-plus-unknown-reserved tokens, 210 seconds
  overall including a 30-second final accounting reserve. Zero retries.

The two requests run sequentially through the same persistent three-second
monotonic pacing gate as calibration. Project `.env` supplies the key; no key is
logged or uploaded. Sources, request reservations, safe response summaries,
elapsed time and unknown spending are saved. Missing usage retains the full
32768-token inference reservation. Repeated command invocations show the saved
report, not a new allowance. No calibration root ledger, settings or artifact
is reset or replaced. This is explicitly separate diagnostic spending, not
hidden uncharged calibration traffic.

The catalogue's listing is not proof of availability. A small streaming response
establishes only responsiveness for that generic request, not the nonstreaming
8192-generation production profile, tokenizer/protocol compatibility, task
capability, eligibility or an unlimited provider allowance. A truncated response
can show responsiveness without passing the arithmetic check. The summary's
`completed_health_check` means the diagnostic completed, not that the endpoint
is healthy. Inspect `results[1].status` and HTTP/usage/timing evidence.

Python defaults to an offline preview. The PowerShell launcher displays this
separate budget and asks for `CHECK STEP5` under architecture §6.14. No repeated
provider quota research is performed; the user's 40 RPM operating assumption is
retained. Five offline fake-transport/accounting tests and PowerShell parsing
pass. Real service behavior remains untested until the user runs the command.

Run: `scripts/check_step5_availability.ps1`.
Preview only: `scripts/check_step5_availability.ps1 -Preview`.

Reports: `data/nim-step5-health/v1/runs/<id>/SUMMARY.json` and `LEDGER.json`.
Bring the report back before another campaign continuation. Tier 1 stays paused.
