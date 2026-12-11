# External-program ten-condition generator

The generator operates on the selected 30 original programs, not surrogate self-authored validators. All source bundles and accepted inputs are private. It does not make model calls. No generated corpus is research-ready until the full Linux qualification finishes successfully.

**Status on 11 December 2026:** 22 offline tests passed, all 30 private source bundles prepared and matched to retained baseline source hashes, and all 900 program/model/condition assignments validated. Full Linux corpus qualification has NOT completed. An early hardware-accelerated compiler startup failed; a background-worker attempt was blocked by sandbox process cleanup; a later foreground attempt was stopped at the user's request. Partial logs are retained privately. The current per-condition foreground driver and live progress reporting await a user-launched full build. Do not claim accepted-input equivalence or behavioural cue effectiveness for the 300 generated binaries before that validation.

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
5. Confirm accurate symbol address, unchanged static `.text`, retained intended cues, no unintended static symbols/debug/compiler metadata and no newly exposed answer string. The string-comparison benchmark already exposes its answer in baseline; preserve and disclose that natural property.
6. Confirm runtime cues appear for the declared wrong candidate and never on accepted inputs; neutral and misleading runtime code bytes match.
7. Keep sources, reports and failure evidence private. Emit a corpus READY marker only after all 30 programs / 300 conditions pass and transferred bytes match hashes. Partial success is not qualification.

Finite differential testing is not a proof of equivalence for every possible input, especially for upstream undefined behaviour or unbounded paths. A failed gate stops approval; do not silently repair upstream validation logic, weaken the scorer or remove cases to obtain a pass.

## Commands

Recommended Windows wrappers (the user launches and monitors; Codex must not start them):

```powershell
.\scripts\run_external_variants.ps1 -Check
```

```powershell
.\scripts\run_external_variants.ps1 -RunName selected30-v1
```

```powershell
.\scripts\monitor_external_variants.ps1 -RunFolder D:\Comsec\Project\data\external-variants\qualification-selected30-v1
```

The monitor shows actual completed program/variant counts, current slot/program/tier/condition, last completed case count, elapsed time and heartbeats. Counters advance only after a variant's gates pass; a heartbeat is not additional build progress. Interrupted or failed runs have no ready marker. Use a new RunName to preserve partial evidence. `-PrepareOnly` prepares sources without launching the compiler VM. These are build/qualification commands, not model-study launch commands.

Prepare in a new private directory (reads existing sources/builds/private answer table; no VM or provider calls):

```powershell
.\.venv\Scripts\python.exe -B tools/external_study/variant_corpus.py prepare --out data/external-variants/prepared-NEW
```

Run the CPU-only pinned Linux compiler qualification, using a new output directory:

```powershell
.\.venv\Scripts\python.exe -B -u tools/external_study/variant_vm_build.py --prepared data/external-variants/prepared-NEW --out data/external-variants/qualification-NEW
```

The VM adapter currently uses the existing pinned tooling checkout at `D:/Orca/home/workspaces/Project/Comsec-Project`, the project's compiler assets and a TCG guest. This is a local build dependency, not a portable research launch command. Compile once on the designated host; teammates receive qualified binaries rather than independently rebuilding them.

Original scientific evidence, active study configurations and the manuscript are not changed. Retention policy: `research_evidence_retention.md`; reporting rules: `team-progress/RESEARCH_REPORTING_RULES.md`.
