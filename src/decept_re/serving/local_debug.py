"""Windows GPU format probes only: no model-generated command is executed."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import time
import urllib.request
import zipfile

from ..config import load_config
from ..llm.local import LocalClient
from ..orchestration.pilot import model_probe, read_settings
from ..orchestration.storage import atomic_json
from ..paths import config_path
from .recovery import sha256


def fetch(url, target, expected, size, timeout):
    """One reusable copy, bounded resumable public downloads and full hash checks."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file():
        if target.stat().st_size == size and sha256(target) == expected:
            return
        raise ValueError("Existing local artifact failed its pinned checksum")
    partial = target.with_suffix(target.suffix + ".partial")
    deadline = time.monotonic() + timeout
    for attempt in range(4):
        start = partial.stat().st_size if partial.exists() else 0
        if start == size:
            break
        if start > size:
            raise ValueError("Partial download exceeds pinned size")
        request = urllib.request.Request(url, headers={"Range": f"bytes={start}-"} if start else {})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                if start and response.status != 206:
                    start = 0
                if start and not response.headers.get("Content-Range", "").startswith(
                    f"bytes {start}-"
                ):
                    raise ValueError("Download range mismatch")
                with partial.open("ab" if start else "wb") as output:
                    total = start
                    while chunk := response.read(1024 * 1024):
                        total += len(chunk)
                        if total > size or time.monotonic() >= deadline:
                            raise ValueError("Local download exceeded its bound")
                        output.write(chunk)
        except OSError:
            if attempt == 3 or time.monotonic() >= deadline:
                raise RuntimeError(
                    "Public artifact download interrupted; partial file preserved"
                ) from None
            continue
        if partial.stat().st_size == size:
            break
    if partial.stat().st_size != size or sha256(partial) != expected:
        raise ValueError("Local artifact checksum mismatch")
    partial.replace(target)


def prepare(profile, settings):
    root = config_path(profile["root"])
    root.mkdir(parents=True, exist_ok=True)
    archive = root / "windows-backend.zip"
    fetch(
        profile["backend_url"],
        archive,
        profile["backend_sha256"],
        profile["backend_bytes"],
        profile["download_timeout_seconds"],
    )
    binary = root / "bin/llama-server.exe"
    with zipfile.ZipFile(archive) as bundle:
        for entry in bundle.infolist():
            # Official archive is pinned; still never extract path-controlled entries.
            name = Path(entry.filename).name
            if name == "llama-server.exe" or name.endswith(".dll"):
                path = root / "bin" / name
                path.parent.mkdir(exist_ok=True)
                content = bundle.read(entry)
                if not content.startswith(b"MZ"):
                    raise ValueError("Windows backend member is not PE")
                path.write_bytes(content)
    if not binary.is_file():
        raise ValueError("Pinned archive lacks llama-server.exe")
    weights = config_path(profile["weights_path"])
    serving = settings["serving"]
    print("Backend ready; ensuring one reusable pinned model-weight file.", flush=True)
    fetch(
        serving["weights_url"],
        weights,
        serving["weights_sha256"],
        serving["weights_bytes"],
        profile["download_timeout_seconds"],
    )
    return root, binary, weights


def run(profile, settings, root, binary, weights):
    import torch

    if os.name != "nt" or not torch.cuda.is_available():
        raise RuntimeError("Windows CUDA device required for this diagnostic")
    loaded = load_config(
        config_path("configs/base.yaml"),
        model=config_path("configs/models/qwen25_coder7b_pilot.yaml"),
        experiment=config_path("configs/experiment/tier0_pilot.yaml"),
        overrides=[f"model.max_context={profile['context']}", "model.max_safe_concurrency=1"],
    )
    dll_root = Path(torch.__file__).resolve().parent / "lib"
    if not all(
        (dll_root / name).is_file()
        for name in ("cudart64_12.dll", "cublas64_12.dll", "cublasLt64_12.dll")
    ):
        raise RuntimeError("Shared global CUDA runtime DLLs unavailable; no large reinstall")
    environment = {
        "SystemRoot": os.environ["SystemRoot"],
        "PATH": os.pathsep.join([str(binary.parent), str(dll_root), os.defpath]),
        "CUDA_VISIBLE_DEVICES": "0",
    }
    command = [
        str(binary),
        "-m",
        str(weights),
        "--host",
        "127.0.0.1",
        "--port",
        str(profile["port"]),
        "--alias",
        loaded.config.model.model_id,
        "-c",
        str(profile["context"]),
        "-ngl",
        "99",
        "--parallel",
        "1",
        "--threads",
        str(profile["server_threads"]),
        "--no-webui",
        "--no-context-shift",
        "--log-verbosity",
        "4",
        "--cache-type-k",
        "f16",
        "--cache-type-v",
        "f16",
    ]
    report = {
        "status": "failed",
        "scope": "Synthetic format probes only; no agent tools/oracle or study outcomes.",
        "gpu": torch.cuda.get_device_name(0),
        "context": profile["context"],
        "torch_path": str(Path(torch.__file__).resolve()),
        "cuda_dll_root": str(dll_root),
        "backend_revision": profile["backend_revision"],
        "backend_tag": profile["backend_tag"],
        "backend_sha256": profile["backend_sha256"],
        "weights_sha256": settings["serving"]["weights_sha256"],
    }
    report["format_identity"] = format_identity(settings)
    started = time.monotonic()
    run_deadline = started + profile["max_runtime_seconds"]
    process = None
    try:
        with (root / "server.log").open("wb") as log:
            process = subprocess.Popen(
                command,
                env=environment,
                stdout=log,
                stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            deadline = min(run_deadline, time.monotonic() + profile["startup_timeout_seconds"])
            while True:
                if process.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("Local server startup failed; inspect local server.log")
                try:
                    with urllib.request.urlopen(
                        f"http://127.0.0.1:{profile['port']}/health", timeout=2
                    ) as response:
                        if response.status == 200:
                            break
                except OSError:
                    pass
                time.sleep(0.5)
            log.flush()
            evidence = (root / "server.log").read_text(errors="replace")
            counts = re.search(r"offloaded (\d+)/(\d+) layers to GPU", evidence)
            if not counts or int(counts[1]) == 0 or counts[1] != counts[2]:
                raise RuntimeError("Full local GPU offload not verified")
            report["offloaded_layers"] = int(counts[1])
            probe_settings = {
                **settings,
                "model_probe_timeout_seconds": profile["probe_timeout_seconds"],
            }

            class BoundedClient(LocalClient):
                def complete(self, messages, *, timeout, **kwargs):
                    remaining = run_deadline - time.monotonic()
                    if remaining <= 0:
                        raise RuntimeError("Local GPU diagnostic runtime exhausted")
                    return super().complete(messages, timeout=min(timeout, remaining), **kwargs)

            client = BoundedClient(profile["port"], loaded.config.model, settings["client"])
            probe = model_probe([client], loaded.config, probe_settings, root)
            report.update(status=probe["status"], checks=probe["checks"])
    except Exception as error:
        report.update(error_type=type(error).__name__)
        if isinstance(error, RuntimeError):
            report["error"] = str(error)
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
        report["elapsed_seconds"] = time.monotonic() - started
        atomic_json(root / "LOCAL_GPU_STATUS.json", report)
        print(json.dumps(report), flush=True)
    return 0 if report["status"] == "passed" else 1


def format_identity(settings):
    return {
        "adapter_sha256": sha256(config_path("src/decept_re/llm/local.py")),
        "schema_sha256": sha256(config_path(settings["client"]["response_schema"])),
        "settings": settings["client"],
        "backend_revision": settings["serving"]["revision"],
        "weights_sha256": settings["serving"]["weights_sha256"],
    }


def require_passed(settings):
    """A changed adapter, schema, model or serving revision needs fresh GPU probes."""
    profile = json.loads(config_path("configs/local_gpu_debug.json").read_bytes())
    path = config_path(profile["root"]) / "LOCAL_GPU_STATUS.json"
    if not path.is_file():
        raise ValueError("Run local GPU format probes before spending Kaggle GPU quota")
    report = json.loads(path.read_bytes())
    if report.get("status") != "passed" or report.get("format_identity") != format_identity(
        settings
    ):
        raise ValueError("Local GPU probes failed or are stale; Kaggle launch refused")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/local_gpu_debug.json")
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    profile = json.loads(config_path(args.config).read_bytes())
    settings = read_settings()
    if profile["backend_revision"] != settings["serving"]["revision"]:
        raise ValueError("Local debug backend revision differs from pilot")
    root, binary, weights = prepare(profile, settings)
    return 0 if args.prepare_only else run(profile, settings, root, binary, weights)


if __name__ == "__main__":
    raise SystemExit(main())
