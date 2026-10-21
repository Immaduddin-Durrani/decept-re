# All-model720-second request continuation — 20 October 2026

User authorizes preparation only; user runs the command. No calibration, VM,
provider request or long historical verification is launched by the assistant.

Latest stopped owner24217f0224d045e19d54f8fb7646d224 failed32/60 with cleanup
passed. Requests14/15 each timed out after360s, returning partial reasoning but
no final. Five completed turns remain saved. The720s cap is a prospective
calibration amendment for all three models (Super/GLM/Step5), not a claim that
all timeouts are unsolved tasks or that every task should eventually succeed.

## Scope

Preserve31 selected historical rows unchanged and all four timeout NA attempts
in a separate original-na tree. Resume the actual five-turn Step5 cal-budget-010
checkpoint, next API16/turn6, then28 untouched logical slots. All five saved
commands were read-only/stateless; no files or notes require reconstruction.
No completed commands or successful requests are replayed. Diagnostic answers
stay separate. The old Step5 cal-budget-013 NA remains selected; finishing does
not imply60 valid independent observations. Infrastructure errors still stop for
review after the existing allowed retry; this does not implement skip-and-continue.

All three models receive a720s request maximum, always clamped to the remaining
episode/campaign deadline. Preserve existing retries (one timeout retry), backoff,
3s shared pacing, concurrency1, model/generation settings and parser. Step5 stays
streaming; Super/GLM retain nonstreaming. Output8192includingreasoning, context
20480,48turns,1.1M cumulative reported-plus-reserved tokens,3submissions and
2format repairs remain. No further generation/format or token/request credit.

## Saved progress and time credits

Carry452requests/3217485reported/389120unknown-reserved campaign tokens;
365666reasoning is a subset. Keep14430requests/67Mtoken ceilings. The case has
26905reported+204800unknown-reserved tokens charged, leaving43turns/868295tokens.
No incomplete streaming reasoning is treated as a final action or completed turn.

Add1757.875s campaign time:43279.764latest elapsed minus41521.889prior elapsed.
This restores the latest failed continuation’s runtime, including its setup and
review overhead. Preserve the previous4951.422s campaign credit once; cumulative
credit becomes6709.297s. New campaign ceiling438709.297s. Carry the actual
43279.764s plus60s new preparation reserve, leaving395369.533s (109h49m29.533s).

Add1030.985s individual time:4972.549latest cumulative case wall minus3941.564
already credited. Recovered case ceiling becomes15772.549s; subtract the full
actual4972.549s, leaving10800s minus fresh recovery overhead. New untouched
cases retain10800s. All actual elapsed and provider/unknown usage stay recorded;
valid solved/unsolved cases still count. Separate diagnostics remain separate.

Reuse360binary artifacts and passed VM/tool/serving measurements with accurate
identities. Fresh guest isolation, exact ELF and correct/wrong pristine scoring
checks remain mandatory. One live TCG VM,4GiB analysis/1GiB oracle,600s tools,
full-state parking/restoration and resource/ownership/cleanup guards stay intact.
Tier1/Cues stay paused. Main-study settings are not automatically adopted.

## One user command: prepare, then start and monitor

```powershell
& 'D:\Comsec\Project\scripts\resume_and_monitor_budget_calibration_720.ps1'
```

This first runs the longer offline fixture checks and historical evidence
verification, displaying preparation stage every15seconds. It seals a new
reviewed-all-model720-v16 plan/source snapshot and writes a success receipt.
Only if preparation passes does the same command launch and monitor calibration.
Preparation sends zero API requests and boots no VM. Source/history/ownership
are checked again before runtime claims the allowance. No confirmation prompt.
If a preparation check fails, calibration remains paused and logs are retained.

Preparation progress/logs live under data/tier0-budget-calibration:
ALL_MODEL720_PREPARATION_PROGRESS.json, ALL_MODEL720_PREPARATION_STATUS.json,
ALL_MODEL720_PREPARATION.log and ALL_MODEL720_PREPARATION_ERROR.log.
Full offline tests produce data/local-unit-checks/ALL_MODEL720_TESTS.xml.

To run only offline preparation without launching calibration:

```powershell
& 'D:\Comsec\Project\scripts\prepare_and_monitor_budget_calibration_720.ps1'
```

Repeated launch calls monitor an already-claimed successor; they do not replay
or reissue credits. Successful preparation is reused. Ctrl+C closes its viewer
only; a background preparation/workload can continue. Runtime evidence checks
can still take several minutes before its first heartbeat.720s is a bound, not
a guarantee that a slow reasoning trajectory will finish.
