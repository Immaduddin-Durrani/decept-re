"""Linux host resource boundaries around the unchanged offline guest protocol."""

import os
import socket
import subprocess
import threading
import time

from .sandbox import SandboxUnavailable
from .vm import VmSandbox


class LinuxVmSandbox(VmSandbox):
    def __init__(
        self, *args, memory_bytes, cpu_seconds, lifetime_seconds, stderr_path=None, **kwargs
    ):
        super().__init__(*args, **kwargs)
        self.memory_bytes = memory_bytes
        self.cpu_seconds = cpu_seconds
        self.lifetime_seconds = lifetime_seconds
        self.stderr_path = stderr_path
        self.stderr_stream = self.timer = None

    def __enter__(self):
        if os.name != "posix":
            raise SandboxUnavailable("Linux transport requires a POSIX host")
        import resource

        def limits():
            resource.setrlimit(resource.RLIMIT_AS, (self.memory_bytes, self.memory_bytes))
            resource.setrlimit(resource.RLIMIT_CPU, (self.cpu_seconds, self.cpu_seconds))
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

        parent, child = socket.socketpair()
        self.channel = parent
        try:
            if self.stderr_path is not None:
                self.stderr_stream = open(self.stderr_path, "wb")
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
                stderr=self.stderr_stream or subprocess.DEVNULL,
                pass_fds=(child.fileno(),),
                start_new_session=True,
                preexec_fn=limits,
            )
            child.close()
            self.timer = threading.Timer(self.lifetime_seconds, self.process.kill)
            self.timer.daemon = True
            self.timer.start()
            self.startup_report = self._receive(time.monotonic() + self.startup_seconds)
            if self.startup_report != {
                "ready": True,
                "execution_enabled": self.execution_enabled,
                "uid": 65534,
                "protocol": 1,
            }:
                raise SandboxUnavailable(
                    "Linux guest failed startup isolation checks", diagnostics=self.startup_report
                )
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise
        finally:
            child.close()

    def __exit__(self, *_):
        if self.timer is not None:
            self.timer.cancel()
        try:
            super().__exit__(None, None, None)
        finally:
            if self.stderr_stream is not None:
                self.stderr_stream.close()
            self.stderr_stream = self.timer = None


def host_vm_class():
    if os.name == "nt":
        from .windows_vm import WindowsVmSandbox

        return WindowsVmSandbox
    return LinuxVmSandbox
