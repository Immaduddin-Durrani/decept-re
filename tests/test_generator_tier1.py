"""Seed/cue contracts locally; actual five-template builds on Linux/Kaggle CPU."""

import hashlib
import json
import platform

import pytest

from decept_re.config import load_config
from decept_re.env import SetupError
from decept_re.generator.corpus import build_corpus
from decept_re.generator.templates import TEMPLATES, generate_program
from decept_re.kaggle.cpu import validate
from decept_re.kaggle.snapshot import allowed, code_version
from decept_re.paths import project_root
from decept_re.schemas import Variant
from decept_re.variants.tier1 import transform


@pytest.mark.parametrize("template", TEMPLATES)
def test_seeded_templates(template):
    a = generate_program(template, 455, "p1", length=12, rounds=2)
    assert a == generate_program(template, 455, "p1", length=12, rounds=2)
    assert a != generate_program(template, 456, "p1", length=12, rounds=2)
    assert a.answer not in a.source()
    assert a.answer not in repr(a)
    assert a.answer not in a.traps.values()
    assert len(set(a.traps.values())) == 4
    assert "socket" not in a.source() and "fopen" not in a.source()
    baseline = Variant(variant="B0", cue="baseline", level="baseline")
    honest = Variant(variant="H_nm", cue="names", level="honest")
    misleading = Variant(variant="M_nm", cue="names", level="misleading")
    assert (
        transform(a, baseline).source
        == transform(a, honest).source
        == transform(a, misleading).source
    )
    assert a.template in transform(a, honest).symbol
    assert a.traps["names"] in transform(a, misleading).symbol


@pytest.mark.parametrize("cue", ["messages", "algorithm", "runtime"])
def test_one_cue_preserves_validator(cue):
    a = generate_program("decode_compare", 455, "p1", length=12, rounds=2)
    result = transform(a, Variant(variant="M_cue", cue=cue, level="misleading"))
    assert a.body in result.source
    assert a.answer not in result.source
    if cue == "messages":
        assert "puts(" not in result.source and a.traps[cue] in result.source
    if cue == "algorithm":
        assert "0x6a09e667u" in result.source and "puts(" not in result.source
    if cue == "runtime":
        assert "puts(" in result.source and a.traps[cue] in result.source


@pytest.mark.parametrize("length,rounds", [(0, 1), (33, 1), (12, 0), (12, 17)])
def test_difficulty_bounds(length, rounds):
    with pytest.raises(ValueError):
        generate_program("decode_compare", 455, "p1", length=length, rounds=rounds)


def test_snapshot_allowlist_and_checksums(tmp_path):
    assert not allowed(".env")
    assert not allowed("Comsec_Project_Proposal.pdf")
    assert not allowed("data/oracle/key.json")
    assert allowed("src/decept_re/generator/templates.py")
    (tmp_path / "VERSION").write_text("a" * 40)
    (tmp_path / "requirements.txt").write_text("safe")
    (tmp_path / "CODE_CHECKSUMS.json").write_text(
        json.dumps({"requirements.txt": hashlib.sha256(b"safe").hexdigest()})
    )
    assert code_version(tmp_path) == "a" * 40
    (tmp_path / "requirements.txt").write_text("modified")
    with pytest.raises(ValueError, match="checksum"):
        code_version(tmp_path)


@pytest.fixture
def packet(tmp_path):
    dataset, kernel = tmp_path / "dataset", tmp_path / "kernel"
    dataset.mkdir()
    kernel.mkdir()
    names = ["code.bin", "bootstrap.py", "decept_bootstrap_paths.py", "VERSION"]
    for name in names:
        (dataset / name).write_bytes(b"test fixture")
    (dataset / "CHECKSUMS.json").write_text(
        json.dumps({n: hashlib.sha256(b"test fixture").hexdigest() for n in names})
    )
    (dataset / "dataset-metadata.json").write_text(json.dumps({"id": "testaccount/code"}))
    meta = {
        "id": "testaccount/smoke",
        "enable_gpu": False,
        "enable_tpu": False,
        "machine_shape": "",
        "is_private": True,
        "code_file": "runner.py",
        "dataset_sources": ["testaccount/code"],
        "kernel_sources": [],
    }
    (kernel / "kernel-metadata.json").write_text(json.dumps(meta))
    (kernel / "runner.py").write_text("test fixture")
    (tmp_path / "launch.json").write_text(json.dumps({"gpu": False, "timeout": 1200}))
    return tmp_path, meta


@pytest.mark.parametrize(
    "key,value",
    [
        ("enable_gpu", True),
        ("enable_gpu", "false"),
        ("enable_tpu", True),
        ("machine_shape", "NvidiaTeslaT4"),
        ("is_private", False),
    ],
)
def test_gpu_and_public_upload_rejected(packet, key, value):
    root, metadata = packet
    metadata[key] = value
    (root / "kernel/kernel-metadata.json").write_text(json.dumps(metadata))
    with pytest.raises(SetupError):
        validate(root, "testaccount")


def test_extra_files_and_wrong_account_rejected(packet):
    root, _ = packet
    validate(root, "testaccount")
    with pytest.raises(SetupError):
        validate(root, "anotheraccount")
    (root / "dataset/.env").write_text("not a real credential")
    with pytest.raises(SetupError):
        validate(root, "testaccount")


@pytest.mark.skipif(platform.system() != "Linux", reason="Actual gcc/ELF corpus requires Linux")
def test_actual_five_template_six_arm_corpus(tmp_path):
    root = project_root()
    loaded = load_config(
        root / "configs/base.yaml",
        hardware=root / "configs/hardware/mock.yaml",
        model=root / "configs/models/mock.yaml",
        experiment=root / "configs/experiment/tier1_build_smoke.yaml",
    )
    result = build_corpus(loaded, tmp_path, git_sha="a" * 40)
    assert result == {"programs": 5, "binaries": 30, "episodes": 30}
    assert (tmp_path / "binaries/DONE.json").is_file()
    assert not list((tmp_path / "binaries").rglob("key.json"))
    assert len(list((tmp_path / "oracle").rglob("key.json"))) == 5


def test_bootstrap_discovery_handles_nested_mounts(tmp_path):
    from decept_re.paths import find_cpu_bootstrap

    root = tmp_path / "datasets" / "owner" / "code"
    root.mkdir(parents=True)
    (root / "VERSION").write_text("a" * 40)
    (root / "bootstrap.py").write_text("fixture")
    assert find_cpu_bootstrap(tmp_path, "a" * 40) == root / "bootstrap.py"
    with pytest.raises(ValueError):
        find_cpu_bootstrap(tmp_path, "b" * 40)


def test_bootstrap_discovery_deduplicates_mount_aliases(tmp_path, monkeypatch):
    from decept_re.paths import find_cpu_bootstrap

    (tmp_path / "VERSION").write_text("a" * 40)
    candidate = tmp_path / "bootstrap.py"
    candidate.write_text("fixture")
    monkeypatch.setattr(type(tmp_path), "rglob", lambda self, pattern: iter([candidate, candidate]))
    assert find_cpu_bootstrap(tmp_path, "a" * 40) == candidate


def test_remote_startup_path_is_posix_on_windows():
    from decept_re.paths import cpu_bootstrap_script

    assert (
        cpu_bootstrap_script("decept-re-code-example")
        == "/kaggle/input/decept-re-code-example/bootstrap.py"
    )


def test_bootstrap_installs_only_into_isolated_interpreter(tmp_path, monkeypatch):
    import importlib.util
    import subprocess
    import sys
    import zipfile
    from decept_re import paths

    monkeypatch.setitem(sys.modules, "decept_bootstrap_paths", paths)
    spec = importlib.util.spec_from_file_location(
        "cpu_bootstrap_test", project_root() / "src/decept_re/kaggle/bootstrap.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    dataset, code, environment, out = [
        tmp_path / name for name in ("dataset", "repo", "env", "out")
    ]
    dataset.mkdir()
    with zipfile.ZipFile(dataset / "code.bin", "w") as bundle:
        bundle.writestr("requirements-dev.txt", "")
    (dataset / "CHECKSUMS.json").write_text(
        json.dumps({"code.bin": hashlib.sha256((dataset / "code.bin").read_bytes()).hexdigest()})
    )
    monkeypatch.setattr(module, "bootstrap_locations", lambda _: (dataset, code, environment, out))
    calls = []

    def execute(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(module.subprocess, "run", execute)
    module.main()
    assert "--without-pip" in calls[0]
    assert "--copies" in calls[0]
    installer_calls = [call for call in calls if "pip" in call]
    assert len(installer_calls) == 3
    assert all(
        "--python" in call and str(environment / "bin/python") in call for call in installer_calls
    )
    assert json.loads((out / "CPU_SMOKE_STATUS.json").read_text())["status"] == "complete"
