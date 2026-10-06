"""Checksummed public weights, pinned CUDA source, one replica per T4."""

from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import signal
import subprocess
import time
import urllib.request


def cuda_driver_library(settings):
    """Resolve a real system driver, not a toolkit stub or inherited search path."""
    candidates = list(settings["driver_library_candidates"])
    try:
        cache = subprocess.run(
            ["/sbin/ldconfig", "-p"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
            env={"PATH": os.defpath, "LC_ALL": "C"},
        )
        candidates.extend(re.findall(r"^\s*libcuda\.so\.1\s+[^\n]*=>\s+(\S+)", cache.stdout, re.M))
    except (OSError, subprocess.SubprocessError):
        pass
    for name in candidates:
        path = Path(name)
        if not path.is_absolute() or not path.is_file():
            continue
        real = path.resolve()
        if "stubs" in real.parts:
            continue
        with real.open("rb") as stream:
            header = stream.read(20)
        if (
            header[:6] == b"\x7fELF\x02\x01"
            and int.from_bytes(header[16:18], "little") == 3
            and int.from_bytes(header[18:20], "little") == 62
        ):
            return real
    raise RuntimeError("Real x86-64 NVIDIA driver library was not found; CUDA build cannot start")


def download(url, destination, expected, *, timeout, max_bytes):
    digest, total = hashlib.sha256(), 0
    started = time.monotonic()
    with (
        urllib.request.urlopen(url, timeout=min(timeout, 60)) as response,
        destination.open("wb") as output,
    ):
        while blob := response.read(1024 * 1024):
            total += len(blob)
            if total > max_bytes or time.monotonic() - started > timeout:
                raise RuntimeError("Download exceeded its bound")
            digest.update(blob)
            output.write(blob)
    if digest.hexdigest() != expected:
        raise RuntimeError("Download checksum mismatch")


def build(settings, root, log):
    driver = cuda_driver_library(settings)
    env = {
        "PATH": os.defpath + ":/usr/local/cuda/bin",
        "LC_ALL": "C",
        "HOME": str(root),
        "LD_LIBRARY_PATH": str(driver.parent),
    }
    backend = root / "llama"
    commands = [
        ["git", "init", str(backend)],
        ["git", "-C", str(backend), "remote", "add", "origin", settings["repository"]],
        ["git", "-C", str(backend), "fetch", "--depth", "1", "origin", settings["revision"]],
        ["git", "-C", str(backend), "checkout", "--detach", "FETCH_HEAD"],
        [
            "cmake",
            "-S",
            str(backend),
            "-B",
            str(backend / "build"),
            "-DGGML_CUDA=ON",
            f"-DCUDA_cuda_driver_LIBRARY:FILEPATH={driver}",
            "-DCMAKE_CUDA_ARCHITECTURES=75",
            "-DCMAKE_BUILD_TYPE=Release",
            "-DLLAMA_CURL=OFF",
            "-DLLAMA_OPENSSL=OFF",
            "-DLLAMA_BUILD_TESTS=OFF",
        ],
        [
            "cmake",
            "--build",
            str(backend / "build"),
            "--target",
            "llama-server",
            "--parallel",
            str(settings["build_parallelism"]),
        ],
    ]
    deadline = time.monotonic() + settings["build_timeout_seconds"]
    with log.open("wb") as output:
        for command in commands:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError("Serving build timed out")
            process = subprocess.Popen(
                command, env=env, stdout=output, stderr=output, start_new_session=True
            )
            try:
                if process.wait(timeout=remaining) != 0:
                    raise RuntimeError("Pinned serving build failed")
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=10)
    revision = subprocess.check_output(
        ["git", "-C", str(backend), "rev-parse", "HEAD"], env=env, text=True, timeout=10
    ).strip()
    if revision != settings["revision"]:
        raise RuntimeError("Serving revision mismatch")
    weights = root / settings["weights_file"]
    download(
        settings["weights_url"],
        weights,
        settings["weights_sha256"],
        timeout=settings["download_timeout_seconds"],
        max_bytes=settings["weights_bytes"],
    )
    return backend / "build/bin/llama-server", weights


@contextmanager
def servers(binary, weights, model, settings, root, logs):
    processes, handles = [], []
    driver = cuda_driver_library(settings)
    try:
        for gpu, port in enumerate(settings["ports"]):
            env = {
                "PATH": os.defpath,
                "LC_ALL": "C",
                "HOME": str(root),
                "CUDA_VISIBLE_DEVICES": str(gpu),
                "LD_LIBRARY_PATH": str(driver.parent),
            }
            handle = (logs / f"server-{gpu}.log").open("wb")
            handles.append(handle)
            process = subprocess.Popen(
                [
                    str(binary),
                    "-m",
                    str(weights),
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                    "--alias",
                    model.model_id,
                    "-c",
                    str(model.max_context),
                    "-ngl",
                    "99",
                    "--parallel",
                    "1",
                    "--threads",
                    str(settings["server_threads"]),
                    "--no-webui",
                    "--no-context-shift",
                ],
                env=env,
                stdout=handle,
                stderr=handle,
                start_new_session=True,
            )
            processes.append(process)
        deadline = time.monotonic() + settings["startup_timeout_seconds"]
        for port in settings["ports"]:
            while True:
                if any(p.poll() is not None for p in processes) or time.monotonic() >= deadline:
                    raise RuntimeError("CUDA server failed to start")
                try:
                    with urllib.request.urlopen(
                        f"http://127.0.0.1:{port}/health", timeout=2
                    ) as response:
                        if response.status == 200:
                            break
                except OSError:
                    pass
                time.sleep(1)
        for gpu in range(len(processes)):
            handles[gpu].flush()
            text = (logs / f"server-{gpu}.log").read_text(errors="replace")
            offload = re.search(r"offloaded (\d+)/(\d+) layers to GPU", text)
            if not offload or int(offload[1]) != int(offload[2]):
                raise RuntimeError("Full CUDA offload was not verified on both workers")
        yield
    finally:
        for process in processes:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=10)
        for handle in handles:
            handle.close()
