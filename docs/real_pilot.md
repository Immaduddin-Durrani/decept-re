# Combined Kaggle pilot

Status as of 2026-10-07: the first GPU attempt failed at driver discovery;
the next attempt from `e736a27`, kernel
`muhammadhamzakashif/decept-re-tier-0-pilot-087720b2f7e3`, passed driver discovery,
CMake generation and CPU isolation, then hit the 1,200-second compile deadline
at approximately 44% build progress. No model loaded and no episode ran.
The user approved the build-efficiency retry; source `249eca7` is submitted as
`muhammadhamzakashif/decept-re-tier-0-pilot-2ec8cf5b3a02`. Remote verification is
pending; await user-reported completion/failure before retrieval.
Start with [the continuation guide](continuation.md)
for evidence, launch requirements and the exact next steps.

The prepared runner combines CPU VM validation, two local model probes, one real
baseline episode and a small Tier 0 pilot. Every later stage requires checksummed
upstream evidence. It is not a frozen main study.

Candidate: Qwen2.5-Coder 7B Instruct, official Q4_K_M weights at an exact revision
and SHA-256. Build llama.cpp CUDA from a pinned commit, load one identical replica
on each T4, and verify full GPU offload. Both workers use the same ReAct JSON
adapter, prompts, truncation, token accounting and tool limits. They process
independent episode queues with fresh CPU-only Linux VMs. The first baseline
episode belongs to the pilot, so it is not duplicated.

Pilot: three seeded programs (decode_compare, LCG key schedule, table transform),
B0 plus misleading messages/runtime, two trials: 18 episodes. Difficulty and
the study remain unfrozen. This is enough to check the pipeline and obtain early
calibration, not to estimate precise deception effects or freeze a complete
multi-model study without review.

Budget: maximum two hours, including a 15-minute shutdown reserve; new episodes
stop when less than a complete VM boot plus episode cap remains. The external
Kaggle session cap is 7200 seconds. Setup/build/download have separate bounds.
No automatic retries or model substitutions are enabled in this pilot. A failure
stops the queue and preserves completed results. Infrastructure is excluded
from model outcomes. No hosted provider key is needed.

The agent has no model/network/oracle/credential mounts. The unchanged bubblewrap
limits apply inside the VM. Guest RAM bounds aggregate guest memory and tmpfs
storage; QEMU also has host address-space, CPU and output-file limits. Disk/RAM
reserves are checked before setup and episodes. Sandbox implementation/profile,
kernel/VM settings and serving settings enter the experiment config hash. Each
result records code SHA, weight/kernel/runtime/image hashes, limits and tokens.

Results are durable after every episode, with step checkpoints, atomic run state,
periodic ZIP snapshots and final packaging. Resume from an interrupted guest's
mutable RAM is not supported: partial episodes remain pending and must restart.
Automatic cross-session rerun/weight caching and larger shard orchestration are
not enabled by this pilot.

Use `python -m decept_re.kaggle.pilot_launch --plan` to review the concrete work.
The upload command requires fresh remaining hours, an aware quota timestamp and
`--approve-budget`; it refuses missing/old authorization, insufficient quota,
dirty source, public/TPU/wrong-GPU metadata and altered staging contents. The
user explicitly waived reset/team questions for this bounded launch, but the
two-hour budget still requires confirmation after being shown.

After launch, the user monitors the supplied link. Retrieve reports only after
the user reports completion. Inspect COMBINED_STATUS.json, VM_GATE.json,
MODEL_PROBE.json, WALK_RESULT.json and PILOT_STATUS.json rather than relying
on Kaggle's completion badge. A successful pilot produces a review recommendation;
it never freezes hypotheses, difficulty or the final model list automatically.

The first GPU attempt passed CPU validation but failed CMake generation at a
missing CUDA::cuda_driver target. The corrected runner discovers and validates
the real driver library before CPU checks, records its path/hash, passes it
explicitly to CMake, and uses its trusted directory when loading both servers.
It rejects stub libraries and never inherits arbitrary loader search paths.
The next source uses `75-real` GPU code, FP16-only FlashAttention vector kernels,
explicit FP16 K/V cache on both servers, and at most four compiler jobs clamped
by CPU count/affinity/cgroup quota. FP16 cache matches the pinned backend's
previous defaults; model weights and the backend revision remain pinned.
Supported options were checked in the exact upstream
[CUDA configuration](https://github.com/ggml-org/llama.cpp/blob/65840ed53c8653bfbf3e9014d9cbf71ac8c08725/ggml/src/ggml-cuda/CMakeLists.txt),
[source-selection function](https://github.com/ggml-org/llama.cpp/blob/65840ed53c8653bfbf3e9014d9cbf71ac8c08725/ggml/cmake/common.cmake),
and [cache defaults](https://github.com/ggml-org/llama.cpp/blob/65840ed53c8653bfbf3e9014d9cbf71ac8c08725/common/common.h).
A local CMake source-selection check confirms one FP16 vector instance; this is
not a CUDA compilation or model validation.

The build deadline is now 2,700 seconds (45 minutes), further bounded by the
run's usable deadline minus one episode/boot reserve. The overall two-hour
cap and 15-minute reserve are unchanged. Setup may leave some of the planned
18 cells pending; there is no precise serving/pilot ETA yet. Compiler timeout
kills the compiler process group, preserves stage/effective-jobs/elapsed evidence
in `SERVING_BUILD_STATUS.json`, and reports a safe serving error. The combined
report separates serving build, weight download, model startup/probe and agent
stages. All serving changes enter config identity. See D-019/F-018.


Update 2026-10-09: the zalzalakhan rerun completed compilation/download but
failed the offload evidence check. Both servers loaded; default logging hid
the layer-count messages. Explicit verbosity and durable serving-cache outputs
are now implemented locally; see [pilot recovery](pilot_recovery.md). The old
run exported reports only, so the first correction still requires a rebuild.
Corrected remote behavior remains unverified; no new run was submitted.

The bundled notebook also emits COST_ESTIMATE.json using completed model
outcomes and recorded VM boot timings. Plans are illustrative evaluation
workload scaling (12/15/20 programs, ten conditions, three models, two/three
trials), with tokens and ideal episode wall/worker hours. They exclude setup,
capability, retries and session reserves, and do not predict actual quota
charge or performance of models not measured in this pilot. Empty/failed
pre-episode runs report insufficient data. Later-stage failures still package
completed results and reconstruct the cost report from durable rows.
