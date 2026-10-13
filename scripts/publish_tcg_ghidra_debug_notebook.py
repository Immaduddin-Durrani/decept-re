"""Publish a disabled CPU-only diagnostic; reuse existing private assets."""

import ast
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
STAGING = ROOT / "data/tcg-ghidra-debug-publication"
NOTEBOOK = ROOT / "notebooks/decept_re_tcg_ghidra_debug.ipynb"


def child():
    from kaggle import api
    from kaggle.api.kaggle_api_extended import ApiGetDatasetRequest

    meta = json.loads((STAGING / "kernel-metadata.json").read_bytes())
    reference = meta["dataset_sources"][0]
    request = ApiGetDatasetRequest()
    request.owner_slug, request.dataset_slug = reference.split("/")
    with api.build_kaggle_client() as client:
        dataset = client.datasets.dataset_api_client.get_dataset(request)
    if dataset.is_private is not True:
        raise ValueError("Assets must remain private")
    expected = {
        p.name: p.stat().st_size
        for p in (ROOT / "data/nim-rich-kaggle-publication/assets").iterdir()
        if p.name != "dataset-metadata.json"
    }
    inventory = api.dataset_list_files(reference, page_size=100)
    if (
        inventory.next_page_token
        or inventory.error_message
        or {f.name: f.total_bytes for f in inventory.dataset_files} != expected
    ):
        raise ValueError("Existing asset inventory mismatch; no upload attempted")
    print(
        json.dumps({"action": "PUBLISHING_CPU_DEBUG_NOTEBOOK", "asset_upload": False}), flush=True
    )
    result = api.kernels_push(str(STAGING), timeout=180)
    if getattr(result, "error", None):
        raise RuntimeError("Publication rejected")
    receipt = {
        "status": "deployed",
        "url": "https://www.kaggle.com/code/" + result.ref.removeprefix("/code/").strip("/"),
        "private": True,
        "gpu": False,
        "execution_guard": False,
        "model_calls": False,
        "asset_upload": False,
        "maximum_runtime_seconds": 7200,
    }
    (STAGING / "DEPLOYMENT.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt), flush=True)


def main():
    if sys.argv[1:] == ["--child"]:
        return child()
    from decept_re.env import load_credentials
    from decept_re.kaggle.launcher import child_environment, verify_identity
    from publish_nim_rich_assets import safe_progress_line, cleanup_child

    data = json.loads(NOTEBOOK.read_bytes())
    guards = [
        n.value.value
        for c in data["cells"]
        if c["cell_type"] == "code"
        for n in ast.parse("".join(c["source"])).body
        if isinstance(n, ast.Assign)
        and isinstance(n.value, ast.Constant)
        and any(isinstance(t, ast.Name) and t.id == "APPROVE_RUN" for t in n.targets)
    ]
    if guards != [False] or NOTEBOOK.stat().st_size > 1_000_000:
        raise ValueError("Disabled bounded notebook required")
    credentials = load_credentials(ROOT / ".env")
    username = verify_identity(credentials, 30)
    if username != "zalzalakhan":
        raise ValueError("Project account mismatch")
    STAGING.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(NOTEBOOK, STAGING / NOTEBOOK.name)
    meta = {
        "id": username + "/decept-re-tcg-ghidra-focused-diagnostics",
        "title": "Decept RE TCG Ghidra focused diagnostics",
        "code_file": NOTEBOOK.name,
        "language": "python",
        "kernel_type": "notebook",
        "is_private": True,
        "enable_gpu": False,
        "enable_tpu": False,
        "enable_internet": True,
        "dataset_sources": [username + "/decept-re-rich-validation-assets-v1"],
        "kernel_sources": [],
        "competition_sources": [],
    }
    (STAGING / "kernel-metadata.json").write_text(json.dumps(meta, indent=2))
    with tempfile.TemporaryDirectory(prefix="tcg-debug-publish-auth-") as home:
        p = subprocess.Popen(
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
            for line in p.stdout:
                print(safe_progress_line(line, credentials.token), end="", flush=True)
            if p.wait():
                raise RuntimeError("Publication failed")
        finally:
            cleanup_child(p)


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
