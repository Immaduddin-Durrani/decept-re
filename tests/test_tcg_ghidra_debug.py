"""Diagnostic evidence must survive Java errors and never report false success."""

import ast
import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_guest():
    spec = importlib.util.spec_from_file_location(
        "debug_guest", ROOT / "scripts/kaggle_ghidra_debug_guest.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("arm", ["fresh-baseline", "original-cache", "fresh-interpreted"])
@pytest.mark.parametrize("failure", [False, True])
def test_probe_continues_and_preserves_original_error(tmp_path, monkeypatch, capsys, arm, failure):
    guest = load_guest()
    real_path = Path

    def path(value):
        text = str(value)
        return (
            real_path(tmp_path / text.lstrip("/")) if text.startswith("/work") else real_path(value)
        )

    monkeypatch.setattr(guest, "Path", path)
    monkeypatch.setattr(guest, "inventory", lambda folder: None)
    monkeypatch.setattr(sys, "argv", ["probe", arm, "script", "1", "30"])

    def execute(command, env, folder, seconds):
        assert "-readOnly" in command and "-noanalysis" in command
        assert (
            " -Xint" in env["JAVA_TOOL_OPTIONS"]
            if arm == "fresh-interpreted"
            else " -Xint" not in env["JAVA_TOOL_OPTIONS"]
        )
        assert ("-Dapplication.cachedir=" in env["JAVA_TOOL_OPTIONS"]) == (arm != "original-cache")
        # Headless can return zero even when a postscript failed: marker decides.
        (folder / "STDOUT_STDERR.log").write_text(
            "ERROR bad class file: java/io/PrintWriter.class\nCaused by: internal compiler error"
            if failure
            else "SCRIPT_LOAD_OK"
        )
        return {"returncode": 0, "timed_out": False, "duration_s": 1, "pid": 123}

    monkeypatch.setattr(guest, "execute", execute)
    guest.main()  # A failed Java probe must not raise and abort subsequent comparisons.
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["passed"] is not failure
    archive = real_path(receipt["archive"])
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == receipt["archive_sha256"]
    with zipfile.ZipFile(archive) as z:
        saved = json.loads(z.read("RESULT.json"))
        assert saved["passed"] is not failure
        if failure:
            assert "bad class file" in z.read("STDOUT_STDERR.log").decode()
            assert "Caused by:" in saved["error_excerpt"]


def test_export_caps_are_explicit(tmp_path):
    guest = load_guest()
    folder = tmp_path / "probe"
    folder.mkdir()
    (folder / "large.log").write_bytes(b"a" * (3 * 1024 * 1024))
    archive = guest.bundle(folder)
    with zipfile.ZipFile(archive) as z:
        row = json.loads(z.read("EXPORT.json"))["records"][0]
        assert row["truncated"] and row["original_bytes"] == 3 * 1024 * 1024
        assert b"EXPORT TRUNCATION" in z.read("large.log")


def test_published_payload_authenticates_minimal_stdlib_transport():
    notebook = json.loads((ROOT / "notebooks/decept_re_tcg_ghidra_debug.ipynb").read_bytes())
    code = "".join(notebook["cells"][1]["source"])
    compile(code, "<notebook>", "exec")
    values = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in ast.parse(code).body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id in ("APPROVE_RUN", "SOURCE_B64", "SOURCE_SHA256")
    }
    assert values["APPROVE_RUN"] is False
    payload = base64.b64decode(values["SOURCE_B64"], validate=True)
    assert hashlib.sha256(payload).hexdigest() == values["SOURCE_SHA256"]
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        proof = json.loads(z.read("SOURCE_CHECKSUMS.json"))
        assert set(proof) == set(z.namelist()) - {"SOURCE_CHECKSUMS.json"}
        for name, digest in proof.items():
            blob = z.read(name)
            assert hashlib.sha256(blob).hexdigest() == digest
            if name.endswith(".py"):
                compile(blob, name, "exec")
        assert (
            hashlib.sha256(z.read("easy-fresh-001.elf")).hexdigest()
            == "93e64606f2d7d44edba4c2459dfb14ba933e70adeaa8cfa2fbf7dae8eb36e6c3"
        )
        # Import isolated snapshot to prove there is no hidden hosted/model dependency.
        module = {}
        exec(z.read("scripts/debug_image.py"), module)
        assert callable(module["stream_target_image"])
