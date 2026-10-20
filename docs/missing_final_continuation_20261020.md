# Empty length-stop handling and Clean continuation

Stopped owner: `data/tier0-budget-calibration/v1/runs/7ac1cb9d04c44ade9cef7d82670d14d9`.
There are 22 valid outcomes (19 solved, three unsolved) and one infrastructure NA.
The new continuation retains all 23 records byte for byte and runs only the
37 untouched logical slots. Tier 1 and Cues remain paused.

## Cause

Step5's thirteenth call for `cal-budget-013` returned HTTP 200 with
`finish_reason=length`, 11,760 prompt tokens, 8,192 completion tokens, nonempty
reasoning and `content=null`. The adapter handled that truncation for explicitly
selected reasoning effort, but omitted the same case for permitted optional
reasoning with the provider's default effort. It raised `ModelUnavailable` with
`Unexpected provider response protocol`. The agent recorded infrastructure NA,
and the campaign's deliberate stop-on-infrastructure-error rule halted further
spending. This was not a VM boot failure, memory stop, rate-limit response or
episode wall-clock/turn limit. All 19,952 tokens of that response were charged.

The original checkpoint has 12 completed turns, 95,323 tokens and two already-used
format repairs. Corrected handling of the final empty response would have been
the third format failure and ended the episode. It does not justify replay or
an extra chance. The original NA remains NA; no new measured failure is fabricated.
`MISSING_FINAL_DISPOSITION.json` explains this counterfactual handling separately.
If all remaining episodes finish, the batch will still include this original NA
and require review; completion does not imply 60 valid capability measurements.

## Scoped repair

`missing_final_client.py` is a reviewed local copy of the qualified hosted client.
Its single behavior change admits this exact empty, length-truncated, permitted
optional-reasoning response into the existing malformed-output path. Reasoning
is never parsed into commands or presented as a model final answer. Exact raw
response and provider usage are retained. The attempt consumes tokens and a turn;
the existing two-repair ceiling applies. Repeated malformed answers end that
episode as a model format failure, allowing the next scheduled episode to proceed.
Unrelated response-contract errors still stop the campaign.

No prompt, model profile, effort, generation cap, context, turn limit, episode
time/token/submission/repair limit, tool cap, VM setting or provider retry ceiling
is increased. New plan and adapter identities disclose the prospective parser
repair. Historical results and sources keep their measured identities and hashes.

The passed real boot/full-state snapshot/isolation/pristine-scoring gates from
this stopped owner are reused, preserving their actual measurement identity with
separate acceptance under the new configuration. The underlying guest and handoff
code is unchanged. Six passed serving replies and all 360 built artifacts are
also reused. Each new episode still checks guest isolation, binary identities
and pristine scoring. No repeated long preflight or model replay is needed.

## Budget and launch

The original ceilings remain 120 hours, 14,430 requests and 67 million reported
plus unknown-reserved tokens. Carry forward 283 requests, 1,865,474 reported tokens,
251,586 reasoning tokens (a subset), and 163,840 unknown-reserved tokens. Prior
charged time is 26,076.577 seconds plus a 60-second review reserve, leaving
405,863.423 seconds (112.740 hours). Nothing is refunded or reset.

One TCG guest at a time, full-state handoff, exact early-boot panic retry policy,
48 turns, 180 minutes, 1.1 million cumulative episode tokens, 8,192 generation
tokens, two format repairs, three submissions, 600-second host/guest commands,
bounded 300-second requests and shared three-second post-attempt pacing remain.
Disk, critical-memory, ownership, cleanup and isolation guards are retained.
The user will free further disk space; no threshold is reduced by this fix.

Offline tests reproduce the old failure using the actual saved response, verify
exact usage accounting, all three model profiles, rejection of other protocols,
third-malformed termination in the real agent, exact retention of the 23 records,
37-slot allocation, unchanged settings, and truthful live-gate reuse. Python and
PowerShell syntax are checked. Test completion is recorded in the preparation
receipt under `data/local-unit-checks`.

Run and monitor from PowerShell:

```powershell
& 'D:\Comsec\Project\scripts\resume_and_monitor_budget_calibration_missing_final.ps1'
```

Repeated invocation monitors its owner only. Ctrl+C closes the viewer while the
bounded supervised workload continues. No Tier 1, Cues or automatic setting
adoption occurs. The assistant prepares and validates files without launching
VMs or calling the provider.

Two stopped snapshots were compressed in place using NTFS compression to retain
their exact bytes. Before/after SHA-256 checks and unchanged allowance/pacing
proof are under `data/storage-audit/stopped-step5-snapshot-compression-20261020`.
No snapshot or academic evidence was deleted.
