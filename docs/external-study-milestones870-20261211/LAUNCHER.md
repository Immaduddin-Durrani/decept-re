# Variant-aware episode launcher

The launcher selects exactly one worker and one milestone from the hash-bound queues in this directory. It never dispatches another worker's IDs, reruns a completed ID, runs the 30 completed Super C01 rows, or automatically crosses a global milestone boundary. Qualified agent/oracle binaries are verified before preparation and before each episode.

## Settings and identities

The shared runtime retains 24 turns, 1,100,000 episode tokens, 10,800 episode seconds, three submissions, 48 format repairs, 16,384 maximum output tokens and 40,960 context tokens. Sampling remains the parent study's temperature 1.0 / top-p 0.95. The original per-program seeds are in `configs/external_study/seeds.json`; conditions/models share each program's seed. Model identity and reported serving versions are retained and checked. Seeds do not guarantee identical hosted responses.

Super retains its existing high-reasoning profile. The new MiniMax and Laguna profiles use provider-default reasoning and prompt-JSON transport, matching the screened transport rather than inheriting Super's request fields. Their official tokenizer data and chat templates are pinned by repository revision and per-file SHA-256 in `configs/external_study/tokenizers.json`. Preparation downloads data/templates only; it executes no upstream model Python code. Requests and per-episode source/profile/configuration hashes record these choices. No fallback model is enabled.

Canonical C01-C10 labels remain in queues/results. The pinned result schema encodes non-baseline cue conditions as `A-<cue>-<level>` with paired design hashes; this is an internal adapter encoding, not an extra experimental condition or a change to binary contents. Program IDs shown to the model are opaque and do not expose the assigned condition or tier.

## Prepare, check, launch and monitor

Use an updated checkout and the previously installed portable Tier 1 runtime/VM assets and Python environment. NVIDIA credentials stay in the host's local environment/.env. Each worker uses its own existing host installation; missing dependencies fail preparation rather than falling back to another runtime.

```powershell
cd D:\Comsec\Project
git pull --ff-only
.\scripts\fetch_external_study_assets.ps1
.\scripts\run_external_episodes.ps1 -Worker immad -Prepare
.\scripts\run_external_episodes.ps1 -Worker immad -Check
```

Prepare/check starts no VM or model request. It verifies all assets and queues, renders each model's tokenizer template, validates every assigned episode configuration and records an immutable preparation binding. A changed binding cannot silently resume a started ledger. Original baseline/qualification records are never modified.

Launch M1 yourself:

```powershell
.\scripts\run_external_episodes.ps1 -Worker immad -Milestone M1 -Hours 12
```

Monitor in a separate window:

```powershell
.\scripts\monitor_external_episodes.ps1 -Worker immad
```

Replace `immad` with `hamza` or `rtx5080` on those PCs. The initial M1 targets are 174, 135 and 126 respectively; full remaining-work totals are 348, 261 and 261.

The user-run launch performs live TCG isolation, pristine positive/negative diagnostic scoring, VM switching and full-state park/restore checks, then simple/history SSE serving and tokenizer-accounting checks on every configured credential for all three models. These checks are not counted as study episodes. Tokenizer drift, unapproved provider names, missing usage or incomplete streams stop admission; no silent profile adjustment or model replacement occurs. Live preflight is intentionally not claimed to have passed by offline tests.

Workers do not need private accepted-input tables for the new programs. The live generic VM diagnostic uses its existing host-private controls. Full corpus qualification supplies positive-input evidence for the exact external pristine bytes; each episode additionally verifies role target hashes/isolation and the external pristine wrong-input verdict. Original accepted-input strings are not copied into the worker corpus. Trusted-host trap classification is reconstructed from qualified cue data, never exposed separately to the model.

## Safe pause and continuation

```powershell
.\scripts\run_external_episodes.ps1 -Worker immad -Stop
```

The launcher waits for the in-flight turn to finish, then parks both guest states at the next checkpoint. The launch window also requests a checkpoint pause when its limit is reached. Keep the launch window open while it saves. Relaunch the same run command to continue automatically; a completed episode is skipped.

One queue ID and stable runtime episode ID identify the whole episode. A continuation creates a new evidence segment, preserves earlier segments, restores the saved VMs and conversation, and carries cumulative turns, tokens, submissions, wall time and unknown-usage reservations. Resume is not a fresh trial and is counted once in solved/unsolved totals. The resume flag and segment lineage remain available for review. Actual park/restore correctness is checked by the live gate, not inferred from the resume flag.

A hard kill, missing snapshot, changed source/profile/binary/configuration or unsettled request stops for review. The launcher does not reset counters, replay uncertain requests or silently recreate a fresh workspace and call it a state-equivalent continuation. Do not delete locks, snapshots or ledgers to bypass a refusal.

## Progress and evidence

All run material is private under `data/external-episodes/qualified-v1/<worker>/`:

- `LEDGER.json`: one persistent state/outcome per assigned logical episode. Pending, running, paused, completed, interrupted/infrastructure and review states are distinct.
- `RESULTS.csv`: per-episode solved/unsolved status, cumulative turns/tokens, termination, segment count, resume flag and result hash. Completion requires a valid scored result; solved additionally requires a correct oracle submission.
- `runs/<launch>/episodes/<runtime-id>/`: exact fitted request payloads, full available responses and streams, transport/errors, contexts, checkpoints, accounting and result records for each segment.
- `turn-logs/<queue-id>.md`: readable combined prompts/replies/reasoning and tool feedback, with references to each request's exact full prompt. Raw evidence remains authoritative.
- `receipts/`: final result, binary, configuration, transcript and evidence-manifest hashes plus capture coverage and continuation lineage.
- `LIVE_STATUS.json` and per-launch `PROGRESS.jsonl`: actual current episode/model/condition/turn, stage counts and ten-second heartbeats. A heartbeat is not completed work. Stale heartbeat does not establish process liveness.

API transport failures and incomplete evidence are never counted as ordinary unsolved outcomes. Original partial responses, errors and all earlier segments remain retained. Credential values are redacted from captures. No raw evidence or credentials are pushed to GitHub by this launcher.

## Global milestone gates and peer progress

After the local stage ends, export the latest sanitized progress:

```powershell
.\scripts\run_external_episodes.ps1 -Worker immad -ExportProgress
```

This writes `data/external-episodes/qualified-v1/immad/PROGRESS_EXPORT.json`. Share only this sanitized snapshot with the coordinator/other workers using your chosen manual transfer; it contains IDs, states, counts and evidence hashes, not prompts, answers, commands or credentials. Exports are not signed remote attestations: the explicit manual transfer establishes trust; the launcher validates assignment ownership, complete ID coverage, snapshot digest, binary hashes and shared protocol identity.

For M2, copy Hamza's and the 5080 worker's current exports to distinct local files, then invoke:

```powershell
.\scripts\run_external_episodes.ps1 -Worker immad -Milestone M2 -Hours 12 -PeerProgress @('D:\Comsec\Project\data\peer-progress\hamza.json','D:\Comsec\Project\data\peer-progress\rtx5080.json')
```

M2 refuses to start unless every M1 ID across all workers is accounted for. Apply the same rule to M3 and M4 with current peer snapshots. Finishing this worker's queue alone never opens a later stage. A stage already completed locally exits without VM/provider calls. Infrastructure/review states cannot satisfy the gate.

The completed baseline provenance remains as documented in `PROVENANCE.md`; declaring them completed for dispatch does not manufacture historical result-to-design evidence or change prior outcome records.

## Validation scope

The 72-check offline suite covers ownership, gates/peer snapshots, scored-outcome checks, one-count continuation accounting, prompt/response retention, immutable run binding and monitoring state separation. All 900 model/program/condition configurations and all three stream-client constructors were also checked offline against the installed pinned runtime. These checks call neither `complete()` nor any VM factory. Live model/VM qualification remains a mandatory step of the user's first launch on each PC and subsequent windows.

Exposure tracking uses the exact qualified carrier extracted from the assigned binary (empty for C01), including the paired neutral carriers. All 300 carrier extractions were verified against their binary bytes. Receipt flags describe fitted-wire delivery/exposure evidence, not proof that a model noticed or believed a cue.

User-requested direct admission (13 December 2026): add `-SkipPreflight` to omit additional generic VM/snapshot/tokenizer/provider probe batches. This records ADMISSION_POLICY.json with passed=false/skipped_by_user, and does not fabricate probe receipts. Per-episode binary/isolation/oracle checks and reported model identity validation remain enabled. The first actual episode observation establishes each model serving reference when none exists. The already stopped preflight, unknown usage reservation and original in-flight pacing record are retained separately; recovery uses a distinct pacing file and carries the unknown reservation into launch accounting. No study episode was running when the user requested force stop. Pre-start source updates preserve an exact ledger backup; any started/paused/completed cell still requires strict existing source/configuration bindings. Repeat the same command, including -SkipPreflight, to resume. Episodes still need to boot their own TCG guests.

Detailed reader-only monitor: the monitor now reads the existing per-launch event log in addition to the heartbeat snapshot. It shows episode queue position/ID, program/difficulty, model/condition, completed turns and checkpoint-derived request turn, request number/key, observed headers/first-byte/reasoning/content events, last reply usage, tool/VM events, oracle labels and checkpoint totals. Launch, current segment (including guest setup), request and last-activity elapsed times are separate; saved prior runtime is displayed for continuations. Reasoning labels mean reasoning text was observed in the provider stream, not knowledge of hidden computation. Events are displayed in Pakistan time. No interim token-generation rate is invented. This reader is excluded from execution source binding, so it may be updated and restarted while an episode continues; the existing launch console remains coarse until the launcher itself is restarted. Use `monitor_external_episodes.ps1 -Worker immad -Every 2` in a separate window. This change was tested only with synthetic monitor records, not by monitoring the live episode.

Console-style display update: `monitor_external_episodes.ps1` now defaults to `-View events`, a baseline-style append-only feed. It prints each new event once with Pakistan time, launch elapsed, episode ID/index, slot/program/difficulty/model/condition, checkpoint-derived turn, request/key, request elapsed and timing/usage fields. Startup shows a bounded recent-event tail; heartbeat/wait lines are throttled. It requires no ANSI screen clearing, so Windows PowerShell 5.1 does not accumulate repeated full dashboards. Use `-View dashboard` for the earlier full-screen snapshot or `-Once` for a single snapshot. Only the monitor/wrapper/tests/docs changed; active episodes and resume bindings remain untouched.

User-approved monitoring contract is now recorded in MONITORING_STANDARD.md and project AGENTS.md. The scrolling view reads only immutable queues and append-only events, avoiding Windows reader locks on producer-replaced JSON. Dashboard/one-shot snapshot mode refuses to open mutable snapshots unless the latest run has a recorded RUN_ENDED event. Keep the episode window running; close all older monitor windows, pull the update, and reopen only the events view. Existing heartbeat-thread failures are not retroactively repaired, and a heartbeat exception alone does not establish episode failure or lost progress.


## Reviewed immad recovery — 14 December 2026

The local H03-SUP-C06 recovery has been prepared offline. Run the same command to continue at turn 16 with cumulative budgets and captured workspace files; the original three completions are skipped. It follows the original external-baseline checkpoint method, not exact RAM restoration. The limitation remains recorded for analysis. All other worker ownership, episode settings and milestone gates are unchanged. Do not apply this episode-specific recovery to another worker or failure.

```powershell
.\scripts\run_external_episodes.ps1 -Worker immad -Milestone M1 -Hours 24 -SkipPreflight
```

Separate PowerShell window, using the required scrolling display:

```powershell
.\scripts\monitor_external_episodes.ps1 -Worker immad -View events -Every 2
```

The user should close older monitor windows before starting the current events view. SUP/MMX/LAG abbreviations remain unchanged. The launcher was not started by the repair. An offline preparation command for this exact reviewed failure is `run_external_episodes.ps1 -Worker immad -RecoverEpisode H03-SUP-C06`; it is already done locally and is not needed before the run command. Full-state normal pauses still resume automatically. Other infrastructure failures require their own review; this is not blanket permission to replay or cold-start an episode.

See [the dated status and evidence coverage](../team-progress/EXTERNAL30_STATUS.md). No routine git pull is needed on this already-updated checkout. Do not change an active worker checkout or assume the immad-specific source-migration receipt authorizes another worker's saved state.
