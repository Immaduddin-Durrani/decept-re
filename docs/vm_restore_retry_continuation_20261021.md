# Practical VM restore recovery and continuation — 21 October 2026

Prepared only. The user runs preparation and calibration; the assistant launches
no VM, provider request or long historical verification. No deliberate failure
is injected into a live VM, and no additional live preflight is introduced.

## Observed failure and practical fix

Owner b7e501f90fd141838fbbb00fffb8c7e0 stopped while restoring the analysis VM
for GLM cal-budget-007, before any model request. QMP connected but received no
greeting within120s; loadvm and cont had not been sent. Other restore startups
in that owner completed in1.8–11.3s. Empty QEMU stderr does not establish the
underlying trigger. This is unrelated to the720s model request cap.

New versioned sequential_vm_restore_retry.py closes QMP sockets/files on failed
construction. It permits at most one restart for a timeout/connection error in
connect or greeting, strictly before snapshot-load transmission. Require the
failed owned QEMU process to have exited and been joined, no live foreign QEMU,
no pending RPC, and the same saved snapshot still present. Use the original
absolute guest deadline and one shared startup window of at most600s; each
control handshake stays bounded by120s and remaining time. Wait3s before retry.

Mark the snapshot-load boundary before sending loadvm, so an uncertain load,
resume or later tool failure never permits this retry. Restore the exact saved
RAM/device/serial state, continue it, verify query-status reports running, and
restore saved RPC sequencing. Never cold-boot a saved episode as a fallback.
Keep existing one-VM ownership, cold APIC handling and cleanup guards unchanged.

Events show attempt, greeting wait/readiness, load, completion, retry/refusal,
PID, QMP port, snapshot path/size, host memory, cleanup proof and remaining time.
Per-restore receipts retain each attempt. Quick tests simulate failures offline;
real runs use the retry only if a real eligible failure occurs. No permanent
hang can be guaranteed away; a second failure still stops and preserves evidence.

## Progress retained

Keep all33 selected records unchanged:28solves,4validunsolved,1originalNA.
Both newly completed Step5 episodes, cal-budget-010 and cal-budget-003, stay
completed. Keep four historical timeout NA archives, transcripts/API evidence,
failed GLM startup files and the old snapshots/logs in their original owner.
Failed startup references are recorded explicitly; no4GiB snapshot copies or
restoration of this failed setup are necessary to recover model work.

The GLM case had no model call/checkpoint/result. It remains untouched from the
model’s perspective and starts first, then26 other remaining slots:27total.
No successful episode or command is replayed. Keep720s for all three models,
Step5 streaming, other models’ existing transports,48turns/1.1Mtokens/3h per
new case,8192generation/20480context,600s tools and existing retry/backoff/pacing.
Tier1/Cues stay paused. No automatic skip-and-count-as-unsolved policy is added.

## Runtime and budget

Carry481requests/3460727reported/409600unknown-reserved tokens, with365666
reasoning as a subset. Preserve14430request/67Mtoken ceilings. No token/request
refund, diagnostic result import or release of unknown reservations.

Credit412.282s to campaign time: terminal47881.702 minus the last successful
EPISODE_COMPLETED boundary47469.420. This is the subsequent failed transition,
startup and cleanup/export window; it does not refund model work from either
successful episode. All earlier credits stay counted once. New campaign cap
439121.579s; actual47881.702s plus60s preparation reserve leaves391179.877s
(108h39m39.877s). Real elapsed time is retained; credits are explicit allowances.

The failed GLM model episode never started, so its individual allowance was
never consumed: preserve the full10800s,48turns and1100000tokens. No additional
individual credit is needed or added. This avoids granting more than a full
case budget merely because its VM startup failed.

## User command

```powershell
& 'D:\Comsec\Project\scripts\resume_and_monitor_budget_calibration_restore.ps1'
```

The command first runs the remaining offline preservation/regression checks and
historical hashes, showing stage progress every15s. It seals reviewed-restore-
retry-v17 and launches calibration only if preparation passes. No deliberate
live failures or extra live preflight. Normal per-case VM/isolation/binary/oracle
checks remain. Initial runtime hash checks may still take minutes before its
first heartbeat. Reinvocation monitors the successor without replay or new credit.
Ctrl+C closes the viewer only. Preparation-only command:

```powershell
& 'D:\Comsec\Project\scripts\prepare_and_monitor_budget_calibration_restore.ps1'
```

Preparation logs/progress/receipt use RESTORE_RETRY_PREPARATION* under
data/tier0-budget-calibration. Full tests write data/local-unit-checks/
RESTORE_RETRY_TESTS.xml. Long checks and the workload remain user-run.
