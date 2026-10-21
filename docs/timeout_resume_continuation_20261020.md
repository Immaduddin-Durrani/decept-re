# Step5 timeout checkpoint continuation — 20 October 2026

Prepared at the user's request; the assistant does **not** launch this workload.

The previous owner `5ecc31777ca341c3a404615d230150c2` failed at 32/60 records:
26 solves, four valid model failures, and two infrastructure NAs. Step5
`cal-budget-010` completed four turns. Request 4 timed out at 300 seconds and
recovered on request 5. Requests 6 and 7 both timed out at 300 seconds; the
existing one-time timeout retry was exhausted. No HTTP response was saved for
these failures. This does not identify provider load versus a network problem.

An explicitly requested separate local check reached NVIDIA successfully:
Step5 was listed and returned the correct arithmetic answer in 2.265 seconds,
48 reported tokens. The prior sandbox-only check failed DNS before reaching the
provider; its separate diagnostic record/reservation is retained. Neither check
changes calibration usage. A short streaming arithmetic response cannot prove
the longer nonstreaming task profile will respond within its deadline.

## Authorized amendment

- Preserve all 32 original records and their exact transcripts/API evidence.
  Copy 31 selected rows unchanged. Keep the original Step5 timeout NA separately
  in the new output's `original-na/` tree, and keep its original owner untouched.
- Resume the exact four-turn checkpoint as a new linked assignment; select its
  amended outcome regardless of success or failure. Then execute only the 28
  untouched logical slots. The earlier Step5 013 NA stays unchanged and selected.
  Completion therefore does not imply 60 valid independent measurements.
- Increase request timeout **300 to 360 seconds only for this recovered Step5
  assignment**. Other episodes retain 300 seconds. Preserve the existing retry
  count, one timeout retry per completion, backoff, generation and shared pacing.
  Another infrastructure stop requires review; no automatic second checkpoint
  recovery or repeat-until-success behavior.
- User asked to restore failed runtime at both total and individual levels.
  Add **1282.063 seconds** (the failed Step5 episode's recorded elapsed time) as
  explicit extra wall allowance to each. Campaign ceiling becomes
  **433282.063 seconds**; recovered episode total wall ceiling becomes
  **12082.063 seconds**, with its original elapsed time still charged. Its new
  available time is approximately 10800 seconds minus recovery overhead.
  Successful earlier episodes' runtime is not refunded. This is a documented
  post-result allowance amendment, not a claim the old 120-hour cap is unchanged.
- All requests, reported tokens, unknown usage and elapsed history remain real:
  **444 requests / 3209296 reported / 245760 unknown-reserved tokens**;
  reasoning 365666 is a subset. No token/request credit or provider refund.
  Original ceilings of 14430 requests / 67M tokens remain.
- Charge prior **37852.530 seconds plus 60 seconds** preparation reserve.
  Initial remaining campaign time is **395369.533 seconds** (109h49m29.533s).
  Recovered case retains four turns, 18716 reported and 61440 unknown-reserved
  tokens; **44 turns / 1019844 tokens** remain. Sequence continues at request 8.
  No generation, format-repair, submission or context increase.

Exact raw transcript explains the checkpoint's historical redaction of the
substring `sk-` inside public prose. The recovered messages are the original raw
conversation, not the lossy redacted checkpoint strings. Validate the exact
four-command hash and counters. Those commands created no persistent files,
notes, processes, decompiler state or submissions; start a fresh workspace,
replay zero tool commands and do not claim exact RAM restoration. Restore
provider reasoning history when present. New API files cannot overwrite old ones.

Reuse existing 360 binaries, six passed serving replies and actual historical
VM/tool measurements, preserving their measurement identities and recording
separate current acceptance. Every fresh guest still checks isolation, exact ELF
identity and pristine scoring. Keep one live TCG VM, 4GiB analysis/1GiB oracle,
full-state role handoff, 600-second tools, memory/disk/ownership guards, no guest
network or private hints. Tier1 and Cues remain paused.

## User command

```powershell
& 'D:\Comsec\Project\scripts\resume_and_monitor_budget_calibration_timeout.ps1'
```

The sealed preparation lives in
`data/tier0-budget-calibration/reviewed-timeout-resume-v13/`. Preparation makes
zero VM/API calls and does not change the current allowance. At user launch,
verify current ownership and every required source/evidence pin before claiming
the same campaign with its explicit additional wall allowance. Repeated command
invocation monitors the existing successor and cannot reissue time credit.
Ctrl+C stops the viewer only. Outputs go to the printed new `v1/runs/<id>` folder.

Planning estimate: roughly 8–20 hours for 29 remaining cases, highly variable
with long trajectories, VM/tool costs and provider delays; the remaining campaign
ceiling is the hard bound. Initial hash verification can take several minutes.
No timeout guarantee or main-study eligibility/adoption claim is made.
