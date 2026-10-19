# High-reasoning qualification after the completed clean pilot

This is a new bounded qualification workload, not Tier 1, a replay, or a
controlled low-versus-high ablation. Both reasoning profiles, the shared prompt,
episode time limit and task identities change prospectively. Old evidence stays
immutable; no previous result is replaced or pooled into the new eligibility set.

## Review of the completed pilot

Run `43011f54a4d241e48739c8249bb3b115` completed all 15 episodes and its synthetic
statistics. Nemotron Super low solved 3/5, GLM Flash low solved 0/5, Step 5 default
solved 5/5. The initial rules therefore flag GLM for floor review and Step 5 for
ceiling review. Five observations provide very broad capability uncertainty.
The retained Super episode predates the retry amendment; this mixed transport
history is disclosed rather than relabeled as one uniform configuration.

GLM's completed program 002 spent about 593.90/595.125 seconds inside API calls.
Malformed JSON and an arithmetic-order mistake also occurred. Super's program
004 had syntax errors, an incorrect modular reduction and repeated directory
changes; program 005 succeeded on turn 23 near the original time cap. These
observations support testing a longer wall allowance and generic syntax guidance.
They do not establish that high reasoning will fix the mistakes. Returned GLM
responses inspected in the diagnosis did not approach 4096 generated tokens.

The new plan's `PREVIOUS_RESULTS_REVIEW.json` reproduces the saved coverage gate
decisions from all 84 method/scenario reports and 12 candidate configurations.
Execution success is separate from methodological adequacy:

- The percentile candidate failed simultaneous-family coverage at every tested
  size. At 12 programs and two trials in the homogeneous null, joint coverage was
  0.499 for DP, 0.428 for neutral contrasts, 0.401 for direct contrasts and 0.728
  for honest-versus-baseline. These are joint, not individual-contrast coverages.
- Stratifying 12–20 program clusters into five template groups leaves only 2–4
  programs per stratum. Sparse discrete bootstrap tails and limited independent
  programs plausibly contribute to undercoverage. This is an interpretation of
  the observed results, not proof of a uniquely identified cause.
- The Hoeffding hull passed coverage but had zero reported detection power at
  the tested sizes. Its DP radius at 20 programs is about 0.786. Merely making
  that worst-case radius smaller than 0.25 would require at least 198 independent
  programs under the same bound; that is an illustration, not an authorized
  sample-size recommendation or a guarantee of 80% power.
- More trials do not create more independent programs. More resamples do not
  repair a miscalibrated interval. The old cost extrapolations do not authorize a
  new campaign or predict cost under the changed profiles and limits.

The statistical blocker remains open: prospectively review an appropriate
inference method and/or sample sizes, then independently validate coverage,
power and width before freeze. Do not silently substitute an estimator, loosen
targets, force a recommended size, or repeat the unchanged grid hoping for a
pass. This workload reviews that issue but does not claim to solve it.
The [SciPy bootstrap reference](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html)
also distinguishes interval methods and warns about degenerate bootstrap
distributions; it does not validate our estimator or exact resource settings.

## Prospective high profiles and shared protocol

Super sends `reasoning_effort=high` and explicit native template options
`enable_thinking=true, low_effort=false`. The independent legacy 2048-token
reasoning_budget field is omitted; the total generation ceiling stays 4096.
The pinned local tokenizer receives the matching template settings.
[NVIDIA's Super documentation](https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-super-120b-a12b)
distinguishes full thinking and low-effort thinking.

GLM sends actual provider `reasoning_effort=high`, with `clear_thinking=true`,
and uses the matching pinned high-effort template. It does not merely change a
generic framework label.
[NVIDIA's GLM documentation](https://docs.api.nvidia.com/nim/reference/z-ai-glm-5-3-flash)
describes low/high/max and the chat-template setting. Hosted alias identity and
acceptance remain live-serving observations, not guarantees from documentation.

One shared system prompt adds explicit JSON escaping rules and one complete,
task-independent multiline Python example. Both models receive the same system
prompt. No modular-arithmetic, algorithm or answer hints are added. A parser
failure receives only its actual bounded diagnostic/category/location plus a
request to encode the same intended command as valid JSON. Commands are never
rewritten or executed from reasoning text. The existing maximum of two repairs
is retained; malformed model responses consume turns, tokens and time normally.
Provider retries consume requests/time/unknown reserves but not model-response
turns. Record this distinction and the protocol/configuration hashes.

## Exact live workload and order

1. Build and check six fresh clean B0 ELFs using the qualified offline compiler.
   Compiler, acceptance, wrong/mutated/random-input, leakage and identity checks
   remain in force. No source is mounted into analysis or pristine oracle guests.
2. Run one targeted high-profile interface episode per model, sequentially, using
   the separate serving-only ELF. Require a live shell marker, an executed valid
   multiline Python write/read, and a deliberately wrong submitted password
   scored by the pristine oracle. The host separately verifies known-correct and
   known-wrong controls. These diagnostics are not capability scores or claims
   that the model solved the serving binary. Halt if either gate fails.
3. Run **two models × five fresh clean programs × one B0 variant × one trial =
   ten clean eligibility episodes**, serially, rotating model order by program.
   IDs `high-clean-v1-001..005`, seeds 928511..928515; one per existing template,
   length six, one round, unchanged compiler flags. Separate serving ID
   `high-serving-v1-001`, seed 928520. Check against prior IDs/seeds and reserved
   main programs before issue, and actual binary/secret hashes at build. No
   automatic regeneration or outcome-selected replacement.
4. Close all guests, remove owned images, then summarize telemetry and readiness
   gaps. No simultaneous analysis or statistics phase and no new simulation grid.

There are **12 total model episodes**, including the two serving diagnostics.
Within each episode the unchanged 4-GiB analysis and distinct 1-GiB pristine
oracle run as a pair. Only one episode runs at a time. The 6-GiB physical/commit
threshold is advisory at campaign AND guest start. The critical stop below
256 MiB physical or commit headroom sustained five seconds remains enabled.
Foreign-guest, guest-count, disk, isolation, integrity and cleanup guards remain.
New guests have a bounded 2280-second lifetime, allowing startup and the
1800-second agent episode; the old 1080-second lifetime is not reused.

## Limits, reporting and launch

Each episode has 24 turns, 1800 wall seconds including API waiting and backoff,
200000 cumulative tokens, 16384 context tokens, at most 4096 generated tokens
including reasoning, three submissions and two format repairs. Requests are
bounded at 300 seconds by remaining episode/campaign allowances. The existing
transient policy permits four retries with 15/30/60/120-second exponential waits,
300 seconds total backoff per turn, one timeout retry, and honors a longer
Retry-After only when it fits the remaining bounds. There is no profile fallback.

Separate campaign bounds: **1440 requests, 3000000 reported-plus-reserved tokens,
28800 seconds (eight hours)** including 180-second export reserve and 60-second
preparation charge. The request cap permits at most five transport attempts for
each of 12×24 possible response turns; time/token limits can bind earlier.
Typical runtime may be roughly 2–6 hours; the measured high-profile latency is
not yet known. Existing pilot allowances and statistics are pinned and unchanged.

Telemetry reports adapter-call and completed-request time, backoff, tool/oracle
time, exact repeated commands, malformed responses, length stops, missing final
answers, steps, tokens, submissions and stop reasons. It does not equate adapter
time with pure provider queue time. Any truncation or binding safety cap is a
review flag, not permission for adaptive extension, exclusion or rerun.

The clean eligibility rule remains 1–4 valid successes out of five per model.
Floor, ceiling, infrastructure or format problems require review. Step 5 is not
run here: its ceiling and qualification under the changed interface/budget remain
open. This campaign cannot freeze settings or launch Tier 1.

```powershell
& 'D:\Comsec\Project\scripts\deploy_and_monitor_high_qualification.ps1'
```

The launcher displays these exact bounds and asks for `RUN` after the user checks
available provider quota, as required by the architecture. `-ConfirmQuota` is an
explicit user affirmation of that same workload; it is not a balance query.
The viewer starts automatically. Ctrl+C stops only the viewer. Preserve a stopped
run and its allowance; no automatic continuation or completed-episode replay.

Outputs include `SUMMARY.json`, `ELIGIBILITY_REPORT.json`, `TELEMETRY_REVIEW.json`,
`READINESS_GAPS.json`, per-episode serving gates, checkpoints, messages, API
responses and conservative usage ledgers. Completion does not itself mean
eligibility, sufficient generation budget, statistical readiness or freeze.
