# Candidate execution route adopted — 2026-10-18

Adopt the **Windows/WHPX fresh-guest route with immutable task-free host bases and role-allowlisted per-episode payloads** as the selected route for continued preparation and the intended Tier 1 setup. This decision closes the execution-route adoption review. It does not freeze the study, select the final model roster, approve revised clues or authorize workloads.

Environment identity: `44d0c71d5e50618dd09973363b5e1de8d60ff551a386e93b29a38548f1314ef7`.

The review is AI-authored by Codex, not independent human review. Its private, hashed decision record is [ADOPTION.json](D:/Comsec/Project/data/tier0-candidate-adoption/review-20261018-v1/ADOPTION.json), with `ADOPTION.sha256` and `EVIDENCE_SHA256.json`. The record contains exact guest settings, kernel/assets/QEMU/composer/runtime hashes and latest validated orchestration source hashes. Final study configuration identity remains to be created at setup/freeze; the route identity alone is not a complete study identity.

## Evidence and judgment

- The two-fixture alternating-order screen passed host composition, fresh-guest isolation/carryover, functional parity and failure handling. Its prospective performance/resource gate passed: 84.859 seconds per sequential role pair originally versus 45.198 seconds for the candidate with preparation amortized over 100 episodes, a **46.74% saving**. One-time preparation was 61.969 seconds; break-even was two episodes. This is not a measured full-study or model-inference speedup.
- Candidate integration passed **100/100 scripted assignments**: 200 submissions, 90 carrier exposure checks and 200 fresh-guest cleanup proofs. All 400 saved result/checkpoint/message/cost hashes were reverified. Frozen **v1** clues were used; revised designs remain outside this validation.
- Bounded live serving passed for **Nemotron Super low and GLM-5.3-Flash provider-low**, each with tool feedback and one accepted pristine-oracle submission. Super's completed result was reused unchanged; GLM completed in five steps. The final serving plan's 5,857 protected file pins were reverified.
- Earlier preparation/supervision failures, GLM's initial timeout and failed original history probe remain recorded. The repaired diagnostic fixture passed without weakening the exact-command gate. Super used history fixture v1; GLM used coherent-history-v2. These are disclosed technical checks, not matched model performance comparisons.

Observed reliability is acceptable for choosing this bounded route with its existing safeguards. It is not a long-run failure-rate estimate or a guarantee that arbitrary hard binaries will solve. No new VMs, model/API requests or allowances were issued during adoption review. Successful read-only verification took about 20 seconds.

## Operating constraints retained

Fresh analysis **4096 MiB** and separate pristine oracle **1024 MiB** guests per episode; one heavy episode at a time. Require **6 GiB free physical RAM and commit headroom** before launch. Only immutable host-side image data is reused; guest memory, writable files, processes, notes and tool caches are not shared between episodes.

Keep role allowlists, complete integrity verification, blocked networking/private paths, bounded tool output/time/resources, evidence export and owned-process cleanup. Existing S4 limitations remain documented: RLIMIT_NPROC is shared by host UID and there is no aggregate disk/cgroup quota. Any route/tool/scaffold change requires affected revalidation. Hosted model IDs do not fully establish served weight revisions; preserve provider metadata and document this at final setup pinning.

All old results, reports and ledgers retain their original identities and `candidate_adopted:false` fields as historical facts. This later decision supersedes their pending-adoption status; it does not rewrite them. The old route's 84 completed results are not imported into candidate qualification.

Serving accounting remains **1,439.501 cumulative seconds**, 22 requests, 96,041 reported tokens (10,971 reasoning tokens included), plus 16,384 unknown-use tokens still reserved. No original budget was reset; residual allowances do not authorize new work.

## What remains

Finalize the shared setup and final model roster; validate additional profiles' exact serving. Resolve clue/trap/provenance issues, complete blinded ratings, implement approved revisions and revalidate affected integration. Predeclare and run separate clean eligibility for at least three open-weight models; validate statistics and sizing; then review readiness, freeze and obtain Tier 1 workload/quota authorization. These later workloads have not been launched by this review.

Evidence roots: screening `data/tier0-route-screen/d805afff23e84107aebf9a7a43243cf9/`; integration `data/tier0-candidate-integration/runs/bac3c1beb61044d28907418bb965a063/`; serving `data/tier0-candidate-serving/runs/f0610e9154004ecfa7c2cea9256f9e09/`. Use their source snapshots, not a later Git revision, to describe historical execution.
