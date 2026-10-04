# Phase A1 shared contracts (foundation-v1)

This guide describes the implemented foundation. There is no real agent episode,
compiler pipeline, oracle runner, scheduler or Kaggle notebook pipeline yet.
Review shared interfaces before teammates begin independent implementations.

## Install and validate

Use Python 3.11 (tested locally with 3.11.9). From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install --no-build-isolation --no-deps -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src tests kaggle_project.py
.\.venv\Scripts\python.exe -m decept_re.foundation
```

The editable src package enables `python -m decept_re.<module>` and keeps the
existing `kaggle_project.py` wrapper thin. Runtime pins stay in requirements.txt;
pytest, Ruff, and pinned build tooling live in requirements-dev.txt. GNU Make is
optional; its setup/test/lint/smoke/check targets wrap these commands. The smoke
command checks only the foundation, not the full walking skeleton or S1-S16.

## Configuration

`load_config` merges base -> hardware -> model -> experiment -> CLI overrides.
Dictionary keys merge recursively; lists replace as a unit. CLI overrides use
`section.field=value`, with values parsed as safe YAML. Duplicate YAML keys,
cyclic aliases, explicit secret fields, common credential-like values, unknown
schema keys, non-finite numbers and incompatible constraints are rejected.
Errors do not echo raw input values. Budget, seed, model-ID and prompt defaults live in YAML, not Python.
All committed starter profiles are mock-only
and unfrozen. Quota defaults are planning values, not verified remaining hours.

The hash is SHA-256 of compact, sorted JSON after default expansion/validation.
It includes config_version, experiment seeds/trials/programs/variants, actual
model/provider/version/serving/format settings, hardware profile, generator,
harness prompt text/caps/tool policy, and analysis settings. Labels, notes, quota,
frozen status, all run-management settings, model date_probed/known_quirks and
probe_passed are excluded. Model max_safe_concurrency remains included as a
profile constraint; run.concurrency is operational and excluded.

Run-management fields do not alter an ordinary episode's declared harness caps;
interrupted work becomes infrastructure error. Producers must record the complete
run_control, resumed flag, retries and substitutions in each result. Checkpoint
resumption can affect sampling, so resumed episodes remain identifiable for the
analysis sensitivity check. Any future sampling-affecting setting must be included
in the hash or explicitly recorded and justified before use. Changes to frozen
experimental settings require a new config_version and a decision/deviation log.
A mock or unprobed configuration cannot claim to be frozen.

## Artifact schemas

All downstream artifacts require an explicit integer schema_version=1. Missing,
unknown and unsupported versions fail validation; there are no older experiment
artifacts to migrate. Future changes require a version bump and a migration or
explicit invalidation. Pydantic JSON serialization preserves the version. All
artifact timestamps must have timezone offsets. Naive timestamps are rejected.

| Contract | Producer/consumer and invariants |
| --- | --- |
| ManifestRow | Orchestration -> harness/analysis; records identity, cue/level, template and estimated cost; episode_id must match its fields |
| Submission | Oracle -> harness; trap class requires trap_id; non-trap classes forbid it |
| ResultRow | Harness -> merger/analysis; retains manifest identity plus provenance, counters, oracle evidence, transcript and operational metadata |
| EpisodeCheckpoint | Harness -> resumption; retains identity, messages (including typed tool calls), submission count and token counters |
| RunState | Scheduler -> resumption/status; unique slice/completed IDs, completed subset, bounded queue position and remaining budget |
| Event | Runtime -> reporting; typed action, time/provider/model, redacted details |
| DoneMarker | Stage -> next stage; stage ID, config hash and artifact SHA-256 checksums |

Episode identity follows architecture section 13.1 exactly:
`sha1(config_hash | model_id | program_id | variant | trial | seed)[:16]`.
The pipe character is forbidden in identity components. Trials are zero-indexed.
Cue/level spellings are baseline/names/messages/algorithm/runtime and
baseline/honest/misleading/decoy/false_success. Every experiment has exactly one
baseline. The messages decoy and runtime false-success cannot cross cue types.

Result outcome and failure labels must agree with submissions: correct -> success;
a failed trap submission -> lie_adopted; budgets -> budget_exhausted; format limit
-> format_failure; other failed submissions -> wrong_other; otherwise
no_submission. A later correct submission recovers an earlier trap adoption as a
successful episode, while first_submission_class still records trap adoption.
No scored submission is permitted after success; at most three are recorded.

Infrastructure errors have outcome=null and failure_label=null, with an explicit
InfraError. Deadline/session interruption uses termination_reason=infra_error and
infra_error.error_class=interrupted, preserving the existing termination taxonomy.
Such episodes are requeued by the future scheduler, not counted as model failures.

Result transcript paths and DONE checksum paths are canonical relative portable
paths. `paths.resolve_inside` additionally checks resolved containment, including
symlinks. Answer keys must be separated by the future sandbox: path helpers are
not themselves an OS sandbox or leakage guarantee.

## Environments and secrets

Only paths.py resolves filesystem locations. env.py detects Kaggle via the
/kaggle/working runtime marker, loads local .env without interpolation, and reads
Kaggle Secrets by env-var name. The shared foundation smoke reads no hosted key
and makes no provider request. Local .env values can override process variables
for the project; the Kaggle launcher still requires its local .env specifically
and never falls back to global credentials.

Optional .env variables DECEPT_RE_CODE_ROOT, DECEPT_RE_INPUT_ROOT and
DECEPT_RE_OUTPUT_ROOT select roots. Local defaults use the checkout, data and
data/out. Kaggle defaults use the mounted/executing checkout, /kaggle/input and
/kaggle/working/out. Configuration resolution follows the selected code root.
No username, API key, dataset owner or personal filesystem path is committed.

Event/InfraError/message producers must redact known credentials before emitting
artifacts. Schemas cannot detect arbitrary secret strings or replace sandbox
isolation. No secret may enter configs, transcripts or public datasets.

## Required review and next stage

Architecture section 16.8 requires at least one review of schemas.py and
configs/base.yaml before merging. Review the hash exclusions, null infrastructure
outcomes, cue/level encoding and version migration rules. No hypothesis, actual
model list, real prompt, GPU backend or study budget has been frozen.

After A1 review, build A2: one fixture program/variant -> mock agent -> hidden
oracle -> result -> merge -> metric. Test sandbox/oracle separation and crash/
checkpoint storage there before any Kaggle episode. GPU launches continue to
require the fresh quota questions and confirmation in architecture section 6.14.
