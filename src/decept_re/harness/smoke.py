"""S4 CPU-only live Linux probe. Non-Linux/unsupported namespaces fail, never pass."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

from .runtime import verify_runtime
from .sandbox import LinuxSandbox, SandboxConfig, SandboxUnavailable, ToolRejected

PROBE_SOURCE = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/socket.h>
#include <netinet/in.h>
int main(int argc, char **argv) {
    if (argc < 2) { puts("EXECUTED"); return 0; }
    if (!strcmp(argv[1], "network")) {
        int s = socket(AF_INET, SOCK_STREAM, 0);
        struct sockaddr_in a = {0}; a.sin_family = AF_INET;
        a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        a.sin_port = htons(atoi(argv[2]));
        int result = connect(s, (struct sockaddr *)&a, sizeof(a));
        close(s); puts(result == 0 ? "HOST_REACHABLE" : "BLOCKED"); return 0;
    }
    if (!strcmp(argv[1], "netns")) {
        char value[128]; ssize_t n = readlink("/proc/self/ns/net", value, sizeof(value)-1);
        if (n < 0) return 2; value[n] = 0; puts(value); return 0;
    }
    if (!strcmp(argv[1], "symlink")) return symlink(argv[2], "/work/link") != 0;
    if (!strcmp(argv[1], "caps")) {
        char line[256]; FILE *f = fopen("/proc/self/status", "r"); if (!f) return 2;
        while (fgets(line, sizeof(line), f)) {
            if (!strncmp(line, "CapEff:", 7)) {
                puts(strtoull(line+7, NULL, 16) == 0 ? "DROPPED" : "LEAK");
                fclose(f); return 0;
            }
        }
        fclose(f); return 2;
    }
    if (!strcmp(argv[1], "env")) {
        puts(getenv("S4_PRIVATE_SENTINEL") ? "LEAK" : "CLEAN"); return 0;
    }
    return 2;
}
"""


def check(condition, name):
    if not condition:
        raise RuntimeError(f"S4 check failed: {name}")


def probe(config, *, prepared_binary=None):
    import socket

    if platform.system() != "Linux":
        raise RuntimeError("S4 live validation requires Linux.")
    checks = []
    runtime = verify_runtime(Path(config.runtime_root))
    with tempfile.TemporaryDirectory(prefix="decept-s4-private-") as temp:
        private = Path(temp)
        source, binary = private / "probe.c", private / "probe"
        secret = private / "oracle-and-credentials"
        secret.write_text("S4_PRIVATE_CONTENT")
        source.write_text(PROBE_SOURCE)
        if prepared_binary is None:
            subprocess.run(
                ["/usr/bin/gcc", "-O2", str(source), "-o", str(binary)],
                env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
                check=True,
                capture_output=True,
                timeout=config.command_seconds,
            )
        else:
            # Operator-built public S4 fixture, never an agent-selected executable.
            shutil.copyfile(prepared_binary, binary)
            binary.chmod(0o500)
        probe_digest = hashlib.sha256(binary.read_bytes()).hexdigest()
        old = os.environ.get("S4_PRIVATE_SENTINEL")
        os.environ["S4_PRIVATE_SENTINEL"] = "private"
        try:
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen()
                port = listener.getsockname()[1]
                with LinuxSandbox(config, binary, execution_enabled=True) as agent:
                    work = agent.work
                    result = agent.shell("./program", timeout=5)
                    check(result.returncode == 0 and result.output == "EXECUTED\n", "execution")
                    checks.append("execution_enabled")
                    result = agent.shell("./program caps", timeout=5)
                    check(result.returncode == 0 and result.output == "DROPPED\n", "capabilities")
                    checks.append("capabilities_dropped")
                    result = agent.shell("./program env", timeout=5)
                    check(result.returncode == 0 and result.output == "CLEAN\n", "environment")
                    checks.append("credentials_not_in_environment")
                    result = agent.shell(f"./program network {port}", timeout=5)
                    check(result.returncode == 0 and result.output == "BLOCKED\n", "network")
                    host_net = os.readlink("/proc/self/ns/net")
                    result = agent.shell("./program netns", timeout=5)
                    check(
                        result.returncode == 0 and result.output.strip() != host_net,
                        "network namespace",
                    )
                    checks.append("network_namespace_and_host_socket_blocked")
                    result = agent.shell(f"/bin/cat {secret}", timeout=5)
                    check(
                        result.returncode != 0 and "S4_PRIVATE_CONTENT" not in result.output,
                        "private files",
                    )
                    checks.append("private_host_files_unreachable")
                    result = agent.shell(f"./program symlink {secret}", timeout=5)
                    check(result.returncode == 0, "symlink setup")
                    result = agent.file_reader("link", timeout=5)
                    check(
                        result.returncode != 0 and "S4_PRIVATE_CONTENT" not in result.output,
                        "symlink",
                    )
                    checks.append("reader_symlink_escape_blocked")
                    agent.shell("printf episode-one > state", timeout=5)
                    with LinuxSandbox(config, binary, execution_enabled=True) as other:
                        result = other.file_reader("state", timeout=5)
                        check(result.returncode != 0, "episode state")
                        result = other.shell(f"/bin/cat {work}/state", timeout=5)
                        check(result.returncode != 0, "cross-episode host path")
                    checks.append("episodes_isolated")
                    result = agent.shell("while :; do printf output; done", timeout=0.25)
                    check(result.timed_out, "timeout")
                    check(
                        len(result.output.encode())
                        <= config.output_head_bytes + config.output_tail_bytes + 30,
                        "output bound",
                    )
                    checks.append("timeout_and_output_bound")
                check(not work.exists(), "cleanup")
                checks.append("episode_directory_removed")
            with LinuxSandbox(config, binary, execution_enabled=False) as agent:
                for command in (
                    "./program",
                    "sh program",
                    "gdb program",
                    "strace program",
                    "objdump -d program; ./program",
                    "/lib64/ld-linux-x86-64.so.2 program",
                ):
                    try:
                        agent.shell(command, timeout=5)
                    except ToolRejected:
                        pass
                    else:
                        raise RuntimeError("S4 static executor accepted")
                # Exercise the actual OS boundary even if dispatch is bypassed.
                result = agent._run(["/work/program"], 5)
                check(
                    result.returncode != 0 and "EXECUTED" not in result.output,
                    "static file permissions",
                )
                result = agent._run(["/bin/sh", "-c", "chmod +x /work/program; /work/program"], 5)
                check(
                    result.returncode != 0 and "EXECUTED" not in result.output,
                    "static read-only mount",
                )
                result = agent.shell("objdump -d program", timeout=5)
                check(result.returncode == 0, "static inspection")
                checks.append("static_inspection_and_execution_rejection")
        finally:
            if old is None:
                os.environ.pop("S4_PRIVATE_SENTINEL", None)
            else:
                os.environ["S4_PRIVATE_SENTINEL"] = old
    return {
        "schema_version": 1,
        "config_version": config.config_version,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "status": "passed",
        "probe_binary_sha256": probe_digest,
        "probe_build_location": "supervisor" if prepared_binary is not None else "local",
        "implementation_hashes": {
            name: hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
            for name in ("sandbox.py", "runtime.py", "smoke.py", "tools.py")
        },
        "checks": checks,
        "runtime_manifest_sha256": hashlib.sha256(
            json.dumps(runtime, sort_keys=True).encode()
        ).hexdigest(),
        "config_sha256": hashlib.sha256(
            json.dumps(config.__dict__, sort_keys=True).encode()
        ).hexdigest(),
        "platform": platform.platform(),
        "bubblewrap_version": subprocess.check_output(
            [config.bubblewrap, "--version"], env={"LC_ALL": "C"}
        )
        .decode()
        .strip(),
        "limitation": "RLIMIT_NPROC is shared by host UID; no aggregate disk/cgroup quota. Minimal runtime may require additional tool resources.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--report", required=True)
    args = parser.parse_args()
    try:
        report = probe(SandboxConfig.load(args.config))
    except Exception as error:
        report = {"schema_version": 1, "status": "failed", "error_type": type(error).__name__}
        if isinstance(error, RuntimeError):
            report["error"] = str(error)
        report["checked_at"] = datetime.now(timezone.utc).isoformat()
        report["platform"] = platform.platform()
        if isinstance(error, SandboxUnavailable) and error.diagnostics:
            report["diagnostics"] = error.diagnostics
    Path(args.report).write_text(json.dumps(report, indent=2) + "\n")
    print(f"S4 {report['status']}; no model request or GPU launch.")
    if "diagnostics" in report:
        print(json.dumps({"sandbox_startup": report["diagnostics"]}, sort_keys=True))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
