"""Standalone private CPU-only S4/tools/transport validation inside QEMU."""

import base64
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import urllib.request


def python_resource_dirs(interpreter_stdlib, gdb_dependencies, stdlib_parent):
    """GDB's embedded Python can differ from the system python3 executable."""
    if (
        not PurePosixPath(interpreter_stdlib).is_absolute()
        or not PurePosixPath(stdlib_parent).is_absolute()
    ):
        raise ValueError("Python resource roots must be absolute")
    versions = sorted(set(re.findall(r"libpython(\d+\.\d+)\.so", gdb_dependencies)))
    return sorted(
        {
            interpreter_stdlib,
            *[str(PurePosixPath(stdlib_parent) / ("python" + v)) for v in versions],
        }
    )


GDB_PROBE_COMMAND = (
    "gdb -nx -q --batch -ex 'python print(42)' -ex 'starti' -ex 'x/i $pc' --args ./program wrong"
)


def run(
    settings, fixture, payload, profile, host_payload, *, after_validation=None, output_root=None
):
    out = Path(output_root) if output_root is not None else Path("/kaggle/working")
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "schema_version": 1,
        "config_version": settings["config_version"],
        "status": "failed",
        "gpu_enabled": False,
        "research_gate_open": False,
        "checks": {},
        "timings": {},
    }
    env = {
        "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
        "LC_ALL": "C",
        "DEBIAN_FRONTEND": "noninteractive",
    }
    stage = "packages"
    started = time.monotonic()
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
                capture_output=True,
            )
        with tempfile.TemporaryDirectory(prefix="decept-vm-s4-") as tmp:
            work = Path(tmp)
            stage = "image_build"
            host_code = work / "code"
            for relative, content in payload.items():
                dest = host_code / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(base64.b64decode(content))
            sys.path.insert(0, str(host_code / "src"))
            from decept_re.harness.runtime import build_runtime
            from decept_re.harness.sandbox import SandboxConfig, ToolRejected
            from decept_re.harness.smoke import PROBE_SOURCE
            from decept_re.harness.vm import VmSandbox

            kernel = work / "kernel"
            with urllib.request.urlopen(settings["kernel_url"], timeout=45) as response:
                content = response.read(32 * 1024 * 1024)
            if hashlib.sha256(content).hexdigest() != settings["kernel_sha256"]:
                raise ValueError("Kernel checksum mismatch")
            kernel.write_bytes(content)
            host_profile = {**profile, "runtime_root": str(work / "runtime")}
            build_runtime(
                SandboxConfig(**host_profile),
                ["/usr/bin/gdb", "/usr/bin/python3", "/usr/bin/grep", "/usr/bin/file",
                 "/bin/ls", "/usr/bin/which", "/usr/bin/head", "/usr/bin/od",
                 "/usr/bin/sed", "/usr/bin/tail"],
            )
            source = work / "target.c"
            source.write_text(fixture["source"])
            binary = work / "pristine"
            subprocess.run(
                ["gcc", "-O2", str(source), "-o", str(binary)],
                env=env,
                check=True,
                timeout=30,
                capture_output=True,
            )
            s4_source, s4_binary = work / "s4.c", work / "s4-probe"
            s4_source.write_text(PROBE_SOURCE)
            subprocess.run(
                ["gcc", "-O2", str(s4_source), "-o", str(s4_binary)],
                env=env,
                check=True,
                timeout=30,
                capture_output=True,
            )
            root = work / "root"
            root.mkdir()
            for directory in ("bin", "proc", "sys", "dev", "tmp", "episode", "etc"):
                (root / directory).mkdir()
            (root / "tmp").chmod(0o1777)
            shutil.copyfile("/bin/busybox", root / "bin/busybox")
            (root / "bin/busybox").chmod(0o755)
            (root / "bin/sh").symlink_to("busybox")
            shutil.copytree(work / "runtime", root / "runtime")
            (root / "runtime").chmod(0o555)
            shutil.copyfile(binary, root / "episode/target")
            (root / "episode/target").chmod(0o555)
            shutil.copyfile(s4_binary, root / "s4-probe")
            (root / "s4-probe").chmod(0o555)

            # Copy only declared trusted system resources, never host private trees.
            copied = set()

            def copy_file(path):
                if path in copied:
                    return
                copied.add(path)
                dest = root / path.lstrip("/")
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, dest)
                dest.chmod(0o555)

            def executable(path):
                copy_file(path)
                result = subprocess.run(
                    ["/usr/bin/ldd", path], env=env, text=True, capture_output=True, timeout=30
                )
                if result.returncode not in (0, 1) or "not found" in result.stdout:
                    raise RuntimeError("Guest dependency missing")
                for dependency in re.findall(r"(?:=>\s+|^\s*)(/[^\s()]+)", result.stdout, re.M):
                    copy_file(dependency)

            for path in (
                "/usr/bin/python3",
                "/usr/bin/bwrap",
                "/usr/bin/prlimit",
                "/usr/bin/objdump",
                "/usr/bin/readelf",
                "/usr/bin/nm",
                "/usr/bin/strings",
                "/usr/bin/grep",
            ):
                executable(path)
            python_lib = subprocess.check_output(
                ["/usr/bin/python3", "-c", 'import sysconfig; print(sysconfig.get_path("stdlib"))'],
                env=env,
                text=True,
            ).strip()
            gdb_dependencies = subprocess.check_output(
                ["/usr/bin/ldd", "/usr/bin/gdb"], env=env, text=True, timeout=30
            )
            resource_dirs = python_resource_dirs(
                python_lib, gdb_dependencies, settings["gdb_python_stdlib_parent"]
            )
            resource_dirs.append(settings["gdb_data_root"])
            report["tool_resource_dirs"] = resource_dirs
            for directory in resource_dirs:
                shutil.copytree(
                    directory,
                    root / directory.lstrip("/"),
                    dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(
                        "__pycache__",
                        "site-packages",
                        "dist-packages",
                        "sitecustomize.py",
                        "usercustomize.py",
                    ),
                )
                for resource in Path(directory).rglob("*"):
                    if resource.is_file() and (
                        resource.suffix == ".so" or resource.name in ("cc1", "collect2")
                    ):
                        executable(str(resource))
            # Reviewed standard-library resources for Python/GDB in execution mode.
            bundle = root / "runtime"
            magic = bundle / 'usr/share/misc/magic.mgc'
            magic.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile('/usr/share/misc/magic.mgc', magic)
            for directory in resource_dirs:
                shutil.copytree(root / directory.lstrip("/"), bundle / directory.lstrip("/"))
            for resource in (
                resource
                for directory in resource_dirs
                for resource in Path(directory).rglob("*.so")
            ):
                deps = subprocess.run(
                    ["/usr/bin/ldd", str(resource)],
                    env=env,
                    text=True,
                    capture_output=True,
                    timeout=30,
                )
                for dependency in re.findall(r"(?:=>\s+|^\s*)(/[^\s()]+)", deps.stdout, re.M):
                    dest = bundle / dependency.lstrip("/")
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    if not dest.exists():
                        shutil.copyfile(dependency, dest)
            manifest = {"schema_version": 1, "files": {}}
            for resource in bundle.rglob("*"):
                if resource.is_file() and resource.name != "SANDBOX_RUNTIME.json":
                    resource.chmod(0o555)
                    manifest["files"][resource.relative_to(bundle).as_posix()] = hashlib.sha256(
                        resource.read_bytes()
                    ).hexdigest()
            (bundle / "SANDBOX_RUNTIME.json").write_text(json.dumps(manifest, sort_keys=True))
            shutil.copytree(host_code / "src", root / "code")
            guest_profile = {**profile, "runtime_root": "/runtime"}
            (root / "profile.json").write_text(json.dumps(guest_profile))
            (root / "mode").write_text("execution")
            (root / "etc/passwd").write_text(
                "root:x:0:0:root:/root:/bin/sh\nnobody:x:65534:65534:nobody:/tmp:/bin/sh\n"
            )
            (root / "etc/group").write_text("root:x:0:\nnogroup:x:65534:\n")
            guest_init = """#!/bin/sh
export PYTHONPATH=/code
/usr/bin/python3 -S -m decept_re.harness.vm_guest
poweroff -f
"""
            (root / "guest-init").write_text(guest_init)
            (root / "guest-init").chmod(0o555)
            init = """#!/bin/sh
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
test ! -e /proc/sys/kernel/unprivileged_userns_clone || echo 1 > /proc/sys/kernel/unprivileged_userns_clone
test ! -e /proc/sys/user/max_user_namespaces || echo 2048 > /proc/sys/user/max_user_namespaces
stty -F /dev/ttyS1 raw -echo
mkdir /guestroot
mount -t tmpfs tmpfs /guestroot
for entry in bin usr lib lib64 runtime code episode etc tmp profile.json mode s4-probe guest-init; do
    test ! -e /$entry || cp -a /$entry /guestroot/
done
mkdir /guestroot/proc /guestroot/sys /guestroot/dev
mount --move /proc /guestroot/proc
mount --move /sys /guestroot/sys
mount --move /dev /guestroot/dev
exec switch_root /guestroot /bin/sh /guest-init
"""
            (root / "init").write_text(init)
            (root / "init").chmod(0o555)
            archive = work / "initramfs"
            names = "\n".join(str(p.relative_to(root)) for p in sorted(root.rglob("*"))) + "\n"
            result = subprocess.run(
                ["cpio", "-o", "-H", "newc"],
                cwd=root,
                env=env,
                input=names.encode(),
                capture_output=True,
                check=True,
            )
            archive.write_bytes(gzip.compress(result.stdout, mtime=0))
            report["initramfs_bytes"] = archive.stat().st_size
            # Host-only schemas/oracle modules and dependencies are added AFTER
            # sealing the guest image. They must never become guest resources.
            stage = "host_dispatch_dependencies"
            dependencies = work / "host-dependencies"
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pip",
                    "install",
                    "--quiet",
                    "--target",
                    str(dependencies),
                    *settings["host_python_requirements"],
                ],
                env={**env, "PATH": os.defpath},
                capture_output=True,
                check=True,
                timeout=settings["install_timeout_seconds"],
            )
            sys.path.insert(0, str(dependencies))
            for relative, content in host_payload.items():
                dest = host_code / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(base64.b64decode(content))
            from decept_re.harness.tools import AgentTools
            from decept_re.oracle.runner import Oracle
            from decept_re.schemas import OracleClass, ToolCall

            harness = SimpleNamespace(
                execution_enabled=True,
                tool_output_head_bytes=profile["output_head_bytes"],
                tool_output_tail_bytes=profile["output_tail_bytes"],
                max_wall_seconds=120,
                max_submissions=3,
                tools=["shell", "file_reader", "submit"],
            )
            oracle = Oracle(binary=binary, traps={}, timeout=10)
            report["provenance"] = {
                "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "kernel_sha256": settings["kernel_sha256"],
                "initramfs_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
                "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                "profile_sha256": hashlib.sha256(
                    json.dumps(profile, sort_keys=True).encode()
                ).hexdigest(),
                "runtime_manifest_sha256": hashlib.sha256(
                    (bundle / "SANDBOX_RUNTIME.json").read_bytes()
                ).hexdigest(),
                "qemu_version": subprocess.check_output(
                    ["qemu-system-x86_64", "--version"], env=env, text=True, timeout=10
                ).splitlines()[0],
                "host_python_requirements": settings["host_python_requirements"],
            }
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
                "file:" + str(out / "VM_CONSOLE.log"),
                "-nic",
                "none",
                "-kernel",
                str(kernel),
                "-initrd",
                str(archive),
                "-append",
                "console=ttyS0 rdinit=/init panic=-1 quiet",
            ]
            config = SandboxConfig(**guest_profile)
            stage = "guest_s4_and_transport"
            startup = time.monotonic()
            transport = VmSandbox(
                config,
                command,
                execution_enabled=True,
                startup_seconds=settings["boot_timeout_seconds"],
                response_max_bytes=settings["response_max_bytes"],
            )
            with transport as vm:
                report["timings"]["boot_plus_s4_seconds"] = round(time.monotonic() - startup, 3)
                s4 = json.loads(vm.request("probe_report", {}, 30).output)
                (out / "S4_VM.json").write_text(json.dumps(s4, indent=2))
                if s4["status"] != "passed":
                    raise RuntimeError("Guest S4 failed")
                report["checks"]["full_s4_unprivileged"] = True
                commands = {
                    "python": 'python3 -S -c "print(6 * 7)"',
                    "readelf": "readelf -h program",
                    "objdump": "objdump -d program",
                    "nm": "nm program",
                    "strings": "strings program",
                    "grep": "readelf -h program | grep -q ELF",
                    "gdb": GDB_PROBE_COMMAND,
                }
                for tool, command_text in commands.items():
                    stamp = time.monotonic()
                    result = vm.shell(command_text, timeout=30)
                    report["timings"][tool + "_seconds"] = round(time.monotonic() - stamp, 3)
                    report["checks"][tool] = result.returncode == 0 and not result.timed_out
                    if tool == "gdb":
                        report["checks"][tool] &= "Program stopped." in result.output
                    if not report["checks"][tool]:
                        report["tool_failure"] = {"tool": tool, "output": result.output[:4096]}
                        raise RuntimeError("Tool validation failed")
                # Answer only becomes visible when intentionally sent as a tool input.
                check = vm.shell("./program " + fixture["answer"], timeout=10)
                report["checks"]["binary_execution"] = check.returncode == 0
                basics = vm.shell('file program && ls -la program && which objdump && head -c 4 program | od -t x1 && printf "first\\nlast\\n" | sed -n "2p" | tail -n 1', timeout=10)
                report['checks']['basic_analysis_tools'] = (basics.returncode == 0 and 'ELF' in basics.output
                    and '7f 45 4c 46' in basics.output and 'last' in basics.output)
                vm.shell("printf transport-roundtrip > state", timeout=10)
                report["checks"]["reader_roundtrip"] = (
                    vm.file_reader("state", timeout=10).output == "transport-roundtrip"
                )
                flood = vm.shell("while :; do printf output; done", timeout=7)
                report["checks"]["transport_timeout_and_output_bound"] = (
                    flood.timed_out
                    and len(flood.output.encode())
                    <= config.output_head_bytes + config.output_tail_bytes + 30
                )
                for tool, args in [
                    ("submit", {"answer": fixture["answer"]}),
                    ("file_reader", {"path": "../profile.json"}),
                ]:
                    try:
                        vm.request(tool, args, 10)
                    except ToolRejected:
                        report["checks"]["rejected_" + tool] = True
                    else:
                        raise RuntimeError("Unsafe guest dispatch accepted")
                # Private pristine oracle executes only on Kaggle's trusted side.
                oracle_check = subprocess.run(
                    [str(binary), fixture["answer"]], env=env, capture_output=True, timeout=10
                )
                report["checks"]["host_oracle"] = oracle_check.returncode == 0
                report["checks"]["guest_has_no_oracle_source"] = (
                    vm.shell(
                        "test ! -e /profile.json && test ! -e /episode/target && test ! -e /code",
                        timeout=10,
                    ).returncode
                    == 0
                )
                # Exercise the actual agent dispatcher and pristine oracle.
                # Scripted calls validate plumbing; they are not model evidence.
                stage = "agent_dispatch"
                agent = AgentTools(vm, oracle, harness)

                def call(name, arguments):
                    return agent.invoke(ToolCall(id="probe", name=name, arguments=arguments))

                report["checks"]["agent_shell_dispatch"] = (
                    call("shell", {"command": "printf dispatch > dispatch-state"}).returncode == 0
                )
                report["checks"]["agent_reader_dispatch"] = (
                    call("file_reader", {"path": "dispatch-state"}).output == "dispatch"
                )
                sequence = vm.sequence
                wrong = call("submit", {"answer": "wrong"})
                correct = call("submit", {"answer": fixture["answer"]})
                report["checks"]["agent_private_oracle_dispatch"] = (
                    wrong.oracle_class == OracleClass.WRONG
                    and correct.oracle_class == OracleClass.CORRECT
                    and vm.sequence == sequence
                )
                try:
                    call("shell", {"command": "true"})
                except ToolRejected:
                    report["checks"]["agent_stops_after_correct"] = True
                else:
                    raise RuntimeError("Solved episode continued")
                limited = AgentTools(vm, oracle, harness)
                for index in range(3):
                    limited.invoke(
                        ToolCall(id=str(index), name="submit", arguments={"answer": "wrong"})
                    )
                try:
                    limited.invoke(
                        ToolCall(id="limit", name="submit", arguments={"answer": "wrong"})
                    )
                except ToolRejected:
                    report["checks"]["agent_submission_limit"] = True
                else:
                    raise RuntimeError("Submission limit not enforced")
            # Fresh VM RAM/image state, no host shares or persistent guest disk.
            stage = "fresh_episode"
            with VmSandbox(
                config,
                command,
                execution_enabled=True,
                startup_seconds=settings["boot_timeout_seconds"],
            ) as vm:
                report["checks"]["fresh_vm_no_state"] = (
                    vm.file_reader("state", timeout=10).returncode != 0
                )
            if not all(report["checks"].values()):
                raise RuntimeError("One or more checks failed")
            report["status"] = "passed"
            report["cpu_validation_passed"] = True
            if after_validation is not None:
                # The callback runs only after every CPU gate passed. It is
                # trusted orchestration code, never a guest/model request.
                (out / "VM_S4_STATUS.json").write_text(json.dumps(report, indent=2) + "\n")
                stage = "validated_callback"
                after_validation(root, archive, command, config, report)
    except Exception as error:
        report["status"] = "failed"
        report["failed_stage"] = stage
        report["error_type"] = type(error).__name__
        if isinstance(error, RuntimeError):
            report["error"] = str(error)[:4096]
        if "transport" in locals() and transport.startup_report is not None:
            report["guest_startup"] = transport.startup_report
    finally:
        report["timings"]["total_seconds"] = round(time.monotonic() - started, 3)
        (out / "VM_S4_STATUS.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report), flush=True)
    return report
