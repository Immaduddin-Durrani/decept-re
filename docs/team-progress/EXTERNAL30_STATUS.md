# External 30-program study — 14 December 2026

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
