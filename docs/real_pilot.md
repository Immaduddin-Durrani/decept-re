# Combined Kaggle pilot

Status as of 2026-10-07: the first GPU attempt failed before model loading;
the driver discovery/linking fix is on main at `0823beb`. It passed local tests
and a corrected run was submitted from source `e736a27` on 2026-10-07 under
`muhammadhamzakashif/decept-re-tier-0-pilot-087720b2f7e3`. Its runtime/results
remain unknown; await user-reported completion before retrieval. Start with [the continuation guide](continuation.md)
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
No retries or model substitutions are enabled in this first pilot. A failure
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
The submitted run will supply corrected serving validation if its gates pass;
acceptance alone is not a pass (F-015/F-017).
