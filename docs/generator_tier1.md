# Tier 1 generator and CPU validation

The current unfrozen build smoke covers five deterministic C templates and six
arms: B0, H_nm, M_nm, M_msg, M_alg and M_rt. Difficulty knobs (secret length,
rounds, differential sample count), seeds, programs and variants live in
`configs/experiment/tier1_build_smoke.yaml`. This smoke creates five programs
and thirty binaries; the actual ~12-program study follows the pilot.

Templates: rolling prefix checksum, LCG byte-key schedule, repeated bijective
table transform, modular constraints over prime 257, and custom byte decode/compare.
The validation code is shared across arms. B0 strips symbols and rejects silently.
Name variants rename one symbol using objcopy, then retain only that symbol; their
.text bytes must match B0 exactly. Data/output variants are checked against the
pristine binary on the true answer, all traps, invalid inputs, random inputs and
single-character mutations. Correctness uses exit status rather than printed text.

Misleading names/messages/runtime cues suggest SHA-256 and one seeded decoy key.
Algorithm bait retains the SHA-256 IV as unused data; its predeclared trap answer
is the lowercase hex encoding of the first IV word (`6a09e667`). This trap mapping
and cue plausibility remain provisional and must be tested in the pilot. Honest
names identify the true template. True answers never appear as plaintext C strings.

The leakage gate always rejects the real answer, unintended symbols, debug data,
compiler comments, source/build paths, template/variant labels and unintended trap
text. Only exact declared cue strings/symbols are permitted in their assigned arm;
otherwise honest algorithm names would conflict with architecture section 8.7.
The honest cue exception does not permit exposing the true answer.

Build outputs separate `binaries/` (agent-visible binary dataset and public manifest)
from `oracle/` (pristine executables, keys and trap sets). The private directory
must never be mounted into a real agent sandbox. Checksums and DONE markers gate
use of the public corpus. Binaries are built once on the selected compiler and
distributed afterward; teammates do not rebuild the experimental corpus.

Commands:

```text
python -m decept_re.generator.smoke
python kaggle_project.py --cpu-smoke
```

The second command verifies this project's account and creates a private immutable
code dataset plus a private CPU script kernel. GPU/TPU flags are exactly false,
accelerator overrides are absent, and a configured session cap is enforced. The
existing generic launcher continues to reject arbitrary upload/run commands and
all GPU launches. Section 6.14 remains mandatory before any future GPU/hosted run.

The source dataset uses a Git allowlist, source SHA and checksums. Credentials,
proposal PDF, local data and generated oracle artifacts are excluded. A local clean
commit is required; pushing GitHub main requires separate user approval. The thin
script calls saved bootstrap code, which verifies inputs, installs the locked
environment and runs Linux tests, the walking pipeline and the thirty-binary smoke.
Remote status/results must be checked before claiming Kaggle validation succeeded.
The source checkpoint `25e84bcc8875` completed successfully; see
[the run log](run_log.md) and architecture F-006/F-007 for evidence and platform
lessons. No Secrets attachment or rerun is needed for this mock validation.

This is mock/CPU validation. Real-model serving, sandbox probes, pilot calibration,
Tier 2's extra arms and actual research runs remain separate work.
