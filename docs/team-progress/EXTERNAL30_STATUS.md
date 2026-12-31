# Decept-RE V2 consolidated progress, 31 December 2026

All three PC reports are present. The 870 worker assignments reconcile to 137 completions, 64 solved and 73 unsolved. The [historical baseline policy](../external-study-milestones870-20261211/PROVENANCE.md) credits 30 additional Super C01 completions for scheduling. Their linked outcomes and request inventories were unavailable. They remain outside the solved and unsolved counts.

| Model | Worker assignments | Historical | Completed | Solved | Unsolved | Outcome unavailable | Remaining of 300 | Remaining of 600 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| MiniMax | 300 | 0 | 47 | 30 | 17 | 0 | 253 | 553 |
| Nemotron Super | 270 | 30 | 75 | 25 | 20 | 30 | 225 | 525 |
| Laguna | 300 | 0 | 45 | 9 | 36 | 0 | 255 | 555 |
| Total | 870 | 30 | 167 | 64 | 73 | 30 | 733 | 1,633 |

[All 900 IDs, programs, conditions and outcomes](external30/20261231-consolidated/EPISODES.csv) | [733 outstanding IDs](external30/20261231-consolidated/REMAINING.csv) | [Exceptions](external30/20261231-consolidated/EXCEPTIONS.json) | [Counts and source hashes](external30/20261231-consolidated/PROGRESS.json) | [Request inventory](external30/20261231-consolidated/REQUESTS.csv)

The expanded target is 60 programs x 3 models x 10 conditions. The additional 30 programs have no published assignment or qualified IDs here, leaving 900 unassigned episodes. The 64 GB RTX 5080 PC is the sole planned execution host with a target of ten concurrent workers around the clock. Capacity is untested. No launches, reassignment, gate changes or ledger edits were made. The remaining list includes holds and is not a launch queue.

## Worker reconciliation and holds

[Immad](external30/20261231-immad/PROGRESS.json) completed 65/348, [Hamza](external30/20261231-hamza/PROGRESS.json) 38/261 and [RTX 5080](external30/20261231-rtx5080/PROGRESS.json) 34/261. Assignment and corpus hashes agree. Protocol hashes differ by worker. Review protocol, preflight waivers and recovery evidence before pooling for analysis. Earlier snapshots overlap these IDs and contribute no additional completions.

- Pending across workers is 730. No current failed, interrupted, deferred, claimed or infrastructure-NA states were reported.
- Paused H04-MMX-C08 remains on Hamza after turn 17. Preserve its snapshots and consumed budgets.
- Two stale running records require review. Immad H03-MMX-C03 and RTX E05-LAG-C04 each lack a final response or error. The last RTX heartbeat was 14 December at 01:07 UTC on turn 13. Request 14 has no final disposition. Keep all three unresolved IDs out of fresh dispatch.
- Resumed completions comprise H03-SUP-C06 (amended analysis, no exact VM resume), H03-MMX-C05, M05-LAG-C09 (force stop) and E04-MMX-C05 (prior HTTP 429 infrastructure failure). Recovered startup failures were E02-LAG-C08 and E02-LAG-C03. Each ID counts once.

## Evidence coverage

| Model | Requests | Responses | Requests with token counts | Requests with duration | Completed input tokens | Completed output tokens | Completed episode seconds |
|---|---:|---:|---:|---:|---:|---:|---:|
| MiniMax | 778 | 771 | 488 | 488 | 12,144,843 | 1,244,069 | 53,197.264 |
| Nemotron Super | 680 | 676 | 385 | 298 | 10,539,755 | 2,625,244 | 35,341.343 |
| Laguna | 932 | 930 | 613 | 613 | 11,572,752 | 481,375 | 17,744.966 |

Completed usage and summed episode time cover the 137 worker results. Request coverage includes unfinished work and retries. All 2,390 requests have hashes, 2,377 have response files, 2,381 have streams and 11 have error files. Presence alone cannot prove completeness. Blank metrics are unknown. Request indices retain worker numbering, including Immad's export-wide index. Transport, adapter and request durations are distinct.

Immad supplied hashes without request usage or duration. Matching by ID and exact request hash to the December 14 recovery export confirmed 88 prompts and supplied 87 usage records. Other Immad prompts are marked request_file_only. Peer originals were not inspected. The December 14 recovery directory already contains conversation derivatives. This update leaves them untouched and publishes only metadata and hashes.

On 31 December at 11:34 UTC the RTX audit matched 34 results, receipts, readable logs and final manifests, 6,201 manifest entries across segments and the retained ZIP digest. All 34 receipts flag skipped admission preflight. RTX recorded 649 episode requests, 645 responses, two partial streams with errors and one other error. Twelve qualification requests are excluded. [RTX episodes](external30/20261231-rtx5080/EPISODES.csv) | [Results](external30/20261231-rtx5080/OUTCOMES.json) | [Segments](external30/20261231-rtx5080/SEGMENTS.csv) | [Requests](external30/20261231-rtx5080/REQUESTS.csv)

Original captures, transcripts, oracle records, checkpoints, continuation state and qualification evidence remain on their originating PCs under the [retention policy](../research_evidence_retention.md) and [reporting rules](RESEARCH_REPORTING_RULES.md). No retention exceptions or restoration tests.

## Source snapshots

# External 30-program study ? Hamza V2 handoff, 31 December 2026

Hamza completed 38 of 135 M1 episodes. One MiniMax episode is paused and 96 M1 episodes are pending. Another 126 pending episodes belong to M2?M4. The RTX 5080 PC is designated for all remaining and additional work. This snapshot retains the original allocation for reconciliation. Coordinate dispatch before claiming IDs and observe global milestone gates.

| Model | Assigned | Completed | Solved | Unsolved | Pending | Paused | Remaining |
|---|---:|---:|---:|---:|---:|---:|---:|
| MiniMax | 90 | 19 | 8 | 11 | 70 | 1 | 71 |
| Nemotron Super | 81 | 9 | 8 | 1 | 72 | 0 | 72 |
| Laguna | 90 | 10 | 0 | 10 | 80 | 0 | 80 |
| Total | 261 | 38 | 16 | 22 | 222 | 1 | 223 |

[Episode and handoff inventory](external30/20261231-hamza/EPISODES.csv) ? [Completed outcomes](external30/20261231-hamza/OUTCOMES.json) ? [Counts and recovery history](external30/20261231-hamza/PROGRESS.json) ? [Per-request coverage](external30/20261231-hamza/REQUESTS.csv)

**H04-MMX-C08** paused after turn 17. Both saved VM images matched the pause receipt. Keep this ID out of fresh dispatch pending reviewed continuation with its original state and spent budgets. Hamza recorded zero interrupted, outstanding failed or resumed episodes. E02-LAG-C08 and E02-LAG-C03 each had a recovered startup failure before model use. Each counts once. All 22 unsolved results ended at the turn limit. Per-episode reports flag the user-waived generic preflight. The 30 historical Super baselines and peer outcomes are excluded.

On 31 December at 09:20 UTC, all 38 result, receipt, readable log and manifest hashes matched, including the files listed in the manifests. The 756 requests include the paused episode. All had fitted prompts, 754 had responses and completed streams. E02-LAG-C07 request 2 and H02-MMX-C06 request 23 returned HTTP 502. Their error records are retained. Blank response usage and duration fields indicate unavailable measurements. Adapter time includes the client call overhead. Measured usage was 11,580,217 input and 1,352,644 output tokens, with 81,920 additional tokens reserved for unknown usage. Raw captures, transcripts, checkpoints, oracle records and snapshots stay on Hamza under the [retention policy](../research_evidence_retention.md) and [reporting rules](RESEARCH_REPORTING_RULES.md). No retention exceptions.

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
