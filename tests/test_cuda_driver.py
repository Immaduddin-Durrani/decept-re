"""Cover Kaggle's versioned driver library, without a GPU or CUDA toolkit."""

import subprocess
import json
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
        "cuda_architectures": "75-real",
        "flash_attention_kv_types": "f16-f16",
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
    assert "-DCMAKE_CUDA_ARCHITECTURES=75-real" in configure
    assert "-DGGML_CUDA_FA_QUANTS=f16-f16" in configure


def test_build_jobs_respect_affinity_and_cpu_quota(monkeypatch):
    monkeypatch.setattr(llamacpp.os, "cpu_count", lambda: 8)
    monkeypatch.setattr(llamacpp.os, "sched_getaffinity", lambda pid: set(range(6)), raising=False)
    monkeypatch.setattr(llamacpp.Path, "read_text", lambda self: "200000 100000")
    assert llamacpp.build_parallelism(4) == 2
    monkeypatch.setattr(llamacpp.Path, "read_text", lambda self: "max 100000")
    assert llamacpp.build_parallelism(4) == 4
    with pytest.raises(ValueError):
        llamacpp.build_parallelism(True)


def test_compile_timeout_records_stage_and_kills_process_group(monkeypatch, tmp_path):
    import json
    from decept_re.orchestration.pilot import read_settings

    library = driver(tmp_path / "libcuda.so.1")
    settings = {**read_settings()["serving"], "driver_library_candidates": [str(library)]}
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=""))
    killed = []
    monkeypatch.setattr(llamacpp.signal, "SIGKILL", 9, raising=False)
    monkeypatch.setattr(
        llamacpp.os, "killpg", lambda pid, sig: killed.append((pid, sig)), raising=False
    )

    class Process:
        pid = 123

        def __init__(self, command, **kwargs):
            self.command = command
            self.running = "--build" in command
            self.waits = 0

        def wait(self, **kwargs):
            self.waits += 1
            if self.running and self.waits == 1:
                raise subprocess.TimeoutExpired(self.command, kwargs["timeout"])
            self.running = False
            return 0

        def poll(self):
            return None if self.running else 0

    monkeypatch.setattr(subprocess, "Popen", Process)
    monkeypatch.setattr(
        llamacpp, "download", lambda *a, **k: pytest.fail("No weights after failure")
    )
    with pytest.raises(llamacpp.ServingBuildError, match="timed out during compile"):
        llamacpp.build(settings, tmp_path, tmp_path / "build.log")
    report = json.loads((tmp_path / "SERVING_BUILD_STATUS.json").read_text())
    assert report["stage"] == "compile" and report["status"] == "failed"
    assert report["error_type"] == "TimeoutExpired"
    assert "configure" in report["completed_stages"]
    assert killed == [(123, llamacpp.signal.SIGKILL)]


def test_serving_build_refuses_exhausted_overall_deadline(monkeypatch, tmp_path):
    import json
    from decept_re.orchestration.pilot import read_settings

    library = driver(tmp_path / "libcuda.so.1")
    settings = {**read_settings()["serving"], "driver_library_candidates": [str(library)]}
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=""))
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("No build after deadline"))
    with pytest.raises(llamacpp.ServingBuildError, match="timed out during source_init"):
        llamacpp.build(settings, tmp_path, tmp_path / "build.log", deadline=0)
    assert json.loads((tmp_path / "SERVING_BUILD_STATUS.json").read_text())["status"] == "failed"


@pytest.mark.parametrize(
    "offload_text,verified",
    [
        ("offloaded 29/29 layers to GPU", True),
        ("offloaded 12/29 layers to GPU", False),
        ("model loaded", False),
        ("offloaded 0/0 layers to GPU", False),
    ],
)
def test_both_servers_use_matching_fp16_cache_and_scrubbed_environment(
    monkeypatch, tmp_path, offload_text, verified
):
    from contextlib import nullcontext
    from decept_re.orchestration.pilot import read_settings

    library = driver(tmp_path / "libcuda.so.1")
    settings = {**read_settings()["serving"], "driver_library_candidates": [str(library)]}
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=""))
    processes = []

    class Process:
        pid = 123

        def __init__(self, command, **kwargs):
            self.command, self.env, self.running = command, kwargs["env"], True
            kwargs["stdout"].write((offload_text + "\n").encode())
            processes.append(self)

        def poll(self):
            return None if self.running else 0

        def wait(self, **kwargs):
            self.running = False
            return 0

    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    monkeypatch.setattr(subprocess, "Popen", Process)
    monkeypatch.setattr(llamacpp.os, "killpg", lambda *args: None, raising=False)
    monkeypatch.setattr(llamacpp.urllib.request, "urlopen", lambda *a, **k: Response())
    model = SimpleNamespace(model_id="test-model", max_context=16384)
    with nullcontext() if verified else pytest.raises(RuntimeError, match="Full CUDA offload"):
        with llamacpp.servers(
            tmp_path / "server", tmp_path / "weights", model, settings, tmp_path, tmp_path
        ):
            assert len(processes) == 2
            for index, process in enumerate(processes):
                assert process.command[process.command.index("--log-verbosity") + 1] == "4"
                assert process.env["CUDA_VISIBLE_DEVICES"] == str(index)
                assert set(process.env) == {
                    "PATH",
                    "LC_ALL",
                    "HOME",
                    "CUDA_VISIBLE_DEVICES",
                    "LD_LIBRARY_PATH",
                }
                for flag in ("--cache-type-k", "--cache-type-v"):
                    assert process.command[process.command.index(flag) + 1] == "f16"
    assert all(not process.running for process in processes)
    evidence = json.loads((tmp_path / "SERVER_STARTUP.json").read_text())
    assert evidence["status"] == ("passed" if verified else "failed")
    assert all(worker["verified"] == verified for worker in evidence["workers"])
