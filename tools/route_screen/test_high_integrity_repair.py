"""Real synthetic archives reproduce redactor damage and prove exact recovery."""

import hashlib
import json
from contextlib import nullcontext
from pathlib import Path
import re
import sys
import time
from types import SimpleNamespace
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import high_integrity_repair as repair
import high_integrity_resume as resume
import screen_composition as composition
from test_screen import archive
from high_integrity_runtime import reuse_saved


@pytest.mark.parametrize(
    "filename",
    [
        "backgroundtask-l1-1-0.json",
        "task-l1-1-0.json",
        "disk-identifier.json",
        "runtime/task/program",
        "opt/paper-python/angr_data/api-ms-win-core-backgroundtask-l1-1-0.json",
    ],
)
def test_legitimate_paths_survive_redaction(filename):
    text = json.dumps(dict(files={filename: "abcd"}))
    assert repair.redact_tokens(text) == text


@pytest.mark.parametrize("prefix", ["sk-", "nvapi-", "KGAT_"])
def test_secret_shaped_tokens_are_still_redacted(prefix):
    text = json.dumps(dict(token=prefix + "exampletoken123"))
    assert prefix + "exampletoken123" not in repair.redact_tokens(text)
    assert "[REDACTED]" in repair.redact_tokens(text)


@pytest.fixture
def damaged(tmp_path):
    root = tmp_path / "original"
    (root / "images").mkdir(parents=True)
    binary = b"\x7fELFsynthetic-only"
    task = root / "program"
    task.write_bytes(binary)
    name = "opt/backgroundtask-l1-1-0.json"
    content = b"public tool metadata"
    manifest = dict(
        schema_version=1,
        files={
            name: hashlib.sha256(content).hexdigest(),
            "task/program": hashlib.sha256(binary).hexdigest(),
        },
    )
    reference = root / "reference.gz"
    archive(
        reference,
        [
            ("episode", 0o40555, b""),
            ("runtime", 0o40555, b""),
            ("runtime/task", 0o40555, b""),
            ("runtime/opt", 0o40555, b""),
            ("episode/target", 0o100555, binary),
            ("runtime/task/program", 0o100500, binary),
            ("runtime/" + name, 0o100444, content),
            (composition.MANIFEST, 0o100444, json.dumps(manifest, sort_keys=True).encode()),
        ],
    )
    base_image = root / "base.gz"
    correct = composition.make_base(reference, base_image)
    correct["base_path"] = str(base_image)
    composition.compose(
        base_image,
        root / "images/super-high-v1--high-serving-v1-001-analysis.cpio.gz",
        correct,
        binary,
    )
    saved = json.loads(
        re.sub(r"(?:nvapi-|KGAT_|sk-)[A-Za-z0-9_-]+", "[REDACTED]", json.dumps(correct))
    )
    repair.base.SAVE(root / "BASE-analysis.json", saved)
    repair.base.SAVE(
        root / "BUILD_RECORDS.json",
        [
            dict(
                program_id="high-serving-v1-001",
                binary_path="program",
                binary_sha256=hashlib.sha256(binary).hexdigest(),
            )
        ],
    )
    assert saved != correct
    return root, correct


def test_exact_recovery_from_archives_leaves_original_evidence_unchanged(damaged):
    root, correct = damaged
    before = {p: repair.base.SHA(p) for p in root.rglob("*") if p.is_file()}
    got = repair.recover(root, "analysis", None, time.monotonic() + 10)
    assert got == correct
    assert {p: repair.base.SHA(p) for p in before} == before
    blob = (root / "program").read_bytes()
    fixed, _ = composition.payload_bytes(got, blob)
    broken = repair.base.load(root / "BASE-analysis.json")
    wrong, _ = composition.payload_bytes(broken, blob)
    assert fixed != wrong
    assert "[REDACTED]" not in json.dumps(got["manifest"])


def test_continuation_uses_recovered_metadata_instead_of_damaged_original(damaged, tmp_path):
    root, correct = damaged
    records = repair.base.load(root / "BUILD_RECORDS.json")
    target = root / "binaries/serving/program"
    target.parent.mkdir(parents=True)
    target.write_bytes((root / "program").read_bytes())
    records[0]["binary_path"] = "binaries/serving/program"
    repair.base.SAVE(root / "BUILD_RECORDS.json", records)
    metadata = tmp_path / "metadata"
    metadata.mkdir()
    for role in ["analysis", "oracle"]:
        value = dict(correct, role=role)
        repair.base.SAVE(metadata / f"BASE-{role}.json", value)
    repair.base.SAVE(root / "PRIVATE_CONTROLS.json", {})
    out = tmp_path / "output"
    out.mkdir()
    plan = dict(
        continuation=dict(assets=str(root), base_metadata=str(metadata)),
        environment=dict(
            environment=dict(
                screened_base_hashes={r: correct["base_sha256"] for r in ["analysis", "oracle"]}
            )
        ),
    )
    c = SimpleNamespace(
        out=out, bases={}, phase=lambda _: nullcontext(), image=lambda name: out / name
    )
    reuse_saved(c, plan, repair.base.SAVE)
    assert "opt/backgroundtask-l1-1-0.json" in c.bases["analysis"]["manifest"]["files"]
    repaired_json = json.loads(repair.redact_tokens(json.dumps(c.bases["analysis"])))
    assert repaired_json == c.bases["analysis"]


@pytest.mark.parametrize("change", ["metadata", "base", "binary"])
def test_recovery_rejects_changes_beyond_redaction(damaged, change):
    root, _ = damaged
    if change == "metadata":
        saved = repair.base.load(root / "BASE-analysis.json")
        saved["base_unpacked"] += 1
        repair.base.SAVE(root / "BASE-analysis.json", saved)
    elif change == "base":
        (root / "base.gz").write_bytes(b"changed")
    else:
        (root / "program").write_bytes(b"\x7fELFchanged")
    with pytest.raises(ValueError):
        repair.recover(root, "analysis", None, time.monotonic() + 10)


def test_second_continuation_preserves_latest_budget_and_rejects_replay(tmp_path):
    previous = tmp_path / "previous"
    previous.mkdir()
    allowance = tmp_path / "ALLOWANCE.json"
    clock = dict(status="failed", owner_output=str(previous), cap_s=28800, elapsed_s=540.234)
    summary = dict(
        completed=0,
        records=[],
        total=12,
        cleanup_errors=[],
        previous_evidence_preserved=True,
        error="SandboxUnavailable: Windows QEMU guest failed isolation startup checks",
    )
    ledger = dict(requests=0, tokens=0, reasoning=0, unknown_usage_reserved=0)
    save = resume.original.SAVE
    save(previous / "SUPERVISOR_CLOCK.json", clock)
    save(allowance, clock)
    save(previous / "SUMMARY.json", summary)
    save(previous / "API_LEDGER.json", ledger)
    save(
        previous / "super-high-v1--high-serving-v1-001-analysis-CLEANUP.json",
        dict(passed=True, live_pids=[], errors=[]),
    )
    got, _ = resume.checkpoint(previous, {}, allowance)
    assert got["elapsed_s"] == 540.234
    plan = dict(
        continuation=dict(
            previous=str(previous),
            original_allowance=clock,
            allowance_sha256=resume.original.SHA(allowance),
            charged_s=1140.234,
        )
    )
    assert resume.reviewed_continuation(plan, tmp_path, previous) == 1140.234
    ledger["requests"] = 1
    save(previous / "API_LEDGER.json", ledger)
    with pytest.raises(ValueError, match="Model usage"):
        resume.checkpoint(previous, {}, allowance)
    save(allowance, dict(status="claimed"))
    with pytest.raises(ValueError, match="Allowance changed"):
        resume.reviewed_continuation(plan, tmp_path, previous)
