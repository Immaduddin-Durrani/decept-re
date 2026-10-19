"""Serial within each input; bounded-memory paired-program validation."""

import math
import copy
from statistical_repair_resume_policy import validate_reports
import time
import numpy as np
from statistical_repair_math import differences, families, lattice_table, lookup_intervals, probabilities, truth, wilson


def evaluate(settings, source, save, event, deadline, resume_reports=None):
    models = len(source["profiles"])
    sizes = families(models)
    reports = copy.deepcopy(resume_reports or [])
    retained_count = validate_reports(settings, reports)
    retained_keys = {(r["programs"],r["trials"],r["scenario"]) for r in reports}
    total = len(settings["program_counts"]) * len(settings["trials"]) * len(settings["scenarios"])
    done = 0
    for n in settings["program_counts"]:
        for trials in settings["trials"]:
            tables = {f: lattice_table(n, trials, size, settings["alpha"]) for f, size in sizes.items()}
            for scenario_index, name in enumerate(settings["scenarios"]):
                if (n, trials, name) in retained_keys:
                    done += 1
                    event("SCENARIO_REUSED", input=source["label"], programs=n, trials=trials, scenario=name, completed=done, total=total)
                    continue
                rng = np.random.default_rng(
                    settings["seed"] + n * 1000 + trials * 100 + scenario_index
                )
                anchor = source["lower_anchor"] if name in ("clean_rate_lower_anchor_effect", "roster_transfer_failure") else source["anchor"]
                true = truth(name, n, trials, models, anchor)
                counts = {
                    method: {family: dict(covered=0, width=0.0, detected=np.zeros(size, dtype=int)) for family, size in sizes.items()}
                    for method in settings["methods"]
                }
                h1 = {method: np.zeros(models, dtype=int) for method in settings["methods"]}
                h1_any = {method: 0 for method in settings["methods"]}
                target_models = (
                    true["DP"].reshape(models, 4) >= settings["minimum_effect"] - 1e-12
                ).all(axis=1)
                relevant = {
                    family: np.abs(v)
                    >= (
                        settings["direct_difference"]
                        if family == "direct"
                        else settings["minimum_effect"]
                    )
                    - 1e-12
                    for family, v in true.items()
                }
                completed = 0
                while completed < settings["simulations"]:
                    if time.monotonic() + 30 >= deadline:
                        save(
                            "PARTIAL.json",
                            dict(
                                status="incomplete_time_limit",
                                reports=reports,
                                incomplete_cell=dict(
                                    programs=n, trials=trials, scenario=name, simulations=completed
                                ),
                                study_ready=False,
                            ),
                        )
                        raise TimeoutError(
                            "Input simulation allowance reached; partial evidence preserved"
                        )
                    b = min(settings["batch_size"], settings["simulations"] - completed)
                    latent = rng.choice([-1, 0, 1], (b, n), p=[0.25, 0.5, 0.25])
                    probs, rho = probabilities(name, n, trials, models, latent, anchor)
                    shared = rng.random((b, n, trials, 1, 1))
                    same = rng.random((b, n, trials, 1, 1)) < rho
                    uniform = np.where(same, shared, rng.random(probs.shape))
                    values = differences((uniform < probs).mean(axis=2))
                    del probs, shared, same, uniform, latent
                    for family, size in sizes.items():
                        for method, (low, high) in lookup_intervals(
                            values[family], tables[family], n, trials
                        ).items():
                            c = counts[method][family]
                            c["covered"] += int(
                                ((low <= true[family] + 1e-12) & (true[family] <= high + 1e-12))
                                .all(axis=1)
                                .sum()
                            )
                            c["width"] += float((high - low).mean(axis=1).sum())
                            if relevant[family].any():
                                correct_direction = np.where(true[family] > 0, low > 0, high < 0)
                                c["detected"] += correct_direction.sum(axis=0)
                            if family == "DP":
                                positive = (low.reshape(b, models, 4) > 0).all(axis=2)
                                h1[method] += positive.sum(axis=0)
                                if target_models.any():
                                    h1_any[method] += int(
                                        positive[:, target_models].any(axis=1).sum()
                                    )
                    completed += b
                    if completed % 100 < b or completed == settings["simulations"]:
                        event(
                            "SIMULATIONS",
                            input=source["label"],
                            programs=n,
                            trials=trials,
                            scenario=name,
                            completed=completed,
                            total=settings["simulations"],
                        )
                for method in settings["methods"]:
                    stats = {}
                    for family, c in counts[method].items():
                        coverage = c["covered"] / completed
                        stats[family] = dict(
                            joint_coverage=coverage,
                            coverage_wilson95=wilson(c["covered"], completed),
                            monte_carlo_se=math.sqrt(coverage * (1 - coverage) / completed),
                            mean_width=c["width"] / completed,
                            meaningful_contrast_power=float((c["detected"][relevant[family]] / completed).mean())
                            if relevant[family].any()
                            else None,
                            meaningful_contrast_power_min=float((c["detected"][relevant[family]] / completed).min()) if relevant[family].any() else None,
                            meaningful_contrast_power_wilson_lower_min=min(wilson(int(k), completed)[0] for k in c["detected"][relevant[family]]) if relevant[family].any() else None,
                            per_contrast_directional_power=(c["detected"] / completed).tolist(),
                        )
                    reports.append(
                        dict(
                            programs=n,
                            trials=trials,
                            scenario=name,
                            method=method,
                            families=stats,
                            h1_same_model_positive_rate=(h1[method] / completed).tolist(),
                            meaningful_h1_any_same_model_power=h1_any[method] / completed
                            if target_models.any()
                            else None,
                            meaningful_h1_power_wilson95=wilson(h1_any[method], completed) if target_models.any() else None,
                            h1_target_model_mask=target_models.tolist(),
                            truth={k: v.tolist() for k, v in true.items()},
                            simulations=completed,
                        )
                    )
                done += 1
                save(
                    "PARTIAL.json",
                    dict(
                        status="running",
                        scenarios_completed=done,
                        total=total,
                        reports=reports,
                        study_ready=False,
                    ),
                )
                event("SCENARIO_COMPLETED", input=source["label"], completed=done, total=total)
    candidates = []
    for method in settings["methods"]:
        for n in settings["program_counts"]:
            for trials in settings["trials"]:
                rows = [
                    r
                    for r in reports
                    if r["method"] == method and r["programs"] == n and r["trials"] == trials
                ]
                coverage = all(
                    f["coverage_wilson95"][0] >= settings["coverage_lower_bound_threshold"]
                    for r in rows
                    for f in r["families"].values()
                )
                effects = [r for r in rows if r["scenario"] in ("clean_rate_anchored_effect", "clean_rate_lower_anchor_effect", "roster_transfer_failure")]
                ordered = next(r for r in rows if r["scenario"] == "ordered_effects")
                width = max(r["families"]["DP"]["mean_width"] for r in rows)
                power_bounds = [r["meaningful_h1_power_wilson95"][0] for r in effects if r["meaningful_h1_power_wilson95"] is not None]
                power = min(power_bounds) if len(power_bounds) == len(effects) else None
                direct = ordered["families"]["direct"]["meaningful_contrast_power_wilson_lower_min"]
                meets = (
                    coverage
                    and width <= settings["target_mean_width"]
                    and power is not None
                    and power >= settings["target_power"]
                    and direct is not None
                    and direct >= settings["target_power"]
                )
                episodes = n * trials * 10 * models
                balanced = n % 5 == 0 and ((n // 5) * trials) % 2 == 0
                candidates.append(
                    dict(
                        method=method,
                        programs=n,
                        trials=trials,
                        models=models,
                        episodes=episodes,
                        coverage_screen_passed=coverage,
                        mean_width_worst=width,
                        h1_power=power,
                        direct_power=direct,
                        targets_met=meets and balanced,
                        balanced_templates_and_two_designs=balanced,
                        within_planning_ceiling=episodes <= settings["maximum_candidate_episodes"],
                        projected_episode_cap_seconds=episodes * source["episode_seconds"],
                        projected_token_cap=episodes * source.get("episode_tokens", 250000),
                        projected_request_attempt_ceiling=episodes * 120,
                        clean_cost_illustration_seconds=n * trials * 10 * sum(p["observed_median_clean_wall_seconds"] for p in source["profiles"]) if all("observed_median_clean_wall_seconds" in p for p in source["profiles"]) else None,
                        clean_cost_illustration_tokens=n * trials * 10 * sum(p["observed_median_clean_reported_tokens"] for p in source["profiles"]) if all("observed_median_clean_reported_tokens" in p for p in source["profiles"]) else None,
                        cost_limitation="Clean-only medians are illustrations, not cue-task forecasts; transferred Step5 costs were measured under earlier limits. Episode-cap sum excludes VM/startup/export overhead. No quota authorized.",
                        projection="Sum of per-episode safety caps, not actual wall-time forecast or authorized API workload",
                    )
                )
    feasible = sorted(
        [
            c
            for c in candidates
            if c["method"] == "bounded_kl_bonferroni"
            and c["targets_met"]
            and c["within_planning_ceiling"]
        ],
        key=lambda c: c["episodes"],
    )
    report = dict(
        status="candidate_requires_readiness_review"
        if feasible
        else "no_feasible_candidate_meets_predeclared_targets",
        source=source,
        retained_completed_cells=retained_count,
        newly_computed_cells=total-retained_count,
        synthetic_only=True,
        actual_clue_effects_estimated=False,
        reports=reports,
        candidates=candidates,
        recommended_candidate=feasible[0] if feasible else None,
        smallest_diagnostic_target_passing_candidate=next(iter(sorted([c for c in candidates if c["method"] == "bounded_kl_bonferroni" and c["targets_met"]], key=lambda c: c["episodes"])), None),
        estimator_adopted=False,
        study_ready=False,
        limitations=[
            "Finite-sample bounds require independent program clusters; arbitrary within-program dependence is allowed.",
            "Simulations only cover declared scenarios; clean rates do not estimate cue effects, covariance or higher-budget counterfactual success.",
            "Familywise coverage is within each declared family; no assertion of simultaneous coverage across all four families together.",
            "Sizes above the planning ceiling are diagnostics, not permission to enlarge the study.",
            "This candidate method is prospective; architecture14.2 is not silently replaced.",
            "Power gates use Wilson lower bounds and the weakest meaningful signed direct contrast, not average power dominated by larger effects.",
        ],
    )
    save("RESULT.json", report)
    return report
