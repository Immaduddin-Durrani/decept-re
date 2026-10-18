"""Verify a pre-freeze shared-setup lock without VMs, API calls or modifications."""

import argparse
import hashlib
import json
from pathlib import Path


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def identity(record):
    body = {k: v for k, v in record.items() if k != "setup_id"}
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def verify(path):
    path = Path(path).resolve()
    if digest(path) != path.with_suffix(".sha256").read_text(encoding="ascii").strip():
        raise ValueError("Setup manifest changed")
    record = json.loads(path.read_bytes())
    if record.get("version") != "shared-setup-lock-v1" or record.get("setup_id") != identity(
        record
    ):
        raise ValueError("Setup identity mismatch")
    if record.get("study_frozen") is not False or record.get("launch_authorized") is not False:
        raise ValueError("This reference lock does not authorize a frozen study or launch")
    for name, expected in record["files_sha256"].items():
        item = Path(name)
        if item.name.startswith(".env") or item.suffix == ".key" or item.name == "kaggle.json":
            raise ValueError("Credentials must not enter the setup lock")
        if item.is_symlink() or not item.is_file() or digest(item) != expected:
            raise ValueError("Pinned file changed or unavailable: " + str(item))
    return dict(
        status="verified_reference_setup_only",
        setup_id=record["setup_id"],
        environment_id=record["environment_id"],
        files_verified=len(record["files_sha256"]),
        validated_profiles=sum(m.get("serving_passed") is True for m in record["models"]),
        selected_models=len(record["models"]),
        final_roster_complete=record["final_roster_complete"],
        study_frozen=False,
        launch_authorized=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.manifest), indent=2))


if __name__ == "__main__":
    main()
