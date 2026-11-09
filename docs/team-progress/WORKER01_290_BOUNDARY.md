# Worker-01 stopping boundary for pending equal-tail allocation

Current activated ownership remains **450** under `team-50-15-35-v1`. The pending plan `equal-tail-290-135-245-v2` remains **prepared, not activated**. Finish at a safe 290-completed boundary; a raw count does not adjudicate primary-analysis eligibility or foreign evidence.

The latest local window `20261109-115915` is still live in the 2026-11-09T18:27:27Z snapshot: 285 completed,164 pending,one claimed. No successful shutdown or stopped export is claimed. Its running source has not been patched. Main's new shutdown recovery is specific to worker03 and does not apply here.

## Current running window

Run this in a separate PowerShell console **only for the current window**:

```powershell
Set-Location 'D:\Comsec\Project'
.\scripts\watch_worker01_290_boundary.ps1 -RunDirectory 'D:\Comsec\Project\data\tier1-campaign\emh30x1-v1\runs\20261109-115915'
```

This user-run watcher checks the owned completion count and writes the existing graceful `ASSIGNED_STOP_REQUESTED` marker at289 or above. It never kills a solver. If the window naturally ends first, it exits. It can stop at289 if there is no in-flight episode, or overshoot if dispatch advances before the marker is observed. Preserve actual totals; the watcher is not an exact atomic dispatch cap. Keep the runner open through final summary and cleanup. No watcher has been started by Codex.

## Additional old-allocation window, if still below290

After the current window ends, inspect its `SUMMARY.json`, `WORKER_SUMMARY.json` and `FINAL_CLEANUP.json`. Any uncertain interruption requires review. With verified clean shutdown:

```powershell
Set-Location 'D:\Comsec\Project'
.\scripts\resume_worker01_to_290.ps1 -Hours 12
```

Type exactly `AUTHORIZE WORKER01 TO 290 12.00H`.

The new standalone Python entry is used by both supervisor and child. At child startup it computes the remaining completions to290 and passes that number to the existing runner's `max_episodes` limit, which is checked before each new assignment. Deferred failures do not increment this counter. Saved work resumes first and consumes its original budgets. Ordinary time/host/infrastructure cutoffs can stop sooner. If already at or above290, no new window is launched. No target control is retroactively installed in the currently running process.

The PowerShell wrapper requires a safe final summary and verified cleanup. It preserves an acknowledged stop marker created by this watcher in the ended run folder before allowing the next launch; it refuses unrelated stop markers. Existing ledger/recovery/guest/resource/source and historical-gate checks remain enforced. Qualification reuse is an explicitly authorized original-PC historical-evidence waiver, not a new qualification pass. No worker03 recovery flags or waivers are used.

New windows record `COMPLETION_BOUNDARY.json` with the target,starting count,remaining allowance,assignment and wrapper hash. Scientific turn/token/time/submission limits and episode identities are unchanged. Syntax was inspected statically; no tests,qualifications,VMs,API probes or study windows were run by this change.

## Waiting and activation

At the final safe boundary collect a fresh **stopped** export from this PC, preserving all unfinished states and completed-result accounting/hashes. Current live reports cannot substitute for it. Wait for fresh stopped exports from worker02 at135 and worker03 at245, reconcile the four foreign holds, and select only proven never-started worker01 IDs.

The proposed transfer is76 to worker02 and8 to worker03; proposed final ownership366/211/323 and additional work76/76/78 apply only after coordinated activation. Do not dispatch guessed incoming IDs, change the current450assignment, or silently use this old-allocation wrapper after adopting a different assignment. Its fixed assignment binding intentionally refuses that.

If actual safe totals differ, retain every result and follow the pending plan's recalculation/protected-work rules. Final eligibility and earliest-valid-attempt duplicate selection remain unadjudicated.
