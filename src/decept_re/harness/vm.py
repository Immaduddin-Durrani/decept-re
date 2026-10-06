"""Bounded QEMU serial transport. The oracle never enters this channel."""

import json
import math
import socket
import subprocess
import time

from .sandbox import SandboxUnavailable, ToolRejected, ToolResult


class VmSandbox:
    """One fresh VM per episode; compatible with AgentTools' sandbox interface."""

    def __init__(
        self,
        config,
        command,
        *,
        execution_enabled,
        startup_seconds=60,
        response_max_bytes=131072,
        cleanup_seconds=5,
    ):
        self.config = config
        self.command = list(command)
        self.execution_enabled = execution_enabled
        self.startup_seconds = startup_seconds
        self.response_max_bytes = response_max_bytes
        self.cleanup_seconds = cleanup_seconds
        self.process = self.channel = None
        self.pending = b""
        self.sequence = 0
        self.startup_report = None
        if type(execution_enabled) is not bool or response_max_bytes < 1024:
            raise ValueError("Invalid VM transport settings")

    def __enter__(self):
        parent, child = socket.socketpair()
        self.channel = parent
        try:
            self.process = subprocess.Popen(
                [
                    *self.command,
                    "-chardev",
                    f"socket,id=rpc,fd={child.fileno()}",
                    "-device",
                    "isa-serial,chardev=rpc,index=1",
                ],
                env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                pass_fds=(child.fileno(),),
                start_new_session=True,
            )
            child.close()
            ready = self._receive(time.monotonic() + self.startup_seconds)
            self.startup_report = ready
            if ready != {
                "ready": True,
                "execution_enabled": self.execution_enabled,
                "uid": 65534,
                "protocol": 1,
            }:
                raise SandboxUnavailable("VM guest did not pass startup isolation checks")
            return self
        except BaseException:
            child.close()
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_):
        if self.channel:
            self.channel.close()
        if self.process:
            self.process.kill()
            self.process.wait(timeout=10)
        self.process = self.channel = None
        self.pending = b""

    def _receive(self, deadline):
        while b"\n" not in self.pending:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SandboxUnavailable("VM transport timed out")
            self.channel.settimeout(remaining)
            try:
                blob = self.channel.recv(min(4096, self.response_max_bytes + 1 - len(self.pending)))
            except (OSError, TimeoutError):
                raise SandboxUnavailable("VM transport unavailable") from None
            if not blob:
                raise SandboxUnavailable("VM transport closed")
            self.pending += blob
            if len(self.pending) > self.response_max_bytes:
                raise SandboxUnavailable("VM response exceeded transport limit")
        line, self.pending = self.pending.split(b"\n", 1)
        try:
            return json.loads(line)
        except (ValueError, UnicodeError):
            raise SandboxUnavailable("VM response is invalid") from None

    def request(self, tool, arguments, timeout):
        if self.channel is None:
            raise SandboxUnavailable("VM is not active")
        if not math.isfinite(timeout) or timeout <= self.cleanup_seconds:
            raise ToolRejected("No tool time remains")
        self.sequence += 1
        message = {
            "id": self.sequence,
            "tool": tool,
            "arguments": arguments,
            "timeout": min(timeout - self.cleanup_seconds, self.config.command_seconds),
        }
        encoded = json.dumps(message, ensure_ascii=True).encode() + b"\n"
        if len(encoded) > self.response_max_bytes:
            raise ToolRejected("VM request exceeds transport limit")
        deadline = time.monotonic() + timeout
        try:
            self.channel.settimeout(timeout)
            self.channel.sendall(encoded)
            response = self._receive(deadline)
            if not isinstance(response, dict) or response.get("id") != self.sequence:
                raise SandboxUnavailable("VM response identity mismatch")
            if response.get("error") == "ToolRejected":
                raise ToolRejected("Guest rejected the tool request")
            if response.get("error"):
                raise SandboxUnavailable("Guest tool failed safely")
            if set(response) != {"id", "result"}:
                raise SandboxUnavailable("Invalid VM result envelope")
            result = response["result"]
            if (
                set(result) != {"output", "returncode", "timed_out"}
                or not isinstance(result["output"], str)
                or type(result["returncode"]) is not int
                or type(result["timed_out"]) is not bool
                or len(result["output"].encode())
                > 3 * (self.config.output_head_bytes + self.config.output_tail_bytes + 30)
            ):
                raise SandboxUnavailable("Invalid VM tool result")
            return ToolResult(**result)
        except ToolRejected:
            raise
        except SandboxUnavailable:
            self.__exit__(None, None, None)
            raise
        except (OSError, ValueError, TypeError):
            self.__exit__(None, None, None)
            raise SandboxUnavailable("VM request failed safely") from None

    def shell(self, command, *, timeout):
        if not isinstance(command, str) or len(command.encode()) > self.config.command_max_bytes:
            raise ToolRejected("Invalid shell request")
        return self.request("shell", {"command": command}, timeout)

    def file_reader(self, path, *, timeout):
        if not isinstance(path, str):
            raise ToolRejected("Invalid reader request")
        return self.request("file_reader", {"path": path}, timeout)
