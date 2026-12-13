# Qualified external-program corpus and three-worker allocation

All 300 analysis variants and all 30 pristine oracle programs passed full finite-suite TCG qualification. This release binds the selected 10 easy / 10 medium / 10 hard programs to exact binary hashes. Calibration labels remain provisional and Nemotron-informed; behavioural cue effectiveness is unmeasured.

- [Release assets](https://github.com/Immaduddin-Durrani/decept-re/releases/tag/external30-qualified-v1): `external30-qualified-v1.zip` and `SHA256SUMS.txt`.
- `RELEASE.json` pins the archive and corpus hashes. `CORPUS.json` maps every slot/condition to its analysis binary; `oracle/` contains pristine copies matching C01.
- `QUALIFICATION.json` publishes sanitized qualification/capture coverage and evidence hashes. Full original evidence, private inputs, traces, compiler logs, contexts, failed attempts and guest images remain retained privately. No evidence was deleted. This check does not audit model-episode evidence.
- `ASSIGNMENT.json` binds all four schedules and preserves original ownership, order, model IDs and whole ten-condition blocks. No allocation annealing or host reassignment was performed.

| Host | Episodes | Program/model blocks | Super | MiniMax | Laguna |
|---|---:|---:|---:|---:|---:|
| immad | 360 | 36 | 120 | 120 | 120 |
| hamza | 270 | 27 | 90 | 90 | 90 |
| rtx5080 | 270 | 27 | 90 | 90 | 90 |

There are 300 episodes per model, one trial for each program/model/condition. Nested milestones remain 450/600/720/900. Use only your `schedule_<host>.csv`; each row gives the assigned analysis path/hash and pristine oracle path/hash. GLM is backup only. Historical results, prior allocations and the manuscript remain unchanged.

## Worker download and verification

From an updated checkout with the project Python environment and GitHub CLI available:

```powershell
cd D:\Comsec\Project
git pull --ff-only
.\scripts\fetch_external_study_assets.ps1
```

The installer verifies the pinned ZIP, exact allowed file set, all 330 ELF hashes and support-file hashes. It refuses to overwrite existing assets; repeat calls verify the installed corpus. Default destination: `data/external-study-assets/qualified-v1`. No VM, model request or episode is started.

Serve only the single assigned `analysis/<slot>/<condition>/program` to the model. Never expose the archive, corpus manifest, schedules, other conditions or oracle tree to the model. Use `oracle/<slot>/program` for scoring with `interfaces.json`; use the task's argv/stdin and verdict rules. Keep actual episodes on TCG with the existing park/save/resume mechanism. Do not rebuild on worker machines.

## Launch status and scientific limits

This publication supplies the qualified corpus and hash-bound assignments. It does not turn the existing Nemotron baseline-only launcher into a three-model ten-condition launcher, freeze provider settings or prompts, authorize automatic model substitution, or start workers. The variant-aware adapter is now available; see the current milestone launcher instructions for offline preparation and user-run live admission checks. Do not run the baseline pilot command against this schedule.

Original binaries include whatever information was already visible in their baseline (including the naturally visible answer in the string-comparison task). The release adds no separate accepted-input table, source bundle, private trap table, credentials, raw traces or VM image. Upstream provenance is in the archive's `UPSTREAM.json`. Finite qualification establishes tested acceptance/output preservation and cue construction/exposure; it is not exhaustive equivalence or evidence of model influence.

Current dispatch: [milestone-gated remaining 870 queues](../external-study-milestones870-20261211/README.md) supersede the original 900-row schedules for future work. The 30 completed Nemotron C01 baselines are excluded from dispatch; the qualified binary release is unchanged.

Variant-aware launch, monitoring and full-state resume: [launcher instructions](../external-study-milestones870-20261211/LAUNCHER.md).
