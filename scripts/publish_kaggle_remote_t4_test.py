"""Publish the guarded connectivity notebook; no GPU launch or dataset upload."""

import ast
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
STAGING = ROOT / "data/remote-t4-publication"
NOTEBOOK = ROOT / "notebooks/decept_re_remote_t4_message_test.ipynb"


def child():
    from kaggle import api

    print(
        json.dumps(
            {"stage": "PUBLISHING_GUARDED_NOTEBOOK", "gpu_launch": False, "dataset_upload": False}
        ),
        flush=True,
    )
    result = api.kernels_push(str(STAGING), timeout=180)
    if getattr(result, "error", None):
        raise RuntimeError("Publication rejected")
    receipt = {
        "status": "deployed",
        "url": "https://www.kaggle.com/code/" + result.ref.removeprefix("/code/").strip("/"),
        "private": True,
        "execution_guard": False,
        "publication_gpu": False,
        "run_gpu": "T4x2 selected by user",
        "hard_runtime_seconds": 5400,
        "dataset_upload": False,
    }
    (STAGING / "DEPLOYMENT.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt), flush=True)


def main():
    if sys.argv[1:] == ["--child"]:
        return child()
    from decept_re.env import load_credentials
    from decept_re.kaggle.launcher import child_environment, verify_identity
    from publish_nim_rich_assets import safe_progress_line, cleanup_child

    nb = json.loads(NOTEBOOK.read_bytes())
    guards = [
        n.value.value
        for c in nb["cells"]
        if c["cell_type"] == "code"
        for n in ast.parse("".join(c["source"])).body
        if isinstance(n, ast.Assign)
        and isinstance(n.value, ast.Constant)
        and any(isinstance(t, ast.Name) and t.id == "APPROVE_RUN" for t in n.targets)
    ]
    if guards != [False] or NOTEBOOK.stat().st_size > 1_000_000:
        raise ValueError("Guarded bounded notebook required")
    credentials = load_credentials(ROOT / ".env")
    username = verify_identity(credentials, 30)
    if username != "zalzalakhan":
        raise ValueError("Project account mismatch")
    STAGING.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(NOTEBOOK, STAGING / NOTEBOOK.name)
    metadata = {
        "id": username + "/decept-re-remote-t4-message-test",
        "title": "Decept RE remote T4 message test",
        "code_file": NOTEBOOK.name,
        "language": "python",
        "kernel_type": "notebook",
        "is_private": True,
        "enable_gpu": False,
        "enable_tpu": False,
        "enable_internet": True,
        "dataset_sources": [],
        "kernel_sources": [],
        "competition_sources": [],
    }
    (STAGING / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2))
    with tempfile.TemporaryDirectory(prefix="remote-t4-publish-auth-") as home:
        process = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--child"],
            cwd=ROOT,
            env=child_environment(credentials, home),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        try:
            for line in process.stdout:
                print(safe_progress_line(line, credentials.token), end="", flush=True)
            if process.wait():
                raise RuntimeError("Publication failed")
        finally:
            cleanup_child(process)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(
            json.dumps(
                {
                    "status": "publication_failed",
                    "error_type": type(e).__name__,
                    "http_status": getattr(getattr(e, "response", None), "status_code", None),
                }
            ),
            flush=True,
        )
        raise SystemExit(1) from None
