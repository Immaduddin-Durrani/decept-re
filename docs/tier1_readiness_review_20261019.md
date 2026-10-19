# Tier 1 readiness review — 19 October 2026

**Completed:** scientific configuration frozen on 19 October 2026 after all required
offline release checks. See [freeze receipt](../data/tier1-freeze/exploratory-v1/FREEZE.json),
[configuration](../data/tier1-freeze/exploratory-v1/CONFIGURATION.json) and
[validation](../data/tier1-freeze/exploratory-v1/OFFLINE_VALIDATION.json).
270 artifact records, 900 assignments, 27 passing tests, 26,607 verified pins and 248
archived source files. **Tier 1 was not launched.** Original power/precision
failures and the qualification/review exceptions remain explicit.

Read-only integrity check: `scripts/verify_tier1_freeze.ps1`. Any later launch
authorization is a separate record referencing the immutable freeze hash.
The prospective text archived inside the freeze remains unchanged; the dated
review below explains the design and limitations.

The selected design is a **resource-constrained exploratory study**: three
models × 15 fresh evaluation programs × ten conditions × two trials = **900
episodes**. It is not an adequately powered confirmatory study. No Tier 1
episode or provider request is authorized by this review or its freeze record.

The original power and precision requirements remain failed benchmarks. This
prospective scope amendment is made before any main-study outcomes under the
user's delegated design authority. A resource-based sample-size justification
requires aligning the claims with the available sensitivity; it does not confer
power. See [Lakens, Sample Size Justification (2022)](https://doi.org/10.1525/collabra.33267)
and [COS preregistration guidance](https://www.cos.io/initiatives/prereg).

## Statistical review

The completed statistical continuation is
`data/tier0-statistical-repair/runs/f97272888f5d43cdbf8de1a70ce3d12d`.
All three synthetic grids completed; original reports, source evidence,
simulation counts, seeds and allowances remain unchanged. The applicability
correction uses the 972 saved method-report rows and adds **zero simulations**.

The previous sizing code treated inapplicable H1 power stress cases as missing
required results. Clipping made the minimum population effect in those cases
0.24988793838, below the unchanged 0.25 target. The correction requires an
applicable primary benchmark and evaluates all applicable stress cases. It
does not round effects upward, impute power or relax the original thresholds.
All nine scenarios remain coverage and width checks.

No three-model design within the previous 1,800-episode planning ceiling meets
the original power and precision targets. For 15 programs/two trials the worst
simulated mean DP interval width is about 1.497 on the [-1,1] effect scale; the
applicable anchored H1 benchmark detected zero of 1,000 synthetic cases. These
are simulation properties under declared scenarios, **not measured clue
effects or predictions of the actual study**. Doubling to 30 programs would
still fail the original requirements, so the initial balanced architecture
target of three programs per template is retained instead of spending twice
as much without achieving those targets.

The selected primary estimator is bounded-variable KL-Chernoff inversion with
Bonferroni adjustment, implemented in `statistical_repair_math.py` and consumed
by `tier1_analysis_final.py` through the paired `tier1_analysis.py` backend. Independent programs are the unit; paired trials/designs
are averaged within program. The named 95% families are DP=12, dLie=12,
direct DP differences=18, and honest-name benefit=3. Coverage is **separate
within each family**, not jointly across all four families. The independent
program assumption and limited five-template task population remain explicit.
The legacy six-arm percentile bootstrap is not the main-study entrypoint.

H1 is an exploratory pattern: the same tested eligible model has all four DP
lower bounds above zero, using the complete 12-comparison family. There is no
assumption that the three ceiling-screened models are mid-capability. H2 is an
exploratory comparison of the tested designs, not an inherent cue ranking.
Nonsignificance is inconclusive. There is no adequate-power, equivalence,
no-effect, complete-ranking or causal model-size claim. Two-stream sensitivity
estimates and finite trap/background rates are descriptive. Relative DP is not
reported. Algorithm trap rate remains NA; all algorithm success comparisons
remain included. Higher-tier hypotheses and analyses are deferred to Tier 2.

## Assets, allocation and execution settings

`tier1_prepare_assets.py`, followed by its explicitly reviewed continuation,
builds 15 fresh evaluation programs with seeds 210001–210005,
210101–210105 and 210201–210205. The historical inventory checks program IDs,
seeds, exact binary hashes and private answer hashes for separation from
calibration/capability material. There is no outcome-driven seed regeneration.
The fixed generator uses length six, one round, gcc -O2 and the qualified
compiler lock. Canonical binaries are built once, then reused by exact hash.

Each program has 18 physical artifacts: shared B0/honest-name baselines plus
misleading/neutral versions of eight reviewed designs. The 270 artifact records
include intentional identical A/B algorithm-neutral copies. Exactly ten
conditions are assigned per trial; the two design streams are counterbalanced
within each program's two trials. The main manifest has exactly 900 unique
schema2 assignments. Deterministic SHA256 ordering uses seed 20261019 and is
fixed before main outcomes.

The fresh binary gate retains the qualified compiler/isolation, leakage,
PIE, name-arm executable-text identity, matched carrier/location/size,
pristine acceptance/rejection and inspection-presentation checks. New binaries
retain the reviewed carrier bytes; review findings are not transformed into
claims that every new program was independently rated. The first assistant-owned compiler startup could not reach its localhost RPC
inside the tool sandbox; an approved run outside that tool boundary restored
the unchanged offline VM route. The failed attempt, 26.047 seconds and 180 seconds
diagnostic charge remain preserved under the original 5,400-second build cap.
No evaluation binary or model episode was replayed. The existing 100-case
real-VM integration is reused for unchanged isolation, tools, oracle, exposure,
checkpoint and schema behavior. The new passive hosted-wire observer records
fitted requests without changing them, distinguishes HTTP200-confirmed delivery
from unconfirmed attempts and leaves semantic exposure/attention unmeasured.
Synthetic final-settings checks exercise the
new execution bridge and complete expanded merge/analysis. They are not live
provider qualifications or study results. Complete gzip JSONL transcripts,
versioned results and checkpoints remain required host-only evidence. The
release checks also reject incompatible adapter/runtime/budget rows.

The shared episode settings are 24 turns, 1,800 seconds including provider
waiting/backoff, 250,000 cumulative reported/unknown-reserved tokens, 20,480
context tokens, 8,192 generation tokens including reasoning, three submissions
and two bounded format repairs. Tools, prompt, JSON guidance, memory scaffold
and budgets are identical across arms and models; only the frozen model
profiles/transport options differ. Super and GLM retain their measured HIGH
profiles; Step5 retains its provider-default profile. Hosted aliases do not
provide a guarantee of immutable underlying weights: reported versions/dates
and request evidence must be preserved; detected serving changes halt review.

Execution remains sequential: one analysis/oracle pair, 4+1 GiB guests, no
fallback, no guest network/private answer data, warning below 6 GiB headroom
and the unchanged critical 256 MiB physical/commit stop after five seconds.
Bounded 300-second request timeouts and accounted transient retries remain
unchanged. Shared prompts include escaped JSON/multiline examples; syntax
repair preserves the intended command and consumes the existing budgets.

## Review dispositions and qualification exceptions

The original author streams, two reviewer return ZIPs, ratings, exposure
declarations and reviewer decisions remain unchanged and hash-pinned. The
owner's separate adjudication records disagreement and limited claims. It is
**not unanimous independent approval**. Fresh-session separation and blinding
are reported, not independently verified. Names are bundled symbol/token cues;
message framing/relevance remain confounded; algorithm neutral controls share
one deterministic carrier. The tested comparisons do not isolate universal
psychological mechanisms or prove belief, recognition or persuasion equality.

Super's amended HIGH 5/5 includes a separately declared same-binary retry;
the original NA and its costs remain in history. GLM has measured HIGH 5/5.
Step5's 5/5 was measured under earlier limits/prompt settings. D-128 waives an
additional Step5 serving/clean campaign; transfer to the final shared settings
is an assumption, **not an observed current-settings 5/5**. Five clean tasks
per profile give imprecise descriptive capability evidence and ceiling effects.
No pilot/qualification row enters main-study effect estimates.

## Budget, stopping and freeze boundary

The fixed main assignment count is 900. Main-workload accounting ceilings are
225 million reported-plus-reserved tokens, 108,000 transport attempts and
600 hours total elapsed time. The latter includes per-episode startup/cleanup
allowances and campaign export margin; all are **upper bounds, not expected
consumption or available provider quota**. A separate 25% compute planning
reserve is unallocated and unspendable without a reviewed amendment. It does
not authorize extra episodes, selective retries or unused quota reuse.

Clean-only median extrapolation is about 54 hours and 36.6 million tokens;
Step5's costs are transferred from earlier settings. Cue tasks can cost more
or less, and VM overhead differs. Recalculate an operational forecast and
confirm actual provider quota before authorizing bounded launch slices.

Valid model failures remain outcomes. Infrastructure NAs and all costs are
preserved and halt for review; there is no automatic terminal episode replay.
Primary analysis does not filter by cue exposure, solve rate or apparent
mechanism. Missing/NA cells block a full primary report rather than silently
changing its program denominator. No outcome-dependent expansion or early
success stopping is permitted. Any future infrastructure disposition or study
setting change requires a new version/decision and explicit effect on prior
results.

`FREEZE.json` and its SHA256 sidecar, if issued after all checks, are the
authoritative freeze receipt. Candidate artifacts alone are not a completed
freeze. The receipt pins canonical assets, allocation, shared prompt/tools,
model/tokenizer profiles, environment/runtime sources, analysis entrypoint,
hypotheses, sampling, budgets, stopping and exceptions. Live architecture notes
can continue append-only without changing the archived preregistration text.

**After freeze:** fresh workload/quota authorization, a reviewed launch adapter
that consumes the exact frozen bridge/settings, and current runtime preflight
remain mandatory. No Tier 1 launch is performed by this work. Readiness does
not imply that unresolved power, provenance or construct limitations vanished.
