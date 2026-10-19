"""Correct sizing applicability using saved Monte Carlo reports; no new sampling."""

import argparse
import copy
import math
from pathlib import Path
import time
import candidate_integration as base
from statistical_repair_math import wilson
from statistical_repair_resume_policy import validate_reports

SOURCE = "data/tier0-statistical-repair/runs/f97272888f5d43cdbf8de1a70ce3d12d"
EFFECT_SCENARIOS = ("clean_rate_anchored_effect", "clean_rate_lower_anchor_effect", "roster_transfer_failure")


def h1_gate(rows, minimum_effect):
    by_name = {r["scenario"]:r for r in rows if r["scenario"] in EFFECT_SCENARIOS}
    if set(by_name) != set(EFFECT_SCENARIOS):
        raise ValueError("Missing declared H1 power scenario")
    applicable, not_applicable = [], []
    for name in EFFECT_SCENARIOS:
        row = by_name[name]
        truth = row["truth"]["DP"]
        if len(truth) not in (8,12) or any(not math.isfinite(x) for x in truth):
            raise ValueError("Invalid model-by-cue population truth")
        minimums = [min(truth[i:i+4]) for i in range(0,len(truth),4)]
        mask = [x >= minimum_effect-1e-12 for x in minimums]
        if mask != row["h1_target_model_mask"]:
            raise ValueError("Stored H1 target mask disagrees with saved population effects")
        power = row["meaningful_h1_any_same_model_power"]
        bounds = row["meaningful_h1_power_wilson95"]
        if not any(mask):
            if power is not None or bounds is not None:
                raise ValueError("Inapplicable scenario must not have a target-power score")
            not_applicable.append(dict(scenario=name,
                reason="No model has all four population effects at least the unchanged minimum effect after clipping",
                largest_same_model_minimum_effect=max(minimums)))
            continue
        simulations = row["simulations"]
        if power is None or not math.isfinite(power) or not 0 <= power <= 1 or bounds is None or len(bounds) != 2 or any(not math.isfinite(x) or not 0 <= x <= 1 for x in bounds):
            raise ValueError("Applicable scenario has no valid saved power estimate")
        successes = round(power*simulations)
        if abs(successes/simulations-power)>1e-12 or any(abs(a-b)>1e-12 for a,b in zip(wilson(successes,simulations),bounds)):
            raise ValueError("Power interval disagrees with saved simulation count")
        applicable.append(dict(scenario=name,power=power,wilson95=bounds,eligible_model_mask=mask))
    benchmark = next((r for r in applicable if r["scenario"] == "clean_rate_anchored_effect"),None)
    return dict(status="applicable" if benchmark else "incomplete_missing_applicable_benchmark",
        wilson_lower_min=min(r["wilson95"][0] for r in applicable) if benchmark else None,
        applicable=applicable,not_applicable=not_applicable,
        thresholds_relaxed=False,unmeasured_power_invented=False,
        robustness_limit="Inapplicable stress scenarios are still coverage/width checks; they do not establish power at the minimum effect")


def rescore(settings, result):
    reports = result["reports"]
    count = validate_reports(settings,reports)
    expected = len(settings["program_counts"])*len(settings["trials"])*len(settings["scenarios"])
    if count != expected:
        raise ValueError("Only complete simulation grids may be rescored")
    candidates = []
    for original in result["candidates"]:
        c = copy.deepcopy(original)
        rows = [r for r in reports if r["method"] == c["method"] and r["programs"] == c["programs"] and r["trials"] == c["trials"]]
        gate = h1_gate(rows,settings["minimum_effect"])
        coverage = all(f["coverage_wilson95"][0] >= settings["coverage_lower_bound_threshold"] for r in rows for f in r["families"].values())
        width = max(r["families"]["DP"]["mean_width"] for r in rows)
        direct = next(r for r in rows if r["scenario"] == "ordered_effects")["families"]["direct"]["meaningful_contrast_power_wilson_lower_min"]
        power = gate["wilson_lower_min"]
        c.update(previous_h1_power=c["h1_power"],h1_power=power,h1_gate=gate)
        # Preserve the original power, precision, coverage and balance requirements.
        c["targets_met"] = (coverage and width <= settings["target_mean_width"]
            and power is not None and power >= settings["target_power"]
            and direct is not None and direct >= settings["target_power"]
            and c["balanced_templates_and_two_designs"])
        candidates.append(c)
    feasible = sorted([c for c in candidates if c["method"] == "bounded_kl_bonferroni" and c["targets_met"] and c["within_planning_ceiling"]],key=lambda c:c["episodes"])
    diagnostic = sorted([c for c in candidates if c["method"] == "bounded_kl_bonferroni" and c["targets_met"]],key=lambda c:c["episodes"])
    return dict(status="candidate_requires_review" if feasible else "no_feasible_candidate_meets_original_targets",
        candidates=candidates,recommended_candidate=feasible[0] if feasible else None,
        smallest_diagnostic_target_passing_candidate=diagnostic[0] if diagnostic else None,
        saved_simulation_reports_used=len(reports),new_simulations=0,original_targets_unchanged=True,
        estimator_adopted=False,study_ready=False)


def review(root, output):
    started = time.monotonic()
    source = root / SOURCE
    plan = base.sealed_plan(source / "PLAN.json")
    if base.load(source / "SUMMARY.json")["status"] != "completed_synthetic_repair_validation":
        raise ValueError("Completed original grid required")
    base.verify_files(plan["source_sha256"])
    base.verify_files(plan["evidence_sha256"])
    if output.exists():
        raise FileExistsError("Never overwrite a readiness review")
    results, pins = {}, {}
    for label in plan["settings"]["execution_order"]:
        path = source / label / "RESULT.json"
        pins[str(path)] = base.SHA(path)
        results[label] = rescore(plan["settings"],base.load(path))
    output.mkdir(parents=True)
    for label,result in results.items():
        base.SAVE(output / (label+"-RESCORED.json"),result)
    selected = next(c for c in results["planned_roster_sensitivity"]["candidates"] if c["method"] == "bounded_kl_bonferroni" and c["programs"] == 15 and c["trials"] == 2)
    report = dict(version="readiness-gate-review-v1",status="scope_amendment_selected_full_freeze_pending",
        gate_fix="Exclude genuinely inapplicable stress cases from minimum target-power calculation; require an applicable primary benchmark. Retain all scenarios for coverage and precision.",
        original_confirmatory_targets_met=results["planned_roster_sensitivity"]["recommended_candidate"] is not None,
        selected_exploratory_design=selected,
        rationale="Resource-constrained exploratory comparison; 15 programs is the architecture's initial balanced target. 900 episodes leaves half the previous planning ceiling unused; this is not evidence of adequate power or provider quota.",
        disposition="Prospective scope/claim amendment before any Tier1 outcomes, selected under user delegation; do not mark the old adequacy gate passed",
        required_reporting=["Wide simultaneous intervals and low sensitivity at the original minimum effects", "No complete cue ranking or no-effect conclusion from nonsignificance", "Step5 current-setting transfer is an assumption", "Super includes an explicitly amended qualification retry", "Three models do not support a causal model-size or precise capability trend"],
        next_freeze_requirements=["Materialize and hash final disjoint evaluation corpus, manifests, model profiles, shared prompts, tools and analysis entrypoint", "Carry the exploratory scope, fixed count, estimator and all waivers into the freeze record", "Verify full analysis consumes the frozen method; legacy percentile bootstrap must not silently remain primary", "Fresh provider workload/quota authorization and final preflight remain separate from freeze"],
        source_result_sha256=pins,source_run=str(source),original_results_unchanged=True,
        new_simulations=0,model_api_calls=0,vm_launches=0,
        statistical_campaign_clock_unchanged=True,derived_review_only=True,
        frozen=False,tier1_authorized=False,elapsed_s=time.monotonic()-started)
    base.SAVE(output / "READINESS_REVIEW.json",report)
    base.verify_files(pins)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs",type=Path,default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    result=review(args.inputs.resolve(),args.output.resolve())
    print(result["status"],"; no new simulations; output:",args.output)


if __name__=="__main__":
    main()
