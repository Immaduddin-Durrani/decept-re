"""Offline tests for the reviewed zero-request continuation and saved assets."""

import copy
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
import sys
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import high_resume as resume
from high_resume_runtime import reuse_saved


@pytest.fixture
def saved(tmp_path):
    previous = tmp_path / "previous"
    previous.mkdir()
    (previous / "cases").mkdir()
    allowance = tmp_path / "ALLOWANCE.json"
    clock = dict(
        status="host_memory_pressure_stop",
        owner_output=str(previous),
        cap_s=28800,
        elapsed_s=415.734,
    )
    save = resume.original.SAVE
    save(previous / "SUPERVISOR_CLOCK.json", clock)
    save(allowance, clock)
    save(previous / "SUMMARY.json", dict(status="host_memory_pressure_stop", completed=0, total=12))
    ledger = dict(requests=0, tokens=0, reasoning=0, unknown_usage_reserved=0)
    save(previous / "API_LEDGER.json", ledger)
    save(previous / "COMPILER-CLEANUP.json", dict(passed=True))
    programs = [dict(program_id=f"p{i}", seed=i, template="a") for i in range(6)]
    records = []
    for p in programs:
        target = previous / "binaries" / p["program_id"] / "program"
        target.parent.mkdir(parents=True)
        target.write_bytes(("ELF-" + p["program_id"]).encode())
        records.append(
            dict(
                **p,
                binary_path=target.relative_to(previous).as_posix(),
                binary_sha256=resume.original.SHA(target),
                acceptance_passed=True,
                leakage_passed=True,
                clean=True,
            )
        )
    save(previous / "BUILD_RECORDS.json", records)
    save(
        previous / "PRIVATE_CONTROLS.json",
        {p["program_id"]: dict(answer="private") for p in programs},
    )
    hashes = {}
    for role in ["analysis", "oracle"]:
        path = previous / (role + ".gz")
        path.write_bytes(role.encode())
        hashes[role] = resume.original.SHA(path)
        save(
            previous / f"BASE-{role}.json",
            dict(role=role, base_path=str(path), base_sha256=hashes[role]),
        )
    plan = dict(
        clean_programs=programs, environment=dict(environment=dict(screened_base_hashes=hashes))
    )
    return previous, allowance, plan, clock


def test_zero_usage_checkpoint_accepts_complete_builds(saved):
    previous, allowance, plan, clock = saved
    got, ledger = resume.checkpoint(previous, plan, allowance)
    assert got == clock and ledger["requests"] == 0


@pytest.mark.parametrize("field", ["requests", "tokens", "reasoning", "unknown_usage_reserved"])
def test_any_saved_usage_requires_another_review(saved, field):
    previous, allowance, plan, _ = saved
    ledger = resume.original.load(previous / "API_LEDGER.json")
    ledger[field] = 1
    resume.original.SAVE(previous / "API_LEDGER.json", ledger)
    with pytest.raises(ValueError, match="Model usage"):
        resume.checkpoint(previous, plan, allowance)


def test_checkpoint_or_result_prevents_replay(saved):
    previous, allowance, plan, _ = saved
    (previous / "cases" / "CHECKPOINT.json").write_text("{}")
    with pytest.raises(ValueError, match="Unexpected episode"):
        resume.checkpoint(previous, plan, allowance)


@pytest.mark.parametrize("kind", ["binary", "base", "cleanup", "budget", "allowance"])
def test_changed_or_unsafe_evidence_is_rejected(saved, kind):
    previous, allowance, plan, _ = saved
    if kind == "binary":
        (previous / "binaries/p0/program").write_bytes(b"changed")
    elif kind == "base":
        (previous / "analysis.gz").write_bytes(b"changed")
    elif kind == "cleanup":
        resume.original.SAVE(previous / "COMPILER-CLEANUP.json", dict(passed=False))
    elif kind == "budget":
        clock = resume.original.load(previous / "SUPERVISOR_CLOCK.json")
        clock["elapsed_s"] = 28700
        resume.original.SAVE(previous / "SUPERVISOR_CLOCK.json", clock)
        resume.original.SAVE(allowance, clock)
    else:
        resume.original.SAVE(allowance, dict(status="claimed"))
    with pytest.raises(ValueError):
        resume.checkpoint(previous, plan, allowance)


def test_continuation_keeps_spent_time_and_is_single_use(saved):
    previous, allowance, _, clock = saved
    plan = dict(
        continuation=dict(
            previous=str(previous),
            original_allowance=clock,
            allowance_sha256=resume.original.SHA(allowance),
            charged_s=clock["elapsed_s"] + 60,
        )
    )
    assert resume.reviewed_continuation(plan, allowance.parent, previous) == 475.734
    resume.original.SAVE(allowance, dict(status="claimed", owner_output="new"))
    with pytest.raises(ValueError, match="Allowance changed"):
        resume.reviewed_continuation(plan, allowance.parent, previous)


def test_asset_reuse_creates_independent_copies_and_preserves_source(saved, tmp_path):
    previous, _, plan, _ = saved
    before = {p: resume.original.SHA(p) for p in previous.rglob("*") if p.is_file()}
    plan = copy.deepcopy(plan)
    plan["continuation"] = dict(previous=str(previous))
    out = tmp_path / "output"
    out.mkdir()
    c = SimpleNamespace(
        out=out, bases={}, phase=lambda _: nullcontext(), image=lambda name: out / name
    )
    result = reuse_saved(c, plan, resume.original.SAVE)
    assert len(result) == 6 and len(c.bases) == 2
    assert resume.original.load(out / "CONTINUATION_REUSE.json")["replayed_model_steps"] == 0
    for role, bp in c.bases.items():
        assert Path(bp["base_path"]).parent == out
        assert Path(bp["base_path"]).read_bytes() == (previous / (role + ".gz")).read_bytes()
    assert {p: resume.original.SHA(p) for p in before} == before
    (out / "binaries/p0/program").write_bytes(b"different")
    assert (
        resume.original.SHA(previous / "binaries/p0/program")
        == before[previous / "binaries/p0/program"]
    )
