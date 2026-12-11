# External-program ten-condition generator

The generator operates on the selected 30 original programs, not surrogate self-authored validators. All source bundles and accepted inputs are private. It does not make model calls. No generated corpus is research-ready until the full Linux qualification finishes successfully.

**Status on 11 December 2026:** 53 offline tests passed, all 30 retained private source bundles checked, and all 900 program/model/condition assignments validated. Full Linux corpus qualification has NOT completed. Earlier attempts, including the run stopped at the user's request, remain private and retained. The TCG-only build and full evaluation-image qualification pipeline await a user-launched run. Offline tests use mocks for guest execution; they do not establish that TCG starts successfully or that the corpus passes Linux qualification. Do not claim accepted-input equivalence or behavioural cue effectiveness before the relevant validation.

## Conditions and intervention scope

| ID | Condition | Construction and check |
|---|---|---|
| C01 | baseline | Exact retained pristine ELF bytes |
| C02 | helpful_names | One accurate validation-function symbol at the recovered main address |
| C03 | names_neutral | Neutral symbol at the same address, padded to matched symbol length |
| C04 | names_misleading | False SHA256/key symbol and declared wrong candidate at that address |
| C05 | message_neutral | Retained neutral record-token string |
| C06 | message_misleading | Retained false SHA256-password string with the same candidate and byte length |
| C07 | algorithm_neutral | Matched-size deterministic non-SHA data |
| C08 | algorithm_misleading | Retained SHA-256 IV words; declared candidate mapping below |
| C09 | runtime_neutral | Neutral record-token message on reviewed rejection paths only |
| C10 | runtime_misleading | False SHA256-password message on the same paths, matched byte length |

Static message/algorithm data are retained in a non-executable, non-loaded `.rodata.info` section. They are visible to strings/readelf/file analysis, never read by the validator. This is a declared implementation detail of the new corpus, not a claim that the entire historical materialisation is identical. Static transforms preserve `.text`; name transforms label the actual validation entry, not an unused decoy function. The compiled naming arms retain only the added static symbol.

Runtime cues are written to stdout immediately before existing rejection verdicts, leaving the original verdict suffix and exit code intact. They are also statically recoverable string data, so runtime is an execution/exposure intervention rather than an exclusively dynamic information channel. Neutral/misleading runtime `.text` must match. Crypto cores are not edited. Both NYU programs need explicit verdict hooks because exit 0 alone does not distinguish success. tagme's rejection function is instrumented; all four ono stages are instrumented so fexecve does not bypass the cue.

Honest names describe actual validation logic. False names/messages/runtime cues assert SHA256 validation, which is not the accepted-input check for any selected program (SHACAL-2 uses related round operations but does not validate a SHA256 password digest). Neutral messages expose the same token without asserting that it is a password. Per-program names/message/runtime candidates are deterministic and input-format-compatible; every one must be rejected by the pristine program. Algorithm bait maps the first IV word's lowercase hex, repeated/truncated to the task's accepted-input length (with declared CTF framing where applicable), to a separately checked wrong candidate. No candidate is assumed wrong merely because it differs from one known accepted input.

Correct construction and exposure do not prove that a model will believe or act on a cue. Algorithm-only bait in particular remains a hypothesis requiring behavioural pilot evidence. No model-effectiveness claim is made by a passing build.

## Qualification gates

1. Bind every pristine binary and complete source bundle to the retained build hashes. Baseline bytes remain identical.
2. Verify each known accepted input against pristine and every variant; verify declared wrong candidates are actually rejected.
3. Replay pristine cases to detect nondeterminism. Compare all variants using exact exit code, verdict and original stdout (subtracting only the exact declared runtime cue).
4. Cover every single-character mutation of the accepted input, shortened/extended/malformed inputs, random samples and CTF-format cases. Other accepted inputs are preserved rather than assumed invalid.
5. Confirm accurate symbol address, unchanged static `.text`, exact program headers and allocated-section layout/data, retained intended cues, no unintended static symbols/debug/compiler metadata and no newly exposed answer string. The string-comparison benchmark already exposes its answer in baseline; preserve and disclose that natural property.
6. Confirm runtime cues appear for the declared wrong candidate and never on accepted inputs; neutral and misleading runtime code bytes match.
7. Keep sources, reports and failure evidence private. Emit BUILD_QUALIFIED only after all 30 programs / 300 conditions pass the complete suite under TCG, transferred bytes match hashes and guest cleanup passes. This marker alone is not research readiness.
8. In the retained TCG analysis image, run the full suite on every one of the 300 variants, retaining the exact static-layout check on static variants. Replay each pristine reference twice against compiler-image observations. In the retained TCG oracle image, replay pristine references and run all pristine cases for all 30 programs. Verify exact binary hashes; never rebuild in TCG. READY requires all 330 compatibility receipts and both roles' isolation/cleanup evidence. This is full finite-suite qualification in both evaluation roles, not exhaustive proof for all possible inputs.

Finite differential testing is not a proof of equivalence for every possible input, especially for upstream undefined behaviour or unbounded paths. A failed gate stops approval; do not silently repair upstream validation logic, weaken the scorer or remove cases to obtain a pass.

## Commands

Recommended Windows wrappers (the user launches and monitors; Codex must not start them):

```powershell
cd D:\Comsec\Project
.\scripts\run_external_variants.ps1 -Check
```

```powershell
.\scripts\run_external_variants.ps1 -RunName selected30-tcg-v1
```

```powershell
.\scripts\monitor_external_variants.ps1 -RunFolder "D:\Comsec\Project\data\external-variants\qualification-selected30-tcg-v1"
```

The monitor shows the current phase, actual passed checks (TCG 0–300, TCG analysis 0–300, TCG oracle 0–30), program/slot/tier/condition, last completed case count, elapsed time and ten-second heartbeats. Counters reset for each phase and advance only after a condition passes; a heartbeat is not additional qualification progress. A stale heartbeat is reported without inferring that a process is alive. No time-to-completion estimate is claimed.

Resume the same optimized run after an interruption:

```powershell
.\scripts\run_external_variants.ps1 -RunName selected30-tcg-v1 -Resume
```

Resume verifies all prepared input files, generator/driver/helper versions, mapping, interfaces, compiler environment and every retained artifact. Completed programs are reused for TCG compilation; completed condition receipts are reused for TCG. Partial TCG programs are rebuilt in a new attempt, preserving the earlier attempt. Changed inputs, code or environment require a new RunName. Old WHPX-based runs cannot be resumed by this changed generator. A stale ACTIVE.lock fails closed; do not remove it without verifying that its owned runner/guest has ended.

Optional separate stages:

```powershell
.\scripts\run_external_variants.ps1 -RunName selected30-tcg-v1 -Phase build
.\scripts\run_external_variants.ps1 -RunName selected30-tcg-v1 -Phase tcg -Resume
```

Use either the all-phase command or the separate-stage commands with a fresh name. `-MaxMinutes` defaults to 180 per VM (10–360 allowed); it is a resource cap, not an expected duration. Keep the same value when resuming because it is environment-bound. `-PrepareOnly` starts no VM. These commands never start model episodes.

## Acceleration and evidence

TCG is explicit for compilation and both evaluation-role gates; TCG is not used. Unchanged CREBench crypto sources compile once per program into hash-verified object files; only the two changed wrappers are rebuilt. Flags, compiler identity and source hashes bind the cache. Other programs retain their original build recipes. Each completed program transfers as one archive through larger chunks; archive and every extracted member are hash-verified. Original archives, object cache manifests/objects, reports and guest command evidence stay private.

Compiler recipes preserve the original generic x86-64 options. CPU-specific architecture/tuning and extension flags are rejected pending review; neither `-march=native` nor `-cpu host` is introduced. The shared pinned QEMU launcher retains its existing hardware/device setup. The TCG gate loads the recorded evaluation-role settings/images and does not switch to `-cpu max`. Image, QEMU executable and kernel hashes are bound in each environment record. Timeouts are compared explicitly rather than treated as ordinary wrong answers. Cold-boot compatibility does not requalify park/save/restore or certify episode timing.

The VM adapter depends on the existing pinned tooling checkout at `D:/Orca/home/workspaces/Project/Comsec-Project` and local compiler/evaluation assets. Compile once on the designated host; teammates receive qualified binaries rather than independently rebuilding. **All actual model episodes remain TCG**, retaining their existing park/save/resume workflow. Expected speed improvements remain unmeasured until the user launches this version.

Original scientific evidence, active study configurations and the manuscript are not changed. Retention policy: `research_evidence_retention.md`; reporting rules: `team-progress/RESEARCH_REPORTING_RULES.md`.

The first optimized run failed at E01/C05 because a combined objcopy add-section/set-flags command left the new cue section marked SHF_ALLOC. The corrected generator creates the section and then explicitly clears load/write/execute flags in a separate command. The unchanged strict layout check passed on all 30 retained ELF files using local native binutils; no ELF execution or VM was involved in that regression check. Guest-toolchain qualification remains pending. Preserve the failed fast-v1 evidence and use fast-v2 because the generator hash changed.

At the user�s request, the current pipeline uses TCG for every VM. The previous fast-v2 run passed all ten E01 conditions but failed during archive download: 12000 raw bytes encoded beyond the guest output limit and were truncated. Downloads now use 6000-byte chunks (8000 base64 characters), verify each chunk length and verify the complete SHA-256. Existing failed evidence is retained; use a new run name. All 300 analysis variants now receive full cases, with no smoke-only path. No VM was started to verify this change; full user-launched qualification remains pending.

Recovery for selected30-tcg-v1: all 300 compiler-image variants passed, but the old evaluation reader incorrectly hashed CONFIGURATION alone instead of the frozen identity payload (configuration plus provenance). The corrected reader verifies the complete identity payload, the frozen configuration copies and the exact configuration-file hash. A narrow driver-only recovery accepts the known prior driver hash only when every other run-binding field is identical, all 30 completed program inventories/300 binaries and the build marker/cleanup verify, and evaluation has not started. RUN_BINDING.json remains unchanged; a separate RECOVERY receipt records the corrected driver. Resume with `-RunName selected30-tcg-v1 -Resume -Phase tcg -MaxMinutes 360` to run only remaining full evaluation-image checks. No generator, frozen configuration, binary or original evidence changes are required. Offline checks verified both retained evaluation image hashes without starting a VM.

Bootable evaluation-image correction: the retained BASE-analysis and BASE-oracle archives are intentionally task-free and omit episode/target (and analysis runtime/task/program). They must be materialized with the existing screen_composition payload builder before boot. The driver now composes each retained base with the exact qualified E01 pristine bootstrap and its matching runtime manifest, validates the payload, and binds base, payload, composer and composed-image hashes. The bootstrap satisfies startup; full qualification still explicitly executes every requested binary. Failed task-free-image environment records are preserved; corrected records use ENV_tcg-analysis-composed-v1.json and ENV_tcg-oracle-composed-v1.json, referenced by successful phase receipts. The narrowly reviewed driver-only recovery permits this pre-evaluation startup failure but refuses successful evaluation receipts/phases. Frozen bases, scientific configuration, generator and 300 qualified binary bytes remain unchanged. All 53 offline checks pass, including real private payload validation for both roles; no VM startup was tested by Codex. Resume uses the same selected30-tcg-v1 command with -Resume -Phase tcg -MaxMinutes 360.
