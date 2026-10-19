# Clean qualification transport amendment

The user requested longer timeouts and exponential backoff on 2026-10-18 after
GLM Flash timed out. A separate generic health check subsequently returned the
correct answer in 157.297 seconds, including 140.110 seconds to response headers.
That shows availability at that instant, not sustained reliability or the cause
of the earlier timeout. The earlier request did not report HTTP 429.

The new continuation uses a 300-second request cap, bounded by remaining episode
and campaign time. It permits four retries for HTTP 429/500/502/503/504, with
15, 30, 60, 120-second waits. Retry-After in seconds or HTTP-date form takes
precedence when longer. Total backoff is capped at 300 seconds per model turn;
when a provider delay cannot fit, stop rather than retry early. A timeout can
be retried once per turn. Authentication, retired endpoints, invalid requests,
malformed responses, admission guards and exhausted deadlines do not retry.
Each attempt gets its own API evidence and exactly one full-context unknown
usage reservation. Unknown usage remains reserved; waits consume original wall
time. No allowance, step, submission, token or time budget is reset.

Three-second request spacing already limits this serial runner to approximately
20 request starts per minute, below the user's 40-RPM planning assumption.
Other clients sharing the account and provider capacity can still cause 429s.
This does not verify the account's current rate entitlement or establish that
the previous timeout was a rate limit.

Original run: `699645268c644ea08815faf67e3eef9e`. Preserve its unsuccessful
Nemotron result, incomplete GLM row, raw requests, checkpoints and ledgers.
Carry forward 25 requests, 146010 reported tokens and 32768 unknown reserved
tokens. Add 60 seconds for review/preparation inside the original 27000-second
total cap: prior charge becomes 1508.36 seconds. Eligibility retains its
21600-second cap; statistics retains 5400 seconds and follows guest shutdown.
Global caps remain 360 requests and 3000000 reported-plus-reserved tokens.

Resume GLM's exact step-3 checkpoint with 548.172 seconds already charged out
of 600, leaving 51.828 active seconds. The preserved history has two read-only
tool calls and a malformed third response followed by the original repair.
No files were written or processes left active by those calls. Start fresh
isolated guests with the identical verified ELF, retain messages/repair history,
restore sequence 4, known tokens and the failed request's 16384-token reservation.
Do not replay commands or the timed-out request as a fresh episode. Its remaining
time can expire without producing a solution. The other 13 assigned cases are
unattempted; reuse all five checked clean binaries without rebuilding them.

All remaining models use the same amended transport. The retained first
Nemotron result used the prior policy; this is explicit mixed-policy prescreen
evidence. Readiness must assess comparability before accepting a complete
eligibility screen. No automatic result replacement, roster change or freeze.

The launcher inherits the original explicitly confirmed quota authorization
within unchanged caps; it does not claim to recheck the provider's balance.
It refuses a changed allowance and cannot be launched twice. The original
launcher and sealed sources remain unchanged. Offline tests exercise the real
accounting wrapper with fake network attempts and clocks. No model requests,
VM launches or statistical simulations are part of this implementation check.

Run in PowerShell after closing memory-heavy applications:

```powershell
& 'D:\Comsec\Project\scripts\resume_and_monitor_clean_qualification.ps1'
```

Requires 6 GiB available physical memory and commit headroom. Ctrl+C stops
the viewer only. A stopped continuation needs a new review; do not clear locks,
delete evidence, reset ALLOWANCE.json or rerun the original deployment command.
