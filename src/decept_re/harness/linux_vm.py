"""Linux host resource boundaries around the unchanged offline guest protocol."""

import os
import json
from pathlib import Path
import socket
import subprocess
import threading
import time

from .sandbox import SandboxUnavailable
from .vm import VmSandbox


class LinuxVmSandbox(VmSandbox):
    def __init__(
        self, *args, memory_bytes, cpu_seconds, lifetime_seconds, stderr_path=None,
        progress=False, **kwargs
    ):
        super().__init__(*args, **kwargs)
        self.memory_bytes = memory_bytes
        self.cpu_seconds = cpu_seconds
        self.lifetime_seconds = lifetime_seconds
        self.stderr_path = stderr_path
        self.stderr_stream = self.timer = None
        self.progress = progress
        self.progress_stop = threading.Event()
        self.progress_thread = None
        self.phase = 'boot_and_isolation'

    def _progress(self):
        started = time.monotonic()
        while not self.progress_stop.wait(30):
            record = {'action': 'VM_HEARTBEAT', 'phase': self.phase,
                      'pid': self.process.pid, 'elapsed_s': round(time.monotonic()-started, 1)}
            try:
                fields = Path(f'/proc/{self.process.pid}/stat').read_text().rsplit(')', 1)[1].split()
                record['cpu_s'] = round((int(fields[11])+int(fields[12])) / os.sysconf('SC_CLK_TCK'), 1)
                record['rss_mib'] = round(int(fields[21])*os.sysconf('SC_PAGE_SIZE') / 1024**2)
            except (OSError, ValueError, IndexError):
                record['exit_code'] = self.process.poll()
            print(json.dumps(record), flush=True)

    def shell(self, command, *, timeout):
        self.phase = 'shell_command'
        try:
            return super().shell(command, timeout=timeout)
        finally:
            self.phase = 'guest_ready'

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
            if self.progress:
                print(json.dumps({'action': 'VM_BOOT_STARTED', 'pid': self.process.pid}), flush=True)
                self.progress_thread = threading.Thread(target=self._progress, daemon=True)
                self.progress_thread.start()
            self.timer = threading.Timer(self.lifetime_seconds, self.process.kill)
            self.timer.daemon = True
            self.timer.start()
            self.startup_report = self._receive(time.monotonic() + self.startup_seconds)
            if self.progress:
                print(json.dumps({'action': 'VM_STARTUP_RESPONSE',
                    'pid': self.process.pid, 'response': self.startup_report}), flush=True)
            if self.startup_report != {
                "ready": True,
                "execution_enabled": self.execution_enabled,
                "uid": 65534,
                "protocol": 1,
            }:
                raise SandboxUnavailable(
                    "Linux guest failed startup isolation checks", diagnostics=self.startup_report
                )
            self.phase = 'guest_ready'
            if self.progress:
                print(json.dumps({'action': 'VM_ISOLATION_READY', 'pid': self.process.pid}), flush=True)
            return self
        except BaseException:
            try:
                self.__exit__(None, None, None)
            except Exception as cleanup_error:
                if self.progress:
                    print(json.dumps({'action': 'VM_STARTUP_CLEANUP_FAILED',
                        'error_type': type(cleanup_error).__name__}), flush=True)
            raise
        finally:
            child.close()

    def __exit__(self, *_):
        self.progress_stop.set()
        if self.progress_thread is not None:
            self.progress_thread.join(timeout=1)
        if self.progress and self.process is not None:
            print(json.dumps({'action': 'VM_EXIT_BEFORE_CLEANUP', 'pid': self.process.pid,
                              'exit_code': self.process.poll()}), flush=True)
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
