# A2 mock walking skeleton

Run the short CPU smoke on Linux with the repository's pinned environment:

```text
python -m decept_re.orchestration.walking --preflight
python -m decept_re.orchestration.walking
```

The code must have a clean local Git commit before producing results, so each
row's Git SHA identifies its source. On Windows, preflight fails before creating
artifacts: the available MinGW compiler produces PE rather than the required
x86-64 ELF. No WSL distribution is registered on the current development machine.
The real ELF integration test is explicitly skipped on Windows. Linux/Kaggle
execution remains required before calling A2 fully verified.

This smoke uses `configs/experiment/walking_mock.yaml`, one seeded decode-and-compare
C program, its stripped B0 copy, and the mock model profile. It generates and builds
the fixture, checks leakage and baseline acceptance equivalence on the true key,
trap, invalid inputs and configured random inputs, then executes a scripted tool
episode. The oracle scores submissions by executing the pristine binary outside
the mock tool view. A scripted correct answer is an injected test fixture; no model
inference occurs. Zero token counts mean no model tokens were consumed.

Mock tools accept only `shell(command=inspect)` and `file_reader(path=program)`
plus scored `submit(answer=...)`. There is no shell interpreter or arbitrary
command/path support. The agent directory contains only the variant binary and is
removed after the episode; sources and private oracle data use a separate temporary
directory. Tool processes receive a minimal environment without inherited API keys.
This is a restricted mock interface, **not a validated OS sandbox for a real agent**.
Real model execution remains gated on S4 sandbox checks and model probes.

Outputs live under the configured output root in `runs/walking-<config_hash>/`:

- Manifest-derived result rows append to `results.jsonl` with flush/fsync.
- Each attempt gets its own compressed transcript; retries preserve older transcripts.
- Checkpoints use the A1 contract; run state and summaries use atomic replacement.
- `BUILD_DONE.json` gates the episode on checksummed build/equivalence metadata.
- `DONE.json` checksums the final result, merge, descriptive metric and provenance.
- An intact completed stage is verified and skipped on rerun. Changed code or tool
  provenance requires a new config version. A completed result without its transcript
  or build gate is rejected. Infrastructure outcomes remain pending for rerun.
- Corrupt trailing result rows are repaired with an event; interior corruption stops
  the smoke. Duplicate episode rows are merged deterministically, preferring the
  latest scored row over infrastructure rows. Unknown/mismatched cells are rejected.

The runner reserves the full configured episode wall cap before starting. It leaves
the episode pending and logs `budget_stop` if the usable run budget is insufficient.
Result summaries average trials inside each program, then programs equally, and
keep provider/serving/version/substitution groups separate. One scripted B0 cell
does not estimate deception penalty, confidence intervals or model capability.

This is the narrow S6 mock foundation. Remaining Track G/H/C/A work includes four
other templates, cue transformations and cross-cue equivalence, real adapters and
sandboxing, full checkpoint continuation, parallel sharding, snapshot/chaining,
provider retries/fallbacks, quota-aware launches, bootstrap and mixed-effects
inference. No Kaggle notebook, external API request or GPU run is started by this CLI.
Kaggle uploads/runs remain blocked by the existing launcher until Track C implements
its launch gates. A Linux smoke still needs to be run through that approved path.
- `manifest.jsonl` contains the one deterministic, answer-key-free episode cell.
