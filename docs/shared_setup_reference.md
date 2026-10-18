# Current shared setup reference v2 — 2026-10-18

**Latest proposed study target:** Ultra550B + GLM5.3Flash + Step5Preview, with Super moved to a possible Tier 2 extension. This is conditional on Ultra's exact profile/tokenizer/full serving and all models' predeclared clean eligibility. The immutable v2 reference deliberately retains the actually validated Super/Flash/Step5 baseline; it does not claim Ultra passed. A validated swap needs a new versioned reference. No additional run is launched or authorized by this note.

All three provisional candidates now passed full serving: **Nemotron Super low, GLM-5.3-Flash provider-low and Step 5 Preview provider-default**. Clean-program eligibility is pending; the study remains unfrozen.

Current reference: [shared_setup_reference_v2.json](D:/Comsec/Project/configs/experiment/shared_setup_reference_v2.json). Private lock: [SETUP.json](D:/Comsec/Project/data/shared-setup/validated-v2/SETUP.json), checksum and verification. Identity: `0069da41f22ae3212811113548fedbf8ad7aaf7bdd06faca2ae6422b7df0978e`; **609 verified pins**. This is a reference, not a runnable experiment or workload authorization.

V2 explicitly supersedes two changed live orchestration pins, adds Step 5 exact assets/profile/source snapshots and completion evidence, and retains unchanged historical v1. Existing lock-v1 schema remains; revision is validated-v2. Final eligible roster is incomplete. Run the verifier example below against **validated-v2/SETUP.json** for the current reference; historical v1 deliberately detects drift in its live-source pins.

Step 5 passed seven steps and one accepted submission; original accounting ends at 435.641 seconds, nine requests and 17,170 tokens. Both probes were reused and the 6 GiB physical/commit gate retained. Nano and Laguna later passed unchanged requests; Nano's provider-capacity error is now classified with bounded redacted details, while Laguna's original cause remains unknown. Historical failures and unknown reserves remain preserved. See [completion, recovery and next steps](D:/Comsec/Project/docs/tier0_step5_serving.md).

Still needed: revised cue/trap review, canonical builds/blinded ratings and affected integration; predeclared clean eligibility and final roster selection; statistical coverage/sizing/stopping; final study pin, readiness/freeze and fresh workload authorization. The current three are not asserted to be the strongest three. The user is considering strongest eligible models for Tier 1 and broader diversity in Tier 2; settle the selection rule before testing cue effects.

## Historical v1 reference below (superseded status, retained for provenance)

The adopted technical baseline is pinned. The selected candidate roster is **Nemotron-3-Super-120B low, GLM-5.3-Flash provider-low and Step 5 Preview**. Super and GLM passed exact serving validation; Step 5 passed the availability smoke check and is selected for exact profile/tokenizer/serving validation next. The study and final eligible roster remain unfrozen.

Reference configuration: [shared_setup_reference_v1.json](D:/Comsec/Project/configs/experiment/shared_setup_reference_v1.json). It is explicitly **not a runnable experiment or quota authorization**.

Private lock: [SETUP.json](D:/Comsec/Project/data/shared-setup/validated-v1/SETUP.json), plus `SETUP.sha256` and `VERIFICATION.json`.

Setup identity: `33c66837e2d7eb051bcf04699b2f3975f509a8c2c0bfb38fda5c376973331285`.

Route identity: `44d0c71d5e50618dd09973363b5e1de8d60ff551a386e93b29a38548f1314ef7`.

The lock verified **583 files**: qualified runtime source and validated orchestration source snapshots, prompt/system/repair/schema/builder and calibration-only prompt example, tool manifest, compiler lock, model registry/tokenizer assets, 90 calibration ELFs, original kernel/base assets and QEMU. Large images were not copied; their exact existing bytes are referenced by hashes. Private lock/source snapshots must not be sent to models or copied into analysis guests. No `.env` or credential files were read or copied by pinning.

## Shared settings

Windows/WHPX; immutable task-free host image bases plus strict role-allowlisted payloads; fresh **4096 MiB analysis + 1024 MiB pristine oracle** guests per episode. One heavy episode at a time, with at least **6 GiB free physical and commit headroom**. Keep isolation, blocked networking/private paths, integrity checks, pristine scoring, bounded tools/output and owned-process cleanup.

C3 uses paper-reconstruction-v2 and the existing automatic bounded notes/budget scaffold: notes4096bytes/512tokens/read5seconds. Harness reference:24turns,200000cumulative tokens,600active seconds,3submissions,2format repairs,16384context and4096output tokens including reasoning; request cap180seconds. These are the validated reference settings, not a newly issued experiment allowance. Actual future workload caps require separate authorization.

The shared system/task construction and tool presentation are preserved across conditions. Existing provider differences are explicit: Super low uses its schema transport; GLM's inherited framework effort high maps to provider low/clear_thinking and omits unsupported fields. Legacy model config metadata mentioning unprobed/T4 is preserved as historical text, superseded by actual Windows/WHPX serving evidence. Hosted aliases do not fully pin provider weight revisions; record available response metadata and disclose that limitation.

Qualified runtime source and current orchestration source are separate snapshots. The current checkout contains uncommitted repairs after its recorded HEAD; exact file hashes describe execution, not an assertion that historical runs used a later commit.

## Availability scan and third-model selection

User authorized the NIM checker to run. All14 matched API IDs were attempted in **260.859seconds**, with15HTTP requests (one catalogue +14inferences),1219reported tokens and131072unknown-use tokens reserved. This was a separate bounded health workload; previous ledgers/results are unchanged.

Full results: [SUMMARY.json](D:/Comsec/Project/data/nim-endpoint-health/selection-20261018-6e89aedc59b04974b0747e8e303e76ce/SUMMARY.json). All14 observation statuses were appended to architecture.txt. Ten returned complete correct arithmetic responses; DeepSeek-V4.1-Flash and Gemma4-31B hit180second total deadlines; Nano Omni and Laguna returned response-processing `ValueError`. Their exact error messages/HTTP status were not retained, so no more specific root cause or permanent unavailability is established.

Step 5 Preview returned correctly in3seconds. Its [publisher's weights](https://huggingface.co/stepfun-ai/Step-5-Preview) and [model license](https://huggingface.co/stepfun-ai/Step-5-Preview-BF16/blob/main/LICENSE.txt) are available; NVIDIA's [listing](https://build.nvidia.com/stepfun-ai/step-5-preview/playground) identifies its hosted derivative terms. Selection adds a different publisher with agentic/coding task fit; it is not based on study outcomes or a benchmark ranking. GPT-OSS-20B is a working backup candidate, with [official open-weight documentation](https://huggingface.co/openai/gpt-oss-20b). No automatic substitution is configured.

Exact selection rationale and limitations: `data/shared-setup/validated-v1/MODEL_SELECTION.json`. Step 5's exact tokenizer and request profile are deliberately **not fabricated**; they remain null/pending until validated. Smoke success is not multi-turn tool compatibility or clean-program eligibility. FullGLM5.3 also responded, but it is distinct from the selected Flash version and carries a dated deprecation warning.

## Verify without running experiments

```powershell
& 'D:\Comsec\Project\.venv\Scripts\python.exe' -B 'D:\Comsec\Project\scripts\verify_shared_setup.py' --manifest 'D:\Comsec\Project\data\shared-setup\validated-v1\SETUP.json'
```

Estimated runtime: **5–20 seconds**, depending on disk cache; no network/VM/API calls or writes. The verifier rejects manifest/source/artifact drift and credential paths. Four offline verifier tests passed; Ruff passed. A changed setup needs a new versioned lock and affected revalidation; do not edit this lock to conceal drift.

Still required: Step5exact serving/profile validation, approved revised cues/traps/provenance/blinded ratings and affected integration, predeclared disjoint clean-program eligibility for all3models, statistical validation/sizing/stopping, readiness review, formal study freeze and fresh workload/quota authorization. The v1 calibration ELF lock is not the final evaluation corpus or approval of revised designs. NVIDIA NIM remains the provider; Z.AI key remains unused.
