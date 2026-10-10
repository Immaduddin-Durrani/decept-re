"""User-monitored upload; one readiness check, then guarded notebook deployment."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
STAGING = ROOT / "data/nim-rich-kaggle-publication"


def child():
    from kaggle import api
    from requests.exceptions import HTTPError

    assets = STAGING / "assets"
    metadata = json.loads((assets / "dataset-metadata.json").read_bytes())
    ref = metadata["id"]
    try:
        status = api.dataset_status(ref)
    except HTTPError as error:
        if error.response is None or error.response.status_code != 404:
            raise
        print("Uploading immutable private offline assets (about1.2GB).", flush=True)
        result = api.dataset_create_new(
            str(assets), public=False, quiet=False, convert_to_csv=False, dir_mode="skip"
        )
        if getattr(result, "error", None):
            raise RuntimeError("Private asset publication rejected")
        status = api.dataset_status(ref)
    if status.lower() != "ready":
        print(
            json.dumps(
                {
                    "status": "dataset_processing",
                    "dataset": ref,
                    "next": "Rerun this publisher after upload processing; no duplicate upload and no monitoring.",
                }
            ),
            flush=True,
        )
        return
    from kaggle.api.kaggle_api_extended import ApiGetDatasetRequest

    request = ApiGetDatasetRequest()
    request.owner_slug, request.dataset_slug = ref.split("/")
    with api.build_kaggle_client() as client:
        dataset = client.datasets.dataset_api_client.get_dataset(request)
    if dataset.is_private is not True:
        raise ValueError("Asset dataset must remain private")
    files = api.dataset_list_files(ref, page_size=100)
    expected = {
        p.name: p.stat().st_size for p in assets.iterdir() if p.name != "dataset-metadata.json"
    }
    actual = {f.name: f.total_bytes for f in files.dataset_files}
    if files.next_page_token or files.error_message or actual != expected:
        raise ValueError("Remote asset inventory mismatch; notebook not deployed")
    result = api.kernels_push(str(STAGING / "notebook"), timeout=180)
    if getattr(result, "error", None):
        raise RuntimeError("Guarded notebook deployment rejected")
    url = "https://www.kaggle.com/code/" + result.ref.removeprefix("/code/").strip("/")
    (STAGING / "DEPLOYMENT.json").write_text(
        json.dumps(
            {
                "status": "deployed",
                "url": url,
                "inference_enabled": False,
                "gpu": False,
                "dataset": ref,
            },
            indent=2,
        )
    )
    print(
        json.dumps({"status": "deployed", "url": url, "inference_enabled": False, "gpu": False}),
        flush=True,
    )


def main():
    if sys.argv[1:] == ["--child"]:
        return child()
    from decept_re.env import load_credentials
    from decept_re.kaggle.launcher import child_environment, verify_identity

    credentials = load_credentials(ROOT / ".env")
    username = verify_identity(credentials, 30)
    ref = username + "/decept-re-rich-validation-assets-v1"
    (STAGING / "assets/dataset-metadata.json").write_text(
        json.dumps(
            {
                "id": ref,
                "title": "Decept RE immutable offline richer validation assets v1",
                "licenses": [{"name": "other"}],
            },
            indent=2,
        )
    )
    # Explicit allowlist prevents stale staging files from being uploaded.
    manifest = json.loads((STAGING / "assets/ASSET_CHECKSUMS.json").read_bytes())
    if {p.name for p in (STAGING / "assets").iterdir()} != set(manifest) | {
        "ASSET_CHECKSUMS.json",
        "dataset-metadata.json",
    }:
        raise ValueError("Unexpected asset staging file")
    from decept_re.kaggle.local_linux import digest

    for name, record in manifest.items():
        path = STAGING / "assets" / name
        if path.stat().st_size != record["bytes"] or digest(path) != record["sha256"]:
            raise ValueError("Staged asset checksum mismatch")
    notebook = ROOT / "notebooks/decept_re_nim_rich_validation.ipynb"
    content = json.loads(notebook.read_bytes())
    import ast

    code = "".join(content["cells"][1]["source"])
    approvals = [
        n
        for n in ast.parse(code).body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id == "APPROVE_RUN"
    ]
    if (
        len(approvals) != 1
        or not isinstance(approvals[0].value, ast.Constant)
        or approvals[0].value.value is not False
    ):
        raise ValueError("Deployment requires inference disabled")
    target = STAGING / "notebook"
    target.mkdir(exist_ok=True)
    shutil.copyfile(notebook, target / notebook.name)
    metadata = {
        "id": username + "/decept-re-nim-rich-kaggle-validation",
        "title": "Decept RE NIM richer offline Kaggle validation",
        "code_file": notebook.name,
        "language": "python",
        "kernel_type": "notebook",
        "is_private": True,
        "enable_gpu": False,
        "enable_tpu": False,
        "enable_internet": True,
        "dataset_sources": [ref],
        "kernel_sources": [],
        "competition_sources": [],
    }
    (target / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2))
    with tempfile.TemporaryDirectory(prefix="nim-rich-auth-") as home:
        process = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--child"],
            env=child_environment(credentials, home),
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        for line in process.stdout:
            line = re.sub(
                r"https?://\S+\?\S+",
                "[SIGNED URL REDACTED]",
                line.replace(credentials.token, "[REDACTED]"),
            )
            print(line, end="", flush=True)
        code = process.wait()
        if code:
            raise RuntimeError("Publication stopped; see safe output above")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(
            json.dumps({"status": "publication_failed", "error_type": type(error).__name__}),
            flush=True,
        )
        raise SystemExit(1) from None
