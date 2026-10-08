"""Publish only verified public serving artifacts as an immutable private dataset."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import zipfile

from ..env import load_credentials
from ..orchestration.pilot import read_settings
from ..paths import config_path, credentials_file, project_root
from ..serving.recovery import sha256
from ..serving.local_debug import require_passed
from ..orchestration.storage import atomic_json
from .launcher import child_environment, verify_identity


def validate(root, username):
    settings = read_settings()["serving"]
    expected = {
        "backend.zip",
        settings["weights_file"],
        "BACKEND_READY.json",
        "WEIGHTS_READY.json",
        "dataset-metadata.json",
    }
    if {p.name for p in root.iterdir()} != expected or any(not p.is_file() for p in root.iterdir()):
        raise ValueError("Unexpected recovery upload files")
    backend = json.loads((root / "BACKEND_READY.json").read_bytes())
    weights = json.loads((root / "WEIGHTS_READY.json").read_bytes())
    metadata = json.loads((root / "dataset-metadata.json").read_bytes())
    if (
        sha256(root / "backend.zip") != backend["sha256"]
        or backend["compatibility"]["revision"] != settings["revision"]
        or sha256(root / settings["weights_file"]) != settings["weights_sha256"]
        or (root / settings["weights_file"]).stat().st_size != settings["weights_bytes"]
        or weights["sha256"] != settings["weights_sha256"]
        or weights["bytes"] != settings["weights_bytes"]
        or metadata["id"] != f"{username}/decept-re-serving-{backend['sha256'][:12]}"
    ):
        raise ValueError("Recovery upload identity/checksum mismatch")
    return metadata["id"], backend["sha256"]


def prepare(username, backend_dir, weights):
    ready = json.loads((backend_dir / "BACKEND_READY.json").read_bytes())
    if not re.fullmatch(r"[0-9a-f]{64}", ready["sha256"]):
        raise ValueError("Invalid recovery staging identity")
    settings = read_settings()["serving"]
    root = config_path(f"data/kaggle-recovery-staging/{ready['sha256']}")
    root.mkdir(parents=True, exist_ok=True)
    # Same-volume hardlinks preserve one local copy of the large public weights.
    for source, name in [
        (backend_dir / "backend.zip", "backend.zip"),
        (backend_dir / "BACKEND_READY.json", "BACKEND_READY.json"),
        (backend_dir / "WEIGHTS_READY.json", "WEIGHTS_READY.json"),
        (weights, settings["weights_file"]),
    ]:
        target = root / name
        if not target.exists():
            os.link(source, target)
    (root / "dataset-metadata.json").write_text(
        json.dumps(
            {
                "id": f"{username}/decept-re-serving-{ready['sha256'][:12]}",
                "title": f"Decept RE reusable serving {ready['sha256'][:12]}",
                "licenses": [{"name": "apache-2.0"}],
            }
        )
    )
    validate(root, username)
    return root


def verify_remote(api, reference, root):
    """Verify privacy and complete file sizes without downloading large assets."""
    from kaggle.api.kaggle_api_extended import ApiGetDatasetRequest

    request = ApiGetDatasetRequest()
    request.owner_slug, request.dataset_slug = reference.split("/")
    with api.build_kaggle_client() as client:
        dataset = client.datasets.dataset_api_client.get_dataset(request)
    if dataset.is_private is not True:
        raise ValueError("Recovery dataset must remain private")
    result = api.dataset_list_files(reference, page_size=100)
    if result.next_page_token or result.error_message:
        raise ValueError("Incomplete remote recovery inventory")
    observed = {f.name: f.total_bytes for f in result.dataset_files}
    plain = {
        p.name: p.stat().st_size
        for p in root.iterdir()
        if p.name not in {"dataset-metadata.json", "backend.zip"}
    }
    zipped = {**plain, "backend.zip": (root / "backend.zip").stat().st_size}
    with zipfile.ZipFile(root / "backend.zip") as archive:
        expanded = {**plain, **{f"backend/{e.filename}": e.file_size for e in archive.infolist()}}
    if observed not in (zipped, expanded):
        raise ValueError("Remote recovery files or sizes mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-dir")
    parser.add_argument("--weights")
    parser.add_argument("--upload-child")
    args = parser.parse_args()
    if args.upload_child:
        root = Path(args.upload_child)
        reference, digest = validate(root, os.environ["KAGGLE_USERNAME"])
        from kaggle import api
        from requests.exceptions import HTTPError

        try:
            api.dataset_status(reference)
            print("Recovery dataset already exists; verifying it without re-upload.", flush=True)
        except HTTPError as error:
            if error.response is None or error.response.status_code != 404:
                raise
            result = api.dataset_create_new(
                str(root), public=False, quiet=False, convert_to_csv=False, dir_mode="skip"
            )
            if getattr(result, "error", None):
                raise RuntimeError("Private recovery dataset upload rejected")
        deadline = time.monotonic() + 600
        while api.dataset_status(reference).lower() != "ready":
            if time.monotonic() >= deadline:
                raise RuntimeError("Private recovery dataset not ready; no GPU launched")
            time.sleep(5)
        verify_remote(api, reference, root)
        atomic_json(
            root.parent / "RECOVERY_DATASET.json",
            {
                "dataset": reference,
                "backend_sha256": digest,
                "status": "ready",
                "private": True,
            },
        )
        print(json.dumps({"dataset": reference, "backend_sha256": digest, "gpu": False}))
        return 0
    require_passed(read_settings())
    credentials = load_credentials(credentials_file())
    username = verify_identity(credentials, 30)
    root = prepare(username, config_path(args.backend_dir), config_path(args.weights))
    with tempfile.TemporaryDirectory(prefix="decept-recovery-auth-") as home:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "decept_re.kaggle.recovery_dataset",
                "--upload-child",
                str(root),
            ],
            cwd=project_root(),
            env=child_environment(credentials, home),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        try:
            for line in process.stdout:
                # Stream progress to the user's terminal, never expose auth or signed URLs.
                line = line.replace(credentials.token, "[REDACTED]")
                line = re.sub(r"https?://\S+\?\S+", "[SIGNED URL REDACTED]", line)
                print(line, end="", flush=True)
            return process.wait()
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        status = getattr(getattr(error, "response", None), "status_code", None)
        detail = (
            str(error)
            if isinstance(error, (RuntimeError, ValueError))
            else f"HTTP {status}"
            if status
            else ""
        )
        print(
            f"Recovery publication refused ({type(error).__name__}): {detail[:160]}",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
