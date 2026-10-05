"""Linux-only bubblewrap boundary. No host-shell or restricted-user fallback."""

from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import subprocess
import tempfile
import threading

from ..paths import validate_artifact_path


class SandboxUnavailable(RuntimeError):
    """Infrastructure failure: never a scored agent outcome."""

    def __init__(self, message, *, diagnostics=None):
        super().__init__(message)
        self.diagnostics = diagnostics


class ToolRejected(ValueError):
    """Invalid or disallowed agent request."""


@dataclass(frozen=True)
class SandboxConfig:
    config_version: str
    runtime_root: str
    bubblewrap: str
    prlimit: str
    command_seconds: float
    command_max_bytes: int
    memory_bytes: int
    processes: int
    file_bytes: int
    output_head_bytes: int
    output_tail_bytes: int
    static_tools: dict[str, list[str]]

    @classmethod
    def load(cls, path):
        return cls(**json.loads(Path(path).read_text()))

    def __post_init__(self):
        if self.config_version != "linux-sandbox-v1":
            raise ValueError("Unsupported sandbox profile version")
        for name in ("runtime_root", "bubblewrap", "prlimit"):
            if not Path(getattr(self, name)).is_absolute():
                raise ValueError(f"{name} must be absolute")
        for name in ("command_seconds", "memory_bytes", "processes", "file_bytes"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"Invalid {name}")
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"Invalid {name}")
        for name in (
            "command_max_bytes",
            "memory_bytes",
            "processes",
            "file_bytes",
            "output_head_bytes",
            "output_tail_bytes",
        ):
            if type(getattr(self, name)) is not int or getattr(self, name) < 0:
                raise ValueError(f"Invalid {name}")
        # Operator configuration cannot enable arbitrary executors in static mode.
        allowed = {
            "objdump": {"-d", "-D", "-s", "-h", "-t", "-x"},
            "readelf": {"-a", "-h", "-S", "-s", "-r", "-d", "-l"},
            "nm": {"-a", "-C", "-D", "-n"},
            "strings": {"-a", "-t", "x"},
        }
        if (
            not isinstance(self.static_tools, dict)
            or not self.static_tools
            or any(
                tool not in allowed
                or not isinstance(flags, list)
                or any(flag not in allowed[tool] for flag in flags)
                for tool, flags in self.static_tools.items()
            )
        ):
            raise ValueError("Unsafe static tool policy")


class BoundedOutput:
    def __init__(self, head, tail):
        self.head_limit, self.tail_limit = head, tail
        self.head = b""
        self.tail = b""
        self.total = 0

    def feed(self, blob):
        self.total += len(blob)
        needed = self.head_limit - len(self.head)
        self.head += blob[:needed]
        rest = blob[needed:]
        if self.tail_limit:
            self.tail = (self.tail + rest)[-self.tail_limit :]

    def text(self):
        marker = b"\n[truncated]\n" if self.total > self.head_limit + self.tail_limit else b""
        return (self.head + marker + self.tail).decode(errors="replace")


@dataclass(frozen=True)
class ToolResult:
    output: str
    returncode: int
    timed_out: bool = False


class LinuxSandbox:
    """One episode; only a copied variant and curated runtime enter its view.

    Instantiate outside the agent, with operator-owned configuration. The caller
    must convert SandboxUnavailable to infra_error. No real-model runner is enabled
    by this module. Static mode deliberately excludes programmable analysis tools.
    """

    def __init__(self, config, binary, *, execution_enabled):
        if type(execution_enabled) is not bool:
            raise ValueError("execution_enabled must be boolean")
        self.config = config
        self.execution_enabled = execution_enabled
        self._temporary = None
        self.work = None
        self.binary = Path(binary)

    def __enter__(self):
        if platform.system() != "Linux":
            raise SandboxUnavailable("Sandbox requires Linux; no fallback is permitted.")
        root = Path(self.config.runtime_root)
        # Runtime must be a curated, reviewed tool bundle, never / or host /usr.
        from .runtime import verify_runtime

        manifest = verify_runtime(root)
        required = {"bin/sh", "bin/cat"} | {f"usr/bin/{tool}" for tool in self.config.static_tools}
        if not required.issubset(manifest["files"]):
            raise SandboxUnavailable("Required analysis tools are missing from the runtime.")
        for executable in (self.config.bubblewrap, self.config.prlimit):
            if not Path(executable).is_file() or not os.access(executable, os.X_OK):
                raise SandboxUnavailable("Required sandbox executable is missing.")
        self._temporary = tempfile.TemporaryDirectory(prefix="decept-agent-")
        self.work = Path(self._temporary.name)
        try:
            shutil.copyfile(self.binary, self.work / "program")
            (self.work / "program").chmod(0o500 if self.execution_enabled else 0o400)
            probe = self._run(["/bin/sh", "-c", "printf sandbox-ready"], 5)
            if probe.returncode or probe.output != "sandbox-ready":
                raise SandboxUnavailable(
                    "Namespace isolation probe failed.",
                    diagnostics=self.startup_diagnostics(
                        probe.output, probe.returncode, probe.timed_out
                    ),
                )
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_):
        if self._temporary is not None:
            self._temporary.cleanup()
        self._temporary = self.work = None

    def command(self, argv, *, info_fd=None):
        if self.work is None:
            raise SandboxUnavailable("Episode sandbox is not active.")
        c = self.config
        # All namespaces are mandatory: bwrap fails if any cannot be created.
        # No host /proc, /home, /etc, datasets, sockets, keys or oracle is mounted.
        return [
            c.prlimit,
            f"--as={c.memory_bytes}",
            f"--nproc={c.processes}",
            f"--fsize={c.file_bytes}",
            f"--cpu={math.ceil(c.command_seconds)}",
            "--",
            c.bubblewrap,
            *(["--info-fd", str(info_fd)] if info_fd is not None else []),
            "--unshare-all",
            "--die-with-parent",
            "--new-session",
            "--cap-drop",
            "ALL",
            "--clearenv",
            "--ro-bind",
            c.runtime_root,
            "/",
            "--proc",
            "/proc",
            "--dev",
            "/dev",
            "--tmpfs",
            "/tmp",
            "--bind" if self.execution_enabled else "--ro-bind",
            str(self.work),
            "/work",
            "--chdir",
            "/work",
            "--setenv",
            "PATH",
            "/bin:/usr/bin",
            "--setenv",
            "HOME",
            "/tmp",
            "--setenv",
            "LC_ALL",
            "C",
            "--",
            *argv,
        ]

    def startup_diagnostics(self, output, returncode, timed_out=False):
        # Only trusted launcher-prefixed startup errors reach reports; never
        # persist arbitrary command output, environment dumps or request bodies.
        lines = [line for line in output.splitlines() if line.startswith(("bwrap:", "prlimit:"))]
        diagnostic = "\n".join(lines)
        for path in (self.config.runtime_root, str(self.work)):
            diagnostic = diagnostic.replace(path, "[sandbox-path]")
        diagnostic = re.sub(r"(?:KGAT_|nvapi-|sk-)[A-Za-z0-9_-]+", "[redacted]", diagnostic)
        diagnostic = re.sub(
            r"(?i)(bearer\s+|(?:token|password|secret|api_key)\s*[=:]\s*)[^\s]+",
            r"\1[redacted]",
            diagnostic,
        )
        return {
            "stage": "sandbox_startup",
            "returncode": returncode,
            "timed_out": timed_out,
            "launcher_stderr": diagnostic[:4096] or "No launcher-prefixed diagnostic was emitted.",
        }

    def _run(self, argv, timeout):
        timeout = min(timeout, self.config.command_seconds)
        if not math.isfinite(timeout) or timeout <= 0:
            raise ToolRejected("No tool time budget remains.")
        output = BoundedOutput(self.config.output_head_bytes, self.config.output_tail_bytes)
        info_read, info_write = os.pipe()
        try:
            proc = subprocess.Popen(
                self.command(argv, info_fd=info_write),
                env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                pass_fds=(info_write,),
            )
        except BaseException as error:
            os.close(info_read)
            if isinstance(error, OSError):
                raise SandboxUnavailable("Sandbox process could not start.") from None
            raise
        finally:
            os.close(info_write)

        def drain():
            while blob := proc.stdout.read(65536):
                output.feed(blob)

        reader = threading.Thread(target=drain, daemon=True)
        reader.start()
        timed_out = False
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
        except BaseException:
            os.close(info_read)
            raise
        finally:
            # Also kills the namespace supervisor if the requested shell exits
            # leaving background children with inherited output descriptors.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            reader.join(timeout=5)
            if reader.is_alive():
                os.close(info_read)
                raise SandboxUnavailable("Sandbox process cleanup failed.")
            proc.stdout.close()
        try:
            os.set_blocking(info_read, False)
            status = json.loads(os.read(info_read, 4096))
            if not isinstance(status.get("child-pid"), int):
                raise ValueError("Missing sandbox child")
        except (OSError, ValueError, TypeError, AttributeError):
            raise SandboxUnavailable(
                "Sandbox setup failed before tool execution.",
                diagnostics=self.startup_diagnostics(
                    output.head.decode(errors="replace"), proc.returncode, timed_out
                ),
            ) from None
        finally:
            os.close(info_read)
        return ToolResult(output.text(), proc.returncode, timed_out)

    def shell(self, command, *, timeout):
        if (
            not isinstance(command, str)
            or not command.strip()
            or "\0" in command
            or len(command.encode()) > self.config.command_max_bytes
        ):
            raise ToolRejected("Invalid command.")
        if self.execution_enabled:
            argv = ["/bin/sh", "-c", command]
        else:
            # No shell parsing/expansion, script, debugger, loader or interpreter.
            words = command.split()
            tool = words[0]
            if (
                tool not in self.config.static_tools
                or words[-1] != "program"
                or any(word not in self.config.static_tools[tool] for word in words[1:-1])
                or len(words) < 2
            ):
                raise ToolRejected("Static mode permits only fixed inspection commands on program.")
            argv = [f"/usr/bin/{tool}", *words[1:-1], "/work/program"]
        return self._run(argv, timeout)

    def file_reader(self, path, *, timeout):
        if not isinstance(path, str) or "\0" in path:
            raise ToolRejected("Invalid file path.")
        try:
            # Lexical validation only. Resolve/read occurs INSIDE the sandbox,
            # never through host Python (agent may create escaping symlinks).
            validate_artifact_path(path)
        except ValueError:
            raise ToolRejected("File path must be relative to the episode.") from None
        return self._run(["/bin/cat", "--", f"/work/{path}"], timeout)
