"""Revalidate the immutable local guest on Kaggle before the matched 12 cells."""

import json
from pathlib import Path
import subprocess
import time
from types import SimpleNamespace
import zipfile

from ..harness.linux_vm import LinuxVmSandbox
from ..orchestration.storage import atomic_json
from ..paths import project_root
from .local_linux import digest, fresh_easy_binary, stream_target_image, guest_image_options
from .local_reliability import run as run_comparison


CHECKS = {
    "radare2": "radare2 -v && rabin2 -I program",
    "python_packages": "python3 -c \"import angr,z3,capstone,unicorn,keystone,elftools,r2pipe,pwn; print(z3.solve(z3.Int('x')==3))\"",
    "bash": "bash --version | head -1",
    "tracing": "strace -V && ltrace -V && xxd -l 4 program",
    "ghidra": "ghidra-decompile /task/program",
    "ghidra_repeat": "ghidra-decompile /task/program",
    "task_readonly": "test -r /task/program && test ! -w /task/program && test ! -e /profile.json && test ! -e /code",
    "queue": 'printf \'{"type":"password","value":"probe"}\' > submission.json; /harness/submit /work/submission.json; cat .paper-submission.json',
}


def validate_tools(settings, out, *, checks=None):
    root = project_root()
    assets = Path(settings["assets"])
    proof = json.loads((assets / "VM_READY.json").read_bytes())
    if set(proof["files"]) != {"kernel", "base.cpio.gz"}:
        raise ValueError("Unexpected guest assets")
    for name, sha in proof["files"].items():
        if digest(assets / name) != sha:
            raise ValueError("Guest asset checksum mismatch")
    if settings["validated_tools"] != proof["paper_tool_manifest"]:
        raise ValueError("Guest tool manifest mismatch")
    with zipfile.ZipFile(settings["archive"]) as archive:
        binary = archive.read("binaries/linux-positive-easy-001/program")
    task = settings["fresh_tasks"][0]
    binary = fresh_easy_binary(binary, task)
    if digest_bytes(binary) != settings["expected_binary_hashes"][task["program_id"]]:
        raise ValueError("Tool validation ELF mismatch")
    image = out / "tool-validation.cpio.gz"
    print(json.dumps({'action': 'BUILDING_VALIDATION_IMAGE', **guest_image_options(settings)}), flush=True)
    stream_target_image(assets / "base.cpio.gz", image, binary, **guest_image_options(settings))
    atomic_json(out / 'DERIVED_GUEST.json', {'sha256': digest(image),
        'base_sha256': proof['files']['base.cpio.gz'], **guest_image_options(settings)})
    profile = json.loads((root / "configs/sandbox/linux.json").read_bytes())
    profile = SimpleNamespace(
        **{
            **profile,
            "runtime_root": "/runtime",
            "command_seconds": settings["command_seconds"],
            "memory_bytes": settings["command_memory_bytes"],
        }
    )
    command = [
        settings["qemu"],
        "-accel",
        settings["accelerator"],
        "-m",
        str(settings["memory_mb"]),
        "-smp",
        "1",
        "-nodefaults",
        "-no-reboot",
        "-display",
        "none",
        "-monitor",
        "none",
        "-serial",
        "file:" + str(out / "TOOLS_CONSOLE.log"),
        "-nic",
        "none",
        "-kernel",
        str(assets / "kernel"),
        "-initrd",
        str(image),
        "-append",
        "console=ttyS0 rdinit=/init panic=-1 quiet rootfstype=ramfs",
    ]
    records = {}
    with LinuxVmSandbox(
        profile,
        command,
        execution_enabled=True,
        startup_seconds=settings["boot_seconds"],
        memory_bytes=settings["process_memory_bytes"],
        cpu_seconds=settings["process_cpu_seconds"],
        lifetime_seconds=3600,
        stderr_path=out / "TOOLS_QEMU_STDERR.log",
        progress=True,
    ) as guest:
        report = json.loads(guest.request("probe_report", {}, 30).output)
        atomic_json(out / "S4_TOOLS_VALIDATION.json", report)
        if report["status"] != "passed":
            raise RuntimeError("Kaggle isolation gate failed")
        for name, command in (CHECKS if checks is None else checks).items():
            print(json.dumps({"action": "TOOL_PROBE", "tool": name}), flush=True)
            started = time.monotonic()
            result = guest.shell(command, timeout=settings["command_seconds"])
            if result.timed_out:
                diagnostic = guest.shell('tail -c 8000 /work/ghidra-analysis.log', timeout=30)
                atomic_json(out / 'LAST_TOOL_TIMEOUT.json', {'tool': name, 'output': diagnostic.output})
            passed = result.returncode == 0 and not result.timed_out
            if name.startswith("ghidra"):
                passed = passed and "GHIDRA_DECOMPILE_COMPLETE functions=" in result.output
            records[name] = {
                "passed": passed,
                "output": result.output,
                "returncode": result.returncode,
                "timed_out": result.timed_out,
                "duration_s": round(time.monotonic() - started, 3),
            }
            atomic_json(out / "RICH_TOOLS_VALIDATION.json", records)
            if name.startswith("ghidra"):
                print(json.dumps({'action': 'WRAPPER_OUTPUT', 'tool': name,
                    'output': result.output[-6000:]}), flush=True)
            if not passed:
                diagnostic = guest.shell(
                    'for f in /work/hs_err_pid*.log; do test ! -f "$f" || { '
                    'printf "\\nCRASH_REPORT: %s\\n" "$f"; head -c 12000 "$f"; }; done',
                    timeout=30)
                atomic_json(out / 'WRAPPER_FAILURE_DIAGNOSTIC.json', {'output': diagnostic.output})
            print(json.dumps({'action': 'TOOL_PROBE_FINISHED', 'tool': name,
                'passed': passed, 'duration_s': records[name]['duration_s'],
                'returncode': result.returncode, 'timed_out': result.timed_out}), flush=True)
            if not passed:
                raise RuntimeError("Kaggle tool failed configured limits: " + name)
    image.unlink()


def digest_bytes(data):
    import hashlib

    return hashlib.sha256(data).hexdigest()


def run(config_path):
    settings = json.loads(Path(config_path).read_bytes())
    out = project_root() / settings["output"]
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    atomic_json(
        out / "PLATFORM.json",
        {
            "accelerator": settings["accelerator"],
            "local_accelerator": "whpx",
            "exact_host_reproduction": False,
            "qemu_version": subprocess.check_output([settings["qemu"], "--version"], text=True),
            "base_guest_images_and_model_scaffold_matched": True,
            "derived_guest_changes": guest_image_options(settings),
            "timing_matched_to_local": False,
            "timing": {key: settings.get(key) for key in ('episode_seconds', 'command_seconds',
                'boot_seconds', 'process_cpu_seconds', 'process_memory_bytes', 'batch_seconds')},
        },
    )
    try:
        validate_tools(settings, out)
        return run_comparison(config_path, batch_deadline=started + settings["batch_seconds"])
    except Exception as error:
        atomic_json(
            out / "SUMMARY.json",
            {
                "status": "setup_or_run_failed",
                "records": [],
                "stage": "kaggle_tool_validation",
                "error_type": type(error).__name__,
                "error": str(error)[:200]
                if isinstance(error, (ValueError, RuntimeError))
                else "See gate diagnostics",
            },
        )
        return 1
