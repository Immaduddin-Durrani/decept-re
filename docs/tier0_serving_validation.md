Current status — 2026-10-18: **Candidate route adopted; Super, GLM Flash and Step5 passed serving.** Step5 completed7steps/1correctsubmission;435.641originalchargedseconds/9requests/17170tokens. Both probes reused,6GiB gate retained. [Step5 completion/handoff](D:/Comsec/Project/docs/tier0_step5_serving.md), [adoption decision](D:/Comsec/Project/docs/tier0_candidate_adoption.md), [referencev2](D:/Comsec/Project/configs/experiment/shared_setup_reference_v2.json). Entries below are history; original artifacts unchanged. Final eligible roster,cue revisions/ratings/affected integration,eligibility,statistics and freeze remain open. No new workload authorized.

---

# GLM history-fixture repair — 2026-10-18

**Launched:** supervisor PID27828; worker process verified, original5400s claim with986.923s carried forward. Output `data/tier0-candidate-serving/runs/f0610e9154004ecfa7c2cea9256f9e09/`. Outcomes pending. Memory passed7.02GiB free/14.15GiB commit headroom; no existing QEMU guests. No duplicate launch or protected source edits while active.

```powershell
& 'D:\Comsec\Project\scripts\watch_tier0_serving.ps1' -Output 'D:\Comsec\Project\data\tier0-candidate-serving\runs\f0610e9154004ecfa7c2cea9256f9e09'
```

Run `386ef9479a854ba1903c89f5fb08795f` stopped after GLM's valid JSON continued triage instead of the exact echo command. Simple probe passed; both requests responded in roughly5s. No GLM guest/episode started. The old history used a vague initial user task and merged tool feedback with the echo instruction through the intentionally unchanged adapter.552local/server tokens and zero dropped rounds rule out history truncation; the model's internal cause cannot be determined. The old failure remains recorded.

Versioned **coherent-history-v2** supplies an explicit two-step diagnostic task, matching assistant action and a clearly marked next-request boundary. Exact `printf probe` acceptance remains; old triage commands are still rejected. Actual study SYSTEM_V2/C3/adapter/parser/model settings are unchanged.635local prompt tokens fit the existing limits.145offline tests passed13.50s; Ruff passed. No diagnostic API/VM calls. Super's passed original v1 history is retained; GLM's new fixture version is disclosed, not treated as a matched comparison.

Only pending GLM history and the original unstarted episode are authorized. Reuse Super and the passed GLM simple check (523prompt/12completion tokens). Original allowance:5400s including180export,60requests,600000reported-plus-reserved tokens. Carry926.923s+60diagnostics=986.923s;4413.077s left. Seed16requests/81875tokens/10799reasoning(subset)/16384unknown reservation. No automatic retry/fallback, dropped reservation or cap reset. Same180s request and600s episode limits.

Sealed plan: `data/tier0-candidate-serving/plans/glm-history-continuation-v1/PLAN.json` (+sha256). Explicit predecessor `386ef9479a854ba1903c89f5fb08795f` required; old plans must not be redeployed. Diagnostics under `data/tier0-candidate-serving/glm-history-diagnostics-20261018/` contain LOCAL_CHECKS and exact revised wire. Failed history/requests remain pinned and are copied under new GLM case/prior-api. Launched after user freed memory and unchanged6GiB gate passed; actual output/monitor command above. Claim uses the original allowance with all prior spending, not a new allowance.

All prior Tier1 design/review/integration/eligibility/statistical/freeze gates remain. Entries below are dated history, superseded by this entry.

---

# GLM-only reviewed continuation — 2026-10-18

**Launched:** supervisor PID33408; output `data/tier0-candidate-serving/runs/386ef9479a854ba1903c89f5fb08795f/`. Worker process and original5400s claim/prior752.657s verified. Sealed plan `data/tier0-candidate-serving/plans/glm-continuation-v1/PLAN.json` (+sha256). Outcomes pending; do not relaunch. Launch receipt in diagnostics folder/CONTINUATION_LAUNCH.json. Do not edit protected deployment sources while running.

Monitor:

```powershell
& 'D:\Comsec\Project\scripts\watch_tier0_serving.ps1' -Output 'D:\Comsec\Project\data\tier0-candidate-serving\runs\386ef9479a854ba1903c89f5fb08795f'
```

The earlier run `3c98f0897c9849d68fdb82447f1f771c` stopped. Super passed its two transport checks and real episode (11 steps, one accepted submission); its complete case is preserved and reused byte for byte. GLM timed out on its first simple probe after180.12s, before any GLM guest/history check. No HTTP headers or response arrived. Saved evidence cannot distinguish backend queue/generation delay from a network stall. No retirement or invalid-payload HTTP error was observed.

Offline checks reproduced the pinned523-token count and provider-low/clear_thinking profile. Historical Flash probes took112.469/112.547s.140 offline tests passed15.92s; Ruff and PowerShell parsing passed. No extra diagnostic API calls or guests. Private `data/tier0-candidate-serving/glm-timeout-diagnostics-20261018/LOCAL_CHECKS.json` records details.

User authorized only GLM's pending simple/history probes and one originally assigned episode. Original5400s/60requests/600000reported-plus-reserved tokens remain, including180s export. Carry692.657s plus60s local diagnostics reservation =752.657s;4647.343s remaining. Seed14requests/80754reportedtokens/10799reasoning(subset)/16384unknown reservation. No dropping unknown usage, resetting caps, rerunning Super, automatic retries or fallback. Request cap180s unchanged; caller185s fixes a misleading episode-timeout label. Both fresh role guests and all task/model/C3 settings remain pinned.

A sealed continuation plan must match the predecessor, complete evidence inventory and allowance hash before launch. Only orchestration sources change; historical source snapshots remain immutable. Completed Super files are copied and hash checked; only GLM is sent to the provider. Original approved NVIDIA payload/destination remains the same. Old serving-v2/default plan must not be redeployed. Actual continuation plan/output and launch status will be recorded here after preparation.

Final serving/adoption, final model roster, eligibility, revised cue review/integration, statistical validation/sizing and Tier1 freeze remain separate gates. Earlier dated entries below are historical and superseded where inconsistent.

---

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
