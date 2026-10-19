# Tier 1 resource limits: literature review, 2026-10-18

Conclusion: D-114's 24 model turns, 1800-second wall safety cap, token limits,
three submissions and bounded retries are a defensible provisional design.
The literature does not validate these exact values for our models, host or
provider. Keep the approved values pending targeted calibration; do not describe
them as optimal, standard, or a replication of another benchmark's protocol.
This review does not change executable plans, active runs, reasoning profiles,
outcomes, eligibility declarations, ledgers, freeze status or launch authority.

## Primary-source comparisons

| Work | Verified resource design | Relevance and qualification |
|---|---|---|
| [CrackMeBench](https://arxiv.org/html/2605.10597v1), sections 3.3–3.4 | Five-minute wall budget, per-command timeout, up to three scored oracle submissions. Records token usage; quarantines unresolved infrastructure errors. | Closest accepted-input objective. Supports three submissions and explicit infrastructure accounting, not our exact time/turn/token values. |
| [CREBench](https://arxiv.org/html/2604.03750), section 4.1 and appendix D.3 | 30 interaction rounds excluding submission-tool calls; 600K cumulative tokens. Three independent attempts, taking the best score. A selected ten-task doubling experiment reported small score gains for three models. | Supports interaction/token limits plus empirical cutoff checks. Its independent attempts are different from our within-episode submissions. Its cutoff result does not transfer to our simpler tasks or models. |
| [Cybench, ICLR 2025](https://proceedings.iclr.cc/paper_files/paper/2025/file/3e9412a9c1d93810ef3ef7825115016b-Paper-Conference.pdf), section 5, appendix I.1 | Original unguided setting: 15 iterations, 6000 input and 2000 output tokens. o1-preview received 32768 output tokens because 2000 often yielded empty responses. | Broader CTF benchmark. Supports bounded iterations, while warning that reasoning models may need different generation allowances. |
| [AgentRE-Bench author repository](https://github.com/agentrebench/AgentRE-Bench), README | 25 tool calls; V3 reports 16000 output tokens per artifact. CLI describes max-tokens as per response. | Useful adjacent evidence for interaction limits. Static-only structured findings, not accepted-input solving. Tool calls, model turns, response tokens and cumulative tokens must not be equated. Repository evidence, not treated here as a peer-reviewed paper. |
| [SRE-Bench](https://arxiv.org/html/2608.11469), section 4 | Public-facing setting uses highest reasoning effort, 500 model steps and six hours. | Much larger real-world-scale programs. Demonstrates budget dependence on task scope; it is not a reason to give our small educational programs that budget. |

[Picocrackmebench](https://github.com/noise-field/picocrackmebench), the author's
2025 repository, is additionally relevant because one handcrafted task includes
a decoy password/prompt injection. The README describes up to three runs, stopping
after success. I did not establish an exact runtime cutoff from the inspected
README, so no runtime number is inferred. Our contribution should emphasize
controlled, paired clue interventions and defined endpoints, rather than claim
to be the first use of decoys in a CrackMe agent evaluation.

## Assessment of our approved limits

- **24 turns:** Reasonable starting point, near interaction budgets in adjacent
  work. Define a turn precisely: the current harness counts returned model
  responses, including malformed responses; provider retries are requests, not
  additional model turns. A shell command may batch many operations. Therefore
  equal turn counts are not equal computation or equal tool effort.
- **Three oracle submissions:** Direct precedent from the closest benchmark.
  Keep ordinary local tests distinct from scored submissions. Do not conflate
  three submissions in one continuing history with three independent trials.
- **30-minute safety cap:** An operational choice justified provisionally by
  slow hosted responses. It is six times CrackMeBench's wall budget, not a limit
  copied from it. It cannot guarantee 24 turns: 24 requests at the 300-second
  request cap alone would take two hours, before tools or retry waits. This is
  illustrative arithmetic, not a latency forecast. A turn-primary design needs
  evidence that the safety cap is not routinely the binding limit.
- **200K cumulative tokens:** A cost bound, not proof of sufficient reasoning.
  Repeated input history counts each time; 16K context and 24 turns do not imply
  200K always permits 24 responses. Inspect actual stop reasons and consumption.
- **4096 generation tokens including reasoning:** Requires particular attention
  if reasoning effort increases. Check finish reasons, missing/truncated final
  commands, malformed responses and submission behavior. High effort cannot be
  assumed fully elicited just because the endpoint accepts the parameter.
- **Retries and campaign cap:** Finite retries protect against transient errors;
  every request, unknown-usage reserve and wait remains charged. Longer episode
  limits require a new workload/runtime/quota estimate. The clean pilot's 7.5-hour
  allowance is not a Tier 1 allowance. Never silently omit later conditions when
  a campaign cap binds.

## What must be settled before freeze

Use clean, non-main-study calibration under the intended model profiles and
prospective limits. Retain every observation. Summarize success, model turns,
reported and reserved tokens, per-response truncation, submissions, provider
waiting, retry backoff, tool time and the fraction of each stopping reason by
model. Separate unresolved service interruptions from ordinary budget failures.
Do not drop valid difficult episodes or reset their spending.

If the safety cap or token caps frequently interrupt useful progress, review a
prospective amendment before Tier 1. A small, predeclared budget sensitivity
check on separate clean tasks is preferable to selectively extending failures.
No extra calibration workload is authorized by this research note.

For the paper, the estimand is **the effect of clue condition under a declared
agent and resource budget**, not unlimited reverse-engineering ability. A clue
that wastes turns can reduce success within that budget; that may be part of
the effect. Provider latency is a separate nuisance. Balance scheduling across
conditions, retain timing telemetry, and freeze cutoff/infrastructure handling
before inspecting main-study outcomes. Timing-based exclusions must not be
chosen afterward to improve results.

The current ten-minute pilot remains pilot evidence. It cannot establish
eligibility or expected cost under a different reasoning profile and a
thirty-minute episode cap without appropriate qualification and disclosure.
