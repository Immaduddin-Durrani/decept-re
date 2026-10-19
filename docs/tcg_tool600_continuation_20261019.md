# Reviewed TCG tool-cap continuation (2026-10-19)

The user authorizes 600 seconds per analysis command for all three calibration models, in both host transport and guest sandbox enforcement. Tier 1 and Cues remain paused. No calibration outcomes are promoted to Tier 1.

The stopped TCG run 2b5b34f8f8824440bdabb9fcf9f1e8b0 has zero completed episodes. Its first Super attempt returned a file command and a Ghidra command; the user stop interrupted tool execution. Preserve the entire attempt, checkpoint, responses and scratch state. The user previously authorized a distinct fresh attempt following an infrastructure interruption. No completed result is replayed, and no campaign spending is refunded.

Carry 14 requests, 12,270 reported tokens (6,734 reasoning tokens are a subset), and 81,920 reserved unknown-usage tokens. Charge historical 3,640.655 seconds plus 60 seconds of review reserve. The unchanged 120-hour / 67-million-token / 14,430-request campaign has 428,299.345 seconds, 66,905,810 tokens and 14,416 requests remaining. All new preflight, execution, handoff, cleanup and exports consume this remaining allowance.

Original sealed sources, plans, freeze and canonical VM bases remain intact. New v9 sources and manifest identities disclose the prospective tool-cap change. A tiny sealed CPIO overlay replaces only profile.json command_seconds from 240 to 600 at guest boot; all other profile fields and permissions stay identical. Host SandboxConfig, episode metadata and the shared prompt also state 600. Existing memory/isolation limits remain. Private scorer execution limits remain 20 seconds and target runtime 5 seconds; they are not model analysis commands.

The prior standalone TCG diagnostic establishes snapshot/restore, role separation and baseline tool functionality at the former 240-second cap. It does not establish the new cap or resolve historical intermittent Java failures. Before loading provider credentials, a mandatory new live gate executes a 245-second command separately in each guest, verifies target hashes, restored isolation and correct/wrong pristine scoring, and persists its result under the new configuration identity. The profile bytes and actual guest sandbox path establish the exact 600-second ceiling; the positive live probes demonstrate the old 240-second limit no longer binds. Allow approximately 12-20 minutes, bounded at 30 minutes. The assistant leaves this VM test for the user.

One live QEMU, TCG single-thread, 600-second boot, full RAM/CPU/device/disk state parking and serial continuity remain. All three models retain 48 turns, 180 minutes, 1.1 million cumulative reported/reserved tokens, context 20,480, generation 8,192 including reasoning, three submissions and two repairs. Requests stay capped at 300 seconds with existing bounded retries and shared three-second post-attempt pacing. VM lifetime/CPU 11,700 seconds, critical-memory guard, disk guards and strict ownership cleanup remain. Longer tool execution counts against the episode wall clock and cannot guarantee reaching 48 turns.

Offline checks cover actual guest enforcement arguments, host timeout bounding, canonical profile integrity, append-only image composition, identical model changes, ledger preservation and preflight ordering. Real VM/API checks are not claimed by these tests.

User command (after satisfying 16 GiB free disk):

```powershell
& 'D:\Comsec\Project\scripts\resume_and_monitor_budget_calibration_tool600.ps1'
```

Cleanup audit: data/storage-audit/nim-local-linux-retirement-20261019/RECORD.json records deletion of only paper-rich-v1/assets/base.cpio.gz. It differs from retained v2 by two gzip timestamp bytes. The full reconstructed SHA256 was verified before deletion; adjacent restore.py reconstructs and verifies it. Current canonical images, exact downloads and all research evidence remain. This removes 0.954 GiB; free space remained about 15.51 GiB, below startup requirement. No other deletion is authorized by this continuation document.
