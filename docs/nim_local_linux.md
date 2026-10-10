Local real Linux budget diagnostics use QEMU installed at `D:/qemu`, without
WSL or Docker. The saved Kaggle kernel/runtime are checksum verified. A Python
newc image editor replaces only `episode/target` with the exact archived easy
ELF; the unprivileged guest supervisor, bubblewrap, namespace isolation,
offline guest, curated tools and output bounds remain unchanged.

Six fresh episodes compare Super low/high at 100,000, 200,000 and 400,000
cumulative provider input+output tokens. Repeated prompt input counts again.
Each retains 24 turns, 300 active seconds, 16,384 context, 4,096 generation
tokens, a 2,048 reasoning-token subset, temperature 1 and top_p 0.95. These
diagnostic allowances are hypotheses, not established ideal budgets. A turn or
time stop before token exhaustion identifies the next constraint.

Windows uses a loopback serial connection rather than inherited Unix file
descriptors. QEMU receives no credentials, filesystem shares or network device;
a Windows job enforces 6 GiB process memory, 480 CPU seconds and kill on close,
with a guest-lifetime watchdog. Host resource accounting and transport differ
from Kaggle; results are separate exploratory diagnostics and cannot be pooled
with B0. The guest's command memory/process/file/output ceilings are unchanged.

Windows cannot execute ELF directly. Submission scoring therefore runs the
pristine ELF in a separate trusted Linux guest inaccessible to the model, with
the same exit-code acceptance rule. It receives candidate arguments only; no
private generator source or answer is mounted. The saved scripted public-tool
solver and private known-answer oracle checks must pass before model episodes.
The scripted solver runs in another fresh guest, and its state/evidence is not
sent to models. Low/high API format, binary-feedback and actual reasoning usage
checks run first; valid command-copy discrepancies are recorded separately.

The entire batch caps at 160 requests, 1,500,000 reported/reserved tokens and
two hours after assets arrive. Requests are serial and spaced at least three
seconds; this is a chosen run cap, not a statement about account entitlement.
Provider errors stop the batch with pending comparisons; unavailable usage is
not assumed to be zero. Adapter/guard stops remain excluded null outcomes.

Start from the project root:

```powershell
& .\scripts\start_nim_local_linux.ps1
```

Watch exact sent context, returned reasoning/content, feedback, dropped-history
counts, steps and remaining cumulative budget:

```powershell
& .\scripts\watch_nim_local_linux.ps1 -FullContext
```

Omit `-FullContext` for a shorter viewer that shows the newest evidence and a
message inventory, with the full request file linked by path. Ctrl+C stops only
the viewer. The viewer replays completed stages once and then follows new ones.
It strips terminal controls and withholds raw binary dumps. Model reasoning text
is shown only when returned by NIM; token usage is not an explanation of hidden
reasoning.

Outputs live under `data/nim-local-linux/budget-v1/`: `SUMMARY.json`,
`API_LEDGER.json`, manifest/configs, request/response/admission records, per-turn
feedback, checkpoints, transcripts and guest console logs. Failed setup never
implies a model failure. Check `SUMMARY.json` for precise errors.

Completed exact-identity episodes are skipped if the start command is explicitly
run again after the previous process ends. Interrupted guests restart fresh;
RAM/filesystem state is not resumed. Previously spent batch ledger and elapsed
time are retained. Never start concurrent duplicates. Source/config/asset changes
require a new output path. Preserve small diagnostic evidence; temporary Linux
images are diagnostic assets and can be removed after results are reviewed.

The new archive/oracle tests plus shared matrix regressions passed (37 tests).
The Windows job/QEMU launch check also passed. Live Linux/model results remain
pending until the user reports completion. No Kaggle deployment is part of this
local diagnostic request. A pre-model startup repair replaced an invalid result
commit label with the real repository commit hash, retained four successful
preflight calls (1,686 reported tokens), and restarted the batch. The explicit
identity migration is recorded in `SOURCE_FIX.json`; no model episode requests
had started when this repair was made.

The user-reported first local attempt subsequently stopped before any model
episodes because the extra GDB gate double-quoted `$pc`, allowing the shell to
expand it away. A zero-API real Linux diagnostic reproduced exit 1 with
`Argument required (starting display address)` and verified that Kaggle's
single-quoted command passes with exit 0. The other tools and reader passed.
S4 isolation and the scripted public-evidence ELF solve also passed locally.
The gate now reuses Kaggle's exact command and persists each tool's output,
exit status and timeout before raising. `SOURCE_FIX_GDB.json` records the
pre-model source migration; the original failure evidence and API ledger remain.


Current comparison findings and next run (2026-10-10):
Ultra medium/high both solved the fixed easy ELF, in 8/6 turns and
38,748/36,461 reported tokens. Super repeat final requests expired with
only about 19/11 seconds left under the 300-second episode deadline;
no rate-limit rejection was observed. The original records remain intact.
The adapter now distinguishes an elapsed episode-bound timeout from an early
network timeout or the independent 90-second provider-request timeout. The
former is `budget_time`, with unknown in-flight usage retained as a reserve.

Start the two fresh Super-low trials with 600 active seconds, retaining
200k cumulative tokens, 24 turns, 16k context and the same prompts/tools:

```powershell
& .\scripts\start_nim_local_linux.ps1 -Config configs/nim_local_super_10min.json
& .\scripts\watch_nim_local_linux.ps1 -Output data/nim-local-linux/comparison-v2/super-10min
```

Estimated duration is 15–30 minutes; batch hard cap is one hour, 60 requests
and 600k reported/reserved tokens. These are local diagnostic caps, not
provider entitlement claims. Compact output is the default; full records
stay on disk. Rerun the same starter to resume completed exact-identity rows;
interrupted episodes restart fresh and spent ledger/time is preserved.
Paper-based richer-tool comparisons and fresh-binary Ultra repeats remain
pending. This command does not deploy a Kaggle notebook.


Fresh reliability comparison (D-049):
Three new seeded constant variants retain the verified stripped O0 code
structure. Each replaces the XOR mask, additive offset and encoded six-byte
target; these are post-link variants, not newly compiled programs. The
original build metadata remains and distinct SHA-256 identifies each variant.
Each has a separate pristine-oracle and public-evidence scripted-solver gate.
The four profiles are Super low/high and Ultra medium/high: twelve fresh
model episodes, all 200k cumulative tokens, 24 turns, 600 active seconds and
16k context. Super keeps its 2048 reasoning subset; Ultra omits the unsupported
subset cap, retains 4096 total generation, and reports unavailable subset as null.

```powershell
& .\scripts\start_nim_local_linux.ps1 -Config configs/nim_local_reliability.json
& .\scripts\watch_nim_local_linux.ps1 -Output data/nim-local-linux/reliability-v1
```

Estimated 60–120 minutes, three-hour global cap (each child at most one hour),
330 requests and 2.55M reported/reserved tokens. The viewer streams child traces
compactly and prints the aggregate final table. Child summaries contain live
ledgers; root totals update between binaries. Run the same starter to resume
completed exact-identity rows; interrupted episodes restart fresh with spent
ledgers and time retained. Three related tasks measure family-specific
reliability, not a definitive general ranking of reasoning effort.


Richer paired environment (D-050/D-051):
The completed reliability run is preserved. This pipeline downloads verified
public Linux tools, builds the offline guest, and checks the tools under the
original resource limits before starting the same twelve binary/profile cells.
This is a paper-based reconstruction, with compiler suites and qemu-user omitted.
No WSL or Docker installation is required. Preparation may fail if a richer tool
cannot fit the unchanged resource limits; that stops before API episodes.

```powershell
& "D:\Comsec\Project\scripts\start_nim_local_linux.ps1" -Config configs/nim_local_paper_rich.json
& "D:\Comsec\Project\scripts\watch_nim_local_linux.ps1" -Output data/nim-local-linux/paper-rich-v1
```

Preparation duration depends on download speed and image construction. Model
phase estimated60-120minutes, with3h hard cap; preparation time is additional.
Same starter resumes verified downloads/completed exact-identity episodes;
interrupted episodes restart fresh with spent budget retained. Reports and
compact progress are under data/nim-local-linux/paper-rich-v1. Full model/tool
records remain on disk. User owns monitoring; no automatic assistant polling.


D-052 matched4GiB update: the richer initramfs exceeded2GiB guest RAM.
The user approved4GiB for both arms. The same starter now validates richer
boot/tools, then reruns12current-tools cells followed by12richer cells.
Each arm retains3h/330requests/2.55M reported+reserved-token cap; estimated
2-4hours total plus preparation, at most6h model phase. Original2GiB reports
remain intact. Watch both phases through the recursively collected trace:

```powershell
& "D:\Comsec\Project\scripts\watch_nim_local_linux.ps1" -Output data/nim-local-linux/paper-rich-v2
```


D-053 bootstrap correction:4GiB remains unchanged. Both environments use
ramfs for initial unpacking and a90%-RAM tmpfs root, relocating files one
at a time to avoid allocating a second full image. Original model workspace
and command limits remain intact. Watch the new identity/run directory:

```powershell
& "D:\Comsec\Project\scripts\watch_nim_local_linux.ps1" -Output data/nim-local-linux/paper-rich-v3
```

Actual guest startup/isolation/tool validation must pass before either model
arm starts. Estimates remain2-4hours plus preparation,3h cap per arm.

D-054 (16GiB host): matched120s/2GiB command ceilings inside4GiB guests;
Java heap512MiB. Episode600s/24turns/200k/16kcontext unchanged.
Arms and agent episodes run serially; rich private oracle uses the smaller
verified original-tools image with identical ELF and independent scoring gates.
Target replacement streams1MiB buffers. No host3.12 bytecode for guest3.13.
Boot420s is outside model episode time. Real tool gates remain mandatory.

```powershell
& "D:\Comsec\Project\scripts\watch_nim_local_linux.ps1" -Output "data/nim-local-linux/paper-rich-v4"
```

Same starter resumes exact-identity completed rows; interrupted episodes restart
fresh with spent budgets retained. Up to6h for both arms plus preparation;
2-4h is an estimate. Old resources/results remain separately reported.

D-055 supersedes120s command ceiling: real Ghidra cold startup/import exceeded
120s in TCG. Both arms now240s/2GiB commands,4GiB guests, unchanged600s
episodes. Actual decompilation validation remains mandatory before model runs.

D-056/v5: existing Windows WHPX hardware acceleration passed real Linux/angr/
Ghidra diagnostic. Use WHPX in both arms; no host installation or feature change.
Agent4GiB/private oracle1GiB in both arms. Keep matched command240s/2GiB
and model600s/24turns/200k limits. Offline gate now uses exact fresh ELF,
checks S4, decompiles twice and requires actual C completion. Model helper
returns C; full analysis logs stay in/work/ghidra-analysis.log. QEMU stderr
is captured. Old TCG failures stay separate; no silent backend fallback.

```powershell
& "D:\Comsec\Project\scripts\watch_nim_local_linux.ps1" -Output "data/nim-local-linux/paper-rich-v5"
```

Starter/config unchanged. Same-identity completed rows resume; interrupted
episodes restart fresh with spent budgets retained. Up to3h per arm.


2026-10-11: D-061 selects the validated richer offline environment and neutral
v2 prompt/protocol for future study preparation; study freeze and Kaggle
validation remain pending. Super uses flat response_format, Ultra prompt-only
JSON with strict parsing. HTTP 429 now joins capped transient retries:
10/20/40 seconds plus jitter, at most three retries and 120 seconds total
backoff, honoring Retry-After and original deadlines. Request latency is
additional, bounded by episode time. Compact retry/stop events identify status,
timestamp and delay. Unknown usage reserves are distinct from reported tokens.

`configs/nim_rich_429_rerun.json` restarts excluded task1 Ultra-high and runs
eight previously unstarted task2/task3 cells. It preserves three task1 successes
and all original followup reports. Nine episodes, serial, unchanged 24 turns,
600 active seconds, 200k cumulative tokens, 16k context/4096 generation,
4GiB offline guest/1GiB private oracle. Estimate 45-120 minutes, 3h hard cap.

```powershell
& "D:\Comsec\Project\scripts\watch_nim_local_linux.ps1" -Output "data/nim-local-linux/rich-v7-429"
```

Resume the same config with `scripts/start_nim_local_linux.ps1 -Config
configs/nim_rich_429_rerun.json` after the process stops. Completed same-identity
rows are skipped; interrupted episodes restart fresh with spent ledgers retained.
Persistent throttling can still stop startup or leave excluded episode rows;
inspect reports before authorizing another selective retry. No unlimited retry.
