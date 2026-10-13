"""Notebook-only serving runtime, authenticated message test and bounded shutdown."""

import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tarfile
import threading
import time
import traceback
import urllib.request
import zipfile

from remote_t4_gateway import Gateway
from remote_download import download


def run(config, quota_remaining_hours):
    started = time.monotonic()
    deadline = started + config["hard_cap_seconds"]
    out = Path("/kaggle/working/remote-t4-test")
    if out.exists():
        out = out.with_name(out.name + "-" + str(time.time_ns()))
    out.mkdir(parents=True)
    artifact_root = Path("/kaggle/working/remote-t4-artifacts")
    artifact_root.mkdir(exist_ok=True)
    processes, handles = [], []
    gateway = None
    status = {
        "status": "preparing",
        "purpose": "api-connectivity-only",
        "vm_booted": False,
        "model": config["model_id"],
        "gpu_budget_seconds": config["hard_cap_seconds"],
        "quota_remaining_hours": quota_remaining_hours,
        "quota_recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_version": config["version"],
    }
    token = None
    log_lock = threading.Lock()

    def save(name, value):
        p = out / name
        temp = p.with_suffix(p.suffix + ".tmp")
        temp.write_text(json.dumps(value, indent=2))
        temp.replace(p)

    def event(stage, **values):
        if stage == "DOWNLOAD_PROGRESS":
            values = {
                "artifact": values["artifact"],
                "downloaded_mib": round(values["bytes"] / 1024**2, 1),
                "total_mib": round(values["total"] / 1024**2, 1),
                "percent": round(100 * values["bytes"] / values["total"], 1),
            }
        row = {"elapsed_s": round(time.monotonic() - started, 1), "stage": stage, **values}
        with log_lock:
            with (out / "PROGRESS.jsonl").open("a") as f:
                f.write(json.dumps(row) + "\n")
            print(f"{row['elapsed_s']:.0f}s | {stage} | " + json.dumps(values), flush=True)

    def export():
        save("SUMMARY.json", {**status, "elapsed_s": round(time.monotonic() - started, 2)})
        destination = Path("/kaggle/working/remote-t4-test-results.zip")
        temp = destination.with_suffix(".tmp")
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as z:
            proof = {}
            for p in sorted(out.iterdir()):
                if not p.is_file() or p.suffix not in (".json", ".jsonl", ".log"):
                    continue
                blob = p.read_bytes()
                if len(blob) > 4 * 1024 * 1024:
                    blob = (
                        blob[: 2 * 1024 * 1024]
                        + b"\n[LOG MIDDLE OMITTED]\n"
                        + blob[-2 * 1024 * 1024 :]
                    )
                if token:
                    blob = blob.replace(token.encode(), b"[REDACTED]")
                z.writestr(p.name, blob)
                proof[p.name] = hashlib.sha256(blob).hexdigest()
            z.writestr("REPORT_CHECKSUMS.json", json.dumps(proof, indent=2))
        temp.replace(destination)
        destination.with_suffix(".zip.sha256").write_text(
            hashlib.sha256(destination.read_bytes()).hexdigest() + "\n"
        )

    try:
        line = Path(__file__).with_name("remote-token.env").read_text().strip()
        if not line.startswith("REMOTE_LLM_TOKEN=") or "\n" in line:
            raise ValueError("Invalid one-key diagnostic environment file")
        token = line.split("=", 1)[1].strip()
        if len(token) < 32 and token != "zalzalakhan":
            raise ValueError("Invalid diagnostic token")
        inventory = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], text=True
        )
        if len(inventory.strip().splitlines()) != 2 or any(
            "T4" not in line for line in inventory.splitlines()
        ):
            raise ValueError("Select exactly Kaggle GPU T4x2 before enabling execution")
        save("CONFIG.json", config)
        save("GPU.json", {"inventory": inventory})
        event("GPU_VERIFIED", gpus=inventory.strip().splitlines(), model=config["model_id"])
        backend = artifact_root / "backend"
        backend.mkdir(exist_ok=True)
        for spec in config["backend_assets"]:
            file = download(spec, artifact_root / spec["name"], deadline - 300, event)
            with tarfile.open(file, "r:gz") as archive:
                members = archive.getmembers()
                if len(members) > 1000 or sum(m.size for m in members) > 2_000_000_000:
                    raise ValueError("Backend archive exceeds bounds")
                for m in members:
                    p = (backend / m.name).resolve()
                    if (
                        not p.is_relative_to(backend.resolve())
                        or m.isdev()
                        or m.islnk()
                        or "\\" in m.name
                        or ":" in m.name
                    ):
                        raise ValueError("Unsafe backend archive")
                    if m.issym() and not (p.parent / m.linkname).resolve().is_relative_to(
                        backend.resolve()
                    ):
                        raise ValueError("Unsafe backend symlink")
                archive.extractall(backend, filter="data")
        weights = download(
            config["weights"], artifact_root / config["weights"]["file"], deadline - 300, event
        )
        tunnel = download(
            config["cloudflared"], artifact_root / "cloudflared", deadline - 300, event
        )
        tunnel.chmod(0o755)
        candidates = [p for p in backend.rglob("llama-server") if p.is_file()]
        if len(candidates) != 1:
            raise ValueError("Expected one pinned llama-server")
        binary = candidates[0]
        libraries = {str(binary.parent), "/usr/local/nvidia/lib64", "/usr/local/cuda/lib64"}
        libraries.update(str(p.parent) for p in backend.rglob("*.so*"))
        env = {
            "PATH": os.defpath,
            "LC_ALL": "C",
            "HOME": str(out),
            "CUDA_VISIBLE_DEVICES": "0,1",
            "LD_LIBRARY_PATH": ":".join(sorted(libraries)),
        }
        command = [
            str(binary),
            "-m",
            str(weights),
            "--alias",
            config["model_id"],
            "--host",
            "127.0.0.1",
            "--port",
            "18091",
            "--ctx-size",
            "2048",
            "--parallel",
            "1",
            "--n-gpu-layers",
            "999",
            "--split-mode",
            "layer",
            "--tensor-split",
            "1,1",
            "--threads",
            "4",
            "--jinja",
            "--reasoning-format",
            "auto",
            "--chat-template-kwargs",
            json.dumps(config["template_kwargs"]),
            "--verbosity",
            "4",
        ]
        save("SERVER_STARTUP.json", {"command": command, "status": "starting"})
        log = (out / "SERVER.log").open("ab")
        handles.append(log)
        model = subprocess.Popen(
            command,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
        processes.append(model)
        event("MODEL_LOADING", context=2048, split="1,1", generation_cap=64)
        load_deadline = min(deadline - 240, time.monotonic() + 600)
        while time.monotonic() < load_deadline:
            if model.poll() is not None:
                raise RuntimeError("Model server stopped; inspect SERVER.log")
            try:
                with urllib.request.urlopen("http://127.0.0.1:18091/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except OSError:
                pass
            time.sleep(2)
        else:
            raise TimeoutError("Model load deadline")
        text = (out / "SERVER.log").read_text(errors="replace")
        offload = re.findall(r"offloaded\s+(\d+)/(\d+)\s+layers", text)
        if not offload or offload[-1][0] != offload[-1][1]:
            raise RuntimeError("Full GPU offload not confirmed; no CPU fallback")
        gpu_use = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True
        )
        if any(int(x.strip()) < 100 for x in gpu_use.splitlines()):
            raise RuntimeError("Both GPUs must show allocated model memory")
        save(
            "SERVER_STARTUP.json",
            {
                "command": command,
                "status": "loaded",
                "offload": offload[-1],
                "gpu_memory_mib": gpu_use.splitlines(),
            },
        )
        event("MODEL_LOADED", offload="/".join(offload[-1]), gpu_memory_mib=gpu_use.splitlines())
        gateway = Gateway(token, config["model_id"], "http://127.0.0.1:18091", event, save)
        gateway.start()
        tunnel_log = (out / "TUNNEL.log").open("ab")
        handles.append(tunnel_log)
        cf = subprocess.Popen(
            [
                str(tunnel),
                "tunnel",
                "--url",
                "http://127.0.0.1:18092",
                "--http-host-header",
                "localhost:18092",
                "--no-autoupdate",
                "--protocol",
                "http2",
            ],
            stdout=tunnel_log,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
        processes.append(cf)
        event("TUNNEL_CONNECTING")
        tunnel_deadline = min(deadline - 180, time.monotonic() + 90)
        url = None
        while time.monotonic() < tunnel_deadline:
            if cf.poll() is not None:
                raise RuntimeError("Tunnel exited; inspect TUNNEL.log")
            text = (out / "TUNNEL.log").read_text(errors="replace")
            match = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", text)
            if match:
                url = match.group()
                break
            time.sleep(1)
        if not url:
            raise TimeoutError("Tunnel URL deadline")
        # Verify actual public connectivity/auth before advertising readiness.
        authenticated = False
        for _ in range(8):
            try:
                request = urllib.request.Request(
                    url + "/ready", headers={"Authorization": "Bearer " + token}
                )
                with urllib.request.urlopen(request, timeout=10) as response:
                    authenticated = json.load(response).get("status") == "ready"
                if authenticated:
                    break
            except OSError:
                time.sleep(2)
        if not authenticated:
            raise RuntimeError("Public tunnel health failed; notebook not READY")
        status.update(status="ready", url=url)
        save(
            "READY.json",
            {
                "url": url,
                "model": config["model_id"],
                "token_source": "remote-token.env",
                "idle_shutdown_seconds": 900,
                "hard_cap_seconds": config["hard_cap_seconds"],
            },
        )
        event("READY", url=url, model=config["model_id"], idle_shutdown_minutes=15)
        event(
            "WINDOWS_COMMAND",
            command="& 'D:\\Comsec\\Project\\scripts\\test_kaggle_remote_model.ps1'",
        )
        export()
        last_log = time.monotonic()
        while not gateway.stop.wait(1):
            if time.monotonic() >= deadline - 60:
                status["stop_reason"] = "hard_time_cap"
                break
            if time.monotonic() - gateway.last_activity >= 900:
                status["stop_reason"] = "no_client_activity_15min"
                break
            if model.poll() is not None or cf.poll() is not None:
                status["stop_reason"] = "server_or_tunnel_exited"
                break
            if time.monotonic() - last_log >= 30:
                event(
                    "WAITING_FOR_WINDOWS",
                    model_calls=gateway.calls,
                    idle_s=round(time.monotonic() - gateway.last_activity),
                    hard_cap_remaining_s=round(deadline - time.monotonic()),
                )
                export()
                last_log = time.monotonic()
        if gateway.stop.is_set():
            status["stop_reason"] = "authenticated_shutdown"
        status["model_calls"] = gateway.calls
        status["status"] = "stopped"
        event("STOPPING", reason=status.get("stop_reason"))
    except Exception as error:
        status.update(status="failed", error_type=type(error).__name__)
        save(
            "FAILURE.json",
            {"error_type": type(error).__name__, "traceback": traceback.format_exc()},
        )
        event("FAILED", error_type=type(error).__name__,
              error=str(error).replace(token or '\0', '[REDACTED]')[:600])
    finally:
        if gateway:
            gateway.close()
        for process in reversed(processes):
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)
        for handle in handles:
            handle.close()
        export()
        event("RESULTS_SAVED", path="/kaggle/working/remote-t4-test-results.zip")
        event("NOTEBOOK_FINISHED", status=status["status"], gpu_processes_stopped=True)
