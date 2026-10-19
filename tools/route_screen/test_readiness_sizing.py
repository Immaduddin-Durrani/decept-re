"""Regress the N/A gate without rerunning Monte Carlo or altering original criteria."""

import copy
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).parent))
import readiness_sizing as r
from statistical_repair_math import wilson

ROOT=Path(__file__).resolve().parents[2]


@pytest.fixture
def saved():
    root=ROOT / r.SOURCE
    return r.base.load(root / "PLAN.json")["settings"],r.base.load(root / "planned_roster_sensitivity" / "RESULT.json")


def test_real_na_gate_is_corrected_without_rounding_up_effects(saved):
    settings,result=saved
    before=copy.deepcopy(result)
    corrected=r.rescore(settings,result)
    candidate=next(c for c in corrected["candidates"] if c["method"]=="bounded_kl_bonferroni" and c["programs"]==15 and c["trials"]==2)
    assert candidate["previous_h1_power"] is None
    assert candidate["h1_power"] is not None
    assert len(candidate["h1_gate"]["not_applicable"])==2
    assert all(x["largest_same_model_minimum_effect"] < .25 for x in candidate["h1_gate"]["not_applicable"])
    assert candidate["targets_met"] is False
    assert candidate["mean_width_worst"] > .75 and candidate["direct_power"] < .8
    assert result==before and corrected["new_simulations"]==0


def make_rows():
    return [dict(scenario=name,truth=dict(DP=[.3]*12),h1_target_model_mask=[True]*3,
        meaningful_h1_any_same_model_power=.9,meaningful_h1_power_wilson95=wilson(900,1000),simulations=1000) for name in r.EFFECT_SCENARIOS]


def test_applicable_bad_stress_power_is_still_binding():
    rows=make_rows()
    rows[1].update(meaningful_h1_any_same_model_power=.1,meaningful_h1_power_wilson95=wilson(100,1000))
    gate=r.h1_gate(rows,.25)
    assert gate["wilson_lower_min"]==wilson(100,1000)[0]
    assert len(gate["applicable"])==3 and not gate["not_applicable"]


def test_missing_applicable_benchmark_never_passes():
    rows=make_rows()
    rows[0].update(truth=dict(DP=[.249887]*12),h1_target_model_mask=[False]*3,
        meaningful_h1_any_same_model_power=None,meaningful_h1_power_wilson95=None)
    gate=r.h1_gate(rows,.25)
    assert gate["wilson_lower_min"] is None
    assert gate["status"]=="incomplete_missing_applicable_benchmark"


@pytest.mark.parametrize("corruption", ["missing_scenario","bad_mask","missing_power","bad_interval"])
def test_invalid_saved_power_is_not_waived(corruption):
    rows=make_rows()
    if corruption=="missing_scenario": rows.pop()
    elif corruption=="bad_mask": rows[0]["h1_target_model_mask"]=[False]*3
    elif corruption=="missing_power": rows[0]["meaningful_h1_power_wilson95"]=None
    else: rows[0]["meaningful_h1_power_wilson95"]=[.01,.99]
    with pytest.raises(ValueError): r.h1_gate(rows,.25)


def test_incomplete_grid_is_not_eligible_for_rescoring(saved):
    settings,result=saved
    result["reports"].pop()
    with pytest.raises(ValueError): r.rescore(settings,result)


def test_prospective_design_is_balanced_bounded_and_honest():
    d=r.base.load(ROOT / "configs/experiment/tier1_exploratory_readiness_v1.json")
    spec=d["design"]
    assert spec["models"]*spec["independent_programs"]*spec["conditions"]*spec["trials_per_condition"]==spec["nominal_episodes"]==900
    assert spec["templates"]*spec["programs_per_template"]==15
    assert d["original_adequacy_gate"]["claimed_passed"] is False
    assert d["episode"]["episode_concurrency"]==1
    assert not d["frozen"] and not d["tier1_authorized"]
