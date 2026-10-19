"""Immutable qualification intake; assumptions never become observed outcomes."""

import copy
from pathlib import Path
from statistics import median
import candidate_integration as base
from statistical_repair_math import wilson


def intake(path, label, *, verify_history=True):
    if label not in ("previous_low", "current_high"):
        raise ValueError("Only the two explicitly identified measured inputs are accepted")
    plan = base.sealed_plan(path / "PLAN.json")
    if verify_history:
        base.verify_files(plan["protected_sha256"])
    summary = base.load(path / "SUMMARY.json")
    high = label == "current_high"
    expected = 13 if high else 15
    status = "completed_high_qualification_review_required" if high else "completed_clean_eligibility_and_statistics"
    if (summary.get("status") != status or summary.get("completed") != expected
        or len(summary.get("records", [])) != expected or summary.get("cleanup_errors")
        or not summary.get("previous_evidence_preserved")):
        raise ValueError("Required terminal qualification records missing or unverified")
    if not (path / "SUPERVISOR_CLOCK.json").is_file():
        raise ValueError("Supervisor has not closed the input run")
    report = base.load(path / "ELIGIBILITY_REPORT.json")
    rows = [r for r in summary["records"] if r.get("phase", "clean") == "clean"]
    if high:
        serving = [r for r in summary["records"] if r["phase"] == "serving"]
        if len(serving) != 2 or any(r["status"] != "passed" for r in serving):
            raise ValueError("Both serving checks must have passed")
        labels = plan["eligibility_inclusion_profiles"]
        if labels != report["included_profiles"] or len(set(labels)) != 10:
            raise ValueError("Amended inclusion list changed")
        excluded = plan["excluded_original_profile"]
        na = [r for r in rows if r["profile"] == excluded]
        if len(na) != 1 or na[0]["outcome"] is not None or na[0]["infra_error"] is None or excluded in labels:
            raise ValueError("Original NA missing or reclassified")
        rows = [r for r in rows if r["profile"] in labels]
        if len(rows) != 10:
            raise ValueError("Amended five-program assignments missing")
    profiles = []
    carried_pins = {}
    for selected in plan["selected_models"]:
        model = selected["model_id"]
        own = [r for r in rows if r["model"] == model]
        if (len(own) != 5 or len({r["program_id"] for r in own}) != 5
            or any(r.get("infra_error") is not None or type(r.get("outcome")) is not bool for r in own)):
            raise ValueError("Five distinct actual boolean clean outcomes per profile required")
        for row in own:
            result_path = path / "cases" / row["profile"] / "RESULT.json"
            if not result_path.is_file():
                # The LOW continuation references its first completed row in place.
                if high or row not in plan.get("retained_records", []):
                    raise ValueError("Missing raw result is not a declared retained episode")
                previous = Path(plan["continuation"]["previous"]).resolve()
                if previous.parent != path.resolve().parent:
                    raise ValueError("Retained result points outside the original run namespace")
                original_summary = previous / "SUMMARY.json"
                if row not in base.load(original_summary)["records"]:
                    raise ValueError("Retained summary row differs from its original")
                result_path = previous / "cases" / row["profile"] / "RESULT.json"
                expected_hash = plan["protected_sha256"].get(str(result_path))
                if expected_hash is None or base.SHA(result_path) != expected_hash:
                    raise ValueError("Retained raw result is not hash-pinned to original evidence")
                carried_pins[str(result_path)] = expected_hash
                carried_pins[str(original_summary)] = base.SHA(original_summary)
            result = base.load(result_path)
            if result["outcome"] != row["outcome"] or result["infra_error"] is not None:
                raise ValueError("Raw result and summary disagree")
        successes = sum(r["outcome"] for r in own)
        saved = next(r for r in report["models"] if r["model"] == model)
        if saved["successes"] != successes or saved["programs"] != 5:
            raise ValueError("Eligibility report and selected observed rows disagree")
        profiles.append(dict(model_id=model, profile=selected["profile"]["id"],
            successes=successes, total=5, eligibility=saved["status"],
            anchor=(successes + 0.5) / 6, lower_anchor=wilson(successes, 5)[0],
            observed_median_clean_wall_seconds=median(r["wall_seconds"] for r in own),
            observed_median_clean_reported_tokens=median(r["tokens"] for r in own),
            evidence_scope="amended_HIGH_screen_including_Super_retry" if high else "prior_LOW_configuration"))
    if len(profiles) != (2 if high else 3):
        raise ValueError("Unexpected measured roster; no fabricated Step5 HIGH results")
    pins = {str(p.resolve()): base.SHA(p) for p in path.rglob("*.json") if p.is_file()}
    pins.update(carried_pins)
    pins[str(path / "PLAN.sha256")] = base.SHA(path / "PLAN.sha256")
    return dict(label=label, path=str(path), profiles=profiles,
        anchor=[p["anchor"] for p in profiles], lower_anchor=[p["lower_anchor"] for p in profiles],
        episode_seconds=1800 if high else 600,
        episode_tokens=250000 if high else 200000,
        assumptions_only=False, rates_are_not_clue_effects=True, paired_clue_outcomes_available=False), pins


def roster_source(low, high, disposition):
    if disposition["current_settings_all_three_5_of_5_observed"] is not False:
        raise ValueError("Step5 transfer cannot be presented as observed HIGH evidence")
    step = next(p for p in low["profiles"] if p["model_id"] == "stepfun-ai/step-5-preview")
    waiver = next(p for p in disposition["models"] if p["model"] == step["model_id"])
    if waiver["additional_clean_qualification_required"] is not False or waiver["current_settings_observed_programs"] != 0:
        raise ValueError("Documented truthful Step5 waiver required")
    assumed = dict(model_id=step["model_id"], profile=step["profile"],
        prior_successes=step["successes"], prior_total=step["total"],
        current_settings_observed_successes=None, current_settings_observed_programs=0,
        anchor=step["anchor"], lower_anchor=step["lower_anchor"],
        observed_median_clean_wall_seconds=step["observed_median_clean_wall_seconds"],
        observed_median_clean_reported_tokens=step["observed_median_clean_reported_tokens"],
        evidence_scope="Step5_prior_rate_transferred_as_an_explicit_assumption_only")
    profiles = copy.deepcopy(high["profiles"]) + [assumed]
    return dict(label="planned_roster_sensitivity", profiles=profiles,
        anchor=[p["anchor"] for p in profiles], lower_anchor=[p["lower_anchor"] for p in profiles],
        episode_seconds=1800, episode_tokens=250000, assumptions_only=True,
        source_paths=[low["path"], high["path"]], observed_outcomes_pooled=False,
        current_settings_all_three_measured=False, paired_clue_outcomes_available=False,
        interpretation="Prospective three-model sensitivity calculation, not a third observed qualification dataset. Step5 transfer and all clue effects/dependence are assumptions.")
