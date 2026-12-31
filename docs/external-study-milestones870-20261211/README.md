# Milestone queues for the remaining 870 episodes

[31 December handoff](../team-progress/EXTERNAL30_STATUS.md) records the sole planned RTX 5080 host and expanded target. These queues preserve historical ownership. Check the consolidated holds before any future dispatch.

This is the current dispatch allocation. The 30 Nemotron Super C01 baselines are marked completed at the user's direction and excluded from future queues. The full design remains 30 programs x 3 models x 10 conditions = 900 episodes. The selected programs, model IDs, conditions and qualified binary hashes are unchanged.

| Cumulative programs per model | Full design observations | Completed baselines in that subset | New episodes required | immad | hamza | rtx5080 |
|---:|---:|---:|---:|---:|---:|---:|
| 15 | 450 | 15 | 435 | 174 | 135 | 126 |
| 20 | 600 | 20 | 580 | 232 | 174 | 174 |
| 24 | 720 | 24 | 696 | 281 | 212 | 203 |
| 30 | 900 | 30 | 870 | 348 | 261 | 261 |

These are cumulative counts, not four independent batches. The additional stage workloads are 435, 145, 116 and 174 episodes. A completed baseline for a program outside the active subset does not satisfy the active milestone. Every milestone contains the same selected program subset for all three models, with all ten conditions accounted for per program/model.

## Dispatch order and global barriers

1. Start with `M1/queue_<host>.csv` only. Finish all conditions for the first 15 programs across Super, MiniMax and Laguna.
2. Open M2 only when M1 is complete across **all three workers**. M2 adds five programs, reaching 20 per model.
3. Open M3 after global M2 completion; add four programs, reaching 24 per model.
4. Open M4 after global M3 completion; add six programs, reaching 30 per model.

A worker finishing its current-stage queue waits. It must not start its next stage merely because its own queue is empty. If collection stops early, the last globally complete milestone supplies the balanced complete-program subset; retain and report any partial later-stage observations separately.

`queue_immad.csv`, `queue_hamza.csv` and `queue_rtx5080.csv` concatenate the four stage queues in order. `queue_all.csv` contains the 870 remaining episodes. `schedule_full_design.csv` includes all 900 design rows, and `completed_nemotron_baselines.csv` identifies the 30 completed rows. `queue_index` gives the current per-worker dispatch order; older host episode numbers are historical. `previous_assignment_host` records previous allocation ownership, not the machine that executed a historical baseline.

The original asset ZIP schedules predate this redistribution. **Use the queues in this directory for dispatch, not the schedules inside the ZIP.** The qualified ELF files and their path/hash bindings remain valid and need no rebuild or additional qualification. `ASSIGNMENT.json` binds all queue files; exact bytes are preserved across operating systems.

## Balance

The final remaining split is exactly 40% / 30% / 30% (348 / 261 / 261). Difficulty totals per worker are exactly 116/116/116, 87/87/87 and 87/87/87. Each host receives its exact final share of each model: Super 108/81/81, MiniMax 120/90/90, Laguna 120/90/90. Super has 270 remaining episodes; the other two models have 300 each.

All remaining conditions for one program/model stay on one worker: nine for Super and ten for each other model. Bounded deterministic optimization improves cumulative workload, tier and model balance at the intermediate milestones while preserving exact final tier/model cell counts. Small intermediate-stage differences remain because whole blocks cannot be divided. No global optimality is claimed. See [the full milestone balance tables](balance_tables.md).

## Read-only milestone check

After the supervisor exports a JSON list of unique terminal episode IDs from the actual completion ledger:

```powershell
.\.venv\Scripts\python.exe -B scripts/external_milestone_status.py --completed-ids data\external-completed-ids.json
```

This verifies queue hashes, counts the declared completed baselines, reports the first incomplete global stage and lists only its dispatchable IDs. It does not start work or verify scientific outcome evidence. Without `--completed-ids`, it reports the initial M1 plan. A terminal ID must come from the reviewed completion ledger; infrastructure failures requiring continuation are not completed scored observations.

Allocation and gate validation starts no VM, model request or episode. The [variant-aware launcher instructions](LAUNCHER.md) provide preparation, user-run launch, monitoring, safe pause/resume and peer-progress gates. These queues do not authorize substitution of GLM, changes to prompts/budgets, or the use of the old baseline pilot launcher for condition runs.

Historical outcome provenance and evidence retention are documented separately in [PROVENANCE.md](PROVENANCE.md). Original schedules, outcome records, failed qualification attempts and raw scientific evidence remain unchanged.
