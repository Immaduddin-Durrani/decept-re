Current status — 2026-10-18: **Candidate execution route adopted after completed screen,100-case integration and two-profile live serving.** See [adoption decision](D:/Comsec/Project/docs/tier0_candidate_adoption.md). Earlier pending-adoption/active-run entries below are dated history. Historical artifacts are unchanged. Final study setup/roster,cue revisions/ratings/affected integration,eligibility,statistics and formal freeze remain open. No new workload authorized by adoption.

---

# Original-route profile and candidate screen

Prepared 2026-10-17; **not launched by the implementation agent**. This is a separate offline calibration workload, not a continuation of the 84/100 integration campaign, a Tier 1 launch, or adoption of the new cue designs.

Run in PowerShell:

```powershell
& 'D:\Comsec\Project\scripts\deploy_and_monitor_tier0_route_screen.ps1'
```

The command starts a hidden supervised worker and opens the live viewer. Ctrl+C closes only the viewer. The command prints its new output directory. To reopen the viewer:

```powershell
& 'D:\Comsec\Project\scripts\watch_tier0_route_screen.ps1' -Output 'PASTE_THE_PRINTED_OUTPUT_DIRECTORY'
```

### Reviewed continuation after the first instrumentation failure

Attempt `f2238be075af4b66b074338e8bd3daef` stopped before any VM boot: its image's Python source uses CRLF endings, while the first instrumentation patch expected LF bytes. Its terminal supervisor charge is 85.515 seconds. The original 39.438-second image-preparation profile remains preserved in that attempt; the incomplete profile stage is repeated with the fix, not marked passed or silently reused.

The diagnostic-only source now follows Python's universal-newline rules, verifies AST equivalence before/after newline normalization and retains the strict security-call anchors. Actual early boot metadata from both pinned images passed the small check; no full image build/boot ran during this repair. The worker performs that metadata check before any future expensive profile build. Synthetic tests cover LF, CRLF, CRCRLF, CR and rejection of a changed integrity call.

Use the reviewed continuation, which starts a new output directory and preserves the predecessor:

```powershell
& 'D:\Comsec\Project\scripts\deploy_and_monitor_tier0_route_screen.ps1' -ContinueFrom 'D:\Comsec\Project\data\tier0-route-screen\f2238be075af4b66b074338e8bd3daef'
```

The default review receipt is `data/tier0-route-screen-diagnostics-20261017/CONTINUATION_REVIEW.json`. It seals the entire failed-attempt file inventory, prior allowance and repaired code hashes. Any mismatch refuses continuation before changing the allowance. The new attempt carries 85.515 seconds plus a conservative 60-second repair-diagnostic reservation: 145.515 seconds accounted, leaving 10654.485 seconds (2h57m34.485s) of the same original screening cap, with the same 180-second export reserve. Development/review time is not represented as measured VM execution. The receipt labels the diagnostic reservation explicitly. No completed stage, episode or old result is reclassified. Running the original fresh-launch command without `-ContinueFrom` still refuses a budget reset.

The cumulative `elapsed_s` counter begins at the carried amount. Per-stage deadlines continue to be bounded by the shared residual. The final supervisor clock includes prior charges and this attempt's time; old receipts remain unchanged. No automatic retries are added. Worker stdout/stderr are explicitly retained in `WORKER_CONSOLE.log` and `WORKER_STDERR.log` even when the supervisor is hidden.

Default executable sources are in `D:\Comsec\Project\tools\route_screen`. Existing validated harness imports come from `D:\Orca\home\workspaces\Project\Comsec-Project`; existing assets come from `D:\Comsec\Project`. No source file in that sealed active checkout is modified. All three paths must exist on this machine. No downloads or new dependencies are performed.

## Budget and resource limits

- Estimated full runtime: **1h 10m–3h**, provisional. Actual work may finish or stop early. Profile allowance is at most 20 minutes. Remaining stages also have explicit per-stage deadlines, all within the shared new cap.
- **One separate 10,800-second allowance**, with a 180-second export reserve; elapsed time includes preflight, failed checks and setup. The supervisor imposes the wall cap and records the final tail. One VM at a time; analysis remains 4096 MiB and oracle 1024 MiB, with the validated command/job resource limits.
- Zero provider/model/API requests, tokens, GPU allocation or endpoint probes. Host networking is restricted to local control transport by the existing offline audit guard. QEMU has `-nic none` and existing unprivileged guest boundaries.
- The old 84 completed episodes, exact 16 pending assignments and original clocks/ledgers are read-only evidence. They are not resumed, reclassified, rescored or pooled with these checks.
- New output: `D:\Comsec\Project\data\tier0-route-screen\<new ID>`. The parent `ALLOWANCE.json` prevents a second launch from silently receiving a fresh three hours. A continuation requires an explicit predecessor and matching reviewed-repair receipt; never delete the allowance or its claims. There is no automatic resume/retry mode.
- At least the unchanged guest RAM plus 512 MiB physical/commit headroom is required before each boot. Disk preflight requires at least 8 GiB or a larger estimate based on image sizes. No old files are deleted. Sustained critical host pressure stops only the owned worker/VM tree.

## Stages

| Stage | Work / pass condition | Estimated execution |
|---|---|---|
| Profile original | Verify original evidence and boot pins; measure gzip/underlying file I/O and transformation overhead; diagnostic-only boot timestamps for relocation, runtime integrity and S4. | 10–20 minutes |
| Host composition | Build separate task-free bases for analysis/oracle; append small strictly validated target+manifest payloads; compare every filesystem entry's content and metadata with canonical old-builder output on two technical fixtures. | 5–20 minutes |
| Fresh isolation | Both roles, A→B fresh boots with distinct targets; check files, notes, tool caches and background-process markers do not carry over; check target hash, S4, networking and private paths. | 10–25 minutes |
| Matched performance | AB then BA ordering on two fixtures, each guest role, sequentially. Measure assembly, ready time, basic analysis, process peak RSS and system paging. Include task-free-base preparation and break-even cost. | 20–60 minutes |
| Functional parity | Substantive angr/Z3, Capstone/Keystone/Unicorn, GDB, radare2, tracing, five-family Ghidra, timeout/output/child cleanup/memory-limit checks; sequential pristine-oracle checks; historical cue/control exposure and private finite-trap scoring/checkpoint checks. | 20–40 minutes |
| Failure handling | Lost control channel and startup failure must remain infrastructure failures; preserve logs; reject corrupt archives before boot. | 5–15 minutes |

Individual estimates overlap the previous broad screen estimate and are provisional, not additional allowances. The global three-hour cap takes precedence over their sum. Useful early performance comparison precedes the full functional suite so a slow candidate does not spend the remaining allowance. Heavy work is sequential throughout; only lightweight heartbeat/memory sampling threads run alongside it.

## Candidate design

Keep fresh WHPX guests. Reuse **no guest RAM, process, work directory, model context, or mutable analysis state**. Build a versioned task-free base once for each role. The base contains neither `episode/target` nor `runtime/task/program`; its runtime manifest also omits the target. Analysis payloads introduce both ELF paths; oracle payloads introduce only `episode/target` and must not add `runtime/task/program`. Each role replaces only `runtime/SANDBOX_RUNTIME.json` with the matching target hash. Payload paths, bytes, modes, ownership and link counts are allowlisted. Base/target hashes and the full canonical filesystem inventory are verified. No host archive extraction occurs.

The output initramfs is one file containing two independently terminated gzip-compressed cpio archives. Supply that **single filename** to `-initrd`. Linux documents concatenated initramfs archives and trailer handling; QEMU's comma-separated multiboot syntax is not used. Permissions, limits, profiles and Ghidra wrappers remain those of the canonical selected route. Changes to the profile/wrappers are prepared in the static base using the existing reviewed builder, not omitted or bypassed.

Primary compatibility source: [Linux initramfs buffer format](https://www.kernel.org/doc/html/latest/driver-api/early-userspace/buffer-format.html). Actual compatibility with the exact pinned executable/kernel remains a measured gate in the user-launched run.

## Measurement limits and decision rules

The profiling-only image has serial-console timestamps added to `init` and the trusted guest verifier. It is a separate generated copy; source assets are untouched. It does not carry a different model prompt or alter the control protocol. Performance comparison uses **uninstrumented** original and candidate images.

The earliest `/proc/uptime` marker combines kernel initialization and initramfs expansion. It cannot separate those two intervals, and the report says so. Host gzip timings are nested wall-time estimates, not claims of pure CPU time or physical disk latency. Raw system paging counters are recorded around each matched run and are not attributed solely to QEMU. Process page faults include soft faults and are never described as hard faults. Windows physical/commit metrics and QEMU RSS are measured; missing data are not replaced with zero evidence.

Screening requires at least 10% and 5 seconds saved per sequential analysis+oracle pair after amortizing base preparation over 100 episodes, break-even within 100, and no measured peak-QEMU-RSS regression beyond 10% plus 64 MiB. These are prospective screening thresholds, not a statistical efficacy claim. Only two fixtures/order blocks are used. This benchmark deliberately serializes guest roles to respect the user's resource requirement; it does not reproduce the historical integration runner's overlapping guest lifetimes.

The canonical source/config identity and original protected evidence are checked before work and again at export. If another agent changes the active sealed source checkout during screening, the screen fails rather than accepting mixed versions.

## Evidence and interpretation

Keep `SUMMARY.json`, `PLAN.json`, `LAUNCH.json`, `source/`, `RUN_CLOCK.json`, `SUPERVISOR_CLOCK.json`, `PROTECTED_SHA256.json`, source/input hashes, archive inventories, all command/console/startup/error logs, profile/performance reports and checkpoints privately. Generated image cleanup is limited to an explicit owned-path list and logged with size/hash/recreation inputs. A hard stop can leave generated images for later reviewed cleanup.

Terminal statuses distinguish `screen_passed_candidate_not_adopted`, `candidate_not_recommended`, `host_resources_insufficient`, failures, budget stops and supervisor stops. Diagnostic failures do not become model failures. No completed-stage claim is written for a failing stage.

A successful screen still requires review, affected full 100-cell integration, final bounded real-model serving checks and a newly pinned route before uniform pre-freeze adoption. The original 84 results remain attached to their old environment. Cue-design corrections and required reviews remain separate open gates.

## Small implementation tests

Use a fresh workspace-local test temp folder, not the sandbox's default Windows temp location:

```powershell
$testTemp = 'D:\Comsec\Project\data\route-screen-unit-' + [guid]::NewGuid().ToString('N')
& 'D:\Comsec\Project\.venv\Scripts\python.exe' -B -m pytest 'D:\Comsec\Project\tools\route_screen\test_screen.py' -q -p no:cacheprovider --basetemp $testTemp
```

Measured implementation check: **46 passed in 0.39 seconds** (excluding interpreter startup). Synthetic archives only; no real boot/profile/screen has been launched. Both PowerShell scripts passed parser checks. These local checks do not establish real-guest compatibility or speed.

## Second failure repair (2026-10-17)

User continuation `a9f7d9aa03d54d45ba81a7c5baeac7bb` reached a ready guest and passed S4/private-path/network checks, then failed the global cleanup gate. The old report did not preserve the offending PID: it cannot establish an owned VM leak. The repair waits up to five seconds for the retained owned process, excludes exited process objects from inventories, records exact cleanup evidence, and refuses any live QEMU or uncertain cleanup. Primary command errors retain cleanup notes. No foreign process is killed.

The console also showed a diagnostic timestamp calling BusyBox at its former path after relocation. The marker now uses `/guestroot/bin/busybox`. Synchronous readiness memory sampling covers short guests. Source assets and the active harness remain unchanged.

66 synthetic checks passed in 0.84s; actual pinned early metadata for both roles passed in 0.219s, plus Ruff and both PS parser checks. No repair VM or provider call. These checks do not establish full guest/candidate success.

The second supervisor clock is cumulative **274.062s**. Another conservative **60s** diagnostic reservation yields **334.062s charged**, **10465.938s remaining** in the same original three-hour screening cap (including its unchanged 180s export reserve). The new receipt seals both failed attempts and repaired sources; it never resets the ledger. Original 84 study results remain untouched.

Deploy and monitor, only when the user executes:

```powershell
& 'D:\Comsec\Project\scripts\deploy_and_monitor_tier0_route_screen.ps1' `
  -ContinueFrom 'D:\Comsec\Project\data\tier0-route-screen\a9f7d9aa03d54d45ba81a7c5baeac7bb' `
  -ContinuationReview 'D:\Comsec\Project\data\tier0-route-screen-cleanup-diagnostics-20261017\CONTINUATION_REVIEW.json'
```

Prepared, not relaunched. Existing failed evidence remains intact. Expected remaining execution is approximately 1–3 hours, bounded by the residual allowance; stop early on safety/performance/resource failure.

## Role-layout repair and latest continuation (2026-10-17)

Attempt `75164616f9174262aa341ef23e149230` completed profiling and analysis host parity for both fixtures, then failed because composition wrongly required the oracle to have the analysis layout. The actual pinned oracle has only `episode/target`, and its complete runtime manifest correctly lacks `task/program`. The repair explicitly validates each role, preserves its exact target set, and forbids cross-role injection or false manifest claims.

89 synthetic tests passed in 1.19s. Actual pinned oracle composition matched all 3,209 filesystem entries against the canonical builder in 13.718s; no VM or API launched. Diagnostic images have a hash/size inventory under `data/tier0-route-screen-role-diagnostics-20261017/PINNED_ORACLE_COMPOSITION_CHECK.json`. Candidate guest compatibility remains pending.

Reuse the completed frozen profile reports. Reference images were cleaned after failure and must be recreated, with their work charged. Do not repeat profiling VM boots. Retry the incomplete host stage; earlier partial host checks remain evidence. Cumulative 675.797s plus 60s conservative diagnostic reservation yields **735.797s charged**, **10064.203s remaining** (2h47m44s, including unchanged 180s export reserve). No allowance reset and no change to the original 84 integration results.

Latest deploy-and-monitor command (not executed by the repair agent):

```powershell
& 'D:\Comsec\Project\scripts\deploy_and_monitor_tier0_route_screen.ps1' `
  -ContinueFrom 'D:\Comsec\Project\data\tier0-route-screen\75164616f9174262aa341ef23e149230' `
  -ContinuationReview 'D:\Comsec\Project\data\tier0-route-screen-role-diagnostics-20261017\CONTINUATION_REVIEW.json'
```

Expected remaining execution is approximately **1–2h40m**, bounded by the residual cap and early-stop gates. This is provisional, not a guaranteed completion time. Earlier commands/receipts above are historical and must not be used as the latest continuation.

## Oracle work-copy probe repair: current continuation (2026-10-17)

Attempt `ec9f579df3ea45d1867f90460b8578cd` completed composition/parity for both roles and both analysis isolation boots. The first oracle hash probe incorrectly assumed analysis's `/task/program`. Pinned `LinuxSandbox` exposes `/work/program` to both roles; `GuestOracle` scores `./program`. The revised check hashes the public work copy, also verifies the immutable copy for analysis, and requires its absence for oracle. No target is added to the oracle.

96 local tests passed in 1.40s, including actual execution of the probe code on small role-specific filesystem fixtures, the four-branch isolation control flow with fake guest transport, recovered base identity and nested evidence reuse. Ruff and PS syntax pass. Source interface hashes/review are under `data/tier0-route-screen-work-target-diagnostics-20261017/ROLE_INTERFACE_REVIEW.json`. No VM or API launched by repair.

The continuation reuses completed profile/host-parity reports. Deleted reference/base images are recreated; their full base hashes, manifests, inventories and metadata must match the completed records. Recovery work is charged to the campaign; performance uses the original recorded one-time preparation cost and separately records recovery cost. All four boots of the incomplete isolation stage run again; earlier partial checks remain preserved.

Prior cumulative 1058.484s plus conservative 60s repair reservation = **1118.484s charged**, **9681.516s remaining (2h41m22s)** within the SAME original three-hour cap, including its 180s export reserve. Original 84 study results/clocks remain separate and unchanged.

Use this latest command; earlier continuation commands above are historical:

```powershell
& 'D:\Comsec\Project\scripts\deploy_and_monitor_tier0_route_screen.ps1' `
  -ContinueFrom 'D:\Comsec\Project\data\tier0-route-screen\ec9f579df3ea45d1867f90460b8578cd' `
  -ContinuationReview 'D:\Comsec\Project\data\tier0-route-screen-work-target-diagnostics-20261017\CONTINUATION_REVIEW.json'
```

Prepared, not launched. Remaining execution estimate **1–2h30m**, bounded by residual cap and early-stop gates; candidate compatibility/performance and adoption remain pending.
