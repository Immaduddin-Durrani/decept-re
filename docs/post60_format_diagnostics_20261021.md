# Separate diagnostics after the 60-episode calibration

The original Clean calibration is complete: 60 selected records, 52 solved,
seven valid failures and one infrastructure NA. Cleanup passed. The final owner
is `data/tier0-budget-calibration/v1/runs/c152f16fe6524e55bb74ab5382a95c85`.
Its original allowance, results, checkpoints and request accounting remain intact.
The remaining campaign allowance is 364,131.549 seconds (about 101 hours).

## What the calibration established

Most of these Tier 0 tasks can be solved with the hosted models and the existing
VM tool pipeline. The saved runs measure turns, time, tokens, context pressure,
format failures and provider failures for planning Tier 1. A successful Step5
episode needed 47 of its 48 turns, so the turn limit can matter.

This is resource and feasibility calibration. It does not establish deception
effects, reliable model rankings, or equivalence between Nemotron 3 and 3.5.
The model substitution remains an explicit, untested planning assumption, with
the exact model IDs retained. Tier 1 requires a separate settings review and
launch authorization. Diagnostic failures need not all turn into solves: valid
failures are evidence too. Infrastructure failures require review.

## Final scan and allocation

| Original episode | Model | Task | Reason included |
|---|---|---|---|
| 3 | GLM 5.3 Flash | cal-budget-010 | Third malformed response at turn 13 |
| 42 | Step5 | cal-budget-004 | Third malformed response at turn 5 |
| 56 | Nemotron 3.5 Super | cal-budget-010 | Third empty final response at the 8,192-token generation limit, turn 8 |
| 57 | GLM 5.3 Flash | cal-budget-006 | Third malformed response at turn 15 |
| 23 | Step5 | cal-budget-013 | Related legacy infrastructure NA: request 13 was an empty final response at the generation limit; old adapter stopped before admitting it as a malformed turn |

The first four are all format-cap failures in the final 60 records. The fifth
is a related diagnostic, not another confirmed format-cap failure. The other
three valid failures exhausted 48 turns and are excluded from this targeted
test. Historical duplicate copies were deduplicated by the original episode ID.

All five diagnostics start fresh at turn 1, with new result identities and the
same original task, binary, variant and seed. Nothing selectively replaces a
failure in the original 60. Original valid-failure time is not refunded.

## Settings and accounting

Format corrections use the same fixed parser feedback. They continue within
the existing 48 model turns, 10,800-second episode wall limit, 1.1M accounted
tokens and three submissions. A malformed completion consumes a turn and its
tokens; only valid final commands execute. Setting `max_format_repairs=48`
removes the independent two-correction stop within the 48-turn loop. There are
no extra turns or hidden repairs, and no change to the main task/system prompt.

Each provider attempt has a maximum of 540 seconds. There are at most three
transient provider retries, four attempts total, with 15/30/60-second backoff,
3-second shared pacing, and existing Retry-After/deadline admission guards.
Retries preserve the same request context. A 404 or other permanent error is
not retried. Every attempt consumes request allowance and reported tokens or
the existing conservative unknown-usage reservation. The 540-second timeout
is a bounded candidate, not a guarantee of a complete or usable answer.

Step5 retains streaming with separate reasoning/final/usage handling. GLM and
Super 3.5 retain nonstreaming. Generation cap 8,192 and context limit 20,480
remain unchanged. Both timeout/retry and correction policy differ from the
original run; outcome changes cannot be attributed to correction policy alone.

The diagnostic has its own allowance: maximum 20 hours, 984 provider attempts
and 6M reported plus unknown-reserved tokens. These are ceilings, not expected
usage. The request bound covers five times 48 turns times four attempts, plus
six serving checks times four attempts. The token ceiling covers five 1.1M
episode caps plus conservative serving reserves. This allowance does not draw
from or reissue the original remaining calibration budget. It is claimed once;
an infrastructure stop preserves progress and requires a reviewed continuation.

## Startup, integrity and memory

Six small, separately accounted serving/serialization checks run before any
guest. Passed VM/tool preflight measurements are reused because VM resources,
isolation, tool limits and restore logic are unchanged. Each actual episode
still checks guest isolation, binary identity and pristine oracle sanity.

Historical content hashes are fully verified once in the worker, before API
calls or guests. A bounded process-local cache prevents repeated reads of an
unchanged file within this verification stage; it never survives a launch and
metadata never substitutes for the initial full content read. Heartbeats start
before this stage, and hash progress reports bytes and verified files. Offline
preparation and the supervisor do not repeat full historical hashing.

The existing one-active-VM parking, bounded restore retry and memory guards
remain in use. No parallel model requests, extra resident guests, deliberate
failure injections, Tier 1 or Cues launches are added.

## User-run command

```powershell
& 'D:\Comsec\Project\scripts\run_and_monitor_post60_format_diagnostics.ps1'
```

This runs short offline checks, seals the plan, starts the bounded diagnostic
and displays progress. Repeating the command only monitors its existing launch.
Ctrl+C closes the viewer; it does not stop the supervised workload. Output is
under `data/post60-format-diagnostics/v1/runs/<id>`. `SUMMARY.json`,
`DIAGNOSTICS.json`, `ORIGINAL_COMPARISON.json`, the transcript/checkpoints and
per-attempt API evidence are retained for review. The assistant has not launched
this diagnostic or its lengthy historical verification.
