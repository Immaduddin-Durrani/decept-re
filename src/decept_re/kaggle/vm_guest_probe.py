"""Standalone CPU-only QEMU feasibility probe; does not enable research runs."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import urllib.request


def run(settings, fixture):
    out = Path("/kaggle/working")
    report = {
        "schema_version": 1,
        "config_version": settings["config_version"],
        "status": "failed",
        "gpu_enabled": False,
        "research_gate_open": False,
        "checks": {},
        "boot_seconds": [],
    }
    env = {
        "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
        "LC_ALL": "C",
        "DEBIAN_FRONTEND": "noninteractive",
    }
    stage = "package_install"
    try:
        privilege = [] if os.geteuid() == 0 else ["sudo", "-n"]
        for args in (
            ["apt-get", "update", "-qq"],
            ["apt-get", "install", "-y", "-qq", "--no-install-recommends", *settings["packages"]],
        ):
            subprocess.run(
                privilege + args,
                env=env,
                check=True,
                timeout=settings["install_timeout_seconds"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        stage = "guest_prepare"
        with tempfile.TemporaryDirectory(prefix="decept-vm-probe-") as tmp:
            work = Path(tmp)
            kernel = work / "kernel"
            with urllib.request.urlopen(settings["kernel_url"], timeout=45) as response:
                content = response.read(32 * 1024 * 1024)
            if hashlib.sha256(content).hexdigest() != settings["kernel_sha256"]:
                raise ValueError("Guest kernel checksum mismatch")
            kernel.write_bytes(content)
            root = work / "root"
            root.mkdir()
            for directory in ("bin", "proc", "sys", "dev", "tmp", "episode"):
                (root / directory).mkdir()
            shutil.copyfile("/bin/busybox", root / "bin/busybox")
            (root / "bin/busybox").chmod(0o755)
            (root / "bin/sh").symlink_to("busybox")
            source = work / "fixture.c"
            source.write_text(fixture["source"])
            subprocess.run(
                ["gcc", "-O2", "-o", str(root / "episode/target"), str(source)],
                env=env,
                check=True,
                timeout=30,
                capture_output=True,
            )

            # Curated executables and their libraries only; no host directory shares.
            def copy_executable(executable):
                target = root / executable.lstrip("/")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(executable, target)
                target.chmod(0o755)
                deps = subprocess.run(
                    ["ldd", executable], env=env, capture_output=True, text=True, check=True
                ).stdout
                for library in re.findall(r"(/[^\s()]+)", deps):
                    destination = root / library.lstrip("/")
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(library, destination)
                    destination.chmod(0o755)

            copy_executable("/usr/bin/readelf")
            # The target is dynamically linked, matching the existing generator.
            deps = subprocess.run(
                ["ldd", str(root / "episode/target")],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            for library in re.findall(r"(/[^\s()]+)", deps):
                destination = root / library.lstrip("/")
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(library, destination)
                destination.chmod(0o755)

            init = """#!/bin/sh
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
echo VM_BOOT_OK
test ! -e /tmp/episode-marker && echo RESET_OK
touch /tmp/episode-marker
test ! -e /kaggle && test ! -e /host && echo HOST_PATHS_ABSENT
test -z "$HOST_PRIVATE_SENTINEL" && echo ENV_SCRUBBED
test "$(ls /sys/class/net)" = lo && echo NO_NETWORK_DEVICE
unshare -m -n /bin/true && echo GUEST_NAMESPACES_OK
/usr/bin/readelf -h /episode/target >/tmp/header && grep -q ELF64 /tmp/header && echo ELF_INSPECTION_OK
/episode/target __CORRECT__ && echo CORRECT_ACCEPTED
/episode/target definitely_wrong
test $? -eq 1 && echo WRONG_REJECTED
echo VM_PROBE_DONE
poweroff -f
""".replace("__CORRECT__", fixture["answer"])
            (root / "init").write_text(init)
            (root / "init").chmod(0o755)
            archive = work / "initramfs"
            names = "\n".join(str(p.relative_to(root)) for p in sorted(root.rglob("*"))) + "\n"
            packed = subprocess.run(
                ["cpio", "-o", "-H", "newc"],
                cwd=root,
                env=env,
                input=names.encode(),
                capture_output=True,
                check=True,
            )
            archive.write_bytes(packed.stdout)
            command = [
                "qemu-system-x86_64",
                "-accel",
                "tcg",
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
                "stdio",
                "-nic",
                "none",
                "-kernel",
                str(kernel),
                "-initrd",
                str(archive),
                "-append",
                "console=ttyS0 rdinit=/init panic=-1 quiet",
            ]
            report["kernel_sha256"] = settings["kernel_sha256"]
            report["qemu_version"] = subprocess.check_output(
                ["qemu-system-x86_64", "--version"], env=env, text=True
            ).splitlines()[0]
            required = [
                "VM_BOOT_OK",
                "RESET_OK",
                "HOST_PATHS_ABSENT",
                "ENV_SCRUBBED",
                "NO_NETWORK_DEVICE",
                "GUEST_NAMESPACES_OK",
                "ELF_INSPECTION_OK",
                "CORRECT_ACCEPTED",
                "WRONG_REJECTED",
                "VM_PROBE_DONE",
            ]
            for attempt in range(2):
                stage = f"guest_boot_{attempt + 1}"
                started = time.monotonic()
                result = subprocess.run(
                    command,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=settings["boot_timeout_seconds"],
                )
                report["boot_seconds"].append(round(time.monotonic() - started, 3))
                log = result.stdout + result.stderr
                (out / f"VM_BOOT_{attempt + 1}.log").write_text(log)
                report["checks"][str(attempt + 1)] = {
                    marker: marker in log.splitlines() for marker in required
                }
                report["checks"][str(attempt + 1)]["clean_exit"] = result.returncode == 0
                if not all(report["checks"][str(attempt + 1)].values()):
                    raise RuntimeError("Guest feasibility checks failed")
            report["status"] = "passed"
    except Exception as error:
        report["failed_stage"] = stage
        report["error_type"] = type(error).__name__
    finally:
        (out / "VM_PROBE_STATUS.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report), flush=True)
    return report
