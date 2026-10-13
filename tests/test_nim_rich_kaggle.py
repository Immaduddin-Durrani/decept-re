"""Cross-platform publication, budget and fail-closed validation contracts."""

import ast
import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest

from decept_re.kaggle import rich_validation
from decept_re.kaggle.local_reliability import child_settings

ROOT = Path(__file__).resolve().parents[1]


def test_linux_vm_scrubs_credentials_and_enforces_host_limits(monkeypatch):
    import sys
    from decept_re.harness import linux_vm

    captured, limits = {}, []
    channel = SimpleNamespace(close=lambda: None, fileno=lambda: 77)
    process = SimpleNamespace(kill=lambda: None, wait=lambda **k: None)

    def popen(command, **kwargs):
        captured.update(command=command, **kwargs)
        kwargs["preexec_fn"]()
        return process

    monkeypatch.setattr(linux_vm.os, "name", "posix")
    monkeypatch.setattr(linux_vm.socket, "socketpair", lambda: (channel, channel))
    monkeypatch.setattr(linux_vm.subprocess, "Popen", popen)
    monkeypatch.setattr(
        linux_vm.threading,
        "Timer",
        lambda *a: SimpleNamespace(start=lambda: None, cancel=lambda: None),
    )
    monkeypatch.setitem(
        sys.modules,
        "resource",
        SimpleNamespace(
            RLIMIT_AS=1, RLIMIT_CPU=2, RLIMIT_CORE=3, setrlimit=lambda *a: limits.append(a)
        ),
    )
    monkeypatch.setattr(
        linux_vm.LinuxVmSandbox,
        "_receive",
        lambda *a: {"ready": True, "execution_enabled": True, "uid": 65534, "protocol": 1},
    )
    vm = linux_vm.LinuxVmSandbox(
        SimpleNamespace(),
        ["qemu", "-nic", "none"],
        execution_enabled=True,
        memory_bytes=6442450944,
        cpu_seconds=480,
        lifetime_seconds=1080,
    )
    with vm:
        assert captured["env"] == {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}
        assert captured["pass_fds"] == (77,) and captured["start_new_session"]
        assert limits == [(1, (6442450944, 6442450944)), (2, (480, 480)), (3, (0, 0))]
        assert "-nic" in captured["command"] and "none" in captured["command"]


def load_bootstrap():
    spec = importlib.util.spec_from_file_location(
        "rich_bootstrap", ROOT / "scripts/nim_rich_kaggle_bootstrap.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_matched_twelve_cells_preserve_model_settings_and_hashes():
    local = json.loads((ROOT / "configs/nim_rich_429_rerun.json").read_bytes())
    kaggle = json.loads((ROOT / "configs/nim_kaggle_rich_validation.json").read_bytes())
    for key in (
        "profiles",
        "fresh_tasks",
        "expected_binary_hashes",
        "validated_tools",
        "paper_prompt_version",
        "context_tokens",
        "generation_tokens",
        "episode_steps",
        "reasoning_tokens",
        "reserve_context_output",
        "request_timeout",
        "provider_retry",
        "memory_mb",
        "oracle_memory_mb",
        "command_memory_bytes",
    ):
        assert local[key] == kaggle[key], key
    assert kaggle['episode_seconds'] == 2400
    assert kaggle['command_seconds'] == kaggle['guest_command_seconds'] == 900
    assert kaggle['ghidra_read_only'] is True
    assert kaggle['child_batch_seconds'] == 14400 and kaggle['batch_seconds'] == 36000
    assert sum(len(child_settings(kaggle, t)["profiles"]) for t in kaggle["fresh_tasks"]) == 12


def test_asset_mount_paths_and_missing_dataset(tmp_path):
    module = load_bootstrap()
    slug = 'decept-re-rich-validation-assets-v1'
    old = tmp_path / slug
    old.mkdir()
    assert module.find_assets(tmp_path) == old
    nested = tmp_path / 'datasets/zalzalakhan' / slug
    nested.mkdir(parents=True)
    assert module.find_assets(tmp_path) == nested
    with pytest.raises(RuntimeError, match='Attach'):
        module.find_assets(tmp_path / 'missing')


def test_runtime_prompt_reports_adjusted_time():
    from decept_re.kaggle.paper_protocol import task_prompt_v2
    assert '2400 active seconds' in task_prompt_v2('task', {}, episode_seconds=2400)
    assert '600 active seconds' in task_prompt_v2('task', {})


@pytest.mark.parametrize('fresh_cache', [False, True])
def test_guest_amendments_preserve_integrity_and_private_boundary(tmp_path, fresh_cache):
    import gzip
    import hashlib
    from decept_re.kaggle.local_linux import stream_target_image, GHIDRA_READONLY_WRAPPER, GHIDRA_FRESH_CACHE_WRAPPER

    def entry(name, data):
        encoded = name.encode() + b'\0'
        fields = [1, 0o100555, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(encoded), 0]
        result = b'070701' + ''.join(f'{v:08x}' for v in fields).encode() + encoded
        result += b'\0' * (-len(result) % 4)
        result += data
        return result + b'\0' * (-len(result) % 4)

    original_profile = {'command_seconds': 240, 'memory_bytes': 2147483648, 'processes': 64}
    entries = {
        'profile.json': json.dumps(original_profile).encode(),
        'episode/target': b'old',
        'runtime/task/program': b'old',
        'runtime/usr/bin/ghidra-decompile': b'original',
        'runtime/usr/bin/ghidra-headless': b'original-headless',
        'runtime/SANDBOX_RUNTIME.json': json.dumps({'schema_version': 1, 'files': {
            'task/program': hashlib.sha256(b'old').hexdigest(),
            'usr/bin/ghidra-decompile': hashlib.sha256(b'original').hexdigest(),
            'usr/bin/ghidra-headless': hashlib.sha256(b'original-headless').hexdigest()}}).encode(),
        'TRAILER!!!': b'',
    }
    source, target = tmp_path/'base.gz', tmp_path/'derived.gz'
    source.write_bytes(gzip.compress(b''.join(entry(n, d) for n, d in entries.items())))
    before = source.read_bytes()
    stream_target_image(source, target, b'new-elf', guest_command_seconds=900, ghidra_read_only=True,
                        ghidra_fresh_cache=fresh_cache)
    data = gzip.decompress(target.read_bytes())
    parsed, offset = {}, 0
    while True:
        fields = [int(data[offset+6+i*8:offset+14+i*8],16) for i in range(13)]
        name = data[offset+110:offset+110+fields[11]-1].decode()
        start = offset+110+fields[11]
        start += -start % 4
        parsed[name] = data[start:start+fields[6]]
        offset = start+fields[6]
        offset += -offset % 4
        if name == 'TRAILER!!!':
            break
    assert source.read_bytes() == before
    assert json.loads(parsed['profile.json']) == {**original_profile, 'command_seconds':900}
    wrapper = GHIDRA_FRESH_CACHE_WRAPPER if fresh_cache else GHIDRA_READONLY_WRAPPER
    assert parsed['runtime/usr/bin/ghidra-decompile'] == wrapper
    manifest = json.loads(parsed['runtime/SANDBOX_RUNTIME.json'])['files']
    for name, digest in manifest.items():
        assert hashlib.sha256(parsed['runtime/'+name]).hexdigest() == digest
    assert b'-readOnly' in GHIDRA_READONLY_WRAPPER
    assert parsed['episode/target'] == b'new-elf'
    if fresh_cache:
        assert b'tempfile.mkdtemp' in wrapper
        assert b'-Dapplication.settingsdir=' in wrapper
        assert b'-Dapplication.cachedir=' in wrapper
        assert b'-Dapplication.tempdir=' in wrapper
        assert b'GHIDRA_INVOCATION_JAVA_OPTIONS' in wrapper
        assert b'${GHIDRA_INVOCATION_JAVA_OPTIONS:-}' in parsed['runtime/usr/bin/ghidra-headless']


@pytest.mark.parametrize("name", ["../escape.py", "D:/escape.py", "src\\escape.py"])
def test_source_restore_rejects_unsafe_paths(tmp_path, name, monkeypatch):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        info = zipfile.ZipInfo("safe")
        info.filename = name
        archive.writestr(info, "unsafe")
    module = load_bootstrap()
    if "\\" in name:
        # Windows zipfile normalizes backslashes on read; preserve the malicious
        # raw name to exercise the boundary Kaggle sees on Linux.
        from unittest.mock import MagicMock

        archive = MagicMock()
        archive.__enter__.return_value = archive
        archive.infolist.return_value = [SimpleNamespace(filename=name, file_size=6)]
        monkeypatch.setattr(module.zipfile, "ZipFile", lambda *a: archive)
    with pytest.raises(ValueError, match="Unsafe"):
        module.restore_source(data.getvalue(), tmp_path)


def test_failed_tool_gate_prevents_any_model_calls(tmp_path, monkeypatch):
    monkeypatch.setattr(rich_validation, "project_root", lambda: tmp_path)
    monkeypatch.setattr(rich_validation.subprocess, "check_output", lambda *a, **k: "QEMU test")

    def fail(*args):
        raise RuntimeError("Ghidra gate failed")

    monkeypatch.setattr(rich_validation, "validate_tools", fail)
    monkeypatch.setattr(
        rich_validation, "run_comparison", lambda *a, **k: pytest.fail("Model run must not start")
    )
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps({"output": "out", "qemu": "qemu", "accelerator": "tcg", "batch_seconds": 14400})
    )
    assert rich_validation.run(config) == 1
    report = json.loads((tmp_path / "out/SUMMARY.json").read_bytes())
    assert report["records"] == [] and report["status"] == "setup_or_run_failed"


def test_notebook_guard_and_pinned_images():
    import base64
    import hashlib

    nbpath = ROOT / "notebooks/decept_re_nim_rich_validation.ipynb"
    nb = json.loads(nbpath.read_bytes())
    code = "".join(nb["cells"][1]["source"])
    assigns = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in ast.parse(code).body
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
    }
    assert assigns["APPROVE_RUN"] is False
    assert nbpath.stat().st_size < 1_000_000
    assert (
        hashlib.sha256(base64.b64decode(assigns["SOURCE_B64"])).hexdigest() == assigns["SOURCE_SHA"]
    )
    bootstrap = base64.b64decode(assigns['BOOTSTRAP_B64'])
    assert hashlib.sha256(bootstrap).hexdigest() == assigns['BOOTSTRAP_SHA']
    assert bootstrap == (ROOT / 'scripts/nim_rich_kaggle_bootstrap.py').read_bytes()
    proof = json.loads(
        (ROOT / "data/nim-local-linux/paper-rich-v3/assets/VM_READY.json").read_bytes()
    )
    assert assigns["ASSET_MANIFEST"]["rich-base.bin"]["sha256"] == proof["files"]["base.cpio.gz"]
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(assigns["SOURCE_B64"]))) as payload:
        assert not any(n.endswith(".env") or n.startswith("data/") for n in payload.namelist())
        assert json.loads(payload.read('configs/nim_kaggle_rich_validation.json')) == json.loads(
            (ROOT / 'configs/nim_kaggle_rich_validation.json').read_bytes())
        assert payload.read('src/decept_re/kaggle/local_linux.py') == (
            ROOT / 'src/decept_re/kaggle/local_linux.py').read_bytes()
