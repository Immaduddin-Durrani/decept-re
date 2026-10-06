"""Cover Kaggle's versioned driver library, without a GPU or CUDA toolkit."""

import subprocess
from types import SimpleNamespace

import pytest

from decept_re.serving import llamacpp


def driver(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    header = bytearray(20)
    header[:6] = b"\x7fELF\x02\x01"
    header[16:18] = (3).to_bytes(2, "little")
    header[18:20] = (62).to_bytes(2, "little")
    path.write_bytes(header)
    return path


def test_versioned_real_driver_works_without_unversioned_link(monkeypatch, tmp_path):
    library = driver(tmp_path / "nvidia/libcuda.so.1")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=""))
    assert llamacpp.cuda_driver_library({"driver_library_candidates": [str(library)]}) == library


def test_driver_can_be_found_in_loader_cache(monkeypatch, tmp_path):
    library = driver(tmp_path / "libcuda.so.1")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: SimpleNamespace(stdout=f" libcuda.so.1 (libc6,x86-64) => {library}\n"),
    )
    assert llamacpp.cuda_driver_library({"driver_library_candidates": []}) == library


def test_stub_or_non_elf_library_never_used(monkeypatch, tmp_path):
    stub = driver(tmp_path / "stubs/libcuda.so.1")
    malformed = tmp_path / "bad.so"
    malformed.write_bytes(b"not a shared library")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=""))
    with pytest.raises(RuntimeError, match="driver library was not found"):
        llamacpp.cuda_driver_library({"driver_library_candidates": [str(stub), str(malformed)]})


def test_build_passes_explicit_driver_to_cmake(monkeypatch, tmp_path):
    library = driver(tmp_path / "libcuda.so.1")
    settings = {
        "driver_library_candidates": [str(library)],
        "repository": "repo",
        "revision": "a" * 40,
        "build_parallelism": 2,
        "build_timeout_seconds": 10,
        "weights_file": "weights.gguf",
        "weights_url": "url",
        "weights_sha256": "b" * 64,
        "download_timeout_seconds": 10,
        "weights_bytes": 100,
    }
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=""))
    commands = []

    class Process:
        def __init__(self, command, **kwargs):
            commands.append(command)
            assert kwargs["env"]["LD_LIBRARY_PATH"] == str(library.parent)

        def wait(self, **kwargs):
            return 0

        def poll(self):
            return 0

    monkeypatch.setattr(subprocess, "Popen", Process)
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "a" * 40)
    monkeypatch.setattr(llamacpp, "download", lambda *a, **k: None)
    llamacpp.build(settings, tmp_path, tmp_path / "build.log")
    configure = next(c for c in commands if c[0] == "cmake" and "-S" in c)
    assert f"-DCUDA_cuda_driver_LIBRARY:FILEPATH={library}" in configure
