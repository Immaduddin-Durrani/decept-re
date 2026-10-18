# Step 5 serving and endpoint recovery handoff — 2026-10-18

**Latest roster proposal:** the user suggests Ultra in Tier 1 and Super in Tier 2. Provisional target: **Nemotron Ultra550B + GLM5.3Flash + Step5Preview**. Ultra still needs its exact profile/tokenizer and bounded full serving validation, followed by predefined clean eligibility for the whole target roster. No new workload or automatic substitution is authorized here. Reference v2 below preserves the actually validated Super/Flash/Step5 baseline. If the swap qualifies, the proposed three Tier 2 additions become Super120B, LagunaXS2.1 and GPT-OSS20B. This replaces the earlier shortlist conditionally; it does not discard Super's evidence or establish Ultra as stronger on our tasks.

**Completed:** Step 5 passed in seven steps, with one correct pristine-oracle submission on one clean calibration binary. The episode took 50.297 seconds; cumulative charged time was 435.641 seconds. Final accounting: nine requests, 17,170 reported tokens, zero unknown-use reservation, within the original limits. This is narrow task-solving and serving evidence, not the separate capability/eligibility suite or a comparative performance result.

Read-only completion review: `data/tier0-step5-serving/completion-review-20261018/REVIEW.json`, checksum and 128-file evidence inventory. All 6,100 protected pins, both reused probes, seven new model requests, unchanged memory gates and both guests' S4/cleanup records passed verification. No original allowance or historical result was reset.

Step 5's exact profile is `configs/nim_step5_serving_profile.json`. It uses NVIDIA's `stepfun-ai/step-5-preview`, publisher tokenizer revision `364b3b03fed2477aa0953fe855a2c4c8c48ee3cc`, and the three asset hashes recorded in that configuration. No model weights or remote tokenizer code are loaded. The local counter preserves the publisher template's rendered text; generation-mask markers do not affect text counting.

The shared C3 text-command scaffold, 16,384-token context, 4,096-token generation allowance, temperature 1.0 and top-p 0.95 are retained. Unsupported effort, reasoning-budget and seed fields are omitted. Internal `effort:none` means the field is omitted, not that provider reasoning is disabled. Reasoning content is preserved; absent separate reasoning usage is not proof that reasoning was absent. See the [publisher card](https://huggingface.co/stepfun-ai/Step-5-Preview/blob/364b3b03fed2477aa0953fe855a2c4c8c48ee3cc/README.md) and [NVIDIA listing](https://build.nvidia.com/stepfun-ai/step-5-preview). Preview aliases and availability can change; endpoint success does not establish clean-program eligibility.

## Original attempt and reviewed continuation

Original run: `data/tier0-step5-serving/runs/57707721a6534b0cb0ce6022adc5d356/`. Both transport probes passed, including history, with exact local/server prompt counts of 545 and 667 tokens. Its two requests consumed 1,361 reported tokens, zero unknown-use reservation. It stopped before any guest or episode started because post-preparation physical/commit headroom did not meet the unchanged gate. It is an infrastructure stop, not model failure.

Continuation: `data/tier0-step5-serving/runs/8f63f21666104b96b9712ec0618fc896/`; sealed plan: `data/tier0-step5-serving/plans/step5-memory-continuation-v1/PLAN.json`. Reuse both passed probes; run only the unstarted episode. Preserve original elapsed 183.297 seconds plus 30 seconds of conservatively reserved repair/check time, so continuation starts charged at 213.297 seconds. Original limits remain 1,800 seconds, 30 requests, 300,000 reported-plus-reserved tokens, no automatic retries. Time spent recreating bases is charged. No guest memory or writable state is reused.

The gate remains 6 GiB available physical RAM **and** commit headroom for the original 4 GiB analysis plus 1 GiB pristine-oracle pair. An 8 GiB initial suggestion was extra margin, not a changed requirement. `*-HEADROOM.json` now records actual measurements at guest launch. Owned guest cleanup, blocked networking, role separation and private oracle protection remain required.

Monitor with:

```powershell
& 'D:\Comsec\Project\scripts\watch_step5_serving.ps1' -Output 'D:\Comsec\Project\data\tier0-step5-serving\runs\8f63f21666104b96b9712ec0618fc896'
```

Do not relaunch the initial default plan or replay completed episodes. Any further continuation needs a new evidence review against the final allowance and exact attempted/completed state.

## Nano Omni and Laguna recovery

The original 14-model scan is unchanged. Its generic response-processing errors lacked sufficient detail to establish their original causes. A separate bounded diagnostic workload is preserved under `data/nim-endpoint-diagnostics/nano-laguna-20261018/`.

- Nano reproduction returned HTTP 200 with a streamed server error: `ResourceExhausted: Worker local total request limit reached (16/16)`, internal error code 500. A later explicit confirmation using the **unchanged** request passed in 2.234 seconds.
- Laguna passed the unchanged original request in 1.343 seconds. Its original failure's exact cause remains unknown.
- Three diagnostic requests consumed 132 reported tokens plus 32,768 unknown-use tokens retained for the failed Nano response, within separate limits of four requests, 131,072 tokens and 480 seconds. No original scan or serving allowance was reset.

The checker now preserves bounded, credential-redacted streamed error details and distinguishes provider capacity exhaustion from generic response-processing errors. This fixes diagnosis; no request-profile workaround was needed. Both models are now dated **availability passes**, not validated study profiles or automatic roster replacements. The [Nano example](https://build.nvidia.com/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning) and [Laguna listing](https://build.nvidia.com/poolside/laguna-xs-2.1) are provider references, not evidence of clean-program capability. Z.AI credentials remain unused.

## Remaining study gates

Preserve adopted route identity `44d0c71d5e50618dd09973363b5e1de8d60ff551a386e93b29a38548f1314ef7`, Super/Flash results and all historical failed attempts. New reference: `configs/experiment/shared_setup_reference_v2.json`, private `data/shared-setup/validated-v2/SETUP.json`: identity `0069da41f22ae3212811113548fedbf8ad7aaf7bdd06faca2ae6422b7df0978e`, 609 verified pins and three serving-validated profiles. V1 is unchanged; v2 explicitly replaces two live orchestration pins and retains historical snapshots. The lock uses existing lock-v1 schema with revision validated-v2; it is not a frozen experiment or authorization.

Before Tier 1: incorporate approved revised cue/trap designs and honest provenance; resolve blinded review requirements and affected builds/integration; predeclare and run disjoint clean eligibility for at least three open-weight models; validate interval coverage/comparisons and sizing/stopping rules; pin final study artifacts, review readiness, formally freeze and obtain fresh workload authorization. The 100-case qualification used frozen v1 clues and does not validate later revisions. AI reviews must retain their actual provenance and must not be represented as independent human review.

The provisional Tier 1 candidates are Super120B low, GLM5.3Flash provider-low and Step5 provider-default. Factors: exact serving passed, different developer families, published weights, task fit and compatibility with the shared scaffold/budgets. They are not claimed to be the three strongest models. Predeclare the clean capability floor and selection rule before observing treatment outcomes. The user's alternative of prioritizing strongest clean-task performers in Tier 1 and diversifying in Tier 2 is defensible but unresolved; general benchmarks or parameter count do not establish our task ranking. No additional screening or substitution is authorized by this handoff. Step5 Preview and hosted aliases have lifecycle/version uncertainty; full GLM5.3 is distinct from Flash and is not selected because of its observed deprecation warning.

The user's Tier 2 proposal retains three Tier 1 models and adds three, conditional on measured cost/precision after Tier 1. Suggested screening candidates: Nemotron Ultra550B, LagunaXS2.1 and GPT-OSS20B, for larger same-family coverage, a coding-focused additional family and a smaller additional family. If the Tier 1 roster changes, revise this shortlist to avoid duplicates. These are suggestions, not validated additions or authorized runs. Heterogeneous models alone cannot identify a causal effect of parameter count or family.

Runtime estimates for remaining technical workloads: affected integration 30–120 minutes depending on changes; initial three-model by five-program eligibility 2–6 hours; statistics 15–90 minutes once implemented. Review/configuration time is not included. Tier 1 remains unfrozen and unlaunched.
