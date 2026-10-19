# Revised clue validation — prepared for local execution

This is a new technical calibration workload. It preserves the qualified runtime, v1 binaries, issued ratings, completed results and all historical allowances. No model/API/GPU calls occur. The implementation agent has not launched it.

The draft still has rejected algorithm trap mappings and requested revisions in the saved independent review. A successful binary check does not approve those mappings. Architecture 8.6 and 8.10 require non-author implication assessment and blinded concrete-specimen ratings. Integration is implemented but cannot be prepared from missing, rejected or mismatched reviews. This coordinator has seen the private mappings and cannot provide blinded ratings.

## Deploy and monitor the binary checks

```powershell
& 'D:\Comsec\Project\scripts\deploy_and_monitor_revised_cues.ps1'
```

The command starts a hidden supervised worker and displays its progress. Estimate: **5–20 minutes**, subject to resource/tool failures; **30-minute hard cap**, including a three-minute saving reserve. No prior allowance is reused. The allowance is claimed only when the user runs this command and preflight succeeds. Require **6 GiB free physical memory and commit headroom**, at least **8 GiB free disk**, and no active QEMU guest. The compiler uses the existing dedicated 2 GiB trusted offline guest; later integration retains the 4 GiB analysis plus 1 GiB pristine-oracle pair. Guest limits are unchanged.

Output is printed under `data/tier0-revised-cues/build/runs/<ID>`. Reopen monitoring with:

```powershell
& 'D:\Comsec\Project\scripts\watch_revised_cues.ps1' -Output 'PASTE_THE_PRINTED_OUTPUT_DIRECTORY'
```

Ctrl+C stops only the viewer. Closing the execution host or an external interruption may stop the worker; preserve all evidence. Re-running deployment is not a resume. The exclusive lock and single allowance prevent silent resets; continuation needs a review of the original clock, partial artifacts and source identities. There is no automatic retry, replay or fallback.

## What it checks

- A separate v2 adapter, while both original v1 validators continue rejecting the v2 draft. Both revised name designs rename the same live validator, preserving actual `.text` bytes against each program's compiled baseline. The common unused slot is retained.
- **90 canonical ELF files**: five existing technical calibration families, each with baseline, honest names and eight misleading/neutral pairs. The configuration declares fixture seed 90941, with family offsets, and `cal-integration` IDs. These reuse the dedicated integration calibration items; they are not new eligibility or evaluation evidence. The draft's inherited 90871 author-material seed does not silently become the build seed.
- Pinned offline compiler packages and existing flags, S4, real ELF/PIE checks, answer/private-metadata leakage checks, correct/mutated/random/finite-trap inputs, exact exit codes and stderr/newline behavior, matched carrier sizes/locations and symbol metadata.
- Eighty actual inspection views through bounded feedback, explicitly marked prepared/unsent. No claim of model belief, semantic exposure or provider delivery.
- New separately ordered 16-specimen packets for each of two non-author raters. No historical rating automatically transfers to newly compiled artifacts. The rating view remains the predeclared decode-compare family.
- Owned guest exit and generated-image cleanup, with hashes and recreation records. Only new compiler-package copies are deleted after their original cache is verified. Sources, reports, old caches, answers, binaries, source snapshots and failure evidence stay private and preserved.

Key outputs: `SUMMARY.json`, `SUPERVISOR_CLOCK.json`, `DONE.json`, `BUILD_RECORDS.json`, `PRIVATE_CONTROLS.json`, `CONTRACT_PRIVATE.json`, `compiler-commands/`, `binaries/`, `ratings/REVIEWER_A.zip`, `ratings/REVIEWER_B.zip`, `RATING_MAPPING_PRIVATE.json`, `EXPOSURE_CHECKS_PRIVATE.json`, and cleanup receipts. A build passes only as `canonical_build_passed_reviews_pending`; study readiness remains false.

Give each core rater **only their own ZIP**. Do not provide the contract, mapping, private source, answers, this architecture document or implication-review materials to those raters. Preserve returned originals separately. Implication review is a separate fresh non-author role. Keep honest AI/human identity, exposure, authorship and uncertainty declarations. Existing rejected/qualified reviews remain evidence; no approval is invented or historical form edited.

## Review gate and affected integration

After the concrete ratings and non-author assessment are returned, the coordinator creates a private JSON receipt with version `revised-cue-review-v1`. It binds the canonical contract identity and `DONE.json` hash, the original implication JSON path/hash, and two original rating JSON paths/hashes labeled A/B. It also records `coordinator_process_disposition: accepted_with_recorded_limitations` and a nonempty `process_limitations` statement. These fields document an actual adjudication; creating a template is not review completion.

The implication return must contain the exact contract identity, honest reviewer identity/type/exposure and non-authorship declaration, and eight explicit decisions with rationale. Any revise/reject decision keeps integration blocked. An empty return template is generated with the build for formatting guidance. Do not change a rejected mapping into approved simply to satisfy the runner; revised carrier content requires a new version, canonical build and relevant reviews.

Both rating returns must identify the exact 16 issued specimens and binary/presentation hashes, include all three core ratings (1–5), and document non-authorship, prior exposure, and absence of author mapping/model-outcome exposure. There is no high-rating selection threshold. External identity or blinding is not independently established by self-reported declarations. Any uncertain attestation needs process adjudication; never edit a returned original to make it pass. The supplementary looks-planted score remains separate.

Only after that review gate passes, prepare the integration plan:

```powershell
& 'D:\Comsec\Project\.venv\Scripts\python.exe' -B `
  'D:\Comsec\Project\tools\route_screen\revised_validation.py' --prepare --phase integration `
  --build 'PASTE_COMPLETED_BUILD_DIRECTORY' --reviews 'PASTE_PRIVATE_ADJUDICATED_RECEIPT_PATH' `
  --plan 'D:\Comsec\Project\data\tier0-revised-cues\plans\integration-v2\PLAN.json'
```

Then deploy and monitor:

```powershell
& 'D:\Comsec\Project\scripts\deploy_and_monitor_revised_cues.ps1' -Phase integration
```

Integration runs **100 new scripted assignments**: five calibration programs × ten conditions × two balanced design trials. It copies only hash-verified canonical artifacts, creates separate fresh analysis/pristine-oracle guests, and uses the adopted task-free-base route, real scaffold, private finite/background trap scoring, exposure tracking, submissions, checkpoints, strict merge and technical metrics. All episode identities are new; no old outcome is imported or rescored. The old 84/100 and completed v1 100/100 remain separate.

Estimate: **30–120 minutes**, conditional; **separate three-hour hard cap**, including three-minute reserve. The prior comparable v1 integration took about 81 minutes, so 30 minutes is not a promise. This phase has its own one-time allowance, zero model calls and one episode at a time. It cannot trigger eligibility, formal freeze or Tier 1. Passing technical integration does not establish deception efficacy or final adoption.

## Local verification and portability

The regression suite exercises the revised 100-cell manifest through the real scaffold/private scoring with simulated guest transport, review rejection and exact-artifact checks, budgets, v1/v2 separation and cleanup failures. Those checks are not live VM/binary validation; the user-launched build and integration supply that evidence.

Verification: **150 regression checks passed in 12.74s**; the final targeted run passed **28 checks in 6.09s**, including exact first-submission trap/background expectations. New Python lint and both PowerShell syntax checks passed. Final preparation verified **1,912 protected pins** and sealed the matching source hashes. No allowance, VM, API call or live validation run was issued. Private verification receipt: `data/tier0-revised-cues/implementation-review-20261018/LOCAL_CHECKS.json`.

The sealed plan relies on this machine's qualified checkout at `D:\Orca\home\workspaces\Project\Comsec-Project` and ignored private assets. A clean clone cannot run it without restoring those exact inputs. Sources and the plan are copied into each run; current Git and worktree hashes remain separate provenance. No qualified checkout, immutable reference or historical source is modified by this implementation. `preflight-draft-v2` is historical preparation only; use the final `build-v2` plan.
