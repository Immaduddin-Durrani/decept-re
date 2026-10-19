"""Paired program-level coverage/sizing simulations, never main-study results."""

import itertools
import math
import time
import numpy as np

FAMILIES = {"DP": 12, "dLie": 12, "direct": 18, "HB": 3}
TEMPLATES = 5


def wilson(successes, total, z=1.959963984540054):
    if (
        type(successes) is not int
        or type(total) is not int
        or not 0 <= successes <= total
        or total <= 0
    ):
        raise ValueError("Invalid binomial counts")
    p = successes / total
    d = 1 + z * z / total
    center = (p + z * z / (2 * total)) / d
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / d
    return [max(0.0, center - half), min(1.0, center + half)]


def eligibility(records, model_ids):
    result = []
    for model in model_ids:
        rows = [r for r in records if r["model"] == model]
        if len(rows) != 5 or len({r["program_id"] for r in rows}) != 5:
            result.append(dict(model=model, status="incomplete", valid_cases=len(rows)))
            continue
        if any(
            r.get("infra_error") is not None or type(r.get("outcome")) is not bool for r in rows
        ):
            result.append(
                dict(
                    model=model,
                    status="incomplete_infrastructure",
                    valid_cases=sum(
                        type(r.get("outcome")) is bool and r.get("infra_error") is None
                        for r in rows
                    ),
                )
            )
            continue
        count = sum(r["outcome"] for r in rows)
        result.append(
            dict(
                model=model,
                successes=count,
                programs=5,
                rate=count / 5,
                wilson95=wilson(count, 5),
                status="eligible_prescreen"
                if 1 <= count <= 4
                else "floor_review"
                if count == 0
                else "ceiling_review",
                inference="Eligibility screening only; five cases do not establish a precise capability axis. Selection and capability estimate use same set; report selection dependence.",
            )
        )
    return result


def differences(arms):
    """Input n-program x 3-model x 10-condition program means; retain shared B0."""
    a = np.asarray(arms, dtype=float)
    if (
        a.ndim != 3
        or a.shape[1:] != (3, 10)
        or not np.isfinite(a).all()
        or (a < 0).any()
        or (a > 1).any()
    ):
        raise ValueError("Expected three models and ten complete condition rates")
    m = a[:, :, 2::2]
    n = a[:, :, 3::2]
    direct = np.stack(
        [m[:, :, j] - m[:, :, i] for i, j in itertools.combinations(range(4), 2)], axis=2
    )
    return {
        "DP": (a[:, :, 0, None] - m).reshape(len(a), 12),
        "dLie": (n - m).reshape(len(a), 12),
        "direct": direct.reshape(len(a), 18),
        "HB": a[:, :, 1] - a[:, :, 0],
    }


def bootstrap_weights(n, samples, seed):
    """Stratify by fixed template allocation; every row keeps the full program cluster."""
    if n < 10 or samples < 1000:
        raise ValueError("Insufficient bootstrap resolution/allocation")
    rng = np.random.default_rng(seed)
    weights = np.zeros((samples, n), dtype=float)
    for template in range(5):
        positions = np.flatnonzero(np.arange(n) % 5 == template)
        weights[:, positions] = (
            rng.multinomial(len(positions), np.full(len(positions), 1 / len(positions)), samples)
            / n
        )
    return weights


def intervals(values, weights, family, alpha=0.05):
    x = np.asarray(values, dtype=float)
    if x.ndim != 2 or x.shape[1] != family or not np.isfinite(x).all() or (np.abs(x) > 1).any():
        raise ValueError("Invalid bounded program contrasts")
    estimate = x.mean(axis=0)
    boots = weights @ x
    low, high = np.quantile(boots, [alpha / (2 * family), 1 - alpha / (2 * family)], axis=0)
    # Hoeffding for independent program clusters X in [-1,1], plus Bonferroni.
    # Guard is the convex hull, never the intersection or the narrower interval.
    radius = math.sqrt(2 * math.log(2 * family / alpha) / len(x))
    guarded_low = np.minimum(low, np.maximum(-1, estimate - radius))
    guarded_high = np.maximum(high, np.minimum(1, estimate + radius))
    return {
        "paired_stratified_program_percentile": (low, high),
        "hoeffding_guarded_percentile": (guarded_low, guarded_high),
    }


def scenario_probabilities(name, n, trials, latent, clean_baseline=None):
    base = np.array([0.3, 0.55, 0.8])
    amp = 0.2
    penalty = np.zeros(4)
    rho = 0.7
    design = 0.0
    if name == "homogeneous_null":
        base = np.full(3, 0.5)
        amp = 0.0
        rho = 0.0
    elif name == "heterogeneous_null":
        pass
    elif name == "clean_rate_anchored_effect":
        if clean_baseline is None or np.asarray(clean_baseline).shape != (3,):
            raise ValueError("Observed three-model clean baseline anchor required")
        base = np.asarray(clean_baseline, dtype=float)
        penalty = np.full(4, 0.25)
        design = 0.04
    elif name == "heterogeneous_effect":
        penalty = np.full(4, 0.25)
        design = 0.04
    elif name == "ordered_effects":
        penalty = np.array([0.10, 0.25, 0.40, 0.55])
        design = 0.06
    elif name == "rare_success":
        base = np.array([0.02, 0.05, 0.1])
        amp = 0.015
        penalty = np.full(4, 0.01)
    elif name == "ceiling":
        base = np.array([0.95, 0.98, 0.99])
        amp = 0.01
        penalty = np.full(4, 0.05)
    else:
        raise ValueError("Unknown scenario")
    offset = (
        np.array([-0.08, -0.04, 0, 0.04, 0.08])[np.arange(n) % 5]
        if name not in ["homogeneous_null", "rare_success", "ceiling"]
        else np.zeros(n)
    )
    p = np.clip(base[None, :] + offset[:, None] + amp * np.asarray(latent)[:, None], 0, 1)
    a = np.repeat(p[:, None, :, None], trials, axis=1) * np.ones((n, trials, 3, 10))
    for j in range(4):
        sign = np.where((np.arange(n)[:, None] + np.arange(trials)[None, :]) % 2 == 0, 1, -1)
        a[:, :, :, 2 + 2 * j] = np.clip(
            p[:, None, :] - penalty[j] - design * sign[:, :, None], 0, 1
        )
    a[:, :, :, 1] = np.clip(p[:, None, :] + (0.03 if penalty.any() else 0), 0, 1)
    return a, rho


def truth(name, n, trials, clean_baseline=None):
    expected = sum(
        w * scenario_probabilities(name, n, trials, np.full(n, z), clean_baseline)[0]
        for z, w in [(-1, 0.25), (0, 0.5), (1, 0.25)]
    )
    return {key: value.mean(axis=0) for key, value in differences(expected.mean(axis=1)).items()}


def h1_positive(dp_lower):
    """Same model must have four positive simultaneous lower bounds."""
    a = np.asarray(dp_lower)
    if a.shape != (12,):
        raise ValueError("Twelve model-by-cue lower bounds required")
    return (a.reshape(3, 4) > 0).all(axis=1)


def validate_and_size(settings, save, event, deadline, costs):
    reports = []
    completed = 0
    target = len(settings["program_counts"]) * len(settings["trials"]) * len(settings["scenarios"])
    for n in settings["program_counts"]:
        for trials in settings["trials"]:
            weights = bootstrap_weights(n, settings["bootstrap_samples"], settings["seed"] + n)
            for index, name in enumerate(settings["scenarios"]):
                rng = np.random.default_rng(settings["seed"] + n * 1000 + trials * 100 + index)
                anchor = costs.get("observed_clean_rates")
                true = truth(name, n, trials, anchor)
                stats = {
                    method: {family: dict(covered=0, width=0.0, detected=0) for family in FAMILIES}
                    for method in settings["methods"]
                }
                h1 = {method: np.zeros(3) for method in settings["methods"]}
                h1_any = {method: 0 for method in settings["methods"]}
                for sim in range(settings["simulations"]):
                    if time.monotonic() + 30 >= deadline:
                        raise TimeoutError(
                            "Statistics deadline; partial reports preserved, no coverage pass"
                        )
                    latent = rng.choice([-1, 0, 1], n, p=[0.25, 0.5, 0.25])
                    probs, rho = scenario_probabilities(name, n, trials, latent, anchor)
                    shared = rng.random((n, trials, 1, 1))
                    use_shared = rng.random((n, trials, 1, 1)) < rho
                    uniforms = np.where(use_shared, shared, rng.random(probs.shape))
                    data = differences((uniforms < probs).mean(axis=1))
                    for family, size in FAMILIES.items():
                        for method, (low, high) in intervals(
                            data[family], weights, size, settings["alpha"]
                        ).items():
                            row = stats[method][family]
                            row["covered"] += int(
                                np.all(
                                    (low <= true[family] + 1e-12) & (true[family] <= high + 1e-12)
                                )
                            )
                            row["width"] += float(np.mean(high - low))
                            relevant = np.abs(true[family]) >= (
                                settings["direct_difference"]
                                if family == "direct"
                                else settings["minimum_effect"]
                            )
                            if relevant.any():
                                row["detected"] += float(
                                    np.mean(((low > 0) | (high < 0))[relevant])
                                )
                            if family == "DP":
                                positive = h1_positive(low)
                                h1[method] += positive
                                h1_any[method] += int(positive.any())
                    if (sim + 1) % 100 == 0:
                        event(
                            "STATISTICS_SIMULATIONS",
                            programs=n,
                            trials=trials,
                            scenario=name,
                            completed=sim + 1,
                            total=settings["simulations"],
                        )
                for method in settings["methods"]:
                    families = {}
                    for family, row in stats[method].items():
                        coverage = row["covered"] / settings["simulations"]
                        families[family] = dict(
                            coverage=coverage,
                            coverage_wilson95=wilson(row["covered"], settings["simulations"]),
                            monte_carlo_se=math.sqrt(
                                coverage * (1 - coverage) / settings["simulations"]
                            ),
                            mean_width=row["width"] / settings["simulations"],
                            power_for_prespecified_meaningful_contrasts=row["detected"]
                            / settings["simulations"]
                            if (
                                np.abs(true[family])
                                >= (
                                    settings["direct_difference"]
                                    if family == "direct"
                                    else settings["minimum_effect"]
                                )
                            ).any()
                            else None,
                        )
                    reports.append(
                        dict(
                            programs=n,
                            trials=trials,
                            scenario=name,
                            method=method,
                            families=families,
                            h1_same_model_power=(h1[method] / settings["simulations"]).tolist(),
                            h1_any_same_model_power=h1_any[method] / settings["simulations"],
                            truth={k: v.tolist() for k, v in true.items()},
                        )
                    )
                completed += 1
                save(
                    "STATISTICS_PARTIAL.json",
                    dict(
                        scenarios_completed=completed,
                        total=target,
                        reports=reports,
                        study_ready=False,
                    ),
                )
                event("STATISTICS_SCENARIO_COMPLETED", completed=completed, total=target)
    candidates = []
    for method in settings["methods"]:
        for n in settings["program_counts"]:
            for trials in settings["trials"]:
                rows = [
                    r
                    for r in reports
                    if r["method"] == method and r["programs"] == n and r["trials"] == trials
                ]
                coverage_ok = all(
                    f["coverage_wilson95"][0] >= settings["coverage_lower_bound_threshold"]
                    for r in rows
                    for f in r["families"].values()
                )
                effect = next(r for r in rows if r["scenario"] == "clean_rate_anchored_effect")
                ordered = next(r for r in rows if r["scenario"] == "ordered_effects")
                width = max(r["families"]["DP"]["mean_width"] for r in rows)
                power = effect["h1_any_same_model_power"]
                direct = ordered["families"]["direct"][
                    "power_for_prespecified_meaningful_contrasts"
                ]
                useful = (
                    coverage_ok
                    and width <= settings["target_mean_width"]
                    and power >= settings["target_power"]
                    and direct is not None
                    and direct >= settings["target_power"]
                )
                episodes = n * 10 * trials * 3
                candidates.append(
                    dict(
                        method=method,
                        programs=n,
                        trials=trials,
                        episodes=episodes,
                        coverage_screen_passed=coverage_ok,
                        mean_width_worst=width,
                        h1_any_same_model_power=power,
                        direct_power=direct,
                        useful=useful,
                        projected_seconds=episodes * costs["median_episode_seconds"],
                        projected_tokens=episodes * costs["median_episode_tokens"],
                    )
                )
    feasible = sorted(
        [c for c in candidates if c["useful"]], key=lambda c: (c["episodes"], c["mean_width_worst"])
    )
    report = dict(
        synthetic_only=True,
        study_ready=False,
        settings=settings,
        reports=reports,
        candidates=candidates,
        recommended_candidate=feasible[0] if feasible else None,
        status="candidate_for_readiness_review"
        if feasible
        else "no_candidate_meets_predeclared_targets",
        estimator_adopted=False,
        not_public_preregistration=True,
        observed_costs_and_clean_anchor=costs,
        contrast_order=dict(
            DP=[
                dict(model_slot=m, cue=c)
                for m in range(3)
                for c in ["names", "messages", "algorithm", "runtime"]
            ],
            dLie="same order as DP",
            direct=[
                dict(model_slot=m, left=i, right=j)
                for m in range(3)
                for i, j in itertools.combinations(["names", "messages", "algorithm", "runtime"], 2)
            ],
            HB=[0, 1, 2],
        ),
        limitations=[
            "Simulation coverage is limited to declared scenarios, not all distributions.",
            "Bootstrap samples use fixed reproducible stratified resampling grids; programs, not trials, are resampled.",
            "Hoeffding guard is a conservative candidate, not silently adopted in place of architecture14.2 bootstrap.",
            "Five clean cases cannot estimate cue penalties or covariance. Synthetic cue effects are assumptions, not observed model effects.",
        ],
        capability_precision_cost=[
            dict(
                programs=n,
                worst_case_wilson95_width=wilson(n // 2, n)[1] - wilson(n // 2, n)[0],
                extra_model_episodes=3 * (n - 5),
                extra_projected_seconds=3 * (n - 5) * costs["median_episode_seconds"],
            )
            for n in settings["capability_counts"]
        ],
    )
    save("STATISTICS_AND_SIZING.json", report)
    return report
