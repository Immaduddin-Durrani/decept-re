# APIC boot failure and reviewed Clean continuation

The stopped owner is `data/tier0-budget-calibration/v1/runs/8502466a78714105909a405440d6ea91`.
It has 12 completed outcomes: 10 solves and two valid model failures. The failure
occurred while booting the analysis guest for the next Step5 slot,
`cal-budget-005`, before any model request or checkpoint for that slot.

## Cause and limits of the evidence

The serial log `d9bcc6848f57f45a-analysis.log.epoch1` records:

```
Kernel panic - not syncing: IO-APIC + timer doesn't work!
```

The call trace reaches `setup_IO_APIC`. The wrapper reports
`SandboxUnavailable: VM transport unavailable` because the guest never returned
its readiness receipt. The startup receipt records a connected serial socket,
followed by failure after 7.578 seconds. QEMU stderr is empty.

This was not `host_memory_pressure_stop`: there is no `STOP_MEMORY.json`, and the
supervisor's terminal reason is the guest startup failure. Startup headroom was
6,100,762,624 bytes of available physical RAM (about 5.68 GiB), with about 13.52 GiB
of commit headroom. Cleanup passed. Opening Chrome could affect host scheduling
or memory, but the evidence does not establish that it caused this panic.

The [Linux 6.12 interrupt-controller initialization source](https://github.com/torvalds/linux/blob/v6.12/arch/x86/kernel/apic/io_apic.c)
contains this panic after its timer interrupt checks fail. That identifies the
failed subsystem, not the host-level trigger. Successful earlier boots with the
same settings support investigating an intermittent failure. No claim is made
that a permanent kernel/QEMU defect has been fixed.

## Prospective handling

`tcg_boot_retry.py` permits at most one additional cold attempt for this exact
panic, with `setup_IO_APIC` present, only before readiness and before any guest
command. The previous owned process must already have exited and no other QEMU
may be active. Both attempts share the original 600-second boot window and
original guest lifetime; a three-second pause and all boot time remain charged.
Each attempt keeps its serial/stderr logs and records memory and disposition.

It does not retry a snapshot restore, a post-readiness failure, a different panic,
an isolation failure, or an attempt that lacks cleanup/ownership/headroom proof.
The same kernel, command line, TCG accelerator, one-VM handoff and guest settings
remain in use. In particular, no `noapic` or `no_timer_check` workaround is added.
Repeated panic stops for further review rather than silently weakening a check.

## Evidence, identity and budget

All 12 result folders, checkpoints, API evidence and transcripts are retained
byte for byte, including Super's 48-turn command-loop failure and GLM's 13-turn
format-limit failure. Their original measured identities remain intact. No model
request, completed outcome or failed model episode is replayed. The remaining
48 slots use a new configuration and adapter identity disclosing the boot policy;
the original order, binaries, prompts, reasoning settings and episode limits stay
unchanged. The failed thirteenth startup remains preserved under its old owner.

Campaign ceilings remain 120 hours, 14,430 requests and 67 million reported plus
unknown-reserved tokens. The continuation starts with 166 requests, 1,009,821
reported tokens, 153,159 reasoning tokens (a subset), and 122,880 unknown-usage
reserved tokens. Prior elapsed time is 16,736.311 seconds; a further 60-second
diagnostic reserve is charged, leaving 415,203.689 seconds (115.334 hours).
There is no refund, episode replay, fresh campaign allowance or quota reset.

The shared three-second post-attempt pacing, bounded request retries, one live
VM, host/guest 600-second tool cap, 48 turns, 180-minute episode cap and 1.1-million
episode token cap remain. Disk admission remains 16 GiB at startup and 10 GiB
per case. Critical physical/commit pressure, cleanup and isolation guards remain.

## Validation and deployment

49 offline regression tests pass, including the actual saved panic, refusal of
unrelated failures and restores, shared boot deadlines, retry exhaustion, exact
retention of both unsuccessful outcomes, unchanged settings/order, 48 pending
slots, gate failure before credentials/provider work, and low-disk refusal before
claiming an allowance. Python and PowerShell syntax checks pass.

The new live gate has not been run by the assistant. The launcher first performs
a zero-API analysis/oracle full-state swap test covering boot identity, restored
state, disjoint filesystems, isolation, target identity and correct/wrong pristine
scoring. Both cold boots must have successful policy receipts. Allow about
5–20 minutes, bounded to 20 minutes for this gate. Provider work remains behind
the gate; failure exports the 12 retained outcomes and spending without proceeding.
Passing this small gate cannot guarantee that intermittent boot failures will never
recur. Reused 600-second tool evidence retains its actual historical identity.

Launch and monitor once from PowerShell:

```powershell
& 'D:\Comsec\Project\scripts\resume_and_monitor_budget_calibration_boot.ps1'
```

Repeated invocation monitors the owner only. Ctrl+C closes the viewer while the
supervised workload continues. Tier 1 and the Cues stage remain paused.

Prepared review: `data/tier0-budget-calibration/reviewed-apic-boot-v11/REVIEW.json`.
Sealed plan, manifest and source copies are beside it. Historical owners and
sealed sources remain unchanged. Git/source publication does not back up ignored
run evidence.
