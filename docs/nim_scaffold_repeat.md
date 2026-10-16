Provisional scaffold repeat v1 — D-074, fixed local calibration

Ten full solving episodes: five fresh clean families, one Super-low and one
Kimi-low provider profile per family. Seed90811, opaque cal-repeat-001..005,
six-character input, one round, GCC-O2. Separate offline trusted compiler uses
the existing v2 package lock; stripped ELF acceptance/rejection/leakage gates
must pass. Compile once, hash pin, reuse immutable rich/pristine bases. Sources,
answers, compiler, oracle paths and credentials never reach the model/guest.

Same provisional reference: neutral SYSTEM_V2/flat command+reason JSON, optional
agent-written file notes delivered unchanged as untrusted text, bounded4096bytes/
512exact-model-tokens, and factual budget snapshots. No scheduled or structured
notes, host-written facts/hints, forced note updates or free model calls. Fresh
notes/workspace per episode. Alternate model order by family. Keep all ten
assignments; one attempt per model/family, trial0, no outcome-selected reruns.

Super-low copied exactly from the previous reference. Kimi copied from the
successful compatibility low profile: the historical internal effort tag is
`high`, while the actual provider request uses reasoning_effort=low and pinned
rendering uses thinking_effort=low. These values are explicitly retained, not
silently corrected into another profile. Kimi optional reasoning usage and its
omitted reasoning_budget/top_p/seed controls stay unchanged. Model counts use
the exact pinned renderer. A small data-only tiktoken view supplies exact notes
token IDs through the existing notes interface, without enabling structural
special tags in untrusted text. Full live command/feedback serialization and
usage gates still precede solving; no three-round compatibility cutoff.

Per episode:24turns/600active seconds/200000cumulative tokens/16384context/
4096generated tokens/3scored submissions. Super reasoning subset2048; Kimi has
no separate supported reasoning subset cap. Same actual total generation cap.
Rich offline WHPX agent4096MiB, independent pristine oracle1024MiB; same
command240s/2GiB and QEMU process limits, fresh S4/fixture/oracle gates and rich
tools including Ghidra twice. No host ELF execution or model-weight download.

Shared whole-process cap10800s includes compiler preparation, guest setup,
preflights, inference, retries and final export. Reserve180s;300APIrequests/
2.2Mreported+unknown-reserved tokens/concurrency1. Existing bounded retries:
max3, timeoutretry1, backoffcap120s, no fallback. Serial family child cap3000s
inside global deadline. Unaffordable work stays explicitly pending. Expected
45–120min, hard3h; timings/model reliability can change that estimate.

Config:`configs/nim_scaffold_repeat.json`; outputs:
`data/nim-local-linux/reference-repeat-v1`. Audit:
`docs/study_readiness_audit.md` and output `STUDY_READINESS_AUDIT.json`.

Start with the original hidden PowerShell launcher (no scheduled task):

```powershell
& 'D:\Comsec\Project\scripts\start_nim_local_linux.ps1' -Config 'configs/nim_scaffold_repeat.json'
```

Monitor, compact existing format (Ctrl+C stops viewer only):

```powershell
& 'D:\Comsec\Project\scripts\watch_nim_local_linux.ps1' -Output 'data/nim-local-linux/reference-repeat-v1'
```

Keep Codex open and Windows awake. User owns monitoring; one startup check is
allowed. Exact-config resume skips completed children and preserves clock/API
ledgers. Any interruption after model requests requires review of checkpoint,
in-flight usage and remaining budgets; this runner stops pending instead of
silently overwriting API records or restarting with a fresh allowance. Source
changes fail closed. Do not promise automatic mid-episode continuation.

After user reports completion, review outcomes, costs, notes, submission and
failure evidence. This is fresh-task calibration on two models, not a causal
memory comparison, eligibility test, final roster, main study or study freeze.
The audit reports gaps; it does not implement expanded controls/measurement.
Inventory/checksum obsolete generated images and verify recreation inputs
before cleanup; preserve raw evidence, calibration ELFs and shared bases.
