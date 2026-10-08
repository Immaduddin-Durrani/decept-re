"""The recovery publisher must reject mixed files and corrupted public artifacts."""

import hashlib
import json

import pytest

from decept_re.kaggle import recovery_dataset


@pytest.fixture
def staged(tmp_path, monkeypatch):
    backend = b"pinned backend"
    weights = b"pinned weights"
    digest = hashlib.sha256(backend).hexdigest()
    weight_digest = hashlib.sha256(weights).hexdigest()
    settings = {
        "weights_file": "model.gguf",
        "weights_sha256": weight_digest,
        "weights_bytes": len(weights),
        "revision": "pinned-revision",
    }
    monkeypatch.setattr(recovery_dataset, "read_settings", lambda: {"serving": settings})
    (tmp_path / "backend.zip").write_bytes(backend)
    (tmp_path / "model.gguf").write_bytes(weights)
    (tmp_path / "BACKEND_READY.json").write_text(
        json.dumps(
            {
                "sha256": digest,
                "compatibility": {"revision": "pinned-revision"},
            }
        )
    )
    (tmp_path / "WEIGHTS_READY.json").write_text(
        json.dumps({"sha256": weight_digest, "bytes": len(weights)})
    )
    (tmp_path / "dataset-metadata.json").write_text(
        json.dumps({"id": f"owner/decept-re-serving-{digest[:12]}"})
    )
    return tmp_path, digest


def test_only_verified_artifacts_for_project_owner(staged):
    root, digest = staged
    assert recovery_dataset.validate(root, "owner") == (
        f"owner/decept-re-serving-{digest[:12]}",
        digest,
    )
    with pytest.raises(ValueError, match="identity/checksum"):
        recovery_dataset.validate(root, "another-owner")


def test_unexpected_sensitive_file_blocks_upload(staged):
    root, _ = staged
    (root / ".env").write_text("fixture only")
    with pytest.raises(ValueError, match="Unexpected"):
        recovery_dataset.validate(root, "owner")


@pytest.mark.parametrize("name", ["backend.zip", "model.gguf"])
def test_corrupted_artifact_blocks_upload(staged, name):
    root, _ = staged
    (root / name).write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="identity/checksum"):
        recovery_dataset.validate(root, "owner")
