"""Recovery identity, archive safety and downstream failure durability."""

import hashlib
import json
import zipfile
from types import SimpleNamespace

import pytest

from decept_re.serving import recovery, llamacpp
from decept_re.orchestration.pilot import read_settings, package


@pytest.fixture
def identity(monkeypatch):
    monkeypatch.setattr(
        recovery,
        "compatibility",
        lambda settings: {"cuda": "test", "revision": settings["revision"]},
    )


def bundle(tmp_path, identity):
    binary = tmp_path / "built/llama-server"
    binary.parent.mkdir()
    binary.write_bytes(b"\x7fELFserver")
    (binary.parent / "libggml-cuda.so").write_bytes(b"\x7fELFcuda")
    settings = read_settings()["serving"]
    archive = recovery.save_backend(binary, tmp_path / "recovery", settings)
    return archive, settings


def test_complete_backend_survives_later_failure_and_restores(tmp_path, identity):
    archive, settings = bundle(tmp_path, identity)
    binary = recovery.restore_backend(
        archive, recovery.sha256(archive), tmp_path / "fresh", settings
    )
    assert binary.read_bytes() == b"\x7fELFserver"
    assert (binary.parent / "libggml-cuda.so").read_bytes() == b"\x7fELFcuda"
    ready = json.loads((archive.parent / "BACKEND_READY.json").read_text())
    assert ready["sha256"] == recovery.sha256(archive)


def test_wrong_hash_and_changed_abi_rejected(tmp_path, identity):
    archive, settings = bundle(tmp_path, identity)
    with pytest.raises(ValueError, match="checksum"):
        recovery.restore_backend(archive, "0" * 64, tmp_path / "fresh", settings)
    with pytest.raises(ValueError, match="identity"):
        recovery.restore_backend(
            archive,
            recovery.sha256(archive),
            tmp_path / "fresh",
            {**settings, "revision": "different"},
        )
    assert not (tmp_path / "fresh").exists()


@pytest.mark.parametrize("name", ["../escape", "/escape", "sub/file", "C:escape", "sub\\file"])
def test_archive_escape_rejected_before_writes(tmp_path, identity, name):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr(name, b"payload")
    with pytest.raises(ValueError, match="Unsafe"):
        recovery.restore_backend(archive, recovery.sha256(archive), tmp_path / "fresh", {})
    assert not (tmp_path / "fresh").exists()


def test_member_corruption_rejected_before_executable_created(tmp_path, identity):
    archive, settings = bundle(tmp_path, identity)
    with zipfile.ZipFile(archive) as source:
        manifest = source.read("manifest.json")
        cuda = source.read("libggml-cuda.so")
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("manifest.json", manifest)
        output.writestr("libggml-cuda.so", cuda)
        output.writestr("llama-server", b"\x7fELFtampered")
    with pytest.raises(ValueError, match="member checksum"):
        recovery.restore_backend(archive, recovery.sha256(archive), tmp_path / "fresh", settings)
    assert not (tmp_path / "fresh").exists()


def test_reports_archive_does_not_duplicate_recovery_weights(tmp_path):
    (tmp_path / "recovery").mkdir()
    (tmp_path / "recovery/weights.gguf").write_bytes(b"large public weights")
    (tmp_path / "COMBINED_STATUS.json").write_text("{}")
    package(tmp_path)
    with zipfile.ZipFile(tmp_path / "pilot-results.zip") as archive:
        assert archive.namelist() == ["COMBINED_STATUS.json"]


def test_staging_accepts_only_explicit_recovery_source(tmp_path):
    from decept_re.kaggle.pilot_launch import validate_staging

    source = b"immutable runner"
    root = tmp_path / hashlib.sha256(source).hexdigest()
    root.mkdir()
    (root / "runner.py").write_bytes(source)
    metadata = {
        "id": f"owner/decept-re-pilot-{root.name[:12]}",
        "is_private": True,
        "enable_gpu": True,
        "enable_tpu": False,
        "machine_shape": "NvidiaTeslaT4",
        "code_file": "runner.py",
        "dataset_sources": [],
        "kernel_sources": ["owner/approved-cache"],
    }
    (root / "kernel-metadata.json").write_text(json.dumps(metadata))
    assert validate_staging(root, "owner", "owner/approved-cache") == root.name
    with pytest.raises(ValueError, match="staging gate"):
        validate_staging(root, "owner")
    with pytest.raises(ValueError, match="staging gate"):
        validate_staging(root, "owner", "owner/different-cache")


def test_restore_skips_compile_and_download_but_checks_weights(tmp_path, identity, monkeypatch):
    archive, settings = bundle(tmp_path, identity)
    weights = b"pinned-weights"
    settings = {
        **settings,
        "weights_bytes": len(weights),
        "weights_sha256": hashlib.sha256(weights).hexdigest(),
    }
    (archive.parent / settings["weights_file"]).write_bytes(weights)
    monkeypatch.setattr(llamacpp, "cuda_driver_library", lambda settings: tmp_path / "driver")
    monkeypatch.setattr(llamacpp, "find_input", lambda digest, **kwargs: archive)
    monkeypatch.setattr(
        llamacpp.subprocess, "Popen", lambda *a, **k: pytest.fail("No compilation on restore")
    )
    monkeypatch.setattr(llamacpp, "download", lambda *a, **k: pytest.fail("No download on restore"))
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    binary, restored = llamacpp.build(
        settings,
        fresh,
        fresh / "build.log",
        recovery_dir=fresh / "recovery",
        reuse_sha256=recovery.sha256(archive),
    )
    assert binary.is_file() and restored.read_bytes() == weights
    assert (fresh / "recovery/backend.zip").is_file()
    assert (fresh / "recovery/WEIGHTS_READY.json").is_file()
    (archive.parent / settings["weights_file"]).write_bytes(b"corrupt")
    second = tmp_path / "second"
    second.mkdir()
    with pytest.raises(llamacpp.ServingBuildError, match="weight checksum"):
        llamacpp.build(
            settings, second, second / "build.log", reuse_sha256=recovery.sha256(archive)
        )


def test_kaggle_extracted_backend_requires_pinned_manifest_and_member_hashes(tmp_path, identity):
    archive, settings = bundle(tmp_path, identity)
    extracted = tmp_path / "mounted/backend"
    extracted.mkdir(parents=True)
    with zipfile.ZipFile(archive) as source:
        for name in source.namelist():
            (extracted / name).write_bytes(source.read(name))
    settings = {
        **settings,
        "recovery_manifest_sha256": recovery.sha256(extracted / "manifest.json"),
    }
    found = recovery.find_input(
        recovery.sha256(archive),
        extracted.parent,
        manifest_sha256=settings["recovery_manifest_sha256"],
    )
    assert found == extracted.resolve()
    binary = recovery.restore_backend(found, recovery.sha256(archive), tmp_path / "fresh", settings)
    assert binary.read_bytes() == b"\x7fELFserver"
    (extracted / "libggml-cuda.so").write_bytes(b"\x7fELFtampered")
    with pytest.raises(ValueError, match="member checksum"):
        recovery.restore_backend(found, recovery.sha256(archive), tmp_path / "corrupt", settings)
    assert not (tmp_path / "corrupt").exists()
    with pytest.raises(ValueError, match="manifest checksum"):
        recovery.restore_backend(
            found,
            recovery.sha256(archive),
            tmp_path / "wrong",
            {**settings, "recovery_manifest_sha256": "0" * 64},
        )


@pytest.mark.parametrize("missing", [False, True])
def test_linker_preflight_searches_restored_libraries_and_reports_failure(
    tmp_path, monkeypatch, missing
):
    binary = tmp_path / "restored/bin/llama-server"
    driver = tmp_path / "driver/libcuda.so.1"
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(
            returncode=0,
            stderr="",
            stdout="libllama-server-impl.so => not found"
            if missing
            else "libllama-server-impl.so => restored/bin/libllama-server-impl.so",
        )

    monkeypatch.setattr(llamacpp.subprocess, "run", run)
    if missing:
        with pytest.raises(RuntimeError, match="shared-library resolution failed"):
            llamacpp.linker_preflight(binary, driver, tmp_path)
    else:
        assert llamacpp.linker_preflight(binary, driver, tmp_path)["status"] == "passed"
    assert str(binary.parent) in calls[0][1]["env"]["LD_LIBRARY_PATH"]
    assert str(driver.parent) in calls[0][1]["env"]["LD_LIBRARY_PATH"]
    report = json.loads((tmp_path / "LINKER_PREFLIGHT.json").read_bytes())
    assert report["status"] == ("failed" if missing else "passed")
