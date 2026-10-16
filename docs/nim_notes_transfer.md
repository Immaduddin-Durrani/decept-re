Local notes and clean-family calibration, version notes-transfer-v1.

Compare the previous C3 notes/budget setup with an explicit model-written notes
schedule: initial plan in the first command, then updates before turns 4, 7, 10,
etc. Remind again if notes remain absent. Record facts, hypotheses, failed
approaches, next actions and original evidence pointers. The host never writes
notes, verifies their content, or gives task hints. Local acceptance takes
priority: submit immediately. Missing notes are a protocol finding, not a reason
to discard a scored failure or change that episode's prompt.

Five fresh clean calibration ELFs: rolling checksum, LCG schedule, table
transform, modular constraints and decode/compare. One binary per family, seed
90751, opaque IDs cal-notes-001 through 005, six-character inputs, one round,
gcc -O2. These are distinct from prior easy tasks and reserved for calibration;
they are not the independent capability set or main evaluation set. One paired
trial per family is preliminary evidence, insufficient for statistical ranking.
Alternate arm order between families. Both profiles are Super-low, flat JSON,
the same v2 tool guide, and the same rich offline Linux WHPX environment.

The binaries are compiled once in a separate offline trusted compiler guest.
Debian build packages are checksum locked in COMPILER_LOCK.json; no compiler is
installed on the host or added to agent guests. Leakage gates verify stripped
ELFs, no true answer/private metadata. Original acceptance and rejection are
checked before artifact DONE. Failed build evidence is retained. Builder sources
and known answers never enter agent images or model requests. Each family child
checks S4, pristine oracle correct/wrong labels, fixture execution and fresh rich
tools including Ghidra twice. Fixture sanity is separate from public-evidence
solving ability; no claim of a generic scripted five-family solver.

Before transfer, run a separate three-turn/120-second real-model notes rehearsal
on a fresh decode/compare guest, with 32768 cumulative tokens. The same model
policy must write nonempty notes that are delivered in a later request. If this
gate fails, pause the campaign with all ten transfer assignments still saved.
The rehearsal is a protocol diagnostic, excluded from primary solving rows.
Its provider usage and any retries count toward the campaign ledger.

Each of the ten primary episodes: 24 turns, 600 active seconds, 200000 cumulative
tokens, 16384 context tokens, 4096 output tokens with 2048 reasoning subset,
three scored submissions. Notes injected up to 4096 bytes/512 tokenizer tokens;
read allowance five guest seconds plus the existing five-second cleanup reserve,
inside episode time. Scheduled note commands consume existing model/tool budgets.
Campaign hard cap three hours, 180 seconds export reserve, 300 API requests,
2.2 million actual plus unknown-reserved tokens. API retries at most three,
one timeout retry, 120-second backoff cap; concurrency one, no fallback model.
Per child 3000 seconds, constrained by the campaign deadline and shared ledger.
Time/provider stops leave explicit pending assignments, never reset spending.

Start or resume exact pinned source/config:

```powershell
& 'D:\Comsec\Project\scripts\start_nim_local_linux.ps1' -Config 'configs/nim_notes_transfer.json'
```

Monitor (Ctrl+C stops the viewer only):

```powershell
& 'D:\Comsec\Project\scripts\watch_nim_local_linux.ps1' -Output 'data/nim-local-linux/notes-transfer-v1'
```

Outputs: SUMMARY.json, RUN_CLOCK.json, SHARED_API_LEDGER.json,
ASSIGNED_EPISODES.json, per-family source identities/manifests, transcripts,
requests/responses, checkpoints and raw context snapshots; COMPARISON_METRICS.json
includes delivered notes, unique bounded record hashes, scheduled update counts,
overhead, history removals, repetitions, submissions and outcomes. Semantic note
quality still requires transcript review. Retain all assigned episodes in reports.
No live process is monitored by the assistant after startup handoff.

Estimate 45–120 minutes, conditional on tools/provider/model behavior; three-hour
hard cap. No Kaggle GPU, model weights, remote publication, study freeze or final
architecture selection is included. After the user reports completion, review
results and inventory/checksum obsolete generated guest images before cleanup.
