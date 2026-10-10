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
