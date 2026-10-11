"""User-monitored upload; one readiness check, then guarded notebook deployment."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
STAGING = ROOT / "data/nim-rich-kaggle-publication"


def safe_progress_line(line, secret):
    line = re.sub(r"https?://\S+\?\S+", "[SIGNED URL REDACTED]", line.replace(secret, "[REDACTED]"))
    for bar in "█▏▎▍▌▋▊▉":
        line = line.replace(bar, "#")
    # The isolated child emits UTF-8, while Windows PowerShell pipes may use
    # cp1252. ASCII output preserves progress without an encoding exception.
    return line.encode("ascii", errors="backslashreplace").decode("ascii")


def cleanup_child(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        # A venv launcher may spawn the actual interpreter: stop this Popen
        # tree only, never other Python uploads or unrelated user processes.
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
    else:
        process.terminate()
        process.wait(timeout=10)


def validate_metadata(metadata):
    reference = metadata.get("id", "")
    parts = reference.split("/")
    title = metadata.get("title", "")
    if len(parts) != 2 or not parts[0] or not 6 <= len(parts[1]) <= 50:
        raise ValueError("Dataset slug must contain 6-50 characters")
    if not 6 <= len(title) <= 50:
        raise ValueError("Dataset title must contain 6-50 characters")
    licenses = metadata.get("licenses", [])
    if len(licenses) != 1 or not licenses[0].get("name"):
        raise ValueError("Exactly one named dataset license is required")


def owned_dataset_exists(api, reference):
    """Use the authenticated private inventory, not missing-dataset HTTP codes."""
    for page in range(1, 51):
        datasets = api.dataset_list(mine=True, page=page)
        if not isinstance(datasets, list):
            raise RuntimeError("Owned dataset inventory unavailable; no upload attempted")
        if any(dataset.ref == reference for dataset in datasets):
            return True
        if not datasets:
            return False
    raise RuntimeError("Owned inventory pagination limit; no upload attempted")


def ensure_dataset(api, assets, reference):
    metadata_path = assets / "dataset-metadata.json"
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_bytes())
        validate_metadata(metadata)
        if metadata["id"] != reference:
            raise ValueError("Dataset metadata account/reference mismatch")
    receipt = STAGING / "DATASET_CREATION.json"
    prior = json.loads(receipt.read_bytes()) if receipt.exists() else None
    if prior and prior["dataset"] != reference:
        raise ValueError("Dataset creation receipt does not match account")
    exists = owned_dataset_exists(api, reference)
    if not exists and not prior:
        print("Uploading immutable private offline assets (about1.2GB).", flush=True)
        # A failed creation may still have reached Kaggle. Preserve the attempt
        # to prevent blind duplicate uploads after network interruptions.
        receipt.write_text(json.dumps({"dataset": reference, "status": "creation_requested"}))
        result = api.dataset_create_new(
            str(assets), public=False, quiet=False, convert_to_csv=False, dir_mode="skip"
        )
        if getattr(result, "error", None):
            raise RuntimeError("Private asset publication rejected")
        receipt.write_text(json.dumps({"dataset": reference, "status": "creation_accepted"}))
    try:
        return api.dataset_status(reference)
    except Exception as error:
        response = getattr(error, "response", None)
        if not exists and receipt.exists() and getattr(response, "status_code", None) in (403, 404):
            print(
                json.dumps(
                    {
                        "action": "dataset_readiness_pending",
                        "http_status": response.status_code,
                        "dataset": reference,
                        "next": "Creation receipt preserved; no duplicate upload. Report this status for review.",
                    }
                ),
                flush=True,
            )
            return "processing"
        raise


def child():
    from kaggle import api

    assets = STAGING / "assets"
    metadata = json.loads((assets / "dataset-metadata.json").read_bytes())
    ref = metadata["id"]
    print(json.dumps({"action": "checking_owned_private_datasets", "dataset": ref}), flush=True)
    status = ensure_dataset(api, assets, ref)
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
                "title": "Decept RE offline richer validation assets v1",
                "licenses": [{"name": "other"}],
            },
            indent=2,
        )
    )
    validate_metadata(json.loads((STAGING / "assets/dataset-metadata.json").read_bytes()))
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
        "id": username + "/decept-re-nim-richer-offline-kaggle-validation",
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
        try:
            for line in process.stdout:
                print(safe_progress_line(line, credentials.token), end="", flush=True)
            code = process.wait()
        finally:
            cleanup_child(process)
        if code:
            raise RuntimeError("Publication stopped; see safe output above")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(
            json.dumps(
                {
                    "status": "publication_failed",
                    "error_type": type(error).__name__,
                    "detail": str(error)[:160] if type(error) is ValueError else None,
                    "http_status": getattr(getattr(error, "response", None), "status_code", None),
                }
            ),
            flush=True,
        )
        raise SystemExit(1) from None
