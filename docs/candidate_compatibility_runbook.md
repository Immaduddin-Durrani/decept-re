# Candidate compatibility diagnostics — 11 October 2026

These checks test normal request, response and rich-tool operation on the fixed
`easy-fresh-001` ELF. Oracle correctness is saved separately. They are excluded
from academic results. Research sources and immutable pins are in
`nim_candidate_modes_research.md`, `nim_candidate_tokenizer_pins.json`,
`local_16gb_modes_research.md` and `local_16gb_artifacts.json`.

The isolation boundary and prompt template are shared. WHPX and TCG have the
existing platform-specific time limits documented in architecture D-062/D-063;
their timing is not an exact matched comparison.

## Hosted NIM, local WHPX

Launched using `configs/nim_candidate_compatibility.json`: six models, twenty
profiles. Super and Ultra are excluded. DeepSeek uses the four documented presets
plus thinking off, as explicitly chosen by the user; other numeric values and
Muse's unverified alias mappings are outside this batch.

Current status: **resumed with explicit user authorization** after fixing the
configuration validation bug and the source-amendment identity path. The injected
tokenizer identity formerly used a text marker where SHA-256 was required; legacy
amendments also restored that invalid value. All 30 real hosted/GPU configurations
now validate through the corrected amendment path. Live acceptance remains
untested. Failed-attempt evidence and elapsed budgets are preserved. The viewer
replays old errors before showing the resumed attempt; they remain historical.

Estimated duration: 2–4 hours, uncertain; hard cumulative batch cap: six hours.

```powershell
& 'D:\Comsec\Project\scripts\watch_nim_local_linux.ps1' -Output 'data/nim-local-linux/candidate-compatibility-v1'
```

Use `-FullContext` for the full sent context. Stopping the viewer leaves the run
running. Reports, profile transcripts, identities and the shared spending ledger
are under `D:\Comsec\Project\data\nim-local-linux\candidate-compatibility-v1`.

After a stopped run, the same launch command resumes unchanged completed profiles:

```powershell
& 'D:\Comsec\Project\scripts\start_nim_local_linux.ps1' -Config 'configs/nim_candidate_compatibility.json'
```

After a reviewed source fix, first ensure the old process has exited. An explicit
amendment preserves completed profile fingerprints, previous identities and spent
budgets:

The background launcher also supports `-AcceptSourceFix` for this amendment.

```powershell
Set-Location -LiteralPath 'D:\Comsec\Project'
& '.\.venv\Scripts\python.exe' -u '.\scripts\nim_candidate_runtime.py' --config 'configs/nim_candidate_compatibility.json' --accept-source-fix
```

## Local weights on Kaggle T4 ×2, TCG

[Private notebook](https://www.kaggle.com/code/zalzalakhan/decept-re-local-candidate-compatibility)
was published with the run guard disabled and accelerator None. No new dataset
upload was needed: it reuses `zalzalakhan/decept-re-rich-validation-assets-v1`.

Select **T4 ×2**, enable Internet, change `APPROVE_RUN=True`, then run. No NVIDIA
API key is needed for local-weight inference. Four models and ten profiles are
scheduled: Devstral Small 2 Q4_K_M (one), Gemma 4 26B-A4B IQ4_XS (two), Granite
4.2 8B Q8_0 (three), Qwen3.5 9B Q8_0 (four). All 24GB-tier models are excluded.

The five-hour cumulative campaign cap includes setup, serial downloads, boots,
tool validation, inference, retries and export, with a five-minute export reserve.
Not all ten profiles are guaranteed to fit. Reports identify every deferred or
failed profile; no result is implied for one that did not run.

Download `/kaggle/working/gpu-compatibility-results.zip` and its `.sha256` companion.
Both refresh during execution. For a fresh session, upload the saved ZIP yourself
as a private Kaggle dataset, attach it, set `RESUME_ZIP` to its absolute input path
and `RESUME_SHA256` to the saved checksum. Spent runtime remains charged against
the same five hours. Offline gaps are recorded separately with a conservative
30-second interrupted-checkpoint allowance. If no allowance remains, more GPU
time requires a new user instruction.

For a reviewed source fix, set `ACCEPT_SOURCE_FIX=True`; completed fingerprints
must still match. A pending attempt always gets a fresh VM. Private oracle values
and mutable guest state are not restored. If any additional dataset is needed,
prepare its exact user-run PowerShell upload command and wait for the user's
next message confirming completion; do not upload it automatically.

Intermittent Java/Ghidra failures remain unresolved. Existing Java settings and
successful read-only wrapper fixes are retained, with bounded crash exports.
The user owns long-run monitoring and reports completion/failure before retrieval.

The notebook live console uses the same compact renderer as the local viewer:
turns, actions, evidence snippets, token counts, returned reasoning excerpts and
bounded progress/retry events. Full context, API responses and step traces remain
saved separately; raw worker output is also in `NOTEBOOK_CONSOLE.log`.

## User-approved targeted retry — 12 October 2026

Local config: `configs/nim_candidate_retry.json`, separate output
`data/nim-local-linux/gemma-default-oss-repair-v1`. Four checks only: Gemma default
(no thinking/effort/template overrides) and GPT-OSS low/medium/high. DeepSeek
medium is excluded from this retry. GPT-OSS's `repair_missing_final` option is
validated against its exact20B model ID. A charged reasoning-only response with
no parsed calls invokes the existing bounded final-JSON repair; reasoning is
never parsed or executed as a command. Other profiles retain existing handling.

Started locally with WHPX, PID33036; one startup check saw `running`, stage
`gemma-default`, guest preparation, matching ELF hash, empty stderr and zero
API requests at that point. Estimated20–60 minutes, depending on API/tool delays;
two-hour hard batch cap. Same prompt, rich guest, token/output caps and retries.
Both tracks keep the three-valid-round compatibility cutoff and separate solve
score. No assumption is made about the hosted Gemma default mode.

```powershell
& 'D:\Comsec\Project\scripts\watch_nim_local_linux.ps1' -Output 'data/nim-local-linux/gemma-default-oss-repair-v1'
```

To resume after an interruption, use the existing launcher with
`-Config 'configs/nim_candidate_retry.json'` once the old process has exited.
Matching completed checks skip, and ledgers/elapsed usage remain charged.

Kaggle republished at the same private notebook link, guard disabled and
accelerator None. Select T4x2 and `APPROVE_RUN=True` to execute. No dataset upload
is needed. The known prior1010.57 seconds is an embedded minimum elapsed charge;
a restored checkpoint with greater spending takes precedence. This leaves at
most16989.43 seconds (about4h43m) for the new session, including the300-second
save reserve, within the original five-hour campaign cap. Inference coverage is
still unverified and deferred profiles remain explicitly pending.

The opt-in `ghidra_fresh_cache` derived-image patch creates unique settings,
cache and temporary directories per call using Ghidra's application directory
properties. It also patches the derived headless launcher to forward those
properties while retaining the original successful Java limits; both modified
wrappers have manifest hashes updated. Attached inputs remain immutable.
`ghidra` and `ghidra_repeat` gates still both must pass.

Each call retains metadata, analysis, application and script logs. Failure adds
a bounded45-second independent javac probe, source hashes/snippets, cache
inventory and disk state. This may expose useful compiler diagnostics but is
not claimed to reproduce the original OSGi compiler invocation exactly. Guest
export is capped at120seconds,40files,512KiB/file and4MiB total; completion and
truncation are recorded. Detailed files are saved in the result ZIP under
`diagnostics/`, with original invocation paths preserved. The console shows a
short failure tail and artifact path, not full diagnostic dumps. Fresh caches
remain a live workaround to test, not a demonstrated Ghidra fix.

## Guest directory dependency correction — 12 October 2026

The latest uploaded GPU result failed before Java started: the fresh-cache
wrapper called `mktemp`, which the pinned isolated image does not provide.
It now uses the guest's Python standard library `tempfile.mkdtemp` instead.
The successful baseline Java flags, Ghidra read-only invocation, pinned assets,
both 900-second command allowances and VM resource limits are retained.
Both Ghidra validation calls remain mandatory. This fixes the missing dependency;
the earlier intermittent Java error still requires a successful TCG retest.

The embedded elapsed floor is now **1469.85 seconds**, accounting for both failed
attempts. At most **16530.15 seconds (4h35m30s)** remain in this campaign, including
the five-minute saving reserve. Greater restored elapsed spending takes precedence.
The same private asset dataset is attached; no new upload is required.

Publication remains guarded with accelerator None. Open the existing notebook,
select **T4 ×2**, keep Internet on, set `APPROVE_RUN=True`, then run. If restoring
the earlier results ZIP, provide its checksum and set `ACCEPT_SOURCE_FIX=True`
for this reviewed correction. Saved evidence and spending remain preserved.

Validation: 24 focused checks passed, including exact successful baseline limits.
The pinned uploaded rich image also passed an actual offline WHPX guest preflight:
startup isolation, Python directory creation, two complete Ghidra decompilations,
and two distinct cache directories. Report:
`data/kaggle-ghidra-python-preflight/REPORT.json`. The temporary derived image was
removed. This verifies guest functionality; Kaggle TCG reliability remains to be
confirmed by the notebook's two mandatory validation calls.

Corrected notebook published at the same link, guard disabled and accelerator None.
Embedded source SHA256:
`9d1a50d86e5ef7a23aa9b8a60520ca80df1e35f84b8352bb5a65a303aa377d12`.

## Local streamed Gemma / native GPT-OSS retry — 12 October 2026

Separate config `configs/nim_transport_retry.json`, output
`data/nim-local-linux/gemma-stream-oss-native-v1`. Only four task profiles:
Gemma default streaming, GPT-OSS low/medium/high native command calls. DeepSeek
medium remains excluded. The initial rich-task v2 prompt, easy ELF, WHPX guest,
tool availability and independent oracle are retained. This transport diagnostic
does not replace earlier profile results or count as a paper run.

Gemma first receives a streamed 32-token short control, then the original task.
Mode controls are omitted. Both use an absolute180-second request deadline;
SSE evidence, header/first-byte/first-token timing and reported usage are saved.
Incomplete streams or missing usage fail closed; commands are never executed
from partial output. Short-control success alone cannot pass compatibility.
The control's requests/tokens and unknown-usage reserve enter the shared ledger
and its wall time enters the600-second episode allowance. It is a separate API
diagnostic, not an agent turn. HTTP202, if returned, is logged with its request ID
and stops; automatic result polling is not implemented in this retry.

GPT-OSS uses the declared `shell` function with exactly the original command/reason
fields, forced native tool selection and pinned tool-aware token admission. Only
one validated server-parsed call is dispatched. Actual call IDs and tool-result
roles enter subsequent history; returned reasoning is retained separately.
Malformed/missing native calls invoke the existing two-repair allowance with
a native-call repair instruction. Reasoning text and plain final text are never
converted into native calls. No extra tools or broader guest permissions.

Same compact monitoring format; streaming chunks/partial responses are saved
separately rather than printed token by token. Four task profiles stop at accepted
submission or three valid command/feedback rounds, with solve status separate.
Request cap100, reported+reserved token cap1M, whole-batch hard cap7200seconds.
Estimate20–60minutes depending on endpoint/tool delays. Resume exact matching
completed checks; retry incomplete profiles in fresh VMs and preserve spending.

```powershell
& 'D:\Comsec\Project\scripts\watch_nim_local_linux.ps1' -Output 'data/nim-local-linux/gemma-stream-oss-native-v1'
```

Restart after the previous process exits with
`scripts/start_nim_local_linux.ps1 -Config 'configs/nim_transport_retry.json'`.
Ctrl+C in the viewer stops only the viewer. No Kaggle republication in this turn.

Launched locally on12October2026, PID2496. One startup check saw `running`,
`gemma-default-stream`, matching ELF hash, guest preparation, empty stderr and
zero API requests at that point.102 regression checks passed with two archived
notebook snapshot checks deselected;14 final transport checks passed after the
config was finalized. Actual streamed/native recovery remains unverified.
