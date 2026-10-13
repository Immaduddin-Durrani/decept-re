"""Embedded after disabled guard and authenticated source payload by builder."""

import base64
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import traceback
import zipfile


def notebook_run():
    source_b64 = globals()["SOURCE_B64"]
    source_sha256 = globals()["SOURCE_SHA256"]
    started = time.monotonic()
    stop = started + 7200
    root = Path("/kaggle/working/tcg-ghidra-debug-repo")
    # Keep previous evidence if rerun in the same Kaggle session.
    if root.exists():
        root = root.with_name(root.name + "-" + str(time.time_ns()))
    root.mkdir(parents=True)
    blob = base64.b64decode(source_b64, validate=True)
    if hashlib.sha256(blob).hexdigest() != source_sha256:
        raise ValueError("Source checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        entries = z.infolist()
        if len(entries) > 50 or sum(e.file_size for e in entries) > 2_000_000:
            raise ValueError("Source exceeds bounds")
        checks = json.loads(z.read("SOURCE_CHECKSUMS.json"))
        if len({e.filename for e in entries}) != len(entries) or set(checks) != {
            e.filename for e in entries
        } - {"SOURCE_CHECKSUMS.json"}:
            raise ValueError("Invalid source inventory")
        for e in entries:
            p = root / e.filename
            if (
                "\\" in e.filename
                or ":" in e.filename
                or not p.resolve().is_relative_to(root.resolve())
            ):
                raise ValueError("Unsafe source path")
            content = z.read(e)
            if e.filename in checks and hashlib.sha256(content).hexdigest() != checks[e.filename]:
                raise ValueError("Source member mismatch")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(content)
    assets = None
    for p in (
        Path("/kaggle/input/datasets/zalzalakhan/decept-re-rich-validation-assets-v1"),
        Path("/kaggle/input/decept-re-rich-validation-assets-v1"),
    ):
        if p.is_dir():
            assets = p
            break
    if assets is None:
        raise RuntimeError("Existing private rich-assets dataset must be attached")
    out = root / "data/tcg-ghidra-debug-v1"
    out.mkdir(parents=True)
    globals()["DEBUG_OUT"] = out
    print("0s | SETUP | No models, GPUs or API credentials used.", flush=True)
    import shutil

    with (out / "SETUP.log").open("wb") as log:
        if not shutil.which("qemu-system-x86_64"):
            for command in (
                ["apt-get", "update", "-qq"],
                ["apt-get", "install", "-y", "--no-install-recommends", "qemu-system-x86"],
            ):
                subprocess.run(
                    command,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=min(180, max(1, stop - time.monotonic() - 180)),
                )
    (out / "NOTEBOOK_RECEIPT.json").write_text(
        json.dumps(
            {
                "source_sha256": source_sha256,
                "whole_notebook_cap_s": 7200,
                "gpu": False,
                "models": False,
                "setup_elapsed_s": time.monotonic() - started,
            },
            indent=2,
        )
    )
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONPATH": str(root / "src"),
        "PYTHONUNBUFFERED": "1",
        "LC_ALL": "C.UTF-8",
    }
    process = subprocess.Popen(
        [sys.executable, str(root / "scripts/kaggle_ghidra_debug_host.py"), str(assets)],
        cwd=root,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    import threading

    def relay():
        with (out / "HOST_CONSOLE.log").open("w") as log:
            for line in process.stdout:
                log.write(line)
                log.flush()
                print(line[:1200].rstrip(), flush=True)

    reader = threading.Thread(target=relay, daemon=True)
    reader.start()
    try:
        process.wait(timeout=max(1, stop - time.monotonic() - 120))
    except subprocess.TimeoutExpired:
        print("NOTEBOOK_TIME_CAP | stopping only this diagnostic worker and its VM.", flush=True)
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
    finally:
        reader.join(timeout=3)
        active = out / "ACTIVE_VM.json"
        if active.exists():
            pid = json.loads(active.read_text()).get("pid")
            if isinstance(pid, int):
                p = Path("/proc") / str(pid) / "cmdline"
                try:
                    cmd = p.read_bytes()
                    if b"qemu-system-x86_64" in cmd and str(out).encode() in cmd:
                        os.kill(pid, signal.SIGKILL)
                except (FileNotFoundError, ProcessLookupError):
                    pass
        result = Path("/kaggle/working/tcg-ghidra-debug-results.zip")
        # Final export even if the worker hit a transport/setup error or hard timeout.
        with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as z:
            checks = {}
            for p in sorted(out.rglob("*")):
                if p.is_file() and p.suffix in (".json", ".jsonl", ".log", ".zip"):
                    name = p.relative_to(out).as_posix()
                    z.write(p, name)
                    checks[name] = hashlib.sha256(p.read_bytes()).hexdigest()
            z.writestr("REPORT_CHECKSUMS.json", json.dumps(checks, indent=2))
        result.with_suffix(".zip.sha256").write_text(
            hashlib.sha256(result.read_bytes()).hexdigest() + "\n"
        )
        print(
            "RESULTS_READY | "
            + str(result)
            + " | elapsed="
            + str(round(time.monotonic() - started, 1))
            + "s",
            flush=True,
        )


if globals().get("APPROVE_RUN", False):
    try:
        notebook_run()
    except Exception:
        # Setup/isolation failures still retain evidence; no unsafe execution fallback.
        out = globals().get("DEBUG_OUT", Path("/kaggle/working/tcg-ghidra-setup-error"))
        out.mkdir(parents=True, exist_ok=True)
        error = traceback.format_exc()
        (out / "NOTEBOOK_SETUP_ERROR.json").write_text(json.dumps({"traceback": error}, indent=2))
        destination = Path("/kaggle/working/tcg-ghidra-debug-results.zip")
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in out.rglob("*"):
                if path.is_file() and path.suffix in (".json", ".jsonl", ".log", ".zip"):
                    archive.write(path, path.relative_to(out).as_posix())
        destination.with_suffix(".zip.sha256").write_text(
            hashlib.sha256(destination.read_bytes()).hexdigest() + "\n"
        )
        print("SETUP_FAILED | " + error[-700:] + " | reports=" + str(destination), flush=True)
else:
    print(
        "Published with execution disabled. Keep Accelerator None; set APPROVE_RUN=True and Run All."
    )
