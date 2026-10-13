# Focused TCG / Java / Ghidra diagnostic, 2026-10-12

Latest uploaded GPU run stopped at ~1116 seconds, not five hours. Its cumulative
campaign elapsed receipt is 2575.16 seconds, including the prior 1469.85-second floor.
The first Ghidra call completed nine functions in 300.74s. The second failed in
324.98s: `javac` inside Ghidra rejected both Ghidra classes and Java's own
`PrintWriter` and `StandardCharsets` classes as invalid. No model tests started.
Fresh caches did not prevent this. The independent compiler evidence probe timed
out after 45s; that timeout does not explain the original failed compilation.

## Research and choice of evidence

Reviewed official sources on 2026-10-12:

- [JDK 25 launcher and unified logging](https://docs.oracle.com/en/java/javase/25/docs/specs/man/java.html):
  use `-Xlog:exceptions=info,class+load=info,class+path=info,verification=info,gc=info,jit+compilation=debug`
  with UTC/uptime/PID/TID/level/tags and rotating files. `-XX:ErrorFile` saves fatal
  JVM reports. `-Xint` disables JIT, making it a comparison rather than an assumed fix.
- [JDK 25 compiler](https://docs.oracle.com/en/java/javase/25/docs/specs/man/javac.html):
  `-verbose` exposes compiler file-loading activity; independent compilation uses
  `-proc:none`, `-XDrawDiagnostics` and a recorded classpath. This is a separate probe,
  not a substitute for the original in-process Ghidra compiler output.
- [Ghidra HeadlessAnalyzer source](https://github.com/NationalSecurityAgency/ghidra/blob/master/Ghidra/Features/Base/src/main/java/ghidra/app/util/headless/HeadlessAnalyzer.java):
  retain separate application and script logs as well as combined stdout/stderr;
  check script/decompilation markers, not only headless exit status.
- [Ghidra compiler/bundle source](https://github.com/NationalSecurityAgency/ghidra/blob/master/Ghidra/Features/Base/src/main/java/ghidra/app/plugin/core/osgi/GhidraSourceBundle.java):
  final bundle/script-load errors may be downstream of compilation diagnostics.
  Preserve the entire bounded original log, including the first error.
- [QEMU logging](https://www.qemu.org/docs/master/system/qemu-manpage.html) and
  [tracing](https://www.qemu.org/docs/master/devel/tracing.html): use `-d guest_errors -D FILE`,
  serial boot output and stderr. Instruction tracing/single-stepping would heavily
  perturb performance and does not automatically explain Java-level failures.

Logging changes can affect timing. This diagnostic is not an exact replay of a
successful experiment and does not establish an underlying QEMU/JIT defect.
`UnknownHostException` in Log4j startup also appeared in a passing invocation; it
must not automatically be treated as the decisive failure.

## Notebook

`notebooks/decept_re_tcg_ghidra_debug.ipynb` is a new private CPU notebook. Existing
notebooks are preserved. Existing private rich-assets dataset is reused without
upload. No NVIDIA secret, model weights, tokenizers or provider calls are needed.
No host pip install is needed; authenticated payload is stdlib-only.

Run with **Accelerator None**, Internet ON for QEMU installation, and
`APPROVE_RUN=True`. CPU host resource counters are saved; this matches the earlier
successful CPU platform, not the T4×2 host of the failed compatibility batch.

Three independent fresh VMs compare:

1. Fresh cache + original Java settings (current failing behavior).
2. Original cache behavior + original Java settings.
3. Fresh cache + original settings plus `-Xint` (one-variable comparison against 1).

Each arm starts with two tiny script loads importing the same four classes, with
autoanalysis disabled to reach compilation sooner. It then hashes selected Java/
Ghidra files, independently compiles the original script, and performs two full
decompilations. Java errors do not abort subsequent probes or arms. If isolation
fails or the guest is unavailable, record the failure and move to the next fresh VM;
never execute guest tasks on the host. Warm-up probes alter state; passing these
is not proof of an unchanged original wrapper sequence.

Retains pinned base/kernel/ELF, TCG, one vCPU, 4096MiB analysis VM, 10GiB host address
cap, 3600s host CPU cap, 600s boot, 2GiB command memory, and 900s host/guest command
boundaries. No scoring VM is booted. Probe caps: 360s script, 240s independent
compiler, 750s full decompilation; diagnostic lifetime up to 3600s rather than the
original 1800s, to fit sequential comparisons. Whole notebook hard cap 7200s.
Expected 45–100 minutes, dependent on TCG speed; first compiler probe needs only
one boot, without unrelated Python/library/basic-tool gates.

Full diagnostic launches call the same analyzeHeadless executable with the original
readOnly project/import/script arguments plus logging. They bypass the old headless
wrapper's environment reset so the recorded flags reach Java. They are diagnostic
launches, not proof the unchanged wrapper is fixed.

Every probe saves exact arguments, Java options, start/end/duration/return code,
timeout, complete bounded exception chains, class load/verification/JIT/GC events,
process/thread wait-state snapshots, application/script/compiler logs, crash reports
and archive checksums. Timeout requests a SIGQUIT thread dump, then terminates only
its process group. Selected JAR classes are read by Python to verify CRC, magic,
version and hash independently of Java; guest file hashes are compared with the
pinned base CPIO bytes. The Java runtime modules file is hashed, not extracted.

Console output is compact. JVM logs rotate at 2MiB with two archived files; each
guest export retains up to 2MiB per file and 16MiB raw total, explicitly recording
any truncation. Evidence is transferred through the existing validated VM channel.
No ptrace/strace fallback, network, new privilege or global sandbox change.

Reports checkpoint after every probe and at finalization to
`/kaggle/working/tcg-ghidra-debug-results.zip` and `.zip.sha256`.
Download before session deletion. Repeated execution creates a separate output
folder; fresh sessions rerun diagnostics, rather than restoring mutable VM state.
The old compatibility campaign's model checkpoints are untouched. This CPU-only
diagnostic does not launch or reset that five-hour GPU campaign.

Interpretation: unchanged hashes with compiler errors rule out changed on-disk
bytes for the checked files, not every possible corruption. A baseline failure
and repeated `-Xint` success support a workaround for this session, not definitive
proof of the root cause or absence of intermittent failures.
