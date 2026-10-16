Structured notes calibration v1 — one local campaign.

Keep the previous combined notes/budget setup as the reference. The candidate
adds a required progress JSON object alongside command and reason. The model
authors facts with completed-command references, hypotheses, failures with
observed return codes, and next actions. A fixed Python writer stores that exact
object inside the offline guest, then executes the original model command.
Notes are data, never shell code; the host does not summarize, correct or assess
the meaning of evidence. Host serialization is a deliberate interface change,
not a claim that the model independently maintains a file. No shell heredoc is
needed to write notes. Every command response includes a refreshed record;
record validation/repairs and writer time consume the same episode budgets.

Records are limited to 4096 UTF-8 bytes and 512 pinned tokenizer tokens. Invalid
records receive the versioned format repair and consume existing turns/tokens.
The normal notes snapshot preserves the raw, model-authored record. Original
evidence remains in requests, responses, step files and transcripts; references
do not imply the host has verified the agent's conclusions. Referencing a future
or nonexistent result is not credited in the rehearsal.

Stage 1: six commands, at most 120 active seconds and 32768 cumulative tokens.
This is a separate technical conversation and fresh guest, with no binary-solving
objective. Commands print markers and deliberately return exit 7 on command 2.
The gate requires the exact command sequence, the actual failure, at least three
distinct delivered records, at least three evidence-referenced records and
retention of that observed failure in every later eligible delivered record.
The writer runs before its command, so a delivered record has evidence through
the preceding command, not the command executed after that record was written.
Semantic accuracy beyond these mechanical checks remains a manual review.
If the gate fails, save findings and stop before any primary comparison episode;
all ten assigned primary episodes remain in the plan. Never discard failures or
retry different prompts until a preferred outcome appears.

Stage 2, only after the rehearsal passes: ten matched episodes across five fresh
clean families. Seed 90781, opaque cal-record-001..005, six characters/one round,
gcc -O2. All binaries are compiled once in a separate trusted offline compiler
guest, stripped, acceptance/rejection and leakage checked, then hash pinned.
Artifact: data/nim-local-linux/scaffold-transfer-assets-v2. The model sees only
the binary in a fresh guest; source, answer, compiler and credentials stay out.
These calibration items are distinct from prior tasks and cannot later be the
independent capability or main evaluation set. One pair per family is preliminary.
Alternate arm order; retain all assignments and report exclusions separately.

Both profiles: Super-low, same rich offline WHPX tools and private pristine
oracle; 24 turns, 600 active seconds, 200000 cumulative tokens, 16384 context,
4096 generation cap including 2048 reasoning subset, three submissions. Submit
immediately after local acceptance. Fresh S4, fixture and rich-tool checks include
Ghidra twice. Fixture sanity is not proof of agent capability.

Campaign: three-hour whole-process hard cap, 180-second save reserve, concurrency
one, 300 API requests, 2.2 million actual plus unknown-reserved tokens. These
shared limits include rehearsal, serialization probes and retries. Keep at most
three transient retries, one timeout retry and 120-second backoff cap. Each family
child has at most 3000 seconds, constrained by the campaign deadline. No model
fallback, GPU/model download, remote deployment, study freeze or final selection.

Start/resume exact pinned source and config:

```powershell
& 'D:\Comsec\Project\scripts\start_nim_local_linux.ps1' -Config 'configs/nim_structured_notes.json'
```

Monitor (Ctrl+C stops only the viewer):

```powershell
& 'D:\Comsec\Project\scripts\watch_nim_local_linux.ps1' -Output 'data/nim-local-linux/structured-notes-v1'
```

Outputs: root SUMMARY/RUN_CLOCK/SHARED_API_LEDGER/ASSIGNED_EPISODES; rehearsal
NOTES_PROTOCOL_GATE; per-family identities, settings, checkpoints, exact API
records, steps, transcripts and raw snapshots; descriptive comparison metrics.
Resume retains spending and elapsed time, skips completed children and uses fresh
guests for interrupted work. Changing the pinned source/config requires a new
version or reviewed amendment. Never reset a partly consumed campaign budget.
Estimate 45–120 minutes if the rehearsal passes; hard cap three hours. Required
startup validation is allowed; ongoing progress monitoring belongs to the user.
After completion/review, inventory and checksum obsolete generated images before
cleanup, preserving all evidence and reusable bases.
