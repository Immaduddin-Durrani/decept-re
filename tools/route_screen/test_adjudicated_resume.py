"""Clock/evidence continuation checks; no image creation, guest or API calls."""

from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import adjudicated_resume as resume


def fixture(tmp_path):
    allowed = tmp_path / "runs"
    previous = allowed / resume.PREVIOUS_ID
    previous.mkdir(parents=True)
    r = resume.runner
    r.SAVE(
        previous / "SUMMARY.json",
        dict(
            status="failed",
            completed=0,
            total=100,
            error=resume.FAILURE,
            cleanup_errors=[],
            previous_evidence_preserved=True,
            model_requests=0,
        ),
    )
    clock = dict(status="failed", cap_s=10800, owner_output=str(previous), elapsed_s=213.375)
    r.SAVE(previous / "SUPERVISOR_CLOCK.json", clock)
    r.SAVE(allowed / "ALLOWANCE.json", clock)
    r.SAVE(previous / "API_LEDGER.json", dict(requests=0))
    (previous / "PROGRESS.jsonl").write_text(
        "\n".join(
            resume.json.dumps(dict(event="STAGE_COMPLETED", stage=s))
            for s in ["prepare_base_analysis", "prepare_base_oracle"]
        )
    )
    r.SAVE(previous / "PLAN.json", dict(cells=[{"test_only": "unattempted"}]))
    (previous / "PLAN.sha256").write_text(r.SHA(previous / "PLAN.json"))
    plan = dict(
        cells=[{"test_only": "unattempted"}],
        config=dict(budget_seconds=10800, export_reserve_seconds=180),
        continuation=dict(
            previous=str(previous),
            previous_allowance_sha256=r.SHA(allowed / "ALLOWANCE.json"),
            frozen_previous_files=resume.inventory(previous),
            diagnostic_reserved_s=60,
            prior_charged_s=273.375,
        ),
    )
    return allowed, previous, plan


def test_exact_unattempted_failure_retains_original_clock(tmp_path):
    allowed, previous, plan = fixture(tmp_path)
    assert resume.continuation_validator(plan, allowed, previous) == 273.375
    assert 10800 - resume.continuation_validator(plan, allowed, previous) == 10526.625


@pytest.mark.parametrize(
    "change",
    [
        "episode",
        "vm_start",
        "image",
        "completed",
        "cleanup",
        "api",
        "cap",
        "reset",
        "reserve",
        "assignment",
        "inventory",
        "ledger",
    ],
)
def test_unreviewed_changes_block_continuation(tmp_path, change):
    allowed, previous, plan = fixture(tmp_path)
    r = resume.runner
    if change == "episode":
        r.SAVE(previous / "episodes/a/RESULT_V2.json", {})
    elif change == "vm_start":
        with (previous / "PROGRESS.jsonl").open("a") as f:
            f.write("\n" + resume.json.dumps(dict(event="VM_START")))
    elif change == "image":
        r.SAVE(previous / "images/unexpected.json", {})
    elif change in ["completed", "cleanup"]:
        summary = r.load(previous / "SUMMARY.json")
        summary["completed" if change == "completed" else "cleanup_errors"] = (
            1 if change == "completed" else ["failed"]
        )
        r.SAVE(previous / "SUMMARY.json", summary)
    elif change == "api":
        r.SAVE(previous / "API_LEDGER.json", dict(requests=1))
    elif change == "cap":
        plan["config"]["budget_seconds"] = 11000
    elif change == "reset":
        plan["continuation"]["prior_charged_s"] = 0
    elif change == "reserve":
        plan["continuation"]["diagnostic_reserved_s"] = 0
    elif change == "assignment":
        plan["cells"][0]["test_only"] = "different"
    elif change == "inventory":
        (previous / "unexpected.log").write_text("new")
    elif change == "ledger":
        r.SAVE(allowed / "ALLOWANCE.json", dict(status="claimed"))
    with pytest.raises(ValueError):
        resume.continuation_validator(plan, allowed, previous)


def test_worker_entry_preserves_reviewed_continuation_context(tmp_path, monkeypatch):
    allowed, previous, plan = fixture(tmp_path)
    plan["code_root"] = str(tmp_path)
    path = tmp_path / "continuation/PLAN.json"
    resume.runner.SAVE(path, plan)
    path.with_suffix(".sha256").write_text(resume.runner.SHA(path))
    monkeypatch.setattr(
        sys, "argv", ["resume", "--worker", "--plan", str(path), "--output", str(tmp_path / "out")]
    )

    def worker(args):
        assert args.continue_from == previous
        assert args.worker_entry == "adjudicated_resume.py"
        assert args.continuation_validator(plan, allowed, previous) == 273.375
        return 0

    monkeypatch.setattr(resume.runner, "worker", worker)
    assert resume.main() == 0
