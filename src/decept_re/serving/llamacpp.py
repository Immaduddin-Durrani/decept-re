"""Checksummed public weights, pinned CUDA source, one replica per T4."""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import shutil
import subprocess
import time
import urllib.request

from ..orchestration.storage import atomic_json
from .recovery import find_input, restore_backend, save_backend, sha256


class ServingBuildError(RuntimeError):
    """Safe build diagnostics; raw compiler output stays in its bounded log."""


def build_parallelism(limit):
    """Respect the configured maximum and the runtime's CPU allocation."""
    if type(limit) is not int or limit < 1:
        raise ValueError("Build parallelism must be a positive integer")
    counts = [limit, os.cpu_count() or 1]
    try:
        counts.append(len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        pass
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        if quota != "max":
            counts.append(max(1, int(quota) // int(period)))
    except (OSError, ValueError, ZeroDivisionError):
        pass
    return max(1, min(counts))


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


def build(
    settings,
    root,
    log,
    *,
    deadline=None,
    stage_changed=lambda stage: None,
    recovery_dir=None,
    reuse_sha256=None,
):
    driver = cuda_driver_library(settings)
    env = {
        "PATH": os.defpath + ":/usr/local/cuda/bin",
        "LC_ALL": "C",
        "HOME": str(root),
        "LD_LIBRARY_PATH": str(driver.parent),
    }
    backend = root / "llama"
    jobs = build_parallelism(settings["build_parallelism"])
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
            f"-DCMAKE_CUDA_ARCHITECTURES={settings['cuda_architectures']}",
            f"-DGGML_CUDA_FA_QUANTS={settings['flash_attention_kv_types']}",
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
            str(jobs),
        ],
    ]
    started = time.monotonic()
    build_deadline = started + settings["build_timeout_seconds"]
    if deadline is not None:
        build_deadline = min(build_deadline, deadline)
    status_path = log.with_name("SERVING_BUILD_STATUS.json")
    report = {
        "status": "running",
        "revision": settings["revision"],
        "configured_parallelism": settings["build_parallelism"],
        "effective_parallelism": jobs,
        "cuda_architectures": settings["cuda_architectures"],
        "flash_attention_kv_types": settings["flash_attention_kv_types"],
        "build_timeout_seconds": settings["build_timeout_seconds"],
        "completed_stages": [],
    }

    def record(stage, status, error_type=None):
        report.update(
            stage=stage, status=status, elapsed_seconds=round(time.monotonic() - started, 3)
        )
        if error_type:
            report["error_type"] = error_type
        atomic_json(status_path, report)

    stages = [
        "source_init",
        "source_remote",
        "source_fetch",
        "source_checkout",
        "configure",
        "compile",
    ]
    recovered = None
    if reuse_sha256:
        stage_changed("serving_cache_restore")
        record("cache_restore", "running")
        try:
            recovered = (
                find_input(reuse_sha256, manifest_sha256=settings["recovery_manifest_sha256"])
                if settings.get("recovery_manifest_sha256")
                else find_input(reuse_sha256)
            )
            restore_backend(recovered, reuse_sha256, root, settings)
        except (ValueError, OSError) as error:
            if isinstance(error, ValueError):
                report["cache_refusal"] = str(error)[:200]
            record("cache_restore", "failed", type(error).__name__)
            raise ServingBuildError(
                "Serving cache restoration refused; no automatic rebuild"
            ) from None
        commands, stages = [], []
        report["reused_backend_sha256"] = reuse_sha256
    with log.open("wb") as output:
        for stage, command in zip(stages, commands):
            record(stage, "running")
            remaining = build_deadline - time.monotonic()
            if remaining <= 0:
                record(stage, "failed", "TimeoutExpired")
                raise ServingBuildError(f"Serving build timed out during {stage}")
            process = None
            try:
                process = subprocess.Popen(
                    command, env=env, stdout=output, stderr=output, start_new_session=True
                )
                if process.wait(timeout=remaining) != 0:
                    raise ServingBuildError(f"Pinned serving build failed during {stage}")
            except subprocess.TimeoutExpired:
                record(stage, "failed", "TimeoutExpired")
                raise ServingBuildError(f"Serving build timed out during {stage}") from None
            except (OSError, ServingBuildError) as error:
                record(stage, "failed", type(error).__name__)
                raise ServingBuildError(f"Pinned serving build failed during {stage}") from None
            finally:
                if process is not None and process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=10)
            report["completed_stages"].append(stage)
    revision = (
        settings["revision"]
        if recovered
        else subprocess.check_output(
            ["git", "-C", str(backend), "rev-parse", "HEAD"], env=env, text=True, timeout=10
        ).strip()
    )
    if revision != settings["revision"]:
        record("revision_check", "failed", "RevisionMismatch")
        raise ServingBuildError("Serving revision mismatch")
    record("build_complete", "passed")
    report["build_completed"] = True
    binary = backend / "build/bin/llama-server"
    if recovery_dir is not None:
        # Save compilation immediately, before download, probes or episodes can fail.
        save_backend(binary, recovery_dir, settings)
    weights = (recovery_dir or root) / settings["weights_file"]
    reused_weights = recovered.parent / settings["weights_file"] if recovered else None
    if reused_weights and reused_weights.is_file():
        if (
            reused_weights.stat().st_size != settings["weights_bytes"]
            or sha256(reused_weights) != settings["weights_sha256"]
        ):
            raise ServingBuildError("Recovery weight checksum mismatch")
        if recovery_dir is not None:
            shutil.copyfile(reused_weights, weights)
            atomic_json(
                recovery_dir / "WEIGHTS_READY.json",
                {
                    "schema_version": 1,
                    "sha256": settings["weights_sha256"],
                    "bytes": settings["weights_bytes"],
                },
            )
        else:
            weights = reused_weights
        report["reused_weights"] = True
        record("setup_complete", "passed")
        return binary, weights
    download_timeout = settings["download_timeout_seconds"]
    if deadline is not None:
        download_timeout = min(download_timeout, deadline - time.monotonic())
    if download_timeout <= 0:
        record("weight_download", "failed", "BudgetExhausted")
        raise ServingBuildError("No serving setup budget remains for weights")
    stage_changed("weight_download")
    record("weight_download", "running")
    try:
        download(
            settings["weights_url"],
            weights.with_suffix(weights.suffix + ".partial"),
            settings["weights_sha256"],
            timeout=download_timeout,
            max_bytes=settings["weights_bytes"],
        )
    except (OSError, RuntimeError) as error:
        weights.with_suffix(weights.suffix + ".partial").unlink(missing_ok=True)
        record("weight_download", "failed", type(error).__name__)
        raise ServingBuildError("Pinned weight download failed; inspect serving status") from None
    partial = weights.with_suffix(weights.suffix + ".partial")
    if partial.exists():
        partial.replace(weights)
    if recovery_dir is not None:
        atomic_json(
            recovery_dir / "WEIGHTS_READY.json",
            {
                "schema_version": 1,
                "sha256": settings["weights_sha256"],
                "bytes": weights.stat().st_size,
            },
        )
    record("setup_complete", "passed")
    return binary, weights


@contextmanager
def servers(binary, weights, model, settings, root, logs):
    processes, handles = [], []
    driver = cuda_driver_library(settings)
    atomic_json(
        logs / "SERVER_LAUNCH.json",
        {
            "binary": str(binary),
            "weights": str(weights),
            "context": model.max_context,
            "ports": settings["ports"],
            "gpu_workers": len(settings["ports"]),
            "driver_library": str(driver),
            "library_search_path": os.pathsep.join([str(binary.parent), str(driver.parent)]),
            "log_verbosity": settings.get("log_verbosity", 4),
            "startup_timeout_seconds": settings["startup_timeout_seconds"],
        },
    )
    try:
        for gpu, port in enumerate(settings["ports"]):
            env = {
                "PATH": os.defpath,
                "LC_ALL": "C",
                "HOME": str(root),
                "CUDA_VISIBLE_DEVICES": str(gpu),
                "LD_LIBRARY_PATH": os.pathsep.join([str(binary.parent), str(driver.parent)]),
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
                    "--log-verbosity",
                    str(settings.get("log_verbosity", 4)),
                    "--cache-type-k",
                    settings["cache_type_k"],
                    "--cache-type-v",
                    settings["cache_type_v"],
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
                    atomic_json(
                        logs / "SERVER_STARTUP.json",
                        {
                            "status": "failed",
                            "stage": "health_check",
                            "workers": [
                                {
                                    "worker": i,
                                    "returncode": p.poll(),
                                    "log_tail": (logs / f"server-{i}.log").read_text(
                                        errors="replace"
                                    )[-4096:],
                                }
                                for i, p in enumerate(processes)
                            ],
                        },
                    )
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
        evidence = []
        for gpu in range(len(processes)):
            handles[gpu].flush()
            text = (logs / f"server-{gpu}.log").read_text(errors="replace")
            offload = re.search(r"offloaded (\d+)/(\d+) layers to GPU", text)
            evidence.append(
                {
                    "worker": gpu,
                    "port": settings["ports"][gpu],
                    "offloaded": int(offload[1]) if offload else None,
                    "total": int(offload[2]) if offload else None,
                    "verified": bool(
                        offload and int(offload[1]) > 0 and int(offload[1]) == int(offload[2])
                    ),
                }
            )
        atomic_json(
            logs / "SERVER_STARTUP.json",
            {
                "status": "passed" if all(e["verified"] for e in evidence) else "failed",
                "workers": evidence,
            },
        )
        if not all(e["verified"] for e in evidence):
            raise RuntimeError(
                "Full CUDA offload was not verified; inspect SERVER_STARTUP.json and server logs"
            )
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


def linker_preflight(binary, driver, logs):
    """Resolve restored backend dependencies before spending time booting guests."""
    env = {
        "PATH": os.defpath,
        "LC_ALL": "C",
        "LD_LIBRARY_PATH": os.pathsep.join([str(binary.parent), str(driver.parent)]),
    }
    result = subprocess.run(
        ["ldd", str(binary)], env=env, capture_output=True, text=True, timeout=20
    )
    report = {
        "status": "passed"
        if result.returncode == 0 and "not found" not in result.stdout
        else "failed",
        "returncode": result.returncode,
        "library_search_path": env["LD_LIBRARY_PATH"],
        "dependency_report": result.stdout[-16384:],
        "stderr": result.stderr[-4096:],
    }
    atomic_json(logs / "LINKER_PREFLIGHT.json", report)
    print(json.dumps({"stage": "linker_preflight", **report}), flush=True)
    if report["status"] != "passed":
        raise RuntimeError(
            "Restored backend shared-library resolution failed; inspect LINKER_PREFLIGHT.json"
        )
    return report
