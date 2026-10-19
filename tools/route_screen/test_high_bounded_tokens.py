import copy
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
import high_remaining_resume as resume
import high_bounded_tokens as policy


def test_only_nine_unattempted_budgets_change_and_outer_caps_retained():
    root = Path(__file__).resolve().parents[2]
    old = resume.original.sealed_plan(root / resume.PREVIOUS / "PLAN.json")
    resume.original.dependencies(Path(old["code_root"]))
    plan = copy.deepcopy(old)
    plan["cases"] = plan["cases"][3:]
    before = copy.deepcopy(plan)
    new = policy.amend(plan)
    assert plan == before and new["config"] == old["config"]
    assert new["limits"]["max_api_tokens"] == 3000000
    assert new["limits"]["generation_tokens"] == 8192
    assert new["cells"][:3] == old["cells"][:3]
    for a, b in zip(plan["cases"], new["cases"]):
        assert b["config"]["harness"]["max_tokens"] == 250000
        assert b["config"]["harness"]["max_steps"] == 24
        assert b["config"]["harness"]["max_wall_seconds"] == 1800
        assert b["cell"]["episode_id"] != a["cell"]["episode_id"]
        assert b["cell"]["program_id"] == a["cell"]["program_id"]
        assert b["config"]["harness"]["system_prompt"] == a["config"]["harness"]["system_prompt"]
