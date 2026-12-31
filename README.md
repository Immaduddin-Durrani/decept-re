# decept-re

[Decept-RE V2 progress and evidence coverage, 31 December 2026](docs/team-progress/EXTERNAL30_STATUS.md)

**Do False Clues Fool AI Reverse-Engineering Agents?**
CSE 455 (Computer Security) project.

We measure how much deliberately misleading non-code cues (symbol names, embedded strings, cipher-constant bait, runtime output) reduce a tool-using LLM agent's ability to recover a hidden secret from a self-built binary, with the validation logic held fixed. The central metric is the **deception penalty**: DP(m, c) = p(m, B0) - p(m, c, Misleading).

Scope: open-weight agents only. All binaries are authored by the team; no real software is analyzed.

## Status

A1 contracts and the A2 scripted mock pipeline are implemented. Kaggle CPU
validation completed successfully: Linux tests, the full mock walking pipeline,
and all five templates with six Tier 1 arms (30 checked binaries). This verifies
the machinery. Kaggle QEMU guest isolation has since passed all 10 S4 checks
and 20 tool/transport/dispatcher checks. The first GPU pilot failed during CUDA
serving setup before model loading; the corrected serving build and real-model
pilot remain unverified. A second attempt passed driver discovery and CMake,
then timed out during compilation before model loading. A more focused T4/FP16
build and clearer diagnostics are prepared locally. See [sandbox setup](docs/sandbox.md).
See [continuation notes](docs/continuation.md) for the next work and
[the run log](docs/run_log.md) for the verified checkpoint.

Local cost-balanced manifest slicing and program-cluster bootstrap analysis
are now available; see [study prerequisites](docs/study_prerequisites.md).
Synthetic interval coverage remains below nominal and needs validation or
refinement before analysis freeze. No real-model results exist yet.
The revised Tier 1 plan adds all-cue neutral controls, balanced lie designs,
independent capability programs and simultaneous intervals. These extensions
remain planned; the existing six-arm generator and pilot are unchanged.

## Read this first

**`PROMPTS (DON'T DELETE)/architecture.txt`** is the single source of truth for architecture, scope, method, workflow and constraints. Every person and every AI assistant must read it fully before touching code, notebooks, configs or data. It is a living document: update it in the same commit as any change that makes it stale.

## Workflow (summary)

- The repo is the source of truth. Kaggle is only a disposable GPU runtime.
- Edit and test locally (mock LLM, no GPU), commit, then push code and notebooks to Kaggle and pull results back.
- Work is split into independent, deterministic episodes that can be sharded across people and machines.
- Secrets never enter the repo: use `.env` locally and Kaggle Secrets on Kaggle.

## Team

Hamza (RTX 3090 + Kaggle), Immad (Kaggle), Rameez/Tabba (Kaggle).

## Setup

Use Python 3.11 and a project-local virtual environment. From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install --no-build-isolation --no-deps -e .
.\.venv\Scripts\python.exe -m pip check
```

`requirements.txt` pins shared runtime packages and their transitive dependencies.
`.venv` and `.env` are ignored by Git. Use the environment's Python explicitly;
activation is optional. Copy `.env.example` to `.env` if needed and fill in your project account's
`KAGGLE_USERNAME` and `KAGGLE_API_TOKEN`. The launcher verifies token identity
before running a command and isolates all credential fallbacks:

```powershell
.\.venv\Scripts\python.exe kaggle_project.py --verify-account
.\.venv\Scripts\python.exe kaggle_project.py -- --version
.\.venv\Scripts\python.exe kaggle_project.py -- kernels list -m
```

Generic commands are read-only. The separate `--cpu-smoke` path permits private
CPU validation uploads/runs; see [the generator guide](docs/generator_tier1.md).
The separate bounded T4x2 pilot launcher implements fresh quota/budget gates;
its corrected CUDA serving setup still needs Kaggle validation. Generic GPU/
hosted uploads remain blocked. See [the current handoff](docs/continuation.md).
Ordinary
`kaggle` commands outside this launcher keep their existing account configuration.
Use the launcher for this project; a `.env` file alone does not switch accounts.
The bootstrap stays thin; implementation lives in `src/decept_re/`.

Run offline credential-isolation checks with:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src tests kaggle_project.py
.\.venv\Scripts\python.exe -m decept_re.foundation
```

GPU-serving packages and Linux binary-analysis/sandbox tools require separate
Kaggle profiles and smoke tests. The first GPU pilot passed VM checks but failed
before model loading; the CUDA driver-discovery fix is published and not yet
rerun on Kaggle. No real-model outcome or Tier 0 result exists yet.

See [dependency setup notes](docs/dependency_setup.md) for the proposal comparison
and remaining setup.

## Shared contracts

See [contract guide](docs/contracts.md) for configuration layering, hashes, artifact
fields and review boundaries. On systems with GNU Make, `make setup`, `make test`,
`make lint`, `make smoke`, and `make check` wrap the commands above. GNU Make is
optional; the direct Python commands work on Windows without it.

```powershell
.\.venv\Scripts\python.exe -m decept_re.foundation --set harness.max_steps=40
```

This validates and reports a mock configuration. It does not run an episode,
freeze a pilot, or authorize GPU use. Model selection and analysis freeze remain
pending. Changes to `schemas.py` or `configs/base.yaml` require review before merge.
## A2 mock pipeline

The CPU-only walking skeleton is available as
`python -m decept_re.orchestration.walking`. Its ELF build requires Linux; Windows
unit tests cover contracts and mock failure handling. See
[the smoke instructions](docs/walking_skeleton.md) for scope and artifacts.
The Kaggle CPU smoke verified Linux execution; real-model launches remain gated.


Research originals are protected during storage audits and cleanup. Retain complete chat/API/tool/oracle evidence and unresolved recovery state under the [research evidence retention rule](docs/research_evidence_retention.md).

The read-only [cleanup precheck](scripts/check_evidence_retention.py), [machine-readable retention policy](docs/team-progress/EVIDENCE_RETENTION_POLICY.json) and root agent instructions apply before future audits or cleanup. Completed, failed and excluded attempts retain their original captures.

## Nemotron guidance study completion, 25 November 2026

All80registered follow-up episodes are execution-complete across the three hosts:48solved,32unsolved. This PC completed40(22solved,18unsolved),with no pending episodes. See [the shared completion record](docs/team-progress/studies/runtime-guidance80-nemotron-v3/progress/COMPLETION_SUMMARY.json) and [per-episode outcomes,turns and capture coverage](docs/team-progress/studies/runtime-guidance80-nemotron-v3/progress/worker-03/20261125-COMPLETE40.md). Raw conversations remain private;retain all continuation and capture disclosures.
