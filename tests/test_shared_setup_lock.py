"""Meaningful tamper/credential guards for the offline setup verifier."""

import json
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_shared_setup as lock


def create(tmp_path, name="runtime.py"):
    source = tmp_path / name
    source.write_text("pinned bytes", encoding="utf-8")
    record = dict(
        version="shared-setup-lock-v1",
        environment_id="env",
        study_frozen=False,
        launch_authorized=False,
        files_sha256={str(source): lock.digest(source)},
        models=[dict(serving_passed=True), dict(serving_passed=True), dict(serving_passed=False)],
        final_roster_complete=False,
    )
    record["setup_id"] = lock.identity(record)
    path = tmp_path / "SETUP.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    path.with_suffix(".sha256").write_text(lock.digest(path), encoding="ascii")
    return path, source


def test_reference_lock_does_not_claim_final_roster_or_launch(tmp_path):
    manifest, _ = create(tmp_path)
    result = lock.verify(manifest)
    assert result["files_verified"] == 1 and result["validated_profiles"] == 2
    assert not result["final_roster_complete"] and not result["launch_authorized"]


def test_source_drift_fails_closed(tmp_path):
    manifest, source = create(tmp_path)
    source.write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="Pinned file changed"):
        lock.verify(manifest)


def test_manifest_drift_fails_closed(tmp_path):
    manifest, _ = create(tmp_path)
    manifest.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="manifest changed"):
        lock.verify(manifest)


def test_credentials_cannot_be_pinned(tmp_path):
    manifest, _ = create(tmp_path, ".env")
    with pytest.raises(ValueError, match="Credentials"):
        lock.verify(manifest)
