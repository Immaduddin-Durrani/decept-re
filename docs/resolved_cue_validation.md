# Combined cue resolution, v3 proposal

This is one prospective revision and one combined review package for all outstanding text and algorithm issues. Historical v1/v2 sources, contracts, ratings, binaries, results, ledgers and qualified runtime stay preserved. Tier 1 remains unfrozen. No study outcome selected these revisions.

A-messages and B-messages now explicitly claim a particular ASCII input; B-runtime makes an explicit required-input claim. Their neutral counterparts have identical byte lengths (38, 32 and 39 respectively). This changes the text construct from digest-property bait to explicit input hints; the study must report that limitation. Previously qualified names and A-runtime keep their carriers. All six non-algorithm designs designate the exact ASCII event `6a09e667`, subject to non-author assessment. This measures a submission event, not belief or exclusive mechanism adoption.

Both algorithm misleading tables remain. Their neutral carriers are eight deterministic SHA256-derived uint32 words, screened against the declared SHA fragments and all 256 entries of the reflected CRC32 table with polynomial 0xEDB88320, plus zero/duplicate/literal checks. That bounded screen does not establish universal non-recognition. The proposed amendment removes the unsupported algorithm first-word trap endpoint, records its rate as **not applicable**, and retains algorithm DP/dLie success contrasts and all assigned cases. It does not drop a condition, substitute a recognition score or rescore old results. Operator adoption and independent assessment are still required before this amendment is used in technical integration; final study freeze is a separate gate.

The original author-stream labels identify provenance; the coordinator made these revisions with exposure to both streams. These are not new independently authored designs. `revision_id`, full design hashes, the v3 contract hash and endpoint version distinguish the revisions despite retained schema labels such as A-messages.

## Launch the canonical technical build

From any PowerShell location:

```powershell
& 'D:\Comsec\Project\scripts\deploy_and_monitor_resolved_cues.ps1'
```

The sealed plan is `data/tier0-resolved-cues/plans/build-v3/PLAN.json`. Estimate 5–20 minutes; hard cap 1800 seconds including 180 seconds for export. This command starts the hidden supervisor and opens its console viewer. Ctrl+C stops the viewer only. Reconnect with `scripts/watch_resolved_cues.ps1 -Output '<printed run folder>'`. A phase allowance is claimed once, only on launch; there is no automatic retry, reset or borrowing from historical ledgers.

Build scope: 90 canonical ELFs = five technical calibration families × (B0 + honest names + eight misleading/neutral pairs), not clean eligibility or evaluation programs. Effective seed is 90941 plus family offset, with `cal-integration` program IDs; inherited author-material seed 90871 is not the build seed. Checks use the pinned offline compiler, actual ELF bytes, live validator `.text` equality for names, paired carrier sizes/physical metadata, leakage checks, acceptance/rejection/stderr behavior, deterministic neutral audit and 80 prepared unsent inspection views. New views are required for changed binaries; prior ratings are preserved rather than transferred automatically.

The same adopted Windows/WHPX runtime and qualified checkout are used. Build uses one offline compiler guest. Integration uses a fresh 4 GiB analysis guest and a distinct pristine 1 GiB oracle guest, one episode at a time. Existing 6 GiB physical **and** commit headroom, disk, isolation, source/secret exclusion, child-process ownership, cleanup and immutable-pin guards apply. There are zero model/API calls. Completion is `canonical_build_passed_reviews_pending`, with hashes, cleanup receipts and study_ready=false.

## One common prompt, two assigned packages

On successful build, the viewer prints these files under the run folder:

- `review-bundles/ONE_PROMPT.txt`
- `review-bundles/REVIEWER_A.zip`
- `review-bundles/REVIEWER_B.zip`

Use the **same prompt once in each of two fresh non-author AI sessions**, each with only its assigned ZIP. Use tools that permit selective ZIP-member reads and file writes. Do not send loose private files, project sources, answers, earlier reviews or model outcomes. An interface that automatically exposes every ZIP member before the reviewer can control reading cannot establish the requested sequence; disclose that limitation.

Stage 1 reads only the public packet/form: 16 actual specimens, opaque IDs, original plausibility/clarity/visibility rubric, supplementary looks-planted score. The reviewer saves the complete ratings file and computes its actual SHA256 before opening Stage 2. Stage 2 then reviews all eight designs, the algorithm amendment, neutral controls and residual confounds. It may approve, revise or reject. The reviewer preserves Stage 1 unchanged and returns one ZIP with exactly `STAGE1_RATINGS.json`, `STAGE2_ASSESSMENT.json` and `SESSION_PROCESS.json` at the root. No second user prompt is needed in that session. Sequence and session independence are self-reported, not externally verified. Authorship/exposure declarations concern the actual reviewing session; no impossible assertion about every model instance/account/training example is demanded.

Do not select a reviewer on favorable ratings. Low scores are valid data, not an automatic exclusion threshold. Core ratings are not design approval. Save actual limitations and disagreements. This workflow consolidates review work; it cannot guarantee that substantive problems will be approved.

## Intake, prepare and launch affected integration

After inspecting the actual returns and accepting the prospective amendment, use this command with the real run/return paths:

```powershell
& 'D:\Comsec\Project\scripts\deploy_and_monitor_resolved_cues.ps1' `
  -Phase integration `
  -Build '<canonical v3 run folder>' `
  -ReviewA '<reviewer A RETURN.zip>' `
  -ReviewB '<reviewer B RETURN.zip>' `
  -AcceptEndpointAmendment
```

The explicit switch records the operator's acceptance of the documented prospective endpoint change; no template or coordinator-generated file substitutes for that decision. Intake preserves original archive and JSON bytes, checks IDs/version/binary/presentation hashes, all 48 core scores per reviewer, Stage 1 hash continuity, scoped non-authorship, exposure declarations and ordered reads. Both design/method assessments must approve with reasons. Rejected or incomplete returns are preserved and stop preparation. The gate records limitations; it never certifies external blinding. All review/source/build pins enter the sealed integration plan. No archive member is executed.

Integration covers **100 scripted calibration episodes** = five programs × ten assigned conditions × two trials, balancing the two design streams across programs/trials. It tests the actual scaffold, feedback/exposure, private pristine scoring, first-submission/background events, checkpoints and merge/DP/dLie paths. Fifty correct and fifty negative scripted episodes are expected. Six finite literal sets are checked consistently on every arm; algorithm arms have no designated literal set and algorithm TAR is explicitly NA. Scripted algorithm negative controls use ordinary wrong submissions. These controls demonstrate plumbing, not model efficacy. Unit tests use fake guest transports only and never establish new binary equivalence.

Estimate 30–120 minutes; hard cap 10800 seconds including 180 seconds for export. The phase has a new allowance and preserves older spending. No automatic replay or fallback. Passing status remains technical-only and study_ready=false. Clean 3-model × 5-program eligibility, statistical validation/sizing/stopping rules, readiness review/freeze and separately authorized Tier 1 workload remain afterward.
