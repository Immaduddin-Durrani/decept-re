# Local NIM debugging before another long run

The user authorized quick local requests with `NVIDIA_KEY` in the project `.env`,
and asked to own monitoring if tests take longer. No secret is printed, passed
on the command line or sent to reference sites. No GPU, model download,
model-generated host shell execution or new dependency is used.

The completed Kaggle matrix took about 25 minutes. Only four of eleven planned
tasks ran; all four stopped with excluded admission outcomes and no submissions.
The easy task failed JSON serialization; low/high offline returned the wrong
probe command; Ultra returned HTTP400. High/web did reason but never called
the reference tools. `sed` and `tail` were missing from the curated runtime.
The complete review and small ZIP remain under `data/kaggle-pilot-results/
nim-matrix-completed/`; do not infer model failure rates from these null results.

Eighteen short local requests established:

- Ultra's exact HTTP400 message says `thinking_token_budget` is unsupported
  by its current V2 model runner. Both top-level and template budget controls
  reproduced this error. The server setting suggested in the message belongs
  to NVIDIA's deployment; it cannot be changed through our client.
- Ultra with reasoning off and no budget returned a valid tool JSON response.
  High/no-budget probes encountered overload503 or a20-second timeout. Ultra
  reasoning availability and solver performance remain unresolved.
- Explicit JSON examples improved Super none/low command copying. High with
  a256-token reasoning budget still corrupted a nested command.
- Standard `response_format` JSON Schema returned valid JSON for all three
  Super efforts in these small samples. None/low preserved the requested command;
  high overescaped it. Native tool calling also changed arguments in all three
  samples. Valid JSON is not exact command fidelity or universal enforcement.
- Successful responses reported8204tokens across the compatibility/structured
  probes. Error/timeout requests had no usage reports; unknown usage is not zero.
- Local WSL initially reported inaccessible and an escalated distro listing
  timed out after15seconds. Docker/QEMU weren't available. User chose Windows
  compatibility/static checks; full isolated Linux ELF episodes cannot be claimed.

Local fixes are prepared but NOT deployed: optional standard JSON Schema
transport, optional omission of unsupported reasoning budget parameters,
bounded/redacted400/422 validation fields, explicit startup JSON examples and
separate command-fidelity errors. Runtime includes sed/tail and validates both.
Matrix candidate v2 requires all declared comparisons to pass preflight before
VM setup; if a profile fails, all remaining tasks stay pending instead of
spending a long run on an incomplete comparison. No malformed command repair,
native-tool fallback, private oracle exposure or isolation weakening.

`REQUESTS_AVAILABLE` is a chosen run call cap, not RPM or a required remaining
credit balance. NVIDIA advertises free unlimited prototyping subject to rate
limits. Account display currently40RPM; local requests are serial with3-second
spacing. GPU quota rules remain unchanged. Actual usage is provider-reported;
unknown-usage requests reserve a conservative maximum in local debug accounting.

The next background readiness batch has22 maximum requests:16 exact-command
checks (two seeds, two commands, Super none/low/high and Ultra none), four
standalone synthetic byte-reversal controls, and two requested reference tools
with actual restricted host dispatch. Super checks use2048reasoning/4096generation
instead of the smaller exploratory allowance. These controls are deliberately
outside the ELF dataset and never counted as binary/oracle successes. Reference
checks show dispatch, not a benefit to autonomous reverse engineering.

Start and monitor from the project:

```powershell
& .\scripts\start_nim_local_debug.ps1 -Phase readiness
& .\scripts\watch_nim_local_debug.ps1 -ReportDirectory data/nim-local-debug/readiness
```

Estimated1-4minutes;10-minute scheduling limit,20-second API request timeout,
100000-token reserve cap. HTTP401/403/429 stops the batch, with no automatic
retry. The launcher rejects another live batch at the same destination.
The viewer reads safe status and exits after completion; Ctrl+C stops only
the viewer. Reports: SUMMARY.json, CONSOLE.log, ERROR.log and PROCESS.json.
Completed/partial reports are preserved. A timeout does not prove no charge.

After the user reports completion, inspect exact-command pass counts and
synthetic control outcomes before choosing profiles. High reasoning remains
unvalidated; Ultra high may require a later small availability check. Full
binary-solving and Internet effects still require matched isolated episodes.
No few-probe sample can guarantee a definitive future run; fail-fast preflight
and explicit exclusions prevent confusing transport failures with ability.

Offline validation:298tests +4subtests pass,2Linux-only skips; the existing
Windows-incompatible sandbox suite is excluded. New tests cover exact-command
failures despite valid JSON, secret redaction, unsupported-budget omission,
standard response format, and complete-comparison preflight skipping VM setup.
Notebook payloads rebuilt for compatibility; no Kaggle upload or run started.

Readiness batch started in a hidden local process, PID3712. User owns its
monitoring; no results or completion are inferred here. Final49scoped regressions
passed after the additional validation-error test; earlier full298tests passed.

Primary references:
[NVIDIA developer access](https://developer.nvidia.com/nim),
[official rate-limit FAQ](https://forums.developer.nvidia.com/t/nvidia-nim-faq/300317),
[Super API](https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-super-120b-a12b-infer),
[Ultra model instructions](https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-ultra-550b-a55b).

Readiness review after user completion (2026-10-10): 22 requests in 103.3s,
14815 reported tokens; two Ultra 503 requests have unknown usage. All twelve
Super command checks passed. Ultra returned one correct command, one changed
command and two overload errors. The synthetic six-byte inversion was correct
only for Super high; one arithmetic sample per profile is not an ELF success
or a reliable model ranking. Low used 2047 reasoning tokens and answered wrong.
The requested web_read dispatched successfully. web_search returned shell
ls -la; the local probe had not added web tools to its system declaration.
That probe is corrected and regression checked. The actual matrix web profile
already declares its web tools, so this is a local probe flaw. No corrected
live reference rerun has been performed yet.

Episode context audit: the initial goal, input convention, tool descriptions
and stripped-binary instructions stay in each request. Actions and technical
feedback are appended and checkpointed; NIM receives tool feedback as user
text. Binary bytes are explicitly withheld from text history, while the
target file remains available for analysis. When requests no longer fit,
whole oldest rounds are removed, preserving system/task/latest round. There
is no persistent progress summary or model-visible remaining budget.
Archived admission records show trimming in 3/30 non-thinking records
(maximum 13 rounds) and 3/23 high/web records (maximum 9 rounds). These counts
include probes and unsent final stops, not just successful model requests.

Existing mocked binary-next-request and history tests validate delivery and
fitting rules. They do not establish that a live model has adequate context
throughout successful solving. Before a large run: inspect exact transmitted
histories, validate multi-turn evidence/continuation, assess shared versioned
state/budget reminders and durable notes, then pass an isolated easy ELF
positive control. Never supply private answers, selectively rescue a profile,
or pool altered scaffolds with the original baseline. No deployment started.
