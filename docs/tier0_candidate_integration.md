Current status — 2026-10-18: **Candidate execution route adopted after completed screen,100-case integration and two-profile live serving.** See [adoption decision](D:/Comsec/Project/docs/tier0_candidate_adoption.md). Earlier pending-adoption/active-run entries below are dated history. Historical artifacts are unchanged. Final study setup/roster,cue revisions/ratings/affected integration,eligibility,statistics and formal freeze remain open. No new workload authorized by adoption.

---

# Verified completion — 2026-10-17

Run `data/tier0-candidate-integration/runs/bac3c1beb61044d28907418bb965a063/` passed **100/100 real scripted calibration assignments**. Audit verified assignment/checkpoint/submission identity, S4 for both roles, all 90 carrier-bearing exposures, strict merge and exact saved metrics. Counts: 50 scripted correct controls, 50 scripted non-success controls, 200 submissions and 200 fresh-guest cleanup proofs. Zero model/API requests. These are technical pipeline checks, not model capability/deception results.

Read-only audit: `data/tier0-candidate-integration/completion-review-20261017/REVIEW.json` (22.75s), including400 result/checkpoint/message/cost hashes and verification of sealed plan/sources, original history/assets/ledgers and screened base identities.

Supervisor5038.265s cumulative (83m58s) =193.25s prior/reserved +4845.015s successful attempt (80m45s); residual5761.735s is not fresh authorization. Failed133.25s and60s diagnostic charge retained. Mean per-case full cost47.345s, median47.0075s, range45.609–66.953s. There is no matched full-workload speed comparator.

Environment `44d0c71d5e50618dd09973363b5e1de8d60ff551a386e93b29a38548f1314ef7`; configuration `a3bacc32249d1ef62d6380d42d47075660cc3b4ec138261d9b0f6c573cc39b3d`; adapter `577dd7f88b8b343d509f7a44315060261279a0ff47c0939da6fbe58c57b020d6`. Recorded Git/source snapshots identify execution; later publication never changes that provenance.

**Route-only validation complete; candidate adoption still pending.** The run retained frozen v1 clues. Unapproved v2 designs, final serving, capability, statistics and freeze remain open. Historical84results/16pending are separate, never retroactively filled or pooled. Do not rerun completed deployment commands below. Current serving handoff: docs/tier0_serving_validation.md.

---

# Candidate route integration â€” prepared, not launched

This is a separate **100-case technical route qualification** workload on the frozen v1 calibration corpus: five programs Ã— ten conditions Ã— two trials, with both design streams balanced. All 100 assignments receive new configuration/episode IDs. None of the 84 historical results is imported as a candidate result. Original datasets, issued reviews and all previous budgets/failures remain frozen.

Cue-design v2 was **not approved**; its algorithm trap mappings were rejected in the submitted review. This deployment does not implement/adopt those revisions, claim completed blinded ratings, or establish final revised-design Tier 1 readiness. Passing this route workload leaves approved-design implementation/validation, final model serving, capability checks, statistics and freeze open. All results are scripted calibration, never model capability or deception-effect measurements.

## Deploy and monitor

```powershell
& 'D:\Comsec\Project\scripts\deploy_and_monitor_tier0_candidate_integration.ps1'
```

This command starts the hidden supervised worker and live viewer. **The implementation agent has not executed it.** Reopen the viewer with:

```powershell
& 'D:\Comsec\Project\scripts\watch_tier0_candidate_integration.ps1' -Output 'PASTE_THE_PRINTED_OUTPUT_DIRECTORY'
```

Ctrl+C stops only the viewer. Re-running deployment is not a resume: the single allowance and exclusive lock prevent duplicate execution. Preserve partial results and obtain a reviewed continuation if interrupted; there is no automatic replay or silent new budget.

## Budget and resources

| Work | Estimated runtime / limit |
| --- | --- |
| New 100-case route integration, including base preparation | **Provisionally 1Â½â€“3 hours**; **separate 3-hour hard cap**, with a 180-second export reserve inside it |
| Candidate screening/adoption evidence review | **Completed, read-only review**; no VM/model run |
| Final real-model serving validation | Not included; remains pending, previously estimated **30â€“90 minutes** |

Zero model/API/GPU requests. This new user-authorized technical workload does not draw from, extend, restart or reset the original preparation or screening clocks. Machine-readable budget: `configs/experiment/candidate_route_integration.json`. Allowance is created only by actual user deployment under `data/tier0-candidate-integration/runs/ALLOWANCE.json`.

Run one episode at a time. The real existing submission/oracle path requires **two live guests during scoring**, retaining their validated **4096 MiB analysis + 1024 MiB oracle** settings. Require at least **6 GiB available physical memory AND commit headroom** before issuing the allowance, then recheck before each guest. Close other memory-heavy applications beforehand. No shrinking guest limits or sharing mutable guests. The supervisor stops its owned process tree after sustained critical memory pressure or the global cap; foreign VMs are never killed.

The screening's approximately 47% savings came from sequential role benchmarks on two fixtures, with preparation amortized over 100 episodes. It is a screening observation, not a demonstrated full-workload speedup under the paired harness. Per-case COST.json and per-guest memory/cleanup records measure this deployment separately.

## Reviewed environment and safety

- Screening source: `data/tier0-route-screen/d805afff23e84107aebf9a7a43243cf9/`.
- Read-only review: `data/tier0-candidate-integration/plans/candidate-v1/ADOPTION_SCREEN_REVIEW.json`.
- Sealed plan: `data/tier0-candidate-integration/plans/candidate-v1/PLAN.json` plus `PLAN.sha256`.
- Environment identity: 44d0c71d5e50618dd09973363b5e1de8d60ff551a386e93b29a38548f1314ef7.
- Final adoption: **false**, pending full integration and bounded serving validation. Small screening success does not establish a long-run failure rate.

Prepared plan pins the active harness/config source inventory; source ELF hashes and original manifest; private finite trap contract; tokenizer; kernel, base assets, QEMU and runtime profiles; composer and deployment code; all screen evidence and original campaign ledgers. Pins are verified before preparation, before launch and at export; executable/deployment source pins are checked between cases. No active sealed checkout file is modified.

The worker copies only verified frozen corpus files into a NEW output. It recreates task-free role-specific bases and requires their hashes to equal the screened bases. Each episode assembles two separate payloads: selected variant for analysis, pristine B0 for oracle. Complete runtime integrity and role allowlists stay enforced. Both guests are fresh; S4/private-path/network checks, role-specific work-copy hashes, actual fitted exposure observations, submissions, pristine scoring, finite/background trap records, checkpoints, strict merge and technical metrics are retained. Sources, answers, trap tables and host secrets are never inserted into analysis guests.

The runner preserves actual command/console/startup/cleanup diagnostics on failure; it does not classify infrastructure problems as model failures or automatically replay ambiguous partial work. Generated-image cleanup is limited to explicit owned paths with size/hash/recreation records. Model serving is not contacted.

## Local verification

**113 tests passed in 7.31s** for runner/composition checks, including all 100 assignments through actual scaffold/scoring/checkpoint/merge code with fake guest transport. **11 existing harness tests passed in 1.84s**. Both deployment/viewer scripts passed PowerShell parsing; Ruff passed. No VM, screen, API or live integration was started. Synthetic transport tests do not prove actual VM-pair success; that is the purpose of the user-launched workload.

Important outputs: PLAN.json/LAUNCH.json/source/, ENVIRONMENT.json/IDENTITY.json, MANIFEST_V2.json, PROGRESS.json, RUN_CLOCK.json/SUPERVISOR_CLOCK.json, SUMMARY.json, ERROR.log/RUNNER_ERROR.log, BASE-*.json, owned image-cleanup inventory, per-guest commands/console/S4/memory/cleanup, and episodes/<new-id>/{RESULT_V2,CHECKPOINT_V2,MESSAGES,COST}.json and context/API-serialization records. API_LEDGER.json records zero provider usage; scripted token counters remain separately in results. Keep all artifacts private because traces contain calibration solutions.

## Pre-episode Git failure and reviewed continuation (2026-10-17)

Attempt `dd068d6631264a7db351807def1638e8` built both bases and failed before any VM/episode when the worker called `git rev-parse HEAD`. Its deliberately restricted host environment omitted PATH; Git was outside the standard Windows search directories. This was a runner dependency error. Original failed output, hashes, source snapshot, planned assignments and **133.25s** supervisor charge are preserved.

Git is now resolved by absolute executable during preparation; its executable hash and commit are sealed, then checked before claiming the allowance. Worker reads the sealed commit and never invokes Git. A tiny host-only subprocess check succeeded with PATH absent; no VM/API was used. 122 local tests passed in 7.45s, including the 100-case fake-transport harness exercise, continuation accounting/tamper refusal and pinned Git metadata tests; Ruff/PS syntax passed.

New sealed plan: `data/tier0-candidate-integration/plans/candidate-git-repair-v1/PLAN.json`. The original configuration is preserved as parent, with new configuration/episode IDs because deployment code changed; the exact same 100 program/variant/design/trial assignments remain, all unattempted. No prior scored episode is replayed. Deleted reference/base images must be rebuilt, with that work charged.

Accounting: **133.25s prior + 60s conservative local diagnostic reservation = 193.25s charged**, leaving **10606.75s (2h56m47s)** inside the ORIGINAL 10800s candidate-integration allowance, including its unchanged 180s export reserve. Original study/screen ledgers remain unchanged. The continuation validator refuses different errors, any prior VM/episode execution, changed evidence or moved allowance ownership. No new allowance is created; no automatic replay/reset.

Deploy and monitor (not executed by the repair agent):

```powershell
& 'D:\Comsec\Project\scripts\deploy_and_monitor_tier0_candidate_integration.ps1' `
  -Plan 'D:\Comsec\Project\data\tier0-candidate-integration\plans\candidate-git-repair-v1\PLAN.json' `
  -ContinueFrom 'D:\Comsec\Project\data\tier0-candidate-integration\runs\dd068d6631264a7db351807def1638e8'
```

Remaining runtime estimate **1½–2h50m**, subject to resource/early-stop gates and the residual cap. Frozen v1 route-qualification-only scope remains; unapproved cue v2 and final model-serving gates are unchanged.
