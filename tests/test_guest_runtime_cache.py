import hashlib
import json
import stat
from pathlib import Path
from types import SimpleNamespace
import pytest
from decept_re.harness import runtime
from decept_re.harness.sandbox import SandboxUnavailable


def fixture(tmp_path):
    root = tmp_path / "runtime"
    root.mkdir()
    (root / "tool").write_bytes(b"public")
    (root / "SANDBOX_RUNTIME.json").write_text(
        json.dumps({"schema_version": 1, "files": {"tool": hashlib.sha256(b"public").hexdigest()}})
    )
    return root


def test_unsealed_runtime_rechecks_modified_bytes(tmp_path):
    root = fixture(tmp_path)
    runtime.verify_runtime(root)
    (root / "tool").write_bytes(b"changed")
    with pytest.raises(SandboxUnavailable):
        runtime.verify_runtime(root)


def test_cache_seal_rejects_agent_owned_or_writable_tree(tmp_path, monkeypatch):
    root = fixture(tmp_path)
    monkeypatch.setattr(runtime.os, "getuid", lambda: 65534, raising=False)
    monkeypatch.setattr(
        Path, "lstat", lambda p: SimpleNamespace(st_uid=65534, st_mode=stat.S_IFREG | 0o644)
    )
    with pytest.raises(SandboxUnavailable, match="not immutable"):
        runtime.verify_runtime(root, seal_immutable_guest=True)


def test_sealed_cache_reuses_hashes_but_invalidates_changed_manifest(tmp_path, monkeypatch):
    root = fixture(tmp_path)
    monkeypatch.setattr(runtime.os, "getuid", lambda: 65534, raising=False)
    monkeypatch.setattr(
        Path, "lstat", lambda p: SimpleNamespace(st_uid=0, st_mode=stat.S_IFREG | 0o555)
    )
    runtime.verify_runtime(root, seal_immutable_guest=True)
    original = runtime.hashlib.sha256
    monkeypatch.setattr(
        runtime.hashlib,
        "sha256",
        lambda data: pytest.fail("immutable contents unnecessarily rehashed"),
    )
    runtime.verify_runtime(root)
    monkeypatch.setattr(runtime.hashlib, "sha256", original)
    marker = root / "SANDBOX_RUNTIME.json"
    data = json.loads(marker.read_text())
    data["files"]["tool"] = "0" * 64
    marker.write_text(json.dumps(data) + " ")
    with pytest.raises(SandboxUnavailable):
        runtime.verify_runtime(root)
    runtime._IMMUTABLE_GUEST_RUNTIME.pop(str(root.resolve()), None)
