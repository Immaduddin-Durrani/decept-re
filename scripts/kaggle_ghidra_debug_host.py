"""CPU-only TCG diagnostic worker; no provider, model, or scoring calls."""

import base64
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import threading
import time
import traceback
from types import SimpleNamespace
import zipfile

from decept_re.harness.linux_vm import LinuxVmSandbox
from debug_image import stream_target_image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/tcg-ghidra-debug-v1"
STATE = {
    "version": "tcg-ghidra-debug-v1",
    "diagnostic_only": True,
    "status": "running",
    "arms": {},
    "no_model_calls": True,
}
START = time.monotonic()
DEADLINE = START + 6900
LOCK = threading.RLock()


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def save(name, value):
    with LOCK:
        p = OUT / name
        p.parent.mkdir(parents=True, exist_ok=True)
        temporary = p.with_suffix(p.suffix + ".tmp")
        temporary.write_text(json.dumps(value, indent=2, default=str))
        temporary.replace(p)


def event(stage, **details):
    row = {"elapsed_s": round(time.monotonic() - START, 1), "stage": stage, **details}
    with LOCK:
        with (OUT / "PROGRESS.jsonl").open("a") as f:
            f.write(json.dumps(row) + "\n")
    print(
        f"{row['elapsed_s']:.0f}s | {details.get('arm', '')} | {stage} | "
        + json.dumps({k: v for k, v in details.items() if k != "arm"}),
        flush=True,
    )


def checkpoint():
    STATE["elapsed_s"] = round(time.monotonic() - START, 2)
    save("SUMMARY.json", STATE)
    package()


def package():
    with LOCK:
        destination = Path("/kaggle/working/tcg-ghidra-debug-results.zip")
        temporary = destination.with_suffix(".tmp")
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as z:
            hashes = {}
            for p in sorted(OUT.rglob("*")):
                if p.is_file() and p.suffix in (".json", ".jsonl", ".log", ".zip"):
                    name = p.relative_to(OUT).as_posix()
                    z.write(p, name)
                    hashes[name] = digest(p)
            z.writestr("REPORT_CHECKSUMS.json", json.dumps(hashes, indent=2))
        temporary.replace(destination)
        destination.with_suffix(".zip.sha256").write_text(digest(destination) + "\n")


def heartbeat(stop, vm, arm):
    while not stop.wait(30):
        row = {"arm": arm, "phase": vm.phase, "pid": vm.process.pid if vm.process else None}
        if vm.process:
            save("ACTIVE_VM.json", {"pid": vm.process.pid, "command": vm.command})
            try:
                fields = Path(f"/proc/{vm.process.pid}/stat").read_text().rsplit(")", 1)[1].split()
                row["cpu_s"] = round(
                    (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK"), 1
                )
                row["rss_mib"] = int(fields[21]) * os.sysconf("SC_PAGE_SIZE") // 1024**2
            except OSError:
                row["exit_code"] = vm.process.poll()
        event("VM_HEARTBEAT", **row)
        save("LIVE.json", {"phase": vm.phase, "arm": arm, "elapsed_s": time.monotonic() - START})


def export(vm, receipt, folder):
    path = receipt["archive"]
    if not path.startswith("/work/debug/") or not path.endswith(".zip") or ".." in Path(path).parts:
        raise ValueError("Unsafe diagnostic archive path")
    count = receipt["archive_bytes"]
    if not isinstance(count, int) or not 0 < count <= 12 * 1024 * 1024:
        raise ValueError("Guest archive exceeds export cap")
    stop = min(time.monotonic() + 120, DEADLINE + 120)
    blob = bytearray()
    for offset in range(0, count, 4096):
        if stop - time.monotonic() < 2:
            raise TimeoutError("Bounded evidence export expired")
        code = (
            "import base64; f=open("
            + repr(path)
            + ',"rb"); f.seek('
            + str(offset)
            + "); print(base64.b64encode(f.read(4096)).decode())"
        )
        r = vm.shell("python3 -c " + shlex.quote(code), timeout=min(10, stop - time.monotonic()))
        if r.returncode or r.timed_out:
            raise RuntimeError("Guest export chunk failed")
        part = base64.b64decode(r.output.strip(), validate=True)
        if len(part) > 4096:
            raise ValueError("Oversized export chunk")
        blob.extend(part)
    if len(blob) != count or hashlib.sha256(blob).hexdigest() != receipt["archive_sha256"]:
        raise ValueError("Diagnostic archive checksum mismatch")
    (folder / "GUEST_LOGS.zip").write_bytes(blob)
    if receipt["kind"] == "integrity":
        import io

        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            integrity = json.loads(z.read("INTEGRITY.json"))
        expected = json.loads((ROOT / "DEBUG_INPUTS.json").read_bytes())["guest_files"]
        save(
            str(folder.relative_to(OUT) / "INTEGRITY_COMPARISON.json"),
            {
                "expected": expected,
                "observed": integrity,
                "matching": all(integrity["files"].get(k) == v for k, v in expected.items()),
            },
        )


def probe(vm, arm, kind, number, seconds=750):
    remaining = DEADLINE - time.monotonic()
    if remaining < 150:
        STATE["arms"][arm]["pending"].append({"kind": kind, "repeat": number, "reason": "time_cap"})
        return None
    seconds = min(seconds, int(remaining - 120))
    # Leave room for timeout cleanup and evidence packaging below the 900s guest boundary.
    command = "python3 /work/debug_probe.py " + shlex.join([arm, kind, str(number), str(seconds)])
    folder = OUT / arm / (kind + "-" + str(number))
    folder.mkdir(parents=True, exist_ok=True)
    event("PROBE_START", arm=arm, probe=kind, repeat=number, cap_s=seconds)
    begin = time.monotonic()
    try:
        r = vm.shell(command, timeout=min(900, seconds + 140))
        receipt = (
            json.loads(r.output)
            if r.returncode == 0 and not r.timed_out
            else {
                "passed": False,
                "transport_returncode": r.returncode,
                "transport_timed_out": r.timed_out,
                "output": r.output,
            }
        )
        save(str(folder.relative_to(OUT) / "RECEIPT.json"), receipt)
        if "archive" in receipt:
            try:
                export(vm, receipt, folder)
            except Exception:
                save(
                    str(folder.relative_to(OUT) / "EXPORT_ERROR.json"),
                    {"traceback": traceback.format_exc()},
                )
                receipt["evidence_export_failed"] = True
        STATE["arms"][arm]["probes"].append({"kind": kind, "repeat": number, **receipt})
        event(
            "PROBE_FINISHED",
            arm=arm,
            probe=kind,
            repeat=number,
            passed=receipt.get("passed", False),
            duration_s=round(time.monotonic() - begin, 1),
            error=receipt.get("error_excerpt", "")[:700],
        )
        checkpoint()
        return receipt
    except Exception:
        error = {
            "kind": kind,
            "repeat": number,
            "passed": False,
            "traceback": traceback.format_exc(),
        }
        STATE["arms"][arm]["probes"].append(error)
        save(str(folder.relative_to(OUT) / "TRANSPORT_ERROR.json"), error)
        event("PROBE_TRANSPORT_FAILED", arm=arm, probe=kind, error=error["traceback"][-500:])
        checkpoint()
        return error


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    inputs = json.loads((ROOT / "DEBUG_INPUTS.json").read_bytes())
    assets = Path(sys.argv[1])
    save("INPUTS.json", inputs)
    save(
        "HOST.json",
        {
            "qemu": subprocess.check_output(
                ["/usr/bin/qemu-system-x86_64", "--version"], text=True
            ),
            "platform": os.uname().release,
            "gpu_used": False,
            **{
                p: Path(p).read_text()[:20000]
                for p in (
                    "/proc/meminfo",
                    "/sys/fs/cgroup/memory.max",
                    "/sys/fs/cgroup/memory.events",
                    "/sys/fs/cgroup/cpu.max",
                )
                if Path(p).exists()
            },
        },
    )
    event("VERIFY_INPUTS")
    for name, meta in inputs["assets"].items():
        if (assets / name).stat().st_size != meta["bytes"] or digest(assets / name) != meta[
            "sha256"
        ]:
            raise ValueError("Pinned asset mismatch: " + name)
    binary = (ROOT / "easy-fresh-001.elf").read_bytes()
    if hashlib.sha256(binary).hexdigest() != inputs["binary_sha256"]:
        raise ValueError("Fresh ELF mismatch")
    image = OUT / "diagnostic.cpio.gz"
    event("BUILD_IMAGE")
    stream_target_image(
        assets / "rich-base.bin", image, binary, guest_command_seconds=900, ghidra_read_only=True
    )
    save(
        "IMAGE.json",
        {
            "sha256": digest(image),
            "base_sha256": inputs["assets"]["rich-base.bin"]["sha256"],
            "guest_command_seconds": 900,
            "ghidra_read_only": True,
            "fresh_cache_wrapper": False,
            "note": "Original readOnly wrapper retained; diagnostics call analyzeHeadless directly with recorded flags.",
        },
    )
    cfg = json.loads((ROOT / "configs/sandbox/linux.json").read_bytes())
    profile = SimpleNamespace(
        **{**cfg, "runtime_root": "/runtime", "command_seconds": 900, "memory_bytes": 2147483648}
    )
    # Current failing fresh-cache case first, original behavior second, one-variable Xint comparison third.
    for arm in ("fresh-baseline", "original-cache", "fresh-interpreted"):
        if DEADLINE - time.monotonic() < 750:
            STATE["arms"][arm] = {"status": "pending_time_cap", "probes": [], "pending": []}
            continue
        STATE["arms"][arm] = {"status": "running", "probes": [], "pending": []}
        folder = OUT / arm
        folder.mkdir(parents=True, exist_ok=True)
        command = [
            "/usr/bin/qemu-system-x86_64",
            "-accel",
            "tcg",
            "-m",
            "4096",
            "-smp",
            "1",
            "-nodefaults",
            "-no-reboot",
            "-display",
            "none",
            "-monitor",
            "none",
            "-serial",
            "file:" + str(folder / "CONSOLE.log"),
            "-nic",
            "none",
            "-kernel",
            str(assets / "rich-kernel"),
            "-initrd",
            str(image),
            "-append",
            "console=ttyS0 rdinit=/init panic=-1 quiet rootfstype=ramfs",
            "-d",
            "guest_errors",
            "-D",
            str(folder / "QEMU_DEBUG.log"),
        ]
        save(
            str(folder.relative_to(OUT) / "VM_CONFIG.json"),
            {
                "command": command,
                "ram_mb": 4096,
                "host_address_space_bytes": 10737418240,
                "host_cpu_s": 3600,
                "boot_s": 600,
                "host_command_s": 900,
                "guest_command_s": 900,
                "command_memory_bytes": 2147483648,
                "diagnostic_vm_lifetime_s": min(3600, int(DEADLINE - time.monotonic())),
                "original_validation_lifetime_s": 1800,
                "all_model_checks_skipped": True,
            },
        )
        vm = LinuxVmSandbox(
            profile,
            command,
            execution_enabled=True,
            startup_seconds=600,
            memory_bytes=10737418240,
            cpu_seconds=3600,
            lifetime_seconds=min(3600, int(DEADLINE - time.monotonic())),
            stderr_path=folder / "QEMU_STDERR.log",
            progress=False,
        )
        stop = threading.Event()
        watcher = threading.Thread(target=heartbeat, args=(stop, vm, arm), daemon=True)
        event("VM_BOOT", arm=arm)
        watcher.start()
        try:
            vm.__enter__()
            save(str(folder.relative_to(OUT) / "STARTUP.json"), vm.startup_report)
            save("ACTIVE_VM.json", {"pid": vm.process.pid, "command": command})
            r = vm.request("probe_report", {}, 30)
            isolation = json.loads(r.output)
            save(str(folder.relative_to(OUT) / "ISOLATION.json"), isolation)
            if isolation.get("status") != "passed":
                raise RuntimeError("Isolation gate failed; no Java commands permitted")
            guest_code = (ROOT / "scripts/kaggle_ghidra_debug_guest.py").read_bytes()
            for offset in range(0, len(guest_code), 6000):
                mode = "wb" if offset == 0 else "ab"
                install = "python3 -c " + shlex.quote(
                    'import base64; open("/work/debug_probe.py",'
                    + repr(mode)
                    + ").write(base64.b64decode("
                    + repr(base64.b64encode(guest_code[offset : offset + 6000]).decode())
                    + "))"
                )
                if len(install.encode()) > profile.command_max_bytes:
                    raise ValueError("Guest install exceeds unchanged shell limit")
                r = vm.shell(install, timeout=30)
                if r.returncode or r.timed_out:
                    raise RuntimeError("Guest probe install failed")
            event("ISOLATION_READY", arm=arm)
            # Reach the script compiler first, before file hashing or unrelated controls.
            probe(vm, arm, "script", 1, 360)
            probe(vm, arm, "script", 2, 360)
            probe(vm, arm, "integrity", 1, 120)
            probe(vm, arm, "compiler", 1, 240)
            # Run full decompilation even after compiler/script errors; do not stop on Java failure.
            probe(vm, arm, "decompile", 1, 750)
            probe(vm, arm, "decompile", 2, 750)
            STATE["arms"][arm]["status"] = (
                "partial_time_cap" if STATE["arms"][arm]["pending"] else "completed"
            )
        except Exception:
            STATE["arms"][arm]["status"] = "infrastructure_failed"
            STATE["arms"][arm]["traceback"] = traceback.format_exc()
            event("ARM_FAILED_CONTINUING", arm=arm, error=STATE["arms"][arm]["traceback"][-600:])
        finally:
            stop.set()
            watcher.join(timeout=2)
            try:
                vm.__exit__(None, None, None)
            except Exception:
                save(
                    str(folder.relative_to(OUT) / "CLEANUP_ERROR.json"),
                    {"traceback": traceback.format_exc()},
                )
            save("ACTIVE_VM.json", {"pid": None})
            checkpoint()
    STATE["status"] = "diagnostics_finished"
    STATE["failed_probes"] = sum(
        not p.get("passed", False) for a in STATE["arms"].values() for p in a["probes"]
    )
    STATE["pending_probes"] = sum(len(a["pending"]) for a in STATE["arms"].values())
    STATE["interpretation"] = (
        "Compare receipts; passing bounded repeats support only this session, not definitive absence of an intermittent fault."
    )
    checkpoint()
    if image.resolve().parent == OUT.resolve():
        image.unlink(missing_ok=True)
    event("RESULTS_READY", path="/kaggle/working/tcg-ghidra-debug-results.zip")


if __name__ == "__main__":
    try:
        run()
    except Exception:
        OUT.mkdir(parents=True, exist_ok=True)
        STATE.update(status="setup_failed", traceback=traceback.format_exc())
        checkpoint()
        event("SETUP_FAILED", error=STATE["traceback"][-700:])
