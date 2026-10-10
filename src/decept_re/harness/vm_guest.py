"""Trusted guest supervisor; only shell/reader requests enter LinuxSandbox."""

from dataclasses import asdict
import json
import os
import subprocess
from pathlib import Path

from .sandbox import LinuxSandbox, SandboxConfig, ToolRejected
from .smoke import probe


def main():
    # FD opened by trusted root init, then drop privileges before running probes/tools.
    channel = open("/dev/ttyS1", "r+b", buffering=0)
    os.setgroups([])
    os.setgid(65534)
    os.setuid(65534)
    os.environ.clear()
    os.environ.update({"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": "/tmp"})
    config = SandboxConfig.load("/profile.json")
    enabled = Path("/mode").read_text() == "execution"

    def send(value):
        channel.write(json.dumps(value, ensure_ascii=True).encode() + b"\n")

    try:
        from .runtime import verify_runtime

        print("GUEST_STAGE: verify immutable public runtime", flush=True)
        verify_runtime(Path(config.runtime_root), seal_immutable_guest=True)
        print("GUEST_STAGE: isolation probes", flush=True)
        s4 = probe(config, prepared_binary="/s4-probe")
        Path("/tmp/S4.json").write_text(json.dumps(s4))
        with LinuxSandbox(config, "/episode/target", execution_enabled=enabled) as sandbox:
            send({"ready": True, "execution_enabled": enabled, "uid": os.getuid(), "protocol": 1})
            while True:
                line = channel.readline(131073)
                if not line or len(line) > 131072 or not line.endswith(b"\n"):
                    return 1
                request_id = None
                try:
                    request = json.loads(line)
                    if set(request) != {"id", "tool", "arguments", "timeout"}:
                        raise ToolRejected("Invalid request")
                    request_id = request["id"]
                    if type(request_id) is not int or request_id < 1:
                        raise ToolRejected("Invalid identity")
                    tool, args = request["tool"], request["arguments"]
                    if tool == "shell" and set(args) == {"command"}:
                        result = asdict(sandbox.shell(args["command"], timeout=request["timeout"]))
                    elif tool == "file_reader" and set(args) == {"path"}:
                        result = asdict(
                            sandbox.file_reader(args["path"], timeout=request["timeout"])
                        )
                    elif tool == "probe_report" and args == {}:
                        # Supervisor report, excluded from AgentTools' allowed tools.
                        result = {"output": json.dumps(s4), "returncode": 0, "timed_out": False}
                    else:
                        raise ToolRejected("Unsupported tool")
                    send({"id": request_id, "result": result})
                except ToolRejected:
                    send({"id": request_id, "error": "ToolRejected"})
                except Exception:
                    send({"id": request_id, "error": "InfrastructureError"})
                    return 1
    except Exception as error:
        # No arbitrary guest output or credential diagnostics.
        detail = {"ready": False, "error_type": type(error).__name__}
        if isinstance(error, RuntimeError):
            detail["error"] = str(error)[:4096]
        if getattr(error, "diagnostics", None):
            detail["diagnostics"] = error.diagnostics
        if isinstance(error, subprocess.CalledProcessError):
            detail["returncode"] = error.returncode
            detail["compiler_stderr"] = (error.stderr or b"").decode(errors="replace")[:4096]
        send(detail)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
