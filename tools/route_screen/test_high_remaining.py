"""Offline retained serving/unknown outcome review; no model or VM calls."""

from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import high_remaining_policy as policy
import high_remaining_resume as resume
from qualification_statistics import eligibility

ROOT = Path(__file__).resolve().parents[2]


def test_saved_progress_and_unknown_reserve_are_retained(tmp_path):
    previous = ROOT / resume.PREVIOUS
    allowance = tmp_path / "ALLOWANCE.json"
    policy.base.SAVE(allowance, policy.base.load(previous / "SUPERVISOR_CLOCK.json"))
    clock, usage, rows = policy.checkpoint(previous, allowance)
    assert clock["elapsed_s"] > 4237
    assert usage["unknown_usage_reserved"] == 20480
    assert rows[0]["status"] == rows[1]["status"] == "passed"
    assert rows[2]["outcome"] is None
    policy.base.SAVE(allowance, dict(status="claimed"))
    with pytest.raises(ValueError):
        policy.checkpoint(previous, allowance)


def test_unresolved_outcome_is_not_a_failure_or_eligible_model():
    rows = [dict(model="m", program_id=str(i), outcome=True, infra_error=None) for i in range(5)]
    rows[0].update(outcome=None, infra_error=dict(message="unknown usage"))
    result = eligibility(rows, ["m"])[0]
    assert result["status"] == "incomplete_infrastructure"
    assert result["valid_cases"] == 4
    assert "successes" not in result
