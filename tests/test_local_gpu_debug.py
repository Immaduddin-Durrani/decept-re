"""Real download recovery and stale format evidence must never pass silently."""

import hashlib
import io
import json

import pytest

from decept_re.serving import local_debug, recovery


class Response(io.BytesIO):
    status = 206
    headers = {"Content-Range": "bytes 3-5/6"}


def test_download_resumes_and_verifies_before_promoting(tmp_path, monkeypatch):
    target = tmp_path / "model.gguf"
    target.with_suffix(".gguf.partial").write_bytes(b"abc")
    requests = []

    def open_request(request, timeout):
        requests.append(request.get_header("Range"))
        return Response(b"def")

    monkeypatch.setattr(local_debug.urllib.request, "urlopen", open_request)
    local_debug.fetch(
        "https://public.invalid/model", target, hashlib.sha256(b"abcdef").hexdigest(), 6, 30
    )
    assert requests == ["bytes=3-"]
    assert target.read_bytes() == b"abcdef"
    assert not target.with_suffix(".gguf.partial").exists()


def test_corrupt_completed_download_not_promoted(tmp_path):
    target = tmp_path / "model.gguf"
    target.with_suffix(".gguf.partial").write_bytes(b"abcdef")
    with pytest.raises(ValueError, match="checksum"):
        local_debug.fetch("https://public.invalid/model", target, "0" * 64, 6, 30)
    assert not target.exists()


def test_recovery_input_requires_exactly_one_approved_hash(tmp_path):
    nested = tmp_path / "datasets/owner/cache/versions/1"
    nested.mkdir(parents=True)
    (nested / "backend.zip").write_bytes(b"saved backend")
    digest = recovery.sha256(nested / "backend.zip")
    assert recovery.find_input(digest, tmp_path) == (nested / "backend.zip").resolve()
    with pytest.raises(ValueError, match="exactly one"):
        recovery.find_input("0" * 64, tmp_path)
    duplicate = tmp_path / "duplicate"
    duplicate.mkdir()
    (duplicate / "backend.zip").write_bytes(b"saved backend")
    with pytest.raises(ValueError, match="exactly one"):
        recovery.find_input(digest, tmp_path)


def test_failed_or_changed_format_evidence_blocks_gpu_launch(tmp_path, monkeypatch):
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps({"root": str(tmp_path)}))
    monkeypatch.setattr(
        local_debug,
        "config_path",
        lambda path: profile if path == "configs/local_gpu_debug.json" else tmp_path,
    )
    monkeypatch.setattr(local_debug, "format_identity", lambda settings: {"schema": "current"})
    report = tmp_path / "LOCAL_GPU_STATUS.json"
    with pytest.raises(ValueError, match="Run local"):
        local_debug.require_passed({})
    for status, identity in [("failed", {"schema": "current"}), ("passed", {"schema": "old"})]:
        report.write_text(json.dumps({"status": status, "format_identity": identity}))
        with pytest.raises(ValueError, match="failed or are stale"):
            local_debug.require_passed({})
    report.write_text(json.dumps({"status": "passed", "format_identity": {"schema": "current"}}))
    local_debug.require_passed({})
