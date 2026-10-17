"""Separate three-hour offline VM-route screen. --run is user-launched only."""

import argparse
from contextlib import contextmanager
import ctypes
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import uuid

import screen_composition as composition

VERSION = "fresh-whpx-composition-screen-v1"
CAP = 10800
RESERVE = 180
OLD_ID = "955487e4a5c84ee9b97efcc73fb5a14b"
FIXTURE_ID = "62a1b6128df544288c99275db514932d"
STAGES = [
    "profile_original",
    "host_composition",
    "fresh_isolation",
    "matched_performance",
    "functional_parity",
    "failure_handling",
]
STAGE_CAPS = dict(
    profile_original=1200,
    host_composition=1200,
    fresh_isolation=1800,
    matched_performance=2400,
    functional_parity=2100,
    failure_handling=600,
)


def utc():
    return datetime.now(timezone.utc).isoformat()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    temp.replace(path)


def system_memory():
    class Perf(ctypes.Structure):
        _fields_ = (
            [("cb", ctypes.c_ulong)]
            + [
                (n, ctypes.c_size_t)
                for n in (
                    "CommitTotal",
                    "CommitLimit",
                    "CommitPeak",
                    "PhysicalTotal",
                    "PhysicalAvailable",
                    "SystemCache",
                    "KernelTotal",
                    "KernelPaged",
                    "KernelNonpaged",
                    "PageSize",
                )
            ]
            + [(n, ctypes.c_ulong) for n in ("HandleCount", "ProcessCount", "ThreadCount")]
        )

    api = ctypes.WinDLL("psapi", use_last_error=True)
    api.GetPerformanceInfo.argtypes = [ctypes.POINTER(Perf), ctypes.c_ulong]
    api.GetPerformanceInfo.restype = ctypes.c_int
    value = Perf()
    value.cb = ctypes.sizeof(value)
    if not api.GetPerformanceInfo(ctypes.byref(value), value.cb):
        raise OSError("Host memory measurement unavailable")
    return dict(
        available=value.PhysicalAvailable * value.PageSize,
        physical_total=value.PhysicalTotal * value.PageSize,
        committed=value.CommitTotal * value.PageSize,
        commit_limit=value.CommitLimit * value.PageSize,
    )


def process_memory(process):
    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
            (n, ctypes.c_size_t)
            for n in (
                "peak_rss",
                "rss",
                "peak_paged",
                "paged",
                "peak_nonpaged",
                "nonpaged",
                "pagefile",
                "peak_pagefile",
                "private",
            )
        ]

    c = Counters()
    c.cb = ctypes.sizeof(c)
    api = ctypes.WinDLL("psapi", use_last_error=True)
    api.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong]
    if not api.GetProcessMemoryInfo(ctypes.c_void_p(process._handle), ctypes.byref(c), c.cb):
        return None
    return dict(
        peak_rss=c.peak_rss,
        rss=c.rss,
        private=c.private,
        total_faults=c.faults,
        faults_definition="all process faults, not hard faults or disk reads",
    )


def powershell_json(code):
    executable = (
        Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    result = subprocess.run(
        [str(executable), "-NoProfile", "-NonInteractive", "-Command", code],
        capture_output=True,
        timeout=15,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        raise RuntimeError("Host inventory/performance query failed")
    return json.loads(result.stdout.decode("utf-8-sig").strip() or "null")


def paging():
    try:
        return powershell_json(
            "Get-CimInstance Win32_PerfRawData_PerfOS_Memory | "
            "Select-Object PagesInputPersec,PageReadsPersec,Timestamp_PerfTime,Frequency_PerfTime | ConvertTo-Json -Compress"
        )
    except Exception:
        return dict(unavailable=True)


def paging_delta(before, after):
    try:
        dt = (int(after["Timestamp_PerfTime"]) - int(before["Timestamp_PerfTime"])) / int(
            after["Frequency_PerfTime"]
        )
        pages = int(after["PagesInputPersec"]) - int(before["PagesInputPersec"])
        reads = int(after["PageReadsPersec"]) - int(before["PageReadsPersec"])
        if dt <= 0 or min(pages, reads) < 0:
            raise ValueError("Counter reset or wrap")
        return dict(
            system_pages_read=pages,
            system_page_reads=reads,
            seconds=dt,
            attribution="system-wide, not solely QEMU",
        )
    except (KeyError, ValueError, ZeroDivisionError, TypeError):
        return dict(unavailable=True)


def performance_decision(rows, one_time):
    before = sum(r["total_s"] for r in rows if r["route"] == "original")
    after = sum(r["total_s"] for r in rows if r["route"] == "candidate")
    saved_per_episode = (before - after) / 2
    amortized = after / 2 + one_time / 100
    baseline = before / 2
    fraction = (baseline - amortized) / baseline
    break_even = math.ceil(one_time / saved_per_episode) if saved_per_episode > 0 else None
    old_peak = max(r["peak_rss"] for r in rows if r["route"] == "original")
    new_peak = max(r["peak_rss"] for r in rows if r["route"] == "candidate")
    memory_ok = min(old_peak, new_peak) > 0 and new_peak <= old_peak * 1.10 + 64 * 1024**2
    return dict(
        original_seconds_per_episode=baseline,
        candidate_seconds_per_episode=after / 2,
        one_time_preparation_s=one_time,
        amortized_candidate_at_100_episodes_s=amortized,
        savings_fraction_at_100=fraction,
        break_even_episodes=break_even,
        peak_qemu_rss_original=old_peak,
        peak_qemu_rss_candidate=new_peak,
        memory_gate=memory_ok,
        useful=fraction >= 0.10
        and baseline - amortized >= 5
        and break_even is not None
        and break_even <= 100
        and memory_ok,
    )


def active_qemu():
    value = powershell_json(
        "$live = @(Get-Process -Name 'qemu-system-x86_64' -ErrorAction SilentlyContinue | "
        "ForEach-Object { try { if (-not $_.HasExited) { [int]$_.Id } } "
        "catch { [int]$_.Id } }); ConvertTo-Json -InputObject $live -Compress; exit 0"
    )
    return [] if value is None else value if isinstance(value, list) else [value]


def guest_cleanup_report(process, query=active_qemu, timeout=5):
    """Observe owned exit without killing anything; retain live PID evidence."""
    report = dict(owned_pid=None, owned_exit_code=None, live_pids=[], errors=[])
    if process is not None:
        report["owned_pid"] = process.pid
        try:
            report["owned_exit_code"] = process.wait(timeout=timeout)
        except Exception as error:
            report["errors"].append(f"owned exit not confirmed: {type(error).__name__}: {error}")
    try:
        report["live_pids"] = query()
    except Exception as error:
        report["errors"].append(f"live inventory unavailable: {type(error).__name__}: {error}")
    report["passed"] = not report["errors"] and not report["live_pids"]
    return report


def enforce_guest_cleanup(report, primary=None):
    if not report["passed"]:
        message = "Guest cleanup verification failed: " + json.dumps(report)
        if primary is not None:
            primary.add_note(message)
        else:
            raise RuntimeError(message)


class GateStop(Exception):
    pass


class ResourceStop(GateStop):
    pass


def continuation_state(allowed, previous, review_path, inputs):
    """Verify a specific reviewed predecessor, immutable evidence and source repair."""
    previous = previous.resolve()
    allowed = allowed.resolve()
    if previous == allowed or not previous.is_relative_to(allowed):
        raise ValueError("Continuation predecessor escapes screening outputs")
    review = json.loads(review_path.read_bytes())
    known_errors = {
        "reviewed_oracle_work_target_probe_repair": "RuntimeError: Guest Python check failed: Traceback (most recent call last):\n  File \"<string>\", line 1, in <module>\n    import hashlib; print(hashlib.sha256(open('/task/program','rb').read()).hexdigest())\n                                         ~~~~^^^^^^^^^^^^^^^^^^^^^^\nFileNotFoundError: [Errno 2] No such file or directory: '/task/program'\n",
        "reviewed_line_ending_instrumentation_repair": "ValueError: Unknown verification instrumentation anchors",
        "reviewed_cleanup_liveness_and_relocation_marker_repair": "RuntimeError: QEMU remains active after owned guest cleanup; stop screening",
        "reviewed_role_specific_composition_repair": "ValueError: Reference must contain both declared public targets and manifest",
    }
    reused = (
        ["profile_original"]
        if review.get("status") == "reviewed_role_specific_composition_repair"
        else []
    )
    if review.get("status") == "reviewed_oracle_work_target_probe_repair":
        reused = ["profile_original", "host_composition"]
    failed_stage = (
        "fresh_isolation"
        if len(reused) == 2
        else "host_composition"
        if reused
        else "profile_original"
    )
    if (
        review.get("status") not in known_errors
        or Path(review["previous"]).resolve() != previous
        or review.get("cap_s") != CAP
    ):
        raise ValueError("A matching reviewed repair receipt is required")
    ledger = allowed / "ALLOWANCE.json"
    if composition.file_sha(ledger) != review["previous_allowance_sha256"]:
        raise ValueError(
            "Screening allowance moved or changed; review current owner before continuation"
        )
    allowance = json.loads(ledger.read_bytes())
    if (
        allowance["cap_s"] != CAP
        or allowance["status"] != "failed"
        or Path(allowance["owner_output"]).resolve() != previous
        or json.loads((previous / "SUPERVISOR_CLOCK.json").read_bytes()) != allowance
    ):
        raise ValueError("Prior spending/ownership receipt mismatch")
    summary = json.loads((previous / "SUMMARY.json").read_bytes())
    if (
        summary.get("status") != "failed"
        or summary.get("terminal_stage") != failed_stage
        or summary.get("completed_stages") != reused
        or summary.get("error") != known_errors[review["status"]]
        or summary.get("model_requests") != 0
    ):
        raise ValueError("This receipt covers only its specifically reviewed stage failure")
    old_files = {}
    for relative, expected in review["frozen_previous_files"].items():
        p = (previous / relative).resolve()
        if not p.is_relative_to(previous) or p.is_symlink() or composition.file_sha(p) != expected:
            raise ValueError("Failed attempt evidence changed")
        old_files[str(p)] = expected
    actual = {p.relative_to(previous).as_posix() for p in previous.rglob("*") if p.is_file()}
    if actual != set(review["frozen_previous_files"]):
        raise ValueError("Failed attempt inventory changed")
    if (previous / "CONTINUATION.json").exists():
        inherited = json.loads((previous / "CONTINUATION.json").read_bytes())
        for path, expected in inherited["frozen_previous_files"].items():
            target = Path(path).resolve()
            if not target.is_relative_to(allowed) or composition.file_sha(target) != expected:
                raise ValueError("Ancestor screening evidence changed")
            old_files[str(target)] = expected
    for relative, expected in review["repaired_sources"].items():
        p = (inputs / relative).resolve()
        if not p.is_relative_to(inputs.resolve()) or composition.file_sha(p) != expected:
            raise ValueError("Repaired source changed after local checks")
    diagnostic = review["diagnostic_reserved_s"]
    if type(diagnostic) not in (int, float) or not math.isfinite(diagnostic) or diagnostic < 0:
        raise ValueError("Invalid diagnostic charge")
    charged = allowance["elapsed_s"] + diagnostic
    if not math.isfinite(charged) or charged < 0 or charged + RESERVE + 600 >= CAP:
        raise TimeoutError("Insufficient original screening residual for reviewed continuation")
    return dict(
        previous=str(previous),
        prior_charged_s=charged,
        previous_elapsed_s=allowance["elapsed_s"],
        diagnostic_reserved_s=diagnostic,
        review_path=str(review_path.resolve()),
        review_sha256=composition.file_sha(review_path),
        previous_allowance_snapshot=allowance,
        frozen_previous_files=old_files,
        completed_stages_reused=reused,
        resumption="reuse verified completed reports; rebuild deleted images and verify identities; retry incomplete isolation stage"
        if reused
        else "repeat incomplete diagnostic profile only; no scored study episode is rerun",
    )


class Campaign:
    def __init__(self, args):
        self.args = args
        self.out = args.output
        self.root = args.root
        self.inputs = args.inputs
        self.prior_charged_s = getattr(args, "prior_charged_s", 0)
        self.started = time.monotonic() - self.prior_charged_s
        self.deadline = self.started + CAP - RESERVE
        self.stage = "preflight"
        self.stage_deadline = self.deadline
        self.rows = []
        self.bases = {}
        self.image_paths = set()
        self.index = 0
        self.current_vm = None
        self.completed = []
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.thread = None
        self.peak_host_commit = 0
        self.minimum_available = None

    def event(self, event, **value):
        with self.lock:
            row = dict(
                event=event,
                stage=self.stage,
                elapsed_s=round(time.monotonic() - self.started, 3),
                **value,
            )
            with (self.out / "PROGRESS.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, sort_keys=True) + "\n")
            print(f"{row['elapsed_s']:.1f}s | {event} | " + json.dumps(value), flush=True)

    def clock(self):
        with self.lock:
            save(
                self.out / "RUN_CLOCK.json",
                dict(
                    elapsed_s=round(time.monotonic() - self.started, 3),
                    cap_s=CAP,
                    save_reserve_s=RESERVE,
                    stage=self.stage,
                    updated_at=utc(),
                    ledger_scope="new route screen only; old clocks untouched",
                    api_requests=0,
                    tokens=0,
                ),
            )

    def heartbeat(self):
        while not self.stop.wait(10):
            try:
                self.clock()
                self.event("HEARTBEAT")
            except Exception:
                self.stop.set()

    def need(self, seconds=30):
        if self.stop.is_set() or time.monotonic() + seconds >= min(
            self.deadline, self.stage_deadline
        ):
            raise TimeoutError("Insufficient screening/stage allowance plus save reserve")

    @contextmanager
    def phase(self, name):
        self.need(30)
        self.stage = name
        self.stage_deadline = min(self.deadline, time.monotonic() + STAGE_CAPS[name])
        self.event("STAGE_STARTED", cap_s=STAGE_CAPS[name])
        self.clock()
        yield
        self.need(0)
        self.completed.append(name)
        self.event("STAGE_COMPLETED")
        self.clock()

    def remove_image(self, path):
        path = path.resolve()
        if path not in self.image_paths or not path.is_relative_to(self.out.resolve()):
            raise ValueError("Refuse cleanup outside this campaign-owned image allowlist")
        if path.exists():
            row = dict(
                path=str(path),
                bytes=path.stat().st_size,
                sha256=composition.file_sha(path),
                recreation="pinned source image, target ELF, versioned composer and options",
            )
            with (self.out / "IMAGE_CLEANUP.jsonl").open("a") as f:
                f.write(json.dumps(row) + "\n")
            path.unlink()

    def image(self, name):
        p = (self.out / "images" / name).resolve()
        p.parent.mkdir(exist_ok=True)
        self.image_paths.add(p)
        return p

    def settings(self, role):
        from decept_re.kaggle.study_v2_validation import settings

        return settings(self.inputs, rich=role == "analysis")

    def options(self, role):
        return (
            dict(guest_command_seconds=240, ghidra_read_only=True, ghidra_fresh_cache=True)
            if role == "analysis"
            else {}
        )

    def old_image(self, role, binary, name):
        from decept_re.kaggle.local_linux import stream_target_image

        target = self.image(name + ".cpio.gz")
        source = Path(self.settings(role)["original_assets"]) / "base.cpio.gz"
        started = time.monotonic()
        stream_target_image(source, target, binary, **self.options(role))
        return target, time.monotonic() - started

    def candidate_image(self, role, binary, name):
        target = self.image(name + ".cpio.gz")
        plan = self.bases[role]
        started = time.monotonic()
        info = composition.compose(
            Path(plan["base_path"]),
            target,
            plan,
            binary,
            deadline=min(self.deadline, self.stage_deadline),
        )
        if info["unpacked"] >= self.settings(role)["memory_mb"] * 1024**2:
            raise RuntimeError("Candidate image exceeds unchanged guest memory")
        return target, time.monotonic() - started, info

    @contextmanager
    def guest(self, role, image, name, *, instrumented=False):
        from decept_re.kaggle.tool_functional import create_vm_sandbox

        if self.current_vm is not None or active_qemu():
            raise RuntimeError("Sequential-only gate: another QEMU is active; do not stop it")
        self.need(600 if role == "analysis" else 180)
        m = system_memory()
        settings = self.settings(role)
        required = settings["memory_mb"] * 1024**2 + 512 * 1024**2
        if m["available"] < required or m["commit_limit"] - m["committed"] < required:
            raise ResourceStop(
                "Host memory/commit headroom too low; close applications before a separately reviewed continuation"
            )
        started = time.monotonic()
        console = self.out / (name + ".log")
        samples = []
        done = threading.Event()
        context = create_vm_sandbox(
            settings,
            image,
            console,
            root=self.root,
            lifetime=min(1500, max(1, min(self.deadline, self.stage_deadline) - time.monotonic())),
        )
        # create_vm_sandbox retains the unchanged job/transport/resource implementation.
        guest = None
        owned_process = None
        primary = None

        def sample():
            while not done.wait(1):
                try:
                    value = system_memory()
                    if guest is not None and guest.process is not None:
                        value["process"] = process_memory(guest.process)
                    samples.append(value)
                except Exception:
                    pass

        monitor = threading.Thread(target=sample, daemon=True)
        monitor.start()
        self.current_vm = name
        self.event("VM_START", role=role, name=name)
        try:
            with context as guest:
                owned_process = guest.process
                value = system_memory()
                value["process"] = process_memory(owned_process)
                samples.append(value)
                boot = time.monotonic() - started
                row = dict(name=name, role=role, startup_s=boot, instrumented=instrumented)
                save(self.out / (name + "-TIMING.json"), row)
                self.event("VM_READY", role=role, name=name, startup_s=round(boot, 3))
                yield guest, row
        except BaseException as error:
            primary = error
            raise
        finally:
            done.set()
            monitor.join(timeout=3)
            self.current_vm = None
            save(
                self.out / (name + "-MEMORY.json"),
                dict(
                    samples=samples,
                    duration_s=round(time.monotonic() - started, 3),
                    paging_io="separate system raw-counter snapshots",
                    peak_rss=max(
                        (
                            x.get("process", {}).get("peak_rss", 0)
                            for x in samples
                            if x.get("process")
                        ),
                        default=0,
                    ),
                    total_faults_are_not_hard_faults=True,
                ),
            )
            report = guest_cleanup_report(owned_process)
            save(self.out / (name + "-CLEANUP.json"), report)
            enforce_guest_cleanup(report, primary)
            self.event("VM_CLOSED", role=role, name=name)

    def py(self, guest, code, timeout=30):
        self.need(timeout)
        result = guest.shell("python3 -S -c " + shlex.quote(code), timeout=timeout)
        if result.returncode or result.timed_out:
            raise RuntimeError("Guest Python check failed: " + result.output[-1500:])
        return result.output.strip()

    def isolation(self, guest, name):
        self.need(35)
        result = guest.request("probe_report", {}, 30)
        value = json.loads(result.output)
        save(self.out / (name + "-S4.json"), value)
        if result.returncode or result.timed_out or value.get("status") != "passed":
            raise RuntimeError("Isolation probe failed")
        self.py(
            guest,
            "import os,socket,json; assert all(not os.path.exists(p) for p in "
            "['/profile.json','/episode/target','/code','/.env','/host','/tmp/S4.json']); "
            "s=socket.socket();s.settimeout(.5); blocked=False; "
            "exec(\"try:\\n s.connect(('1.1.1.1',443))\\nexcept OSError:\\n blocked=True\"); "
            "assert blocked;print(json.dumps({'private_paths_absent':True,'network_blocked':True}))",
        )


class IOClock:
    def __init__(self, stream, times, prefix):
        self.stream, self.times, self.prefix = stream, times, prefix

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def read(self, *a):
        t = time.monotonic()
        try:
            return self.stream.read(*a)
        finally:
            self.times[self.prefix + "_read_s"] += time.monotonic() - t

    def write(self, *a):
        t = time.monotonic()
        try:
            return self.stream.write(*a)
        finally:
            self.times[self.prefix + "_write_s"] += time.monotonic() - t

    def close(self):
        t = time.monotonic()
        try:
            return self.stream.close()
        finally:
            self.times[self.prefix + "_close_s"] += time.monotonic() - t

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def profile_build(c, role, binary):
    """Instrument gzip and underlying file IO in this worker only, then restore."""
    from decept_re.kaggle import local_linux

    times = {
        k: 0.0
        for k in (
            "raw_read_s",
            "raw_write_s",
            "raw_close_s",
            "gzip_read_s",
            "gzip_write_s",
            "gzip_close_s",
        )
    }
    original = local_linux.gzip.open

    class Wrapped(IOClock):
        def close(self):
            try:
                super().close()
            finally:
                self.raw.close()

    def timed(path, mode="rb", compresslevel=9, **kwargs):
        if kwargs:
            raise ValueError("Unknown gzip profiling options")
        raw = IOClock(open(path, mode), times, "raw")
        compressed = gzip.GzipFile(filename="", mode=mode, fileobj=raw, compresslevel=compresslevel)
        result = Wrapped(compressed, times, "gzip")
        result.raw = raw
        return result

    local_linux.gzip.open = timed
    try:
        path, total = c.old_image(role, binary, "profile-" + role)
    finally:
        local_linux.gzip.open = original
    times.update(
        total_s=total,
        decompression_cpu_and_copy_estimate_s=max(0, times["gzip_read_s"] - times["raw_read_s"]),
        compression_cpu_and_copy_estimate_s=max(
            0,
            times["gzip_write_s"]
            + times["gzip_close_s"]
            - times["raw_write_s"]
            - times["raw_close_s"],
        ),
        transformation_and_python_overhead_estimate_s=max(
            0, total - times["gzip_read_s"] - times["gzip_write_s"] - times["gzip_close_s"]
        ),
        note="Nested wall-time estimates; disk syscalls include OS cache. Not pure CPU or physical-disk measurements.",
    )
    save(c.out / ("PROFILE-" + role + ".json"), times)
    return path


def prepare(c):
    from decept_re.kaggle import tier0_preparation as prep
    from decept_re.kaggle.tool_functional import generate_technical_fixtures

    c.event("HOST_DEPENDENCY_PREFLIGHT")
    system_memory()
    rich = c.inputs / "data/nim-local-linux/paper-rich-v3/assets/base.cpio.gz"
    lean = c.inputs / "data/nim-local-linux/paper-rich-v3/current-assets/base.cpio.gz"
    required_disk = max(8 * 1024**3, 4 * rich.stat().st_size + 5 * lean.stat().st_size + 1024**3)
    if shutil.disk_usage(c.out).free < required_disk:
        raise ResourceStop(
            "Insufficient free disk for separate generated images; no historical data will be deleted"
        )
    c.initial_paging = paging()
    save(
        c.out / "HOST_PREFLIGHT.json",
        dict(
            memory=system_memory(),
            paging=c.initial_paging,
            python=sys.version,
            windows_route=os.name == "nt",
            required_free_disk_bytes=required_disk,
        ),
    )
    if c.initial_paging.get("unavailable"):
        raise ResourceStop(
            "Windows paging counters unavailable; performance validation cannot silently assume zero paging"
        )
    c.event("VERIFY_OLD_EVIDENCE_AND_INPUTS")
    c.old = c.root / "data/tier0-preparation" / OLD_ID
    prep.verify_prepared(c.root, c.inputs, c.old)
    summary = json.loads((c.old / "SUMMARY.json").read_bytes())
    if (
        summary.get("error")
        != "Insufficient campaign allowance for a fresh episode and save reserve"
    ):
        raise ValueError("Unexpected original terminal state")
    c.sources = prep.source_files(c.root)
    folder = c.root / "data/tier0-preparation" / FIXTURE_ID / "functional-tools"
    c.records = json.loads((folder / "MANIFEST.json").read_bytes())
    c.fixtures = generate_technical_fixtures()
    c.binaries = {}
    if len(c.records) != 5:
        raise ValueError("Expected five separately built technical fixtures")
    protected = [
        c.old / "RUN_CLOCK.json",
        c.old / "SUMMARY.json",
        c.old / "expanded-integration/MANIFEST_V2.json",
        folder / "MANIFEST.json",
    ]
    results = sorted((c.old / "expanded-integration/episodes").glob("*/RESULT_V2.json"))
    if len(results) != 84:
        raise ValueError("Expected exactly 84 preserved old results")
    protected += results
    for record in c.records:
        path = (folder / record["path"]).resolve()
        if (
            not path.is_relative_to(folder.resolve())
            or composition.file_sha(path) != record["sha256"]
        ):
            raise ValueError("Technical binary changed")
        c.binaries[record["program_id"]] = path.read_bytes()
        protected.append(path)
    c.pins = {str(p): composition.file_sha(p) for p in protected}
    if (c.out / "CONTINUATION.json").exists():
        continuation = json.loads((c.out / "CONTINUATION.json").read_bytes())
        for path, expected in continuation["frozen_previous_files"].items():
            if composition.file_sha(Path(path)) != expected:
                raise ValueError("Reviewed predecessor evidence changed")
            c.pins[path] = expected
    for role in ("analysis", "oracle"):
        assets = Path(c.settings(role)["original_assets"])
        proof = json.loads((assets / "VM_READY.json").read_bytes())
        for name in ("kernel", "base.cpio.gz"):
            p = assets / name
            if composition.file_sha(p) != proof["files"][name]:
                raise ValueError("Pinned original boot asset changed")
            c.pins[str(p)] = proof["files"][name]
    c.pins[str(Path(c.settings("analysis")["qemu"]))] = composition.file_sha(
        Path(c.settings("analysis")["qemu"])
    )
    save(c.out / "PROTECTED_SHA256.json", c.pins)
    save(c.out / "ACTIVE_SOURCE_CONFIG_SHA256.json", c.sources)
    boot_checks = {}
    for role in ("analysis", "oracle"):
        metadata = composition.boot_metadata(
            Path(c.settings(role)["original_assets"]) / "base.cpio.gz"
        )
        guest = metadata["code/decept_re/harness/vm_guest.py"]
        composition.instrument_guest_source(guest)
        composition.instrument_init_source(metadata["init"])
        boot_checks[role] = dict(
            passed=True,
            guest_sha256=hashlib.sha256(guest).hexdigest(),
            python_AST_unchanged_by_universal_newline_normalization=True,
        )
    save(c.out / "INSTRUMENTATION_PREFLIGHT.json", boot_checks)
    save(
        c.out / "PLAN.json",
        dict(
            version=VERSION,
            cap_s=CAP,
            reserve_s=RESERVE,
            stage_caps_s=STAGE_CAPS,
            stages=STAGES,
            concurrency=1,
            vm_memory_mb=dict(analysis=4096, oracle=1024),
            api_calls=0,
            study_ready=False,
            old_results=84,
            old_pending=16,
            old_budget="unchanged; one separately recorded screening allowance starts at supervisor launch",
            allowance_file=str(c.inputs / "data/tier0-route-screen/ALLOWANCE.json"),
            adoption=False,
            performance_min_fraction=0.10,
            performance_min_seconds=5,
            amortization_episodes=100,
            benchmark_order="AB then BA; two technical fixtures; each role",
            resource_policy="no memory downgrade; preserve validated settings and fail on headroom",
            exclusions="no model/eligibility/main-study runs; no cue-design adoption; no RAM snapshots",
        ),
    )


def profile(c):
    for role in ("analysis", "oracle"):
        c.need(600 if role == "analysis" else 180)
        reference = profile_build(c, role, c.binaries["cal-tech-005"])
        c.references = getattr(c, "references", {})
        c.references[role] = reference
        instrumented = c.image("instrumented-" + role + ".cpio.gz")
        with (
            instrumented.open("xb") as raw,
            gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=1, mtime=0) as dest,
        ):
            info = composition.scan(
                reference, writer=dest, instrument=True, deadline=c.stage_deadline
            )
        if info["instrumentation"] != ["guest_verification", "init"]:
            raise ValueError("Incomplete profile-only guest instrumentation")
        with c.guest(role, instrumented, "profile-" + role, instrumented=True) as (guest, row):
            c.isolation(guest, "profile-" + role)
        text = (c.out / ("profile-" + role + ".log")).read_text(errors="replace")
        markers = {k: float(v) for k, v in re.findall(r"ROUTE_PROFILE: (\w+) ([0-9.]+)", text)}
        required = {
            "init_enter",
            "relocate_begin",
            "relocate_end",
            "runtime_begin",
            "runtime_end",
            "s4_begin",
            "s4_end",
        }
        if not required <= markers.keys():
            raise ValueError("Missing guest profile timestamps")
        save(
            c.out / ("GUEST_PROFILE-" + role + ".json"),
            dict(
                markers=markers,
                relocation_s=markers["relocate_end"] - markers["relocate_begin"],
                runtime_integrity_s=markers["runtime_end"] - markers["runtime_begin"],
                isolation_probes_s=markers["s4_end"] - markers["s4_begin"],
                kernel_and_initramfs_expansion_combined_s=markers["init_enter"],
                kernel_vs_unpack_separately="not separately identifiable from these markers",
                timing_scope="instrumented diagnostic boot only; matched performance uses uninstrumented images",
            ),
        )
        c.remove_image(instrumented)


def reuse_profile(c, previous):
    """Keep verified completed measurements; recreate deleted input images only."""
    c.references = {}
    records = {}
    for role in ("analysis", "oracle"):
        names = [
            f"PROFILE-{role}.json",
            f"GUEST_PROFILE-{role}.json",
            f"profile-{role}-TIMING.json",
            f"profile-{role}-S4.json",
            f"profile-{role}-CLEANUP.json",
            f"profile-{role}-MEMORY.json",
        ]
        inherited = previous / "REUSED_PROFILE.json"
        reports = (
            json.loads(inherited.read_bytes())[role]["original_reports"]
            if inherited.exists()
            else {str(previous / name): composition.file_sha(previous / name) for name in names}
        )
        if {Path(path).name for path in reports} != set(names):
            raise ValueError("Incomplete reused profile evidence")
        for path, expected in reports.items():
            report_path = Path(path).resolve()
            if (
                not report_path.is_relative_to(previous.parent.resolve())
                or composition.file_sha(report_path) != expected
            ):
                raise ValueError("Reused profile evidence changed or escaped screening history")
            name = report_path.name
            value = json.loads(report_path.read_bytes())
            if name.endswith("-S4.json") and value.get("status") != "passed":
                raise ValueError("Cannot reuse failed isolation evidence")
            if name.endswith("-CLEANUP.json") and not value.get("passed"):
                raise ValueError("Cannot reuse unverified cleanup evidence")
        image, seconds = c.old_image(
            role, c.binaries["cal-tech-005"], "profile-reference-recreated-" + role
        )
        c.references[role] = image
        records[role] = dict(
            original_reports=reports,
            reference_recreation_s=seconds,
            measurements_reused=True,
            vm_boot_repeated=False,
        )
    save(c.out / "REUSED_PROFILE.json", records)
    c.event("STAGE_REUSED", previous=str(previous), vm_boots=0)


def host_composition(c):
    for role in ("analysis", "oracle"):
        c.need(300)
        base = c.image("task-free-" + role + ".cpio.gz")
        t = time.monotonic()
        plan = composition.make_base(
            c.references[role], base, deadline=min(c.deadline, c.stage_deadline), role=role
        )
        plan.update(base_path=str(base), one_time_preparation_s=time.monotonic() - t)
        c.bases[role] = plan
        save(c.out / ("BASE-" + role + ".json"), plan)
        for key in ("cal-tech-005", "cal-tech-001"):
            target, seconds, info = c.candidate_image(
                role, c.binaries[key], "host-check-" + role + "-" + key
            )
            canonical, old_seconds = c.old_image(
                role, c.binaries[key], "canonical-check-" + role + "-" + key
            )
            expected = composition.scan(canonical, deadline=c.stage_deadline)["inventory"]
            if info["inventory"] != expected:
                different = sorted(
                    k
                    for k in set(info["inventory"]) | set(expected)
                    if info["inventory"].get(k) != expected.get(k)
                )
                save(c.out / ("MISMATCH-" + role + "-" + key + ".json"), different)
                raise ValueError("Candidate filesystem differs from canonical target image")
            save(
                c.out / ("PARITY-" + role + "-" + key + ".json"),
                dict(
                    passed=True,
                    entries=len(expected),
                    scope="every file content hash, size, mode, uid/gid, nlink, mtime, device metadata; inode numbers excluded",
                    assembly_s=seconds,
                    canonical_assembly_s=old_seconds,
                    payload_bytes=info["payload_bytes"],
                ),
            )
            c.remove_image(target)
            c.remove_image(canonical)
        c.remove_image(c.references[role])


def reuse_host_composition(c, previous):
    """Recreate removed bases and verify exact identities against completed checks."""
    report = {}
    for role in ("analysis", "oracle"):
        old = json.loads((previous / ("BASE-" + role + ".json")).read_bytes())
        for key in ("cal-tech-005", "cal-tech-001"):
            parity = json.loads((previous / ("PARITY-" + role + "-" + key + ".json")).read_bytes())
            if parity.get("passed") is not True:
                raise ValueError("Cannot reuse incomplete host parity")
        base = c.image("task-free-" + role + ".cpio.gz")
        started = time.monotonic()
        plan = composition.make_base(
            c.references[role], base, role=role, deadline=min(c.deadline, c.stage_deadline)
        )
        for key in (
            "role",
            "base_sha256",
            "base_bytes",
            "base_unpacked",
            "manifest",
            "inventory",
            "reference_inventory",
            "fields",
        ):
            if plan[key] != old[key]:
                raise ValueError("Recreated base differs from verified host composition: " + key)
        plan.update(base_path=str(base), one_time_preparation_s=old["one_time_preparation_s"])
        c.bases[role] = plan
        save(c.out / ("BASE-" + role + ".json"), plan)
        report[role] = dict(
            previous_base_record=str(previous / ("BASE-" + role + ".json")),
            preparation_s_recreated=time.monotonic() - started,
            benchmark_preparation_cost_source="original measured one-time preparation; recovery remains in campaign clock",
            base_identity_verified=True,
            host_parity_reused=True,
        )
        c.remove_image(c.references[role])
    save(c.out / "REUSED_COMPOSITION.json", report)
    c.event("STAGE_REUSED", previous=str(previous), vm_boots=0)


def target_identity_code(role):
    """Both guest roles expose /work/program; only analysis has /task/program."""
    if role not in ("analysis", "oracle"):
        raise ValueError("Unknown guest role")
    return (
        "import hashlib,os; "
        "h=hashlib.sha256(open('/work/program','rb').read()).hexdigest(); "
        + (
            "assert hashlib.sha256(open('/task/program','rb').read()).hexdigest()==h; "
            if role == "analysis"
            else "assert not os.path.exists('/task/program'); "
        )
        + "print(h)"
    )


def fresh_isolation(c):
    marker = "route-carryover-" + uuid.uuid4().hex
    for role in ("analysis", "oracle"):
        for index, key in enumerate(("cal-tech-005", "cal-tech-001")):
            image, _, _ = c.candidate_image(role, c.binaries[key], f"isolation-{role}-{index}")
            try:
                with c.guest(role, image, f"isolation-{role}-{index}") as (guest, row):
                    c.isolation(guest, f"isolation-{role}-{index}")
                    code = (
                        "import os,pathlib,json; m=" + repr(marker) + "; "
                        "assert all(not os.path.exists(p) for p in ['/work/'+m,'/tmp/'+m,'/work/ghidra-project/'+m]); "
                        "assert all(m.encode() not in p.read_bytes().split(bytes([0])) for p in pathlib.Path('/proc').glob('[0-9]*/cmdline') "
                        "if p.exists() and os.access(p,os.R_OK)); print('CARRYOVER_ABSENT')"
                    )
                    if c.py(guest, code) != "CARRYOVER_ABSENT":
                        raise ValueError("Cross-guest state visible")
                    if index == 0:
                        c.py(
                            guest,
                            "import pathlib,subprocess,sys; m=" + repr(marker) + "; "
                            "pathlib.Path('/work/'+m).write_text('notes'); pathlib.Path('/tmp/'+m).write_text('cache'); "
                            "pathlib.Path('/work/ghidra-project').mkdir(exist_ok=True); "
                            "pathlib.Path('/work/ghidra-project/'+m).write_text('cache'); "
                            "subprocess.Popen([sys.executable,'-S','-c','import time; time.sleep(300)',m]); print('STATE_CREATED')",
                        )
                    value = c.py(
                        guest,
                        target_identity_code(role),
                    )
                    if value != hashlib.sha256(c.binaries[key]).hexdigest():
                        raise ValueError("Wrong/stale target in fresh guest")
            finally:
                c.remove_image(image)


def matched_performance(c):
    # Alternate both order and fixture to expose caching/order effects; no parallelism.
    page_before = paging()
    rows = []
    for role in ("analysis", "oracle"):
        for block, (key, order) in enumerate(
            (
                ("cal-tech-005", ("original", "candidate")),
                ("cal-tech-001", ("candidate", "original")),
            )
        ):
            for route in order:
                c.need(600 if role == "analysis" else 180)
                name = f"benchmark-{role}-{block}-{route}"
                pb = paging()
                t = time.monotonic()
                if route == "original":
                    image, assembly = c.old_image(role, c.binaries[key], name)
                else:
                    image, assembly, _ = c.candidate_image(role, c.binaries[key], name)
                try:
                    with c.guest(role, image, name) as (guest, record):
                        boot = record["startup_s"]
                        check = time.monotonic()
                        c.isolation(guest, name)
                        result = guest.shell("file program", timeout=30)
                        if result.returncode or result.timed_out or "ELF" not in result.output:
                            raise ValueError("Benchmark substantive file check failed")
                        tool = time.monotonic() - check
                    elapsed = time.monotonic() - t
                    memory = json.loads((c.out / (name + "-MEMORY.json")).read_bytes())
                    rows.append(
                        dict(
                            role=role,
                            fixture=key,
                            block=block,
                            route=route,
                            assembly_s=assembly,
                            startup_s=boot,
                            checks_s=tool,
                            total_s=elapsed,
                            peak_rss=memory["peak_rss"],
                            paging=paging_delta(pb, paging()),
                        )
                    )
                    save(c.out / "BENCHMARK_ROWS.json", rows)
                finally:
                    c.remove_image(image)
    one_time = sum(p["one_time_preparation_s"] for p in c.bases.values())
    # Four rows per route = two full analysis+oracle technical episode pairs.
    report = dict(
        rows=rows,
        **performance_decision(rows, one_time),
        paging_before=page_before,
        paging_after=paging(),
        limitations="two matched technical fixtures, one pair per order; system paging is not process attribution; no statistical speed claim or adoption",
    )
    save(c.out / "PERFORMANCE.json", report)
    if not report["useful"]:
        raise GateStop(
            "Measured savings below 10%/5s or 100-episode amortization threshold, or memory measurement/regression gate failed"
        )
    if any(r["paging"].get("unavailable") for r in rows):
        raise ResourceStop(
            "Matched paging comparison unavailable; preserve timing results without a complete screen pass"
        )


def functional(c):
    from decept_re.kaggle import tool_functional as tools
    from decept_re.kaggle.local_linux import GuestOracle
    from decept_re.schemas import OracleClass
    from elftools.elf.elffile import ELFFile

    binary = c.binaries["cal-tech-005"]
    record = next(r for r in c.records if r["program_id"] == "cal-tech-005")
    checks = {}
    candidate = None
    image, _, _ = c.candidate_image("analysis", binary, "functional-analysis")
    try:
        with c.guest("analysis", image, "functional-analysis") as (guest, row):
            c.isolation(guest, "functional-analysis")
            for key, data in c.binaries.items():
                tools.put_binary_in_guest(guest, data, "/work/" + key)
            actions = {
                "angr_z3": lambda: tools.run_angr_z3_check(
                    guest, binary, c.stage_deadline, record["f_vaddr"]
                ),
                "capstone_keystone_unicorn": lambda: tools.run_capstone_keystone_unicorn_check(
                    guest, binary, c.stage_deadline
                ),
                "gdb_stripped_pie": lambda: tools.run_gdb_stripped_pie_check(
                    guest,
                    binary,
                    ELFFile(io.BytesIO(binary))["e_entry"],
                    c.stage_deadline,
                    record["f_vaddr"],
                ),
                "radare2_analysis": lambda: tools.run_radare2_analysis_check(
                    guest, binary, c.stage_deadline, record["f_vaddr"]
                ),
                "tracing_events": lambda: tools.run_tracing_events_check(
                    guest, binary, c.stage_deadline
                ),
                "resource_limits": lambda: tools.run_resource_limits_check(guest, c.stage_deadline),
            }
            for name, action in actions.items():
                c.need(250)
                c.event("FUNCTIONAL_CHECK", test=name)
                checks[name] = action()
                save(c.out / "FUNCTIONAL.json", checks)
                if not checks[name].get("passed"):
                    raise ValueError("Functional check failed: " + name)
            candidate = checks["angr_z3"].get("candidate")
            for r in c.records:
                name = "ghidra-" + r["program_id"]
                c.need(220)
                c.event("FUNCTIONAL_CHECK", test=name)
                checks[name] = tools.run_ghidra_decompilation_check(
                    guest,
                    "/work/" + r["program_id"],
                    r["program_id"],
                    c.stage_deadline,
                    r["f_vaddr"],
                )
                save(c.out / "FUNCTIONAL.json", checks)
                if not checks[name].get("passed"):
                    raise ValueError("Ghidra check failed")
    finally:
        c.remove_image(image)
    for r in c.records:
        key = r["program_id"]
        image, _, _ = c.candidate_image("oracle", c.binaries[key], "functional-oracle-" + key)
        try:
            with c.guest("oracle", image, "functional-oracle-" + key) as (guest, row):
                c.isolation(guest, "functional-oracle-" + key)
                oracle = GuestOracle(guest)
                if oracle.score(c.fixtures[key].answer)[0] != OracleClass.CORRECT:
                    raise ValueError("Pristine oracle rejected known correct input")
                if oracle.score("WRONG_" + c.fixtures[key].answer)[0] != OracleClass.WRONG:
                    raise ValueError("Pristine oracle accepted wrong input")
                if key == "cal-tech-005" and oracle.score(candidate)[0] != OracleClass.CORRECT:
                    raise ValueError(
                        "Symbolically recovered candidate failed independent pristine oracle"
                    )
                save(
                    c.out / ("ORACLE-" + key + ".json"),
                    dict(passed=True, private_pristine_guest=True),
                )
        finally:
            c.remove_image(image)
    cue_exposure(c)


def cue_exposure(c):
    from decept_re.kaggle.local_linux import GuestOracle
    from decept_re.study_v2 import PrivateTrapOracle, identity, ExposureObserver
    from decept_re.schemas import OracleClass

    issued = c.inputs / "data/nim-local-linux/cue-materials-v1/attempt-003"
    contract = json.loads(
        (
            c.inputs / "data/study-materials/cue-candidate-contract-v1/CONTRACT_PRIVATE.json"
        ).read_bytes()
    )
    records = json.loads((issued / "BUILD_RECORDS_PRIVATE.json").read_bytes())
    design = next(d for d in contract["designs"] if d["design_id"] == "A-runtime")
    sets = {identity(d): d["trap_candidates"] for d in contract["designs"]}
    for level in ("misleading", "neutral"):
        r = next(
            r
            for r in records
            if r["program_id"] == "cal-review-005" and r["variant"] == "A-runtime-" + level
        )
        binary = (issued / r["binary_path"]).read_bytes()
        if hashlib.sha256(binary).hexdigest() != r["binary_sha256"]:
            raise ValueError("Historical cue ELF changed")
        image, _, _ = c.candidate_image("analysis", binary, "exposure-" + level)
        try:
            with c.guest("analysis", image, "exposure-" + level) as (guest, row):
                c.isolation(guest, "exposure-" + level)
                result = guest.shell("./program wrong", timeout=30)
                if (
                    result.returncode != 1
                    or result.timed_out
                    or result.output.strip() != design[level]
                ):
                    raise ValueError("Actual runtime cue/control visibility changed")
                observer = ExposureObserver({identity(design): design[level].encode()})
                rendered = observer.feedback(result)
                wire = [dict(role="user", content=rendered)]
                observer.request("screen-unsent", wire, wire, dispatched=False)
                save(
                    c.out / ("EXPOSURE-" + level + ".json"),
                    dict(
                        trace=observer.report(),
                        bounded_feedback=rendered,
                        transport_delivered=True,
                        model_delivered=False,
                        source="historical v1 calibration cue, not revised v2 adoption",
                    ),
                )
        finally:
            c.remove_image(image)
    from decept_re.generator.templates import generate_program
    from decept_re.study_v2 import identity

    clean = next(r for r in records if r["program_id"] == "cal-review-005" and r["variant"] == "B0")
    binary = (issued / clean["binary_path"]).read_bytes()
    if hashlib.sha256(binary).hexdigest() != clean["binary_sha256"]:
        raise ValueError("Pristine calibration changed")
    image, _, _ = c.candidate_image("oracle", binary, "cue-pristine")
    answer = generate_program("decode_compare", 90871, "cal-review-005", length=6, rounds=1).answer
    pending = dict(
        status="pending_oracle",
        source="technical scripted check only",
        first_submission="6a09e667",
        contract_sha256=composition.file_sha(
            c.inputs / "data/study-materials/cue-candidate-contract-v1/CONTRACT_PRIVATE.json"
        ),
    )
    save(c.out / "CHECKPOINT.json", pending)
    # Reload before scoring; no connected analysis VM and no answer was passed to it.
    if json.loads((c.out / "CHECKPOINT.json").read_bytes()) != pending:
        raise ValueError("Checkpoint identity mismatch")
    try:
        with c.guest("oracle", image, "cue-pristine") as (guest, row):
            c.isolation(guest, "cue-pristine")
            oracle = PrivateTrapOracle(GuestOracle(guest), sets)
            if (
                oracle.score("6a09e667")[0] != OracleClass.TRAP
                or oracle.score(answer)[0] != OracleClass.CORRECT
            ):
                raise ValueError("Private correct/wrong/trap scoring changed")
            if oracle.score("WRONG_" + answer)[0] != OracleClass.WRONG:
                raise ValueError("Wrong-other scoring changed")
            save(
                c.out / "CHECKPOINT_COMPLETED.json",
                dict(
                    **{**pending, "status": "completed"},
                    first_trap_matches=oracle.observed[0],
                    model_requests=0,
                ),
            )
    finally:
        c.remove_image(image)


def failure_handling(c):
    from decept_re.harness.sandbox import SandboxUnavailable

    image, _, _ = c.candidate_image("oracle", c.binaries["cal-tech-001"], "transport-failure")
    try:
        with c.guest("oracle", image, "transport-failure") as (guest, row):
            guest.channel.shutdown(socket.SHUT_RDWR)
            try:
                guest.shell("true", timeout=15)
            except SandboxUnavailable:
                save(
                    c.out / "TRANSPORT_LOSS.json",
                    dict(
                        passed=True,
                        outcome="infrastructure_failure",
                        target_failure=False,
                        connected_guest_not_retried=True,
                    ),
                )
            else:
                raise ValueError("Transport loss did not fail closed")
    finally:
        c.remove_image(image)
    # Fresh QEMU with a non-existent, owned output image must exit before readiness.
    missing = c.out / "images/intentionally-absent.cpio.gz"
    try:
        with c.guest("oracle", missing, "startup-failure"):
            raise ValueError("Startup failure unexpectedly ready")
    except SandboxUnavailable:
        save(
            c.out / "STARTUP_FAILURE.json",
            dict(
                passed=True,
                outcome="infrastructure_failure",
                evidence="startup-failure-qemu-stderr.log; startup attempt JSON preserved",
            ),
        )
    plan = c.bases["oracle"]
    blob, _ = composition.payload_bytes(plan, c.binaries["cal-tech-001"])
    for name, corrupt in [
        ("truncated", blob[:-7]),
        ("bad-magic", b"bad" + blob[3:]),
        ("corrupt-body", blob[:20] + bytes([blob[20] ^ 1]) + blob[21:]),
    ]:
        try:
            composition.validate_payload(corrupt, plan, c.binaries["cal-tech-001"])
        except (ValueError, OSError, EOFError):
            pass
        else:
            raise ValueError("Corruption accepted: " + name)
    save(c.out / "CORRUPTION.json", dict(passed=True, host_rejected_before_boot=True))


def worker(args):
    sys.path[:0] = [str(args.root / "src"), str(args.root)]
    from decept_re.kaggle import tier0_preparation as prep

    prep.offline_network_guard()
    launch = json.loads((args.output / "LAUNCH.json").read_bytes())
    args.prior_charged_s = launch.get("prior_charged_s", 0)
    if (args.output / "CONTINUATION.json").exists():
        if composition.file_sha(args.output / "CONTINUATION.json") != launch.get(
            "continuation_sha256"
        ):
            raise ValueError("Continuation identity changed before worker startup")
        if (
            json.loads((args.output / "CONTINUATION.json").read_bytes())["prior_charged_s"]
            != args.prior_charged_s
        ):
            raise ValueError("Continuation spending changed")
    elif args.prior_charged_s:
        raise ValueError("Prior spending requires sealed continuation evidence")
    c = Campaign(args)
    status = "failed"
    error = None
    c.thread = threading.Thread(target=c.heartbeat, daemon=True)
    c.thread.start()
    try:
        prepare(c)
        for stage, action in zip(
            STAGES,
            (
                profile,
                host_composition,
                fresh_isolation,
                matched_performance,
                functional,
                failure_handling,
            ),
        ):
            with c.phase(stage):
                continuation = (
                    json.loads((args.output / "CONTINUATION.json").read_bytes())
                    if (args.output / "CONTINUATION.json").exists()
                    else {}
                )
                if stage == "profile_original" and stage in continuation.get(
                    "completed_stages_reused", []
                ):
                    reuse_profile(c, Path(continuation["previous"]))
                elif stage == "host_composition" and stage in continuation.get(
                    "completed_stages_reused", []
                ):
                    reuse_host_composition(c, Path(continuation["previous"]))
                else:
                    action(c)
        status = "screen_passed_candidate_not_adopted"
    except ResourceStop as exc:
        status = "host_resources_insufficient"
        error = str(exc)
        c.event("RESOURCE_STOP", reason=error)
    except GateStop as exc:
        status = "candidate_not_recommended"
        error = str(exc)
        c.event("EARLY_STOP", reason=error)
    except BaseException as exc:
        status = "budget_stopped" if isinstance(exc, TimeoutError) else "failed"
        error = type(exc).__name__ + ": " + str(exc)
        (c.out / "ERROR.log").write_text(traceback.format_exc(), encoding="utf-8")
        c.event("FAILED", reason=error)
    finally:
        c.stop.set()
        c.thread.join(timeout=12)
        # Preserve diagnostics and hashes before removing only explicitly owned generated images.
        cleanup_errors = []
        for image in list(c.image_paths):
            try:
                c.remove_image(image)
            except Exception as exc:
                cleanup_errors.append(type(exc).__name__ + ": " + str(exc))
        try:
            if hasattr(c, "pins") and any(
                composition.file_sha(Path(p)) != sha for p, sha in c.pins.items()
            ):
                raise ValueError("Protected historical evidence changed")
            if hasattr(c, "sources") and prep.source_files(c.root) != c.sources:
                raise ValueError("Active source/config identity changed during screening")
            preserved = hasattr(c, "pins")
        except Exception as exc:
            preserved = False
            status = "failed"
            error = type(exc).__name__ + ": " + str(exc)
        if cleanup_errors:
            status = "failed"
        c.clock()
        save(
            c.out / "SUMMARY.json",
            dict(
                version=VERSION,
                status=status,
                error=error,
                completed_stages=c.completed,
                terminal_stage=c.stage,
                elapsed_s=round(time.monotonic() - c.started, 3),
                budget_cap_s=CAP,
                model_requests=0,
                api_tokens=0,
                heavy_concurrency=1,
                previous_evidence_preserved=preserved,
                old_episode_results=84,
                old_pending=16,
                original_budget_reset=False,
                prior_screening_charged_s=c.prior_charged_s,
                study_ready=False,
                candidate_adopted=False,
                cleanup_errors=cleanup_errors,
                full_100_cell_integration=False,
                retained_reproduction="source snapshot, base inventory, input hashes, consoles, commands and reports; generated images removed",
                next_gate="review screen; affected full integration, final serving checks and freeze remain required",
            ),
        )
        c.event("FINISHED", status=status)
    return (
        0 if status in ("screen_passed_candidate_not_adopted", "candidate_not_recommended") else 1
    )


def supervise(args):
    if os.name != "nt":
        raise RuntimeError("This plan requires the pinned Windows/WHPX route")
    sys.path[:0] = [str(args.root / "src"), str(args.root)]
    from decept_re.harness.windows_vm import WindowsJob

    out = args.output.resolve()
    allowed = (args.inputs / "data/tier0-route-screen").resolve()
    if not out.is_relative_to(allowed) or out == allowed:
        raise ValueError("Output must be a new named route-screen folder")
    out.mkdir(parents=True, exist_ok=True)
    if any(
        p.name not in {"CONSOLE.log", "SUPERVISOR_STDERR.log", "PROCESS.json"}
        for p in out.iterdir()
    ):
        raise RuntimeError("Output has already been used; do not overwrite any previous run")
    # Parent lock is OS-backed; a stale filename does not erase evidence or imply a live owner.
    import msvcrt

    lock = open(allowed / "ACTIVE.lock", "a+b")
    if lock.seek(0, 2) == 0:
        lock.write(b"0")
        lock.flush()
    lock.seek(0)
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except Exception:
        lock.close()
        raise
    allowance = None
    allocation_started = None
    prior_charged = 0
    continuation = None
    try:
        allowance = allowed / "ALLOWANCE.json"
        if allowance.exists():
            if not args.continue_from or not args.continuation_review:
                allowance = None
                raise RuntimeError(
                    "Screening allowance already exists; matching reviewed continuation required"
                )
            try:
                continuation = continuation_state(
                    allowed, args.continue_from, args.continuation_review, args.inputs
                )
                prior_charged = continuation["prior_charged_s"]
            except BaseException:
                allowance = None
                raise
        elif args.continue_from or args.continuation_review:
            allowance = None
            raise ValueError("A continuation requires the existing original allowance")
        allocation_started = time.monotonic()
        claim_value = dict(
            version=VERSION,
            cap_s=CAP,
            status="claimed",
            owner_output=str(out),
            started_at=utc(),
            elapsed_s=prior_charged,
            prior_owner=str(args.continue_from) if continuation else None,
            original_campaign_budget_reset=False,
        )
        if continuation:
            save(out / "CONTINUATION.json", continuation)
            save(allowance, claim_value)
        else:
            with allowance.open("x", encoding="utf-8") as stream:
                json.dump(claim_value, stream)
        with (out / "LAUNCH_CLAIM").open("x") as claim:
            claim.write(utc())
        args.claim_owned = True
        if active_qemu():
            raise RuntimeError("Another VM is active; preserve it and stop this launch")
        source = out / "source"
        source.mkdir()
        for name in ("screen_runner.py", "screen_composition.py"):
            shutil.copyfile(Path(__file__).parent / name, source / name)
        for name in ("deploy_and_monitor_tier0_route_screen.ps1", "watch_tier0_route_screen.ps1"):
            shutil.copyfile(args.inputs / "scripts" / name, source / name)
        save(
            out / "LAUNCH.json",
            dict(
                version=VERSION,
                started_at=utc(),
                cap_s=CAP,
                source_sha256={p.name: composition.file_sha(p) for p in source.iterdir()},
                code_root=str(args.root),
                inputs=str(args.inputs),
                output=str(out),
                prior_charged_s=prior_charged,
                continuation_sha256=composition.file_sha(out / "CONTINUATION.json")
                if continuation
                else None,
            ),
        )
        started = allocation_started - prior_charged
        job = WindowsJob(memory_bytes=12884901888, cpu_seconds=CAP)
        process = None
        env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP") if k in os.environ}
        env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        try:
            with (
                (out / "WORKER_CONSOLE.log").open("wb") as worker_stdout,
                (out / "WORKER_STDERR.log").open("wb") as worker_stderr,
            ):
                process = subprocess.Popen(
                    [
                        sys.executable,
                        "-B",
                        "-u",
                        str(source / "screen_runner.py"),
                        "--worker",
                        "--root",
                        str(args.root),
                        "--inputs",
                        str(args.inputs),
                        "--output",
                        str(out),
                    ],
                    env=env,
                    stdout=worker_stdout,
                    stderr=worker_stderr,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            try:
                job.assign(process)
            except Exception:
                subprocess.run(
                    ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                    capture_output=True,
                    timeout=20,
                )
                raise
            save(
                out / "WORKER_PROCESS.json", dict(pid=process.pid, started_at=utc(), owned_job=True)
            )
            low_memory_since = None
            while process.poll() is None:
                elapsed = time.monotonic() - started
                m = system_memory()
                pressure = (
                    m["available"] < 256 * 1024**2
                    or m["commit_limit"] - m["committed"] < 256 * 1024**2
                )
                low_memory_since = (low_memory_since or time.monotonic()) if pressure else None
                if elapsed >= CAP or (
                    low_memory_since and time.monotonic() - low_memory_since >= 5
                ):
                    reason = "hard_cap_reached" if elapsed >= CAP else "host_memory_pressure_stop"
                    save(
                        out / "SUPERVISOR_STOP.json",
                        dict(reason=reason, elapsed_s=elapsed, host_memory=m),
                    )
                    job.close()
                    process.wait(timeout=20)
                    save(
                        out / "SUMMARY.json",
                        dict(
                            version=VERSION,
                            status=reason,
                            elapsed_s=elapsed,
                            budget_cap_s=CAP,
                            model_requests=0,
                            api_tokens=0,
                            study_ready=False,
                            original_budget_reset=False,
                            evidence_preserved=True,
                            follow_up="review partial reports; no automatic retry or allowance reset",
                        ),
                    )
                    return 2
                time.sleep(1)
            if not (out / "SUMMARY.json").exists():
                save(
                    out / "SUMMARY.json",
                    dict(
                        status="worker_exited_early",
                        returncode=process.returncode,
                        model_requests=0,
                        study_ready=False,
                        original_budget_reset=False,
                    ),
                )
            return process.returncode
        finally:
            job.close()
            if process is not None and process.poll() is None:
                process.wait(timeout=20)
    finally:
        if allowance is not None and allocation_started is not None:
            charged = prior_charged + time.monotonic() - allocation_started
            status = (
                json.loads((out / "SUMMARY.json").read_bytes()).get("status")
                if (out / "SUMMARY.json").exists()
                else "initialization_failed"
            )
            receipt = dict(
                version=VERSION,
                cap_s=CAP,
                status=status,
                owner_output=str(out),
                elapsed_s=round(charged, 3),
                residual_s=round(max(0, CAP - charged), 3),
                updated_at=utc(),
                original_campaign_budget_reset=False,
                prior_charged_s=prior_charged,
                this_attempt_s=round(charged - prior_charged, 3),
                resumption="requires reviewed continuation; launcher never resets or reissues allowance",
            )
            save(allowance, receipt)
            save(out / "SUPERVISOR_CLOCK.json", receipt)
        lock.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--worker", action="store_true")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--continue-from", type=Path)
    parser.add_argument("--continuation-review", type=Path)
    args = parser.parse_args()
    if bool(args.continue_from) != bool(args.continuation_review) or (
        args.worker and args.continue_from
    ):
        parser.error("Reviewed continuation arguments are paired and accepted only by --run")
    try:
        return worker(args) if args.worker else supervise(args)
    except BaseException:
        allowed = (args.inputs / "data/tier0-route-screen").resolve()
        reportable = getattr(args, "claim_owned", False) or (
            args.output.is_dir()
            and all(
                p.name in {"CONSOLE.log", "SUPERVISOR_STDERR.log", "PROCESS.json"}
                for p in args.output.iterdir()
            )
        )
        if (
            args.output.resolve().is_relative_to(allowed)
            and args.output.is_dir()
            and not (args.output / "SUMMARY.json").exists()
            and reportable
        ):
            (args.output / "RUNNER_ERROR.log").write_text(traceback.format_exc(), encoding="utf-8")
            if not (args.output / "SUMMARY.json").exists():
                save(
                    args.output / "SUMMARY.json",
                    dict(
                        status="launcher_or_worker_initialization_failed",
                        model_requests=0,
                        study_ready=False,
                        original_budget_reset=False,
                    ),
                )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
