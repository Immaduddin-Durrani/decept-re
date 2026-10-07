"""Unfrozen synthetic power sanity check for a stated Bernoulli scenario."""

import argparse
import json

import numpy as np

from ..config import load_config
from ..paths import config_path
from ..orchestration.storage import atomic_json
from .bootstrap import cluster_interval


def power_sanity(settings, *, programs, trials, baseline_rate, penalty, simulations, seed):
    for value in (programs, trials, simulations):
        if type(value) is not int or value <= 0:
            raise ValueError("Counts must be positive integers.")
    if not (0 <= baseline_rate <= 1 and 0 <= baseline_rate - penalty <= 1):
        raise ValueError("Baseline and misleading-arm probabilities must lie in [0,1].")
    rng = np.random.default_rng(seed)
    detected = covered = 0
    widths = []
    for _ in range(simulations):
        baseline = rng.binomial(trials, baseline_rate, programs) / trials
        misleading = rng.binomial(trials, baseline_rate - penalty, programs) / trials
        interval = cluster_interval((baseline - misleading).tolist(), settings)
        detected += interval["ci_low"] > 0 or interval["ci_high"] < 0
        covered += interval["ci_low"] <= penalty <= interval["ci_high"]
        widths.append(interval["ci_high"] - interval["ci_low"])
    fraction = detected / simulations
    return {
        "schema_version": 1,
        "synthetic_only": True,
        "frozen": False,
        "scenario": "Independent Bernoulli trials/arms with homogeneous program difficulty",
        "limitation": "Omits program heterogeneity and within-program correlation; replace with pilot-informed scenarios before freeze.",
        "programs": programs,
        "trials": trials,
        "baseline_rate": baseline_rate,
        "penalty": penalty,
        "simulations": simulations,
        "simulation_seed": seed,
        "analysis_settings": settings.model_dump(mode="json"),
        "fraction_intervals_excluding_zero": fraction,
        "monte_carlo_standard_error": float(np.sqrt(fraction * (1 - fraction) / simulations)),
        "coverage_fraction": covered / simulations,
        "mean_interval_width": float(np.mean(widths)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="configs/base.yaml")
    parser.add_argument("--hardware", default="configs/hardware/mock.yaml")
    parser.add_argument("--model", default="configs/models/mock.yaml")
    parser.add_argument("--experiment", default="configs/experiment/foundation_mock.yaml")
    parser.add_argument("--programs", type=int, required=True)
    parser.add_argument("--trials", type=int, required=True)
    parser.add_argument("--baseline-rate", type=float, required=True)
    parser.add_argument("--penalty", type=float, required=True)
    parser.add_argument("--simulations", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        settings = load_config(
            config_path(args.base),
            hardware=config_path(args.hardware),
            model=config_path(args.model),
            experiment=config_path(args.experiment),
        ).config.analysis
        output = config_path(args.output)
        if output.exists():
            raise ValueError("Choose a new report artifact.")
        report = power_sanity(
            settings,
            programs=args.programs,
            trials=args.trials,
            baseline_rate=args.baseline_rate,
            penalty=args.penalty,
            simulations=args.simulations,
            seed=args.seed,
        )
        atomic_json(output, report)
        print(
            json.dumps(
                {
                    "synthetic_only": True,
                    "fraction_intervals_excluding_zero": report[
                        "fraction_intervals_excluding_zero"
                    ],
                }
            )
        )
    except (OSError, ValueError):
        parser.exit(
            1, "Power sanity check failed; check counts, probabilities, seed and output path.\n"
        )


if __name__ == "__main__":
    main()
