# Continue Immad's work

Current handoff (2026-10-15): read architecture.txt Section0.13 and latest
D-075/F-155 first. The checkpoint below is historical. The local reference
repeat is stopped pending after6/10 episodes; four unattempted cases remain.
Timeout accounting and completed-child continuation need reviewed correction
before any resume. No worker is running, no automatic launch is authorized,
and the academic study remains unfrozen. Architecture.txt owns all current
status, constraints, evidence paths, decisions, findings and next steps.

Updated 2026-10-07. Start by reading every line of
[`architecture.txt`](../PROMPTS%20(DON'T%20DELETE)/architecture.txt), then the
[latest failure/fix checkpoint](run_log.md#2026-10-06-gpu-pilot-failed-before-model-loading-driver-discovery-fixed).
The architecture owns constraints/decisions/findings; the run log owns evidence
and recovery commands. Avoid copying those details into another status file.

## Current checkpoint: start here

**Kaggle VM isolation works in the tested setup; CUDA model serving is the next
unverified gate. No real model episode or Tier 0 result exists yet.**

| Checkpoint | Result |
| --- | --- |
| CPU generator/tests/mock | Completed; preserve F-006/F-010 evidence |
| Host Kaggle bubblewrap | Namespace permission denial, F-010; do not retry unchanged |
| QEMU guest + unprivileged bubblewrap | All 10 S4 checks and 20 tool/transport/dispatcher checks passed, F-014 |
| First two-T4 GPU pilot | Both T4s and CUDA 12.8.93 detected; all CPU checks passed again; CMake failed before model loading, F-015 |
| Corrective source | `0823beb`, already pushed to main: explicit real NVIDIA driver discovery/linking and early serving preflight |
| Local validation at that source | 179 tests + 4 subtests passed; 2 Linux-only checks skipped on Windows; Ruff passed |
| Corrected Kaggle attempt | Failed after about 1,500 seconds: driver/CMake and all CPU checks passed, compile hit its 1,200-second deadline at ~44%; no model/episode |
| Optimized-build retry | Approved and submitted from `249eca7`: `muhammadhamzakashif/decept-re-tier-0-pilot-2ec8cf5b3a02`; two-hour cap, runtime/results unknown |

The failed [GPU notebook](https://www.kaggle.com/code/zalzalakhan/decept-re-tier-0-pilot-d25edf678e1d)
ran source `fcb349b`, not the corrected source. Its CMake error was a missing
`CUDA::cuda_driver` target. The toolkit/compiler were detected; the exact real
driver location and why discovery failed are still unmeasured. Notebook-conversion
SyntaxWarnings are unrelated. This is infrastructure failure, not model failure.

Evidence is under ignored `data/kaggle-pilot-results/d25edf678e1d/` on the current
machine. A fresh clone will not contain it; use the read-only retrieval command
below if the project account has access. Preserve `SERVING_BUILD.log`,
`launch.json`, `VM_GATE.json`, `S4_VM.json`, and `COMBINED_STATUS.json`.

## User context not encoded in experiment configs

- Immad is the first teammate to start implementation. They want experiment
  execution on Kaggle, with source/configuration work kept in the repository.
  Development machine: Windows, project `D:\Comsec\Project`.
- This project's account is **zalzalakhan**, verified through the isolated
  launcher. Another project uses the global account; do not replace or reuse
  its configuration. Use this project's ignored `.env`/`.venv` and launcher.
- The failed GPU launch measured two Tesla T4s, 15360 MiB each. CUDA serving
  compatibility is unverified. The previous 30-hour answer applied to that
  launch only; ask for current remaining GPU hours before another launch.
- The proposal PDF remains local and gitignored by explicit request. Its
  comparison and unresolved model-count question are in
  [dependency setup notes](dependency_setup.md); do not upload the PDF.
- User authorized main pushes/deployments in this session and requested this
  documentation handoff on 2026-10-07. This request authorizes documentation
  and push only: do not launch Kaggle as part of the handoff. Future operators
  follow their current human authorization; this page grants none.
- For long Kaggle runs, provide the API-returned notebook link and stop.
  **Do not monitor, poll, or create a watcher/automation.** Retrieve outputs
  only after the user reports completion/failure.
- The user explicitly waived quota-reset/team-activity questions. Still obtain
  fresh remaining hours and show/confirm the concrete launch budget per section
  6.14. Never reuse the previous quota timestamp or assume 30 hours remain.
- Minimize GPU use. Use both T4s for independent work, not tensor parallelism
  for this pilot. Keep the two-hour maximum and 15-minute reserve unless the
  user explicitly approves a different concrete budget. No hosted key is
  needed for the prepared local open-weight candidate.

Historical account details must be reverified through the project launcher for
the current operator before remote actions. Never touch global Kaggle settings.

The screenshot allocation is the eventual Tier 2 target, not a frozen manifest:

| Member | Hosted work (both shared large models) | Separately served model |
| --- | --- | --- |
| Hamza | Programs 1-8 | Mid/A3B-class, RTX 3090, all 24 programs |
| Immad | Programs 9-16 | Small #1, Kaggle T4 x2, all 24 programs |
| Rameez/Tabba | Programs 17-24 | Small #2, Kaggle T4 x2, all 24 programs |

Each member's planned allocation is 176 hosted + 264 separately served cells =
440 with one trial, or 1,320 with three; team total 1,320 / 3,960 respectively.
Those counts assume 24 programs and 11 arms. Model identities, program ordering,
trial count and manifest-based assignments still need the pilot/freeze; do not
use the screenshot as an execution-ready shard. Tier 1 has six arms and a smaller
corpus as specified in architecture section 2.

## Resume order when requested

Merge update 2026-10-08: origin's revised study plan D-017/D-018 is retained.
The local serving-build decision is now D-019 because both branches assigned
D-017 independently; D-020 records the mapping. Expanded controls, lie-design/
split provenance, background trap scoring and simultaneous intervals remain
planned; the current six-arm/pilot code does not implement them. Preserve the
existing pilot identities while preparing future schema/migration work.

The user reported the corrected pilot failed and its outputs have been
retrieved. The driver fix worked; compilation exceeded its own deadline.
The next local correction is in the pilot guide and F-018. The user reports
29 hours left at `2026-10-07T10:30:07+00:00` for the proposed retry; show and
confirm its concrete two-hour budget before launching. The user has now approved
that budget and the optimized retry was submitted from `249eca7`. Await their
completion/failure report before retrieving this new kernel's outputs; do not
poll or submit another run. Do not infer model failure from the earlier timeout.

Local update 2026-10-07: [study prerequisites](study_prerequisites.md) now
provide deterministic manifest slicing and strict Tier 1 bootstrap analysis.
Fourteen new synthetic/CLI tests pass. Synthetic percentile interval coverage
is below nominal (F-016); validate/refine it before freezing the analysis.
The user subsequently reported 25 GPU hours and authorized efficient use of
the previously shown two-hour pilot budget. Live account verification on this
machine identifies `muhammadhamzakashif`; historical account references above
describe earlier runs. See the latest run log for this launch's source/link
and status. This update does not replace the resume order below.

1. Read F-014/F-015, D-015/D-016, and [the prepared pilot guide](real_pilot.md).
   Do not restart generator/mock work or weaken isolation. Check main is clean
   and includes `0823beb`; read current commits rather than deploying the old
   failed snapshot.
2. Review the corrected early `serving_preflight` and driver discovery. It
   searches declared real system libraries/loader cache, rejects stubs and
   non-x86-64 shared objects, and supplies `CUDA_cuda_driver_LIBRARY` explicitly
   to CMake. Both servers get only the trusted driver directory as their loader
   path. Actual discovery/build remains to be validated on Kaggle.
3. Ask for fresh remaining GPU hours; show and confirm the two-hour cap,
   15-minute reserve and 18-cell workload. Use the dedicated project-isolated
   pilot launcher, give the returned URL to the user, and do not monitor it.
4. After user-reported completion, retrieve reports. The notebook gates driver
   preflight -> complete VM checks -> pinned CUDA build/weight download -> two
   model probes -> one real B0 episode -> remaining pilot cells. If a stage
   fails, preserve its diagnostics and fix that stage before another launch.
   No weaker backend or silent model substitution is authorized.
5. If the pilot passes, review actual B0 success, variability, trap submissions,
   tokens, model/VM times and infrastructure exclusions. This pilot is one
   model, three programs, B0/M_msg/M_rt, two trials: 18 cells. The first real B0
   cell is reused, not repeated. It validates/calibrates the pipeline; it does
   not automatically freeze the multi-model study. Tune difficulty if needed,
   validate additional model/tool profiles, then record the freeze decision.
6. Complete general study operations and analysis before Tier 1: disjoint
   manifests/sharding, cross-session restart/resume policy, retry/health/provider
   controls, bootstrap CIs and remaining S1-S16 checks. Guest RAM resumption,
   automatic cross-session reruns/weight caching and larger study shards are
   not implemented by the narrow pilot. The SHA-256 algorithm-bait trap remains
   provisional (D-012); radare2/other production tools remain unvalidated.
7. Build/distribute the frozen corpus once, execute Tier 1, then consider Tier 2
   allocation, extra arms/mixed-effects analysis/transcript coding and writing
   deliverables. Tier 1 is never cut. No performance estimate comes from mock
   success or the CPU sandbox checks.

## Entry points and reports

Local preparation, without GPU use:

```powershell
.\.venv\Scripts\python.exe kaggle_project.py --verify-account
.\.venv\Scripts\python.exe -m decept_re.kaggle.pilot_launch --plan
.\.venv\Scripts\python.exe -m pytest tests/test_cuda_driver.py tests/test_real_pilot.py -q
```

Only after fresh quota and budget confirmation; replace both placeholders:

```powershell
.\.venv\Scripts\python.exe -m decept_re.kaggle.pilot_launch --remaining-hours "<CURRENT_HOURS>" --asked-at "<UTC_ISO_TIMESTAMP>" --approve-budget
```

Use a timezone-aware ISO timestamp for the current answer, e.g. a `+00:00` UTC
offset. The launcher requires committed clean source, checksummed staging and
exact private T4x2 metadata. Its final JSON returns the actual normalized kernel
reference; Kaggle may change the slug derived from the title.

Retrieve the known failed run, or substitute the new API-returned kernel ref
only after the user reports that new run completed:

```powershell
.\.venv\Scripts\python.exe kaggle_project.py kernels output zalzalakhan/decept-re-tier-0-pilot-d25edf678e1d -p data/kaggle-pilot-results/d25edf678e1d
```

| Report | Check |
| --- | --- |
| `COMBINED_STATUS.json` | Overall passed/failed/budget stop and failing stage |
| `SERVING_ENV.json` | Real driver path/hash, early preflight evidence |
| `SERVING_BUILD.log`, `server-0.log`, `server-1.log` | Configure/compile/startup and full CUDA offload |
| `VM_GATE.json`, `S4_VM.json`, `VM_S4_STATUS.json` | Isolation/transport checks; `cpu_validation_passed` separates downstream failure |
| `MODEL_PROBE.json` | Both replicas, format/token/context/stop behavior and observed throughput |
| `WALK_RESULT.json`, `results.jsonl`, transcripts | Actual oracle outcomes; infrastructure is not model failure |
| `PILOT_STATUS.json`, `state.json`, `VM_BOOT_TIMINGS.json` | Completion/pending cells, calibration and cost |
| `config.json`, build reports, DONE markers, ZIP | Exact versions/hashes/limits and durable artifacts |

A report may be absent if the run failed before its stage. `gpu_enabled=false`
inside the nested CPU report describes that probe, not the overall GPU notebook.
Kaggle COMPLETE alone is not a pass; check the saved reports and stage gates.

Main implementation: `src/decept_re/serving/llamacpp.py` (current fix),
`orchestration/pilot.py` (gates/queues/budgets), `harness/agent.py` (real loop),
`llm/local.py` (adapter), `harness/vm.py`/`vm_guest.py` (boundary), and
`kaggle/pilot_launch.py`/`pilot_bootstrap.py` (upload/bootstrap). Profiles are
`configs/kaggle_pilot.json`, `configs/experiment/tier0_pilot.yaml`,
`configs/hardware/t4x2_pilot.yaml`, `configs/models/qwen25_coder7b_pilot.yaml`.

This page is a continuation index, not permission to launch a run. New assistants
must verify current repository state and follow the linked current constraints.
