# Linux agent sandbox (linux-sandbox-v1)

The real-tool boundary is implemented separately from the scripted mock runner.
It does not start a model or enable the real-model walking skeleton. No API keys
are needed. Use the operator-owned profile in `configs/sandbox/linux.json`.
`LinuxSandbox` is an episode context manager; `AgentTools` dispatches existing
`ToolCall` contracts and records existing `Submission` contracts. The caller must
handle `SandboxUnavailable` and oracle failures as infrastructure errors, and
handle `ToolRejected` as a rejected request. It must still implement the agent
loop, step/token limits, checkpoints and scored termination.

## Boundary

Each episode receives a private temporary directory containing only a copied
variant binary. Bubblewrap creates user, mount, network, PID, IPC, UTS and cgroup
namespaces. Namespace creation is mandatory. There is no host-command fallback.
Only the episode and a curated, checksummed runtime are mounted. Host home,
credentials, datasets, source, oracle and other episode directories are absent.
`/proc` describes the new PID namespace; devices and temporary storage are newly
created. Environment and inherited descriptors are scrubbed. Oracle scoring
happens in the supervisor and never mounts private data into the agent.

Execution mode accepts a shell command inside that boundary. Static mode accepts
only fixed objdump/readelf/nm/strings arguments ending in `program`, with no shell,
interpreter, debugger, tracing, plugins, response files or redirection. The binary
has no execute permission and the episode mount is read-only. This is an enforced
broker policy plus filesystem isolation, not an instruction in a prompt. The
private `_run` method belongs to the trusted supervisor and is never an agent API;
static mode does not expose a loader or programmable tool that could interpret
binary contents. Programmable tools such as radare2 require an additional reviewed
static policy before being enabled there. This restricted static toolset must be
recorded in an eventual ablation's frozen configuration and limitations.

The reader invokes cat inside the namespace. It never opens an agent path with
host Python, so even symlinks created by an executing agent cannot expose host
files. Requests use canonical relative paths. The submission tool enforces the
configured maximum (at most three under the shared harness contract), and checks
mode/output policy agreement with that contract.

Tool output is drained into bounded head/tail buffers rather than captured without
limit. Each command has wall/CPU, address-space, process and per-file size limits.
Timeouts kill the namespace supervisor/process group; namespace death removes its
children. Episode directories are removed on normal and exceptional context exit.
RLIMIT_NPROC counts the host UID's processes and is not a cgroup-based per-episode
quota; privileged/root launches must not be used for research. RLIMIT_FSIZE limits
individual files, not aggregate disk use; aggregate disk/cgroup guards remain a
runner requirement before unattended experiments. Limits are provisional and
must be calibrated uniformly before freezing.

## Build and probe on Linux

Install system bubblewrap, util-linux (prlimit/ldd), gcc and binutils first. Do not
install these into Python requirements. No new Python dependency was introduced.
The runtime builder copies only selected trusted system executables and their
loader/shared-library dependencies; it never runs ldd on a generated/agent binary.
It rejects an existing destination and produces a checksum manifest. Runtime
integrity is checked before each episode. Keep the bundle operator-owned and
outside all episode mounts.

```sh
python -m decept_re.harness.runtime --config configs/sandbox/linux.json
python -m decept_re.harness.smoke --config configs/sandbox/linux.json --report /tmp/S4.json
```

The example profile targets Kaggle paths; on another Linux machine supply a local
copy with an appropriate absolute `runtime_root` and tool paths. The report records
profile/runtime hashes, platform and bubblewrap version. Failed probes return
nonzero and write `status=failed`; macOS cannot produce a passing S4 report.

The builder supports explicit additional trusted executables through `--tool`,
but executables needing plugin/data trees (radare2/Ghidra/gdb) need a reviewed
extended offline bundle and their own probes. The initial bundle contains shell,
cat, chmod and binutils. Advanced analysis tools are not claimed as validated.
Pin/distribute the tested bundle and include its profile/hash in experimental
provenance/configuration before real-model runs; the current standalone sandbox
profile is not yet integrated into experimental config_hash or launch gates.

S4 checks real execution, distinct network namespaces and blocked access to a
host listening socket, scrubbed environment, inaccessible private host files,
reader symlink escapes, episode isolation/cleanup, bounded flooding/timeouts,
static request rejection, direct execute-permission rejection and the read-only
mount. This is a CPU-only probe; no model requests or GPU time are needed.
The Linux CLI must also pass on Kaggle itself before any real agent runs there.

## Private Kaggle CPU deployment

The project-isolated `kaggle_project.py --cpu-smoke` path now includes S4 after
Linux tests, the mock walking pipeline and the generator check. It installs the
configured system packages from `configs/kaggle_sandbox_smoke.json`, builds the
runtime in temporary storage and runs the probe as an unprivileged user. It keeps
`S4_KAGGLE.json` even when namespaces are blocked. GPU and TPU metadata remain
exactly false; no hosted request or model is involved. The private output report
must be inspected before claiming Kaggle isolation. Account identity comes from
the current ignored `.env`; historical run-log usernames are not reused.

Startup failures now include `diagnostics` in the S4 report: launcher-prefixed
stderr, return code and timeout status. Only bwrap/prlimit error lines are
retained, with host paths and credential patterns redacted. The same safe fields
are printed in the kernel log; arbitrary agent output is not logged this way.

## QEMU guest validation on Kaggle

The host namespace denial remains recorded in F-010. A private CPU-only QEMU
TCG guest now passes the complete existing S4 checks as UID/GID 65534 (F-012).
The guest uses a normal tmpfs root after switch_root; its bubblewrap policy is
unchanged. No guest network device or shared host folders are configured.

`python -m decept_re.kaggle.vm_probe --sandbox` submits a separate private CPU
validation kernel. It uses `configs/kaggle_vm_s4.json`, curated standard-library
resources, and the checksummed guest kernel. It does not enable real agents.

`harness/vm.py` provides bounded JSON shell/reader requests over a dedicated
serial socket. Invalid/oversized/mismatched replies fail as infrastructure errors
and close the VM. The guest drops privileges before S4 and tools. AgentTools
retains submit/oracle dispatch on the trusted side; no oracle data enters the VM.
Each episode gets a fresh VM. Cleanup time is reserved within the request budget.

F-014 records the corrected `9de9317be8a3` CPU run: all 20 integration checks
and all 10 S4 checks passed, including Python/binutils/GDB, reader/flood/reset,
actual AgentTools dispatch, private pristine scoring and submission limits.
Trusted oracle/schema code and pinned host dependencies are added after sealing
the guest archive. Reports include runner/kernel/image/binary/profile/runtime
hashes. Scripted calls validate plumbing only, not model capability.

The combined real-pilot runner adds resource accounting and configuration/launch
gates, but its first GPU attempt failed at CUDA serving setup after all CPU checks
passed again (F-015). No model loaded or episode ran. The published driver-library
fix `0823beb` remains unverified on Kaggle. CPU reports now preserve
`cpu_validation_passed` so a downstream build error is not mistaken for failed
isolation. See [the current handoff](continuation.md) and [pilot guide](real_pilot.md).
No weaker fallback or study freeze is enabled. Give the user the next launch
link without monitoring; retrieve outputs only after user-reported completion.
