# Run log

## 2026-10-04 - Phase A1 foundation

Author: Codex. Related config: foundation-v1. Runtime: local, Python 3.11.9.
Implemented contracts, layered validation/hashing, runtime roots/environment,
package installation and offline checks. No model episode or GPU run occurred.
Shared schemas and configs/base.yaml require review before merge under section
16.8. Team shard assignments and remaining GPU quota are not yet recorded here;
collect them at launch under section 6.14. A2 walking skeleton remains next.

## 2026-10-04: A1 merge and A2 local implementation

- Immad approved the reviewed A1 merge and push. Main now includes
  `eb48f39ff20c08e5aa22c3b0d21b9ab843d690f6`; PR #1 is merged.
- Current preference: push only main, with a fresh approval before each push.
- A2 mock fixture and cross-track plumbing are implemented locally. Validation:
  107 tests and 4 subtests passed; 1 Linux-only integration skipped; Ruff passed.
- Windows preflight stops because ELF compilation requires Linux. No registered
  WSL distribution was found. Linux/Kaggle CPU validation remains pending.
- Mocked orchestration tests cover completed-stage skipping, persisted transcripts,
  budget stops and checksum gates. These tests do not prove ELF or OS sandbox behavior.
- A2 has no real model, API or Kaggle launch. GPU hours used: 0; no experiment shard
  assigned or run. Remaining quota has not been requested because no GPU launch occurred.
- Immad approved the reviewed A2 changes for commit and push to main on
  2026-10-04. Linux/Kaggle CPU verification remains pending.

## 2026-10-04: Tier 1 generator and CPU validation preparation

- User authorized all five templates, deceptive variants and Kaggle verification.
- Implemented the six Tier 1 arms across five seeded templates; local tests:
  126 passed, 4 subtests passed, 2 Linux-only integration tests skipped.
- Prepared private CPU-only source upload and validation; GPU/TPU remain disabled.
- CPU results are pending at this source checkpoint. No main push is authorized
  by this work request; ask again before publishing the completed change to main.

## 2026-10-04: Kaggle CPU validation complete; publication checkpoint

Author: Codex. Validated source: `25e84bcc8875032362b374f0a148f7e022f8edcf`.
Configs: `walking-mock-v1`, `tier1-generator-v1`; unfrozen, mock-only.

- [Private successful kernel](https://www.kaggle.com/code/zalzalakhan/decept-re-cpu-smoke-25e84bcc8875)
  reports COMPLETE; its status artifact and build/metric reports confirm success.
  Architecture F-006 records the measured results and hashes; F-007 records
  setup failures and fixes. This supersedes the earlier pending checkpoints.
- Local suite at that source: 130 passed, 2 Linux-only skipped, 4 subtests passed.
  Kaggle bootstrap completed Linux pytest and pip check; exact remote test count
  is not claimed because the downloaded log is empty.
- Outputs recovered locally: status, build report, walking metrics and DONE
  markers under `data/kaggle-cpu-results/25e84bcc8875/`. This was a selected-report
  download, not a complete corpus/oracle/results backup. Data stays gitignored;
  the private kernel retains outputs for recovery. Do not present this smoke
  corpus as the frozen experimental dataset.
- GPU/TPU hours used: 0. No hosted model, real agent, pilot, experiment shard or
  freeze. Remaining GPU/request quota is unknown and must be freshly collected
  before a future launch under section 6.14.
- Immad explicitly authorized updating notes/status and pushing to main now.
  This publishes the already committed generator/CPU implementation and its
  fixes along with these notes. After this checkpoint, stop until Immad says
  to continue; future pushes still require their own approval.

Read-only recovery (project environment, signed into the project account):

```powershell
.\.venv\Scripts\python.exe kaggle_project.py -- kernels status zalzalakhan/decept-re-cpu-smoke-25e84bcc8875
.\.venv\Scripts\python.exe -X utf8 kaggle_project.py -- kernels output zalzalakhan/decept-re-cpu-smoke-25e84bcc8875 -p data/kaggle-cpu-results/25e84bcc8875 --file-pattern '.*(CPU_SMOKE_STATUS.json|metrics.json|build_report.json|DONE.json)$'
```

For a full output download, omit `--file-pattern`; it includes private oracle
artifacts and must remain ignored and outside any agent view. Existing reports
may be skipped as newer local copies. The Windows UTF-8 download workaround is
not yet verified; if the child still reports a charmap error, configure UTF-8 for
that isolated CLI process rather than editing global credentials or rerunning
Kaggle. Inspect downloaded artifacts before deciding a run failed.
