"""Bounded WHPX check of new guest logging; never claims TCG verification."""

import ast
import base64
import hashlib
import io
import json
from pathlib import Path
import shlex
import sys
import time
from types import SimpleNamespace
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def run():
    from decept_re.harness.linux_vm import host_vm_class
    from decept_re.kaggle.local_linux import stream_target_image

    notebook = json.loads((ROOT / "notebooks/decept_re_tcg_ghidra_debug.ipynb").read_bytes())
    nodes = ast.parse("".join(notebook["cells"][1]["source"])).body
    values = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in nodes
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id in ("SOURCE_B64", "SOURCE_SHA256")
    }
    payload = base64.b64decode(values["SOURCE_B64"])
    assert hashlib.sha256(payload).hexdigest() == values["SOURCE_SHA256"]
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        binary = z.read("easy-fresh-001.elf")
        code = z.read("scripts/kaggle_ghidra_debug_guest.py")
    out = ROOT / "data/tcg-ghidra-debug-preflight" / str(time.time_ns())
    out.mkdir(parents=True, exist_ok=True)
    image = out / "preflight.cpio.gz"
    assets = ROOT / "data/nim-rich-kaggle-publication/assets"
    report = {
        "source_sha256": values["SOURCE_SHA256"],
        "accelerator": "whpx",
        "tcg_reliability_verified": False,
        "checks": [],
        "passed": False,
    }
    print("Preparing pinned diagnostic guest. No provider calls.", flush=True)
    try:
        stream_target_image(
            assets / "rich-base.bin",
            image,
            binary,
            guest_command_seconds=900,
            ghidra_read_only=True,
        )
        cfg = json.loads((ROOT / "configs/sandbox/linux.json").read_bytes())
        profile = SimpleNamespace(
            **{
                **cfg,
                "runtime_root": "/runtime",
                "command_seconds": 900,
                "memory_bytes": 2147483648,
            }
        )
        qemu = json.loads((ROOT / "configs/nim_transport_retry.json").read_bytes())["qemu"]
        command = [
            qemu,
            "-accel",
            "whpx",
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
            "file:" + str(out / "CONSOLE.log"),
            "-nic",
            "none",
            "-kernel",
            str(assets / "rich-kernel"),
            "-initrd",
            str(image),
            "-append",
            "console=ttyS0 rdinit=/init panic=-1 quiet rootfstype=ramfs",
        ]
        with host_vm_class()(
            profile,
            command,
            execution_enabled=True,
            startup_seconds=600,
            memory_bytes=10737418240,
            cpu_seconds=3600,
            lifetime_seconds=1200,
            stderr_path=out / "QEMU_STDERR.log",
        ) as vm:
            report["startup"] = vm.startup_report
            for offset in range(0, len(code), 6000):
                chunk = base64.b64encode(code[offset : offset + 6000]).decode()
                install = "python3 -c " + shlex.quote(
                    'import base64; open("/work/debug_probe.py",'
                    + repr("wb" if offset == 0 else "ab")
                    + ").write(base64.b64decode("
                    + repr(chunk)
                    + "))"
                )
                r = vm.shell(install, timeout=30)
                assert r.returncode == 0 and not r.timed_out, r.output
            for arm, kind, number in [
                ("fresh-baseline", "script", 1),
                ("fresh-baseline", "script", 2),
                ("fresh-interpreted", "script", 3),
                ("original-cache", "compiler", 4),
            ]:
                print("Checking " + arm + " " + kind + " " + str(number), flush=True)
                r = vm.shell(
                    "python3 /work/debug_probe.py " + shlex.join([arm, kind, str(number), "180"]),
                    timeout=360,
                )
                assert r.returncode == 0 and not r.timed_out, r.output
                receipt = json.loads(r.output)
                report["checks"].append(receipt)
                (out / "REPORT.json").write_text(json.dumps(report, indent=2))
                # Retrieve a log using bounded chunks to verify persisted unified logging,
                # compiler evidence, ZIP checksums and supported flags in the actual guest.
                blob = bytearray()
                for offset in range(0, receipt["archive_bytes"], 4096):
                    command = "python3 -c " + shlex.quote(
                        "import base64; f=open("
                        + repr(receipt["archive"])
                        + ',"rb"); f.seek('
                        + str(offset)
                        + "); print(base64.b64encode(f.read(4096)).decode())"
                    )
                    response = vm.shell(command, timeout=10)
                    assert response.returncode == 0 and not response.timed_out
                    blob.extend(base64.b64decode(response.output.strip(), validate=True))
                assert hashlib.sha256(blob).hexdigest() == receipt["archive_sha256"]
                (out / (arm + "-" + kind + "-" + str(number) + ".zip")).write_bytes(blob)
                with zipfile.ZipFile(io.BytesIO(blob)) as z:
                    assert any(p.startswith("jvm-") for p in z.namelist()), z.namelist()
                    options = json.loads(z.read("COMMAND.json"))["JAVA_TOOL_OPTIONS"]
                    assert (" -Xint" in options) == (arm == "fresh-interpreted")
                    assert "exceptions" in options
                assert receipt["passed"], receipt
            report["passed"] = True
    finally:
        (out / "REPORT.json").write_text(json.dumps(report, indent=2))
        if image.resolve().parent != out.resolve() or not out.resolve().is_relative_to(
            (ROOT / "data").resolve()
        ):
            raise ValueError("Unsafe temporary image cleanup")
        image.unlink(missing_ok=True)
    print(
        json.dumps(
            {
                "passed": report["passed"],
                "checks": len(report["checks"]),
                "report": str(out / "REPORT.json"),
                "tcg_reliability_verified": False,
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    run()
