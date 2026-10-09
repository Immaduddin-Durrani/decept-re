"""Offline recovery checks: no model requests, subprocesses or downloads."""

import ast
import base64
import hashlib
import json
from pathlib import Path
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]


def run_launcher(tmp_path, monkeypatch, *, corrupt=False, unpacked=False):
    source = (ROOT / "scripts/qwen14_48k_portable_cell.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id == "REMAINING_GPU_HOURS":
                node.value = ast.Constant(10)
            if node.targets[0].id == "APPROVE_90_MINUTES":
                node.value = ast.Constant(True)
    tree = ast.fix_missing_locations(tree)
    bundle = (ROOT / "notebooks/qwen14-portable-bundle.zip").read_bytes()
    if unpacked:
        with zipfile.ZipFile(ROOT / "notebooks/qwen14-portable-bundle.zip") as archive:
            archive.extractall(tmp_path / "input" / "portable")
    mapping = {
        "/kaggle/working": str(tmp_path / "working"),
        "/kaggle/input": str(tmp_path / "input"),
    }

    def fake_path(value):
        value = str(value)
        for prefix, destination in mapping.items():
            if value.startswith(prefix):
                value = destination + value[len(prefix) :]
                break
        return Path(value)

    calls = []

    def stop_before_runner(code, namespace):
        calls.append(namespace)
        out = tmp_path / "outputs"
        out.mkdir()
        (out / "AUDIT_EVENTS.jsonl").write_text("download failed\n")
        for folder in ("corpus", "dependencies", "recreated-baseline-corpus"):
            (out / folder).mkdir()
            (out / folder / "private-or-large.txt").write_text("excluded")
        namespace["OUT"] = out
        raise RuntimeError("simulated early download failure")

    # Replace only the launcher's Path import; all actual filesystem work is scoped to tmp_path.
    source = ast.unparse(tree).replace("from pathlib import Path", "Path = FAKE_PATH")
    namespace = {"FAKE_PATH": fake_path, "In": [source], "exec": stop_before_runner}
    if not unpacked:
        namespace["PORTABLE_BUNDLE_B64"] = base64.b64encode(
            bundle + (b"bad" if corrupt else b"")
        ).decode()
    with pytest.raises(RuntimeError) as exc:
        exec(compile(source, "launcher", "exec"), namespace)
    return exc.value, calls


@pytest.mark.parametrize("unpacked", [False, True])
def test_fresh_session_authenticates_and_packages_early_failure(tmp_path, monkeypatch, unpacked):
    error, calls = run_launcher(tmp_path, monkeypatch, unpacked=unpacked)
    assert str(error) == "simulated early download failure"
    assert len(calls) == 1
    with zipfile.ZipFile(tmp_path / "outputs/pilot-results.zip") as archive:
        assert set(archive.namelist()) == {"AUDIT_EVENTS.jsonl", "EARLY_FAILURE.json"}
        assert json.loads(archive.read("EARLY_FAILURE.json"))["error_type"] == "RuntimeError"


def test_tampered_bundle_refuses_execution(tmp_path, monkeypatch):
    error, calls = run_launcher(tmp_path, monkeypatch, corrupt=True)
    assert "checksum mismatch" in str(error)
    assert calls == []


def test_embedded_notebook_matches_pinned_bundle():
    notebook = json.loads((ROOT / "notebooks/decept_re_qwen14_portable.ipynb").read_bytes())
    assert len(notebook["cells"]) == 1
    source = "".join(notebook["cells"][0]["source"])
    tree = ast.parse(source)
    values = {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id in {"PORTABLE_BUNDLE_B64", "BUNDLE_SHA"}
    }
    blob = base64.b64decode(values["PORTABLE_BUNDLE_B64"], validate=True)
    assert hashlib.sha256(blob).hexdigest() == values["BUNDLE_SHA"]
    assert blob == (ROOT / "notebooks/qwen14-portable-bundle.zip").read_bytes()


def test_recursive_kaggle_zip_unpack_restores_exact_original_bundle(tmp_path):
    input_root = tmp_path / "input"
    with zipfile.ZipFile(ROOT / "notebooks/qwen14-portable-bundle.zip") as archive:
        archive.extractall(input_root)
    source_archive = input_root / "source_snapshot.zip"
    with zipfile.ZipFile(source_archive) as archive:
        archive.extractall(input_root / "source_snapshot")
    source_archive.unlink()
    output_zip = tmp_path / "working/bundle.zip"

    def fake_path(value):
        value = str(value)
        if value == "/kaggle/input/datasets/zalzalakhan/qwen14-portable-bundle":
            return input_root
        if value == "/kaggle/working/qwen14-portable-bundle.zip":
            return output_zip
        return Path(value)

    code = (ROOT / "scripts/restore_kaggle_portable_bundle.py").read_text(encoding="utf-8")
    code = code.replace("from pathlib import Path", "Path = FAKE_PATH")
    namespace = {"FAKE_PATH": fake_path}
    exec(compile(code, "restore", "exec"), namespace)
    expected = (ROOT / "notebooks/qwen14-portable-bundle.zip").read_bytes()
    assert output_zip.read_bytes() == expected
    assert base64.b64decode(namespace["PORTABLE_BUNDLE_B64"]) == expected
