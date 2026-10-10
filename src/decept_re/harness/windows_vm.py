"""Windows QEMU transport; unchanged unprivileged Linux guest sandbox."""

import ctypes
from ctypes import wintypes
import os
import socket
import subprocess
import threading
import time

from .sandbox import SandboxUnavailable
from .vm import VmSandbox


class WindowsJob:
    """Kill the VM on close, with process memory and CPU ceilings."""

    def __init__(self, memory_bytes, cpu_seconds):
        class Basic(ctypes.Structure):
            _fields_ = [('PerProcessUserTimeLimit', ctypes.c_int64),
                       ('PerJobUserTimeLimit', ctypes.c_int64), ('LimitFlags', wintypes.DWORD),
                       ('MinimumWorkingSetSize', ctypes.c_size_t),
                       ('MaximumWorkingSetSize', ctypes.c_size_t),
                       ('ActiveProcessLimit', wintypes.DWORD), ('Affinity', ctypes.c_size_t),
                       ('PriorityClass', wintypes.DWORD), ('SchedulingClass', wintypes.DWORD)]

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in
                        ('ReadOperationCount', 'WriteOperationCount', 'OtherOperationCount',
                         'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]

        class Extended(ctypes.Structure):
            _fields_ = [('BasicLimitInformation', Basic), ('IoInfo', IO),
                       ('ProcessMemoryLimit', ctypes.c_size_t), ('JobMemoryLimit', ctypes.c_size_t),
                       ('PeakProcessMemoryUsed', ctypes.c_size_t), ('PeakJobMemoryUsed', ctypes.c_size_t)]

        self.api = ctypes.WinDLL('kernel32', use_last_error=True)
        self.api.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        self.api.CreateJobObjectW.restype = wintypes.HANDLE
        self.api.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                                     ctypes.c_void_p, wintypes.DWORD]
        self.api.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self.api.CloseHandle.argtypes = [wintypes.HANDLE]
        self.handle = self.api.CreateJobObjectW(None, None)
        limits = Extended()
        limits.BasicLimitInformation.LimitFlags = 0x2000 | 0x100 | 0x2
        limits.BasicLimitInformation.PerProcessUserTimeLimit = int(cpu_seconds * 10_000_000)
        limits.ProcessMemoryLimit = memory_bytes
        if not self.handle or not self.api.SetInformationJobObject(
                self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            self.close()
            raise SandboxUnavailable('Windows VM resource boundary unavailable')

    def assign(self, process):
        if not self.api.AssignProcessToJobObject(self.handle, wintypes.HANDLE(process._handle)):
            raise SandboxUnavailable('QEMU could not enter the Windows resource boundary')

    def close(self):
        if getattr(self, 'handle', None):
            self.api.CloseHandle(self.handle)
            self.handle = None


class WindowsVmSandbox(VmSandbox):
    def __init__(self, *args, memory_bytes, cpu_seconds, lifetime_seconds, stderr_path=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.memory_bytes = memory_bytes
        self.cpu_seconds = cpu_seconds
        self.lifetime_seconds = lifetime_seconds
        self.job = self.timer = None
        self.stderr_path = stderr_path
        self.stderr_stream = None

    def __enter__(self):
        if os.name != 'nt':
            raise SandboxUnavailable('This transport requires Windows')
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(('127.0.0.1', 0))
        listener.listen(1)
        listener.settimeout(self.startup_seconds)
        port = listener.getsockname()[1]
        try:
            self.job = WindowsJob(self.memory_bytes, self.cpu_seconds)
            # No credentials or host filesystem shares enter the child process.
            env = {k: os.environ[k] for k in ('SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP') if k in os.environ}
            if self.stderr_path is not None:
                self.stderr_stream = open(self.stderr_path, 'wb')
            self.process = subprocess.Popen(
                [*self.command, '-chardev', f'socket,id=rpc,host=127.0.0.1,port={port}',
                 '-device', 'isa-serial,chardev=rpc,index=1'], env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=self.stderr_stream if self.stderr_stream is not None else subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW)
            self.job.assign(self.process)
            self.timer = threading.Timer(self.lifetime_seconds, self.job.close)
            self.timer.daemon = True
            self.timer.start()
            self.channel, _ = listener.accept()
            self.startup_report = self._receive(time.monotonic() + self.startup_seconds)
            if self.startup_report != {'ready': True, 'execution_enabled': self.execution_enabled,
                                       'uid': 65534, 'protocol': 1}:
                raise SandboxUnavailable('Windows QEMU guest failed isolation startup',
                                         diagnostics=self.startup_report)
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise
        finally:
            listener.close()

    def __exit__(self, *_):
        if self.timer:
            self.timer.cancel()
        if self.job:
            self.job.close()
        try:
            super().__exit__(None, None, None)
        finally:
            self.job = self.timer = None
            if self.stderr_stream is not None:
                self.stderr_stream.close()
                self.stderr_stream = None
