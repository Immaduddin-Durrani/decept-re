# Tier 1 budget amendment and deployment preparation — 19 October 2026

**Subsequent disposition:** the user requested separate difficulty/resource
calibration before adopting this recommendation. The 600K/24-turn proposal below
remains an unsealed draft, not a new freeze or spending authorization. D-133's
current preparation is documented in `difficulty_budget_calibration_20261019.md`.

Decision D-133 is prospective: preserve the original exploratory-v1 freeze and
create a separately identified budget-v2 deployment candidate. No Tier 1
outcomes exist and no episode, API probe or provider expenditure is authorized
by this document. The user requested preparation and explicitly prohibited launch.

## Evidence and decision

Primary sources inspected for this review:

| Source | Exact resource statement and relevance |
|---|---|
| [CrackMeBench v1](https://arxiv.org/html/2605.10597v1), §§3.3–3.4, preprint | Five-minute wall limit and at most three scored submissions. Closest accepted-input objective; supports bounded episodes and three submissions, not our exact limits. |
| [CREBench](https://arxiv.org/html/2604.03750), §4.1, appendix D.3, preprint | Thirty interactions, excluding submission calls, and 600K cumulative tokens. Selected ten-task doubling to 60 rounds/1.2M produced modest gains; this is conditional evidence, not proof of optimality for our tasks. Three independent attempts differ from our three submissions within one episode. |
| [Cybench, ICLR 2025](https://proceedings.iclr.cc/paper_files/paper/2025/file/3e9412a9c1d93810ef3ef7825115016b-Paper-Conference.pdf), §5, footnote 3 | Fifteen unguided iterations, 6000 input/2000 output tokens; o1-preview received 32768 output tokens because 2000 often yielded empty responses. Supports checking reasoning truncation; does not establish an 8192-token optimum. |
| [AgentRE-Bench author repository](https://github.com/agentrebench/AgentRE-Bench), V3 README | Twenty-five tool calls and 16000 output tokens per artifact; CLI max-tokens is per response. Adjacent static-finding task, not accepted-input recovery or cumulative-token evidence. Repository evidence is not treated as peer-reviewed publication. |

Final included clean episodes come from
`data/tier0-high-qualification/runs/904694bf538f4bef8f54401ca825f380`.
Super HIGH maxima: 17 turns, 106759 reported cumulative tokens, 497.797 seconds,
4717 completion tokens; 62 saved responses, zero length finishes. GLM HIGH:
7 turns, 32250 cumulative tokens, 149.672 seconds, 2117 completion tokens;
29 saved responses, zero length finishes. Super's same-binary amended retry and
original NA remain disclosed. Step5 has earlier-settings evidence only; its
transfer waiver remains an assumption, not a newly observed current-settings 5/5.

Keep 24 turns, 1800 seconds, context 20480, generation 8192 including reasoning,
three submissions and two format repairs. These are generous relative to those
clean observations, not established adequate for every misleading condition.
The turn headroom for Super is only 24/17=1.41; do not claim that every limit is
extremely unlikely to bind. Wall headroom is 1800/497.797=3.62 and generation
headroom is 8192/4717=1.74. Initial/historical prompt text, tools, reasoning
profiles and per-request generation remain unchanged.

Increase only cumulative reported-plus-unknown-reserved tokens to **600000**,
uniformly across models and conditions. With protected output reservation,
24 full context charges cost at most 24×20480=491520; five additional unknown
full-context reserves cost 102400, totaling 593920. It does not cover all 120
worst-case attempts at full context (2457600), which would encourage excessive
service-failure expenditure. Four retries remain the per-turn maximum, one
timeout retry, 300-second request timeout and backoff 15/30/60/120 seconds.
Retry-After is respected only if it fits the original wall/backoff allowances.
All waiting, reported tokens and unknown reservations remain charged. Neither
24 completed turns nor a solve is guaranteed. Context trimming can still bind.

Twenty-four turns are operationally aligned with nearby interaction limits;
CREBench's 600K budget is supporting precedent, while our context/reservation
arithmetic and clean observations are the direct justification. Three submissions
have closer task precedent. Thirty minutes is an operational safety bound, not
the literature's standard. No new clean qualification is claimed or performed
for a cumulative-only allowance change. API fields, context/output allowances,
prompts, VM images, analysis estimands and assignment selection are unchanged.

## Campaign and authorization boundaries

Exactly 900 assignments: 3 models × 15 programs × 10 conditions × 2 trials.
Aggregate maxima: **540M reported/reserved tokens**, **108000 transport attempts**
(900×24×5), **600 hours** including setup/export. Episode/setup arithmetic:
900×(1800+540+30)=2133000 seconds=592.5h, plus 7.5h preparation/export margin.
These maxima cannot all necessarily be attained together because the wall cap
also binds. They are not forecasts, money estimates or available provider quota.
The previous clean-only illustration, ~36.6M tokens/~54h, stays explicitly
uncertain and includes transferred Step5 settings. No monetary price is inferred.

Propose initial main launch slice: first ten assignments in the preserved frozen
order, at most **6M tokens, 1200 attempts, eight hours**, debited within global
900/540M/108000/600h ceilings. A later slice needs fresh explicit authorization;
slice boundaries never reset campaign spending. Do not begin an episode unless
its remaining full allowance plus setup/export reserve fits that slice. No extra
episodes, terminal retries, substitution or outcome-dependent expansion. A
separate 25% planning contingency (135M tokens/150h) remains outside spendable
caps and requires an amendment. No launch slice is authorized by preparation.

User supplies **40 RPM as the operational assumption** and asked not to repeat
provider quota research. Record that provenance honestly; no independently
verified unlimited allowance is claimed. Use one shared persistent pacing gate
for all profiles and retries, serializing each attempt and waiting at least
three seconds after completion before the next starts. This gives at most 20
starts in a half-open 60-second interval from this runner, below 40. Other
applications sharing the key must not consume its remaining headroom. Unsettled
in-flight state or ledger requires reviewed recovery, never an allowance reset.

## Deployment and preflight

New budget-v2 episode/analysis modules are forks of the exact v1 sources. Old
files, freeze, completed outcomes, reviews and allowances stay unchanged.
Amended assignment IDs/config hash change, but the same 900 scientific cells,
ELF hashes and relative schedule are preserved. Source snapshots and prospective
documents are archived. Candidate status is not a completed amendment freeze.

The prepared command performs full v1 pin verification, amendment identity and
allocation checks, affected offline tests/tokenizer admission, then one brief
analysis/oracle VM pair using a historical calibration ELF. It checks isolation,
target hashes, tool access and private correct/wrong oracle behavior. It does not
solve evaluation programs or dispatch API calls; an audit hook blocks external
network access. Host 6GiB startup remains advisory; physical OR commit headroom
below 256MiB for five seconds stops the owned worker tree. Hard preflight cap
3600 seconds, including 180 seconds export and 60 seconds diagnostic reserve.
Original failed/partial preflight files are retained; no automatic replay.

Long command is user-run and monitored with the supplied PowerShell viewer.
Passing offline checks can seal the prospective budget amendment; VM readiness
is a separate receipt. Current provider serving/admission and explicit spending
authorization remain separate. The deployment preparation command has no main
study launch option, never reads an API key, and cannot authorize Tier 1.
