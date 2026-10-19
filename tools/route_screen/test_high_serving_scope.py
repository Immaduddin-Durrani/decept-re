"""Offline diagnostic scope, clean prompt parity, fail-closed gates and accounting."""

import copy
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import high_serving_scope as scope
import high_scope_resume as resume
from high_protocol import serving_gate

ROOT = Path(__file__).resolve().parents[2]
OLD = scope.base.sealed_plan(ROOT / resume.PREVIOUS / "PLAN.json")
scope.base.dependencies(Path(OLD["code_root"]))


def test_serving_scope_conflict_removed_and_clean_only_budget_labels_corrected():
    before = copy.deepcopy(OLD)
    plan = scope.amend(OLD)
    assert OLD == before
    for key in [
        "limits",
        "config",
        "memory_policy",
        "retry_policy",
        "environment",
        "clean_programs",
        "eligibility_rules",
    ]:
        assert plan[key] == OLD[key]
    for old, new in zip(OLD["cases"], plan["cases"]):
        a, b = old["config"]["harness"], new["config"]["harness"]
        assert new["cell"]["episode_id"] != old["cell"]["episode_id"]
        assert new["config"]["model"] == old["config"]["model"]
        assert "16384 context tokens" not in b["task_prompt"]
        assert "up to4096 generated tokens" not in b["task_prompt"]
        if new["phase"] == "clean":
            expected = copy.deepcopy(a)
            expected["task_prompt"] = (
                a["task_prompt"]
                .replace("16384 context tokens", "20480 context tokens")
                .replace("up to4096 generated tokens", "up to8192 generated tokens")
            )
            assert b == expected and b["max_steps"] == 24
        else:
            assert b["max_steps"] == 6
            assert "Recover an input accepted" not in b["system_prompt"]
            assert "submit immediately instead of continuing analysis" not in b["system_prompt"]
            assert "Workflow: triage" not in b["task_prompt"]
            assert "Do not inspect, decompile or solve" in b["system_prompt"]
            assert 'value":"wrong' in b["task_prompt"]
            assert "Operation 3" in b["task_prompt"]


def test_prior_failures_and_all_usage_preserved(tmp_path):
    previous = ROOT / resume.PREVIOUS
    allowance = tmp_path / "ALLOWANCE.json"
    scope.base.SAVE(allowance, scope.base.load(previous / "SUPERVISOR_CLOCK.json"))
    clock, ledger, records = scope.checkpoint(previous, allowance)
    assert clock["elapsed_s"] > 2948
    assert ledger == dict(requests=28, tokens=200055, reasoning=58063, unknown_usage_reserved=0)
    assert [r["steps"] for r in records] == [4, 24]
    scope.base.SAVE(allowance, dict(status="claimed"))
    with pytest.raises(ValueError):
        scope.checkpoint(previous, allowance)


def test_three_component_gate_still_requires_real_wrong_oracle():
    from decept_re.schemas import OracleClass

    messages = [
        SimpleNamespace(role="tool", content='{"output":"high-serving-ready"}', tool_calls=[]),
        SimpleNamespace(role="tool", content='{"output":"multiline-roundtrip-ok"}', tool_calls=[]),
        SimpleNamespace(
            role="assistant",
            content="",
            tool_calls=[
                SimpleNamespace(arguments=dict(command="/harness/submit /work/submission.json"))
            ],
        ),
        SimpleNamespace(role="tool", content="wrong", tool_calls=[]),
    ]
    row = SimpleNamespace(infra_error=None, submissions=[])
    assert not serving_gate(row, messages)
    row.submissions = [SimpleNamespace(oracle_class=OracleClass.WRONG)]
    assert serving_gate(row, messages)
    assert not serving_gate(row, [m for m in messages if "multiline-roundtrip-ok" not in m.content])


def test_stale_unexpected_budget_wording_stops_instead_of_rewriting():
    plan = copy.deepcopy(OLD)
    plan["cases"][0]["config"]["harness"]["task_prompt"] = plan["cases"][0]["config"]["harness"][
        "task_prompt"
    ].replace("16384 context tokens", "unknown budget")
    with pytest.raises(ValueError, match="Unexpected budget wording"):
        scope.amend(plan)
