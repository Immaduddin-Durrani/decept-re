# External 30-program study — Immad, 31 December 2026

2026-12-31 | External30 V2 immad M1 completed 65/174 (38 solved, 27 unsolved), 108 pending, one stale running record. Across 348 assignments, 282 pending and H03-MMX-C03 unresolved. Peer results and calibration excluded.

| Model | Assigned | Completed | Solved | Unsolved | Pending | Unresolved | Remaining |
|---|---:|---:|---:|---:|---:|---:|---:|
| MiniMax | 120 | 18 | 12 | 6 | 101 | 1 | 102 |
| Super | 108 | 27 | 17 | 10 | 81 | 0 | 81 |
| Laguna | 120 | 20 | 9 | 11 | 100 | 0 | 100 |
| Total | 348 | 65 | 38 | 27 | 282 | 1 | 283 |

[All episode IDs](external30/20261231-immad/EPISODES.csv) · [Completed results](external30/20261231-immad/OUTCOMES.json) · [Shared progress](external30/20261231-immad/PROGRESS.json) · [Request file hashes](external30/20261231-immad/REQUESTS.csv)

The last local status for H03-MMX-C03 records a model request on 14 December at 13:05 UTC. Its final request has no response, stream or error file. The ledger still says running. Review the continuation state before any reassignment. H03-SUP-C06 and H03-MMX-C05 resumed and each counts once. No paused or interrupted ledger states were recorded.

All 65 result, receipt and final manifest hashes matched. Across ledger-linked segments, 985 requests had 978 response files and six errors, two with stream files. File presence does not establish complete responses. Original payloads and transcripts stay private. The report uses the local ledger and results directly because the existing progress export carries a different ledger hash. No peer host was inspected.

## Earlier snapshots

# External 30-program study — 14 December 2026

Snapshot at **13:49:57 PKT**. Immad M1 has **58/174 completed: 36 solved and 22 unsolved**. H03-MMX-C02 is recorded as running. Another 115 M1 episodes and 174 later-milestone episodes are pending. Across all 348 episodes assigned to immad, that is 58 completed, 1 running and 289 pending.

[All episode IDs and statuses](external30/20261214-134957-immad/EPISODES.csv) · [Verified outcomes and breakdowns](external30/20261214-134957-immad/OUTCOMES.json) · [Shared worker progress](external30/20261214-134957-immad/PROGRESS.json)

All 58 completed result, receipt and evidence-manifest hashes were verified. The snapshot includes per-episode recovery and admission flags. The two peer workers' current outcomes are unavailable in this snapshot. The 30 earlier calibration baselines sit outside the 348-episode worker allocation. Original run evidence remains on the originating host.

## Earlier checkpoint recovery

Local immad evidence: **3 completed, 0 solved, 3 unsolved; 344 pending; 1 reviewed continuation prepared.** No episode is claimed as running by this update. No new guest or model request was launched during this repair.

| Episode | Recorded disposition | Completed turns |
| --- | --- | --- |
| H03-SUP-C03 | Unsolved, turn limit | 24 |
| H03-SUP-C04 | Unsolved, turn limit | 24 |
| H03-SUP-C05 | Unsolved, turn limit | 24 |
| H03-SUP-C06 | Infrastructure failure retained; reviewed continuation ready | 15 |

The fourth result remains outcome-unavailable. Its next request is for turn 16, with nine turns remaining. Carry-in: 284,659 reported input/output tokens, 40,960 unknown-use reservation, 16 prior requests, one prior attempt for the interrupted turn, and 854.656 active episode seconds. The incomplete response is not executable. The original three completion receipts/results were verified before the source-binding migration; none was reopened or recounted.

The retained analysis VM snapshot predates the study turns. Recovery follows the existing external-baseline reviewed checkpoint method: fresh isolated guests, saved conversation/counters, and captured workspace files restored by verified bytes. `solve.py` comes from its complete heredoc; `ghidra-decompiled.c` comes from its complete 317-line output. No model analysis command is replayed. **This is not exact RAM/process restoration and requires amended-analysis review.** Those flags remain attached to the logical episode and its eventual receipt/export; completion alone will not establish primary-analysis eligibility.

The failed request received HTTP 200, began reasoning and retained a partial stream, then reported a local `PermissionError`. The original runtime converted that exception into generic provider/tool unavailability. The status snapshot writer is the most likely source: the same session had an explicit `LIVE_STATUS.json.part` replacement denial, and the streaming event callback used that replacement path. The terminal error omitted its filename/traceback, so this audit cannot prove the exact denied filename. The patch uses unique temporary files, bounded replacement retries, and append-first event logging; snapshot access denial no longer escapes into a provider response. Required evidence/ledger write failures still stop execution. Future infrastructure-NA returns attempt a full-state park, subject to the existing no-pending-RPC checks.

Thirty-one offline tests passed. Additional offline checks verified the exact runtime episode identity, configuration, checkpoint identity, workspace extraction, source migration, and runtime bridge construction. Live VM restoration and provider execution remain user-run work, not checks claimed by this update.

The dated [publication manifest](external30/20261214-immad-recovery/PUBLICATION.json), [all 348 local episode states](external30/20261214-immad-recovery/EPISODES.csv), [outcome records](external30/20261214-immad-recovery/OUTCOMES.json), and [shared progress export](external30/20261214-immad-recovery/PROGRESS.json) identify this snapshot. Four episode directories contain readable turn records plus all 88 fitted request payloads and their captured responses/errors/streams. These are user-authorized, credential-checked publication copies. Private originals, VM snapshots, failed records and source-ledger backups remain retained unchanged. Request 16 of C06 has an incomplete stream and no final response/usage, not a recovered complete answer.

Hamza and rtx5080 live records were not accessed; their current outcomes and progress are unavailable in this local update. Their assignment and existing snapshots are unchanged. M1/global milestone gates remain in force. See [launcher instructions](../external-study-milestones870-20261211/LAUNCHER.md) and the [monitoring standard](../external-study-milestones870-20261211/MONITORING_STANDARD.md).
