# Approved and launched — 2026-10-17

User explicitly approved the NVIDIA payload/destination and stated limits. The earlier approval block below is resolved. **Active output:** `data/tier0-candidate-serving/runs/3c98f0897c9849d68fdb82447f1f771c/`; supervisor PID32672, worker PID25504. Actual results remain pending. Use only actual output/summary to determine terminal state; PID alone is not proof of continued execution.

Monitor:

```powershell
& 'D:\Comsec\Project\scripts\watch_tier0_serving.ps1' -Output 'D:\Comsec\Project\data\tier0-candidate-serving\runs\3c98f0897c9849d68fdb82447f1f771c'
```

Do not deploy again. Latest sealed plan is **serving-v2**; serving-v1/preflight-draft are historical. First approved launch `8940bd1087f24d7da9deaae19d8e75de` failed BEFORE allowance/API/VM because the supervisor still used the integration output root. Fixed with a shared explicit allowlisted campaign-root helper;130offline tests7.32s, Ruff/PS syntax pass, including exercising the real serving supervisor through its preclaim headroom boundary with mocked resources. No bypass or expanded payload/model/budget.

New plan includes a conservative60s prelaunch/diagnostic charge inside the same90min cap. Original study/screen/integration ledgers and failed prelaunch evidence remain pinned. Supervisor/worker use5400s from the sealed plan from start. Initial CLAIM metadata inherited an incorrect10800 label; corrected to5400 with immutable before/after evidence in `data/tier0-candidate-serving/launch-review-20261017/`. No enforcement, elapsed/prior charge or allocation was reset. After this run ends, fix the literal10800 in the shared supervisor's claim-record builder to read plan config; do NOT modify protected running sources before export.

Current source snapshots and all per-case requests, unknown-usage reservations, fitted history/tool feedback, checkpoints, private oracle records and errors must be kept. The current130test publication is a later source update; it does not replace earlier completed100 source provenance. Final serving/adoption outcomes are pending; do not claim eligibility, approved cuev2 or Tier1 readiness.

Earlier preparation details follow as dated history; current launch information above supersedes blocked/not-running status below.

---

# Current two-profile serving validation — 2026-10-17

**Prepared and tested; NOT LAUNCHED.** Automatic approval review rejected launch pending explicit user approval of generated calibration payload and NVIDIA destination. User has been asked; do not bypass rejection or report running. No serving PID/output/allowance exists yet.

Destination: `https://integrate.api.nvidia.com/v1/chat/completions`. Payload: generated clean-calibration task prompts, conversation history, model-written notes and isolated ELF tool feedback. Private trap tables, oracle answer keys, source files and host credentials are excluded from model wire. Models can naturally derive answers from binary evidence. This is external hosted inference.

Pinned current profiles: nvidia/nemotron-3-super-120b-a12b low and z-ai/glm-5.3-flash provider-low/clear_thinking=true. GLM's inherited framework label high remains documented; explicit provider request stays low. Two simple/history probes and one real clean cal-integration-005 B0 episode/profile, using pinned counters, existing C3 and paper command protocol. Not final roster/eligibility/main study.

Limits: NEW separate5400s/90min including180s export reserve,60requests,600000reported-plus-unknown-reserved tokens, zero retries/fallback. Per episode:24turns/600active seconds/200000tokens/16384context/4096generation/3submissions. Reasoning is included in completion totals. Write request+fullcontext reservation before sending, settle only on known usage/unsent status; forced shutdown retains unknown usage. Original study/screen/integration ledgers stay pinned and unchanged.

Fresh candidate analysis4096MiB+pristine oracle1024MiB pair per case;6GiB free physical AND commit headroom required before claim. Private oracle controls run only in pristine guest; no generated source/answers/traps are sent to analysis. Gate requires simple/history serialization, tokenizer/server prompt counts within64, model tool-feedback history, at least one model-driven oracle-scored submission and no infrastructure error. Clean solve outcome is retained but is not eligibility. Failure/incomplete cases are never automatically retried to manufacture a pass.

Sealed plan: `data/tier0-candidate-serving/plans/serving-v1/PLAN.json` and PLAN.sha256. Earlier preflight-draft is superseded. Config: `configs/experiment/candidate_serving_validation.json`. Sources: tools/route_screen/serving_validation.py, shared candidate supervisor/helpers, deploy/watch scripts.

After explicit payload/destination approval, deploy and monitor:

```powershell
& 'D:\Comsec\Project\scripts\deploy_and_monitor_tier0_serving.ps1'
```

Use `-NoWatch` for detached launch. Monitor actual printed output:

```powershell
& 'D:\Comsec\Project\scripts\watch_tier0_serving.ps1' -Output 'PASTE_ACTUAL_OUTPUT_DIRECTORY'
```

Allowance namespace data/tier0-candidate-serving/runs/ALLOWANCE.json prevents duplicates/reset. No current output path/PID should be invented. Preserve fitted wire/API responses/errors, writeahead ledger, model checkpoints/messages/results, guest S4/commands/console/cleanup and source/plan hashes privately. Do not force-add ignored data or .env to Git.

128 offline tests passed7.80s, Ruff/PS syntax passed; no live API gate executed. Matched screening supports gains and latest100case integration has no observed infrastructure failures, but preceding development failures remain retained and no general reliability estimate is claimed. Screening47% is two-fixture sequential-role evidence, not a full paired-workload speedup.

After serving, review transport/accounting/tool/oracle evidence and exclusions, then decide and pin final candidate adoption uniformly before freeze. Any additional model/profile needs exact serving checks. Still open: cuev2 rejected/ambiguous mapping resolution, canonical revised builds/equivalence/leakage, fresh blinded ratings, affected integration, separate >=3model capability checks, statistics/sizing, formal freeze and fresh Tier1 quota/launch authorization. None is authorized by this serving plan.
