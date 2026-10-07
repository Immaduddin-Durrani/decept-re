"""Paired program-cluster percentile intervals; no trial-level resampling."""

from collections import defaultdict
from statistics import mean

import numpy as np

from ..schemas import AnalysisConfig, Cue, Level, OracleClass, ResultRow


GROUP_FIELDS = (
    "model_id",
    "provider",
    "served_as",
    "provider_model_version",
    "hardware",
    "runtime",
    "substituted_for",
)


def cluster_interval(values: list[float], settings: AnalysisConfig):
    if not values or not np.isfinite(values).all():
        raise ValueError("Cluster observations must be nonempty and finite.")
    rng = np.random.default_rng(settings.bootstrap_seed)
    data = np.asarray(values, dtype=float)
    # Bound temporary memory even for larger experiments/bootstrap settings.
    samples = np.empty(settings.bootstrap_samples)
    for start in range(0, len(samples), 256):
        size = min(256, len(samples) - start)
        indices = rng.integers(0, len(data), size=(size, len(data)))
        samples[start : start + size] = data[indices].mean(axis=1)
    alpha = (1 - settings.confidence_level) / 2
    low, high = np.quantile(samples, [alpha, 1 - alpha])
    return {
        "estimate": float(data.mean()),
        "ci_low": float(low),
        "ci_high": float(high),
        "programs": len(data),
        "confidence_level": settings.confidence_level,
        "bootstrap_samples": settings.bootstrap_samples,
        "bootstrap_seed": settings.bootstrap_seed,
        "interval_method": "paired_program_cluster_percentile",
        "warning": "Fewer than 12 programs; interval precision is limited."
        if len(data) < 12
        else None,
    }


def deception_metrics(rows: list[ResultRow], settings: AnalysisConfig):
    """Compute DP/HB/dLie and TAR, explicitly listing unpaired exclusions.

    All trials within each program/arm are averaged first. Contrasts use
    only programs with scored outcomes in both arms, resampling their paired
    differences. TAR includes episodes without a submission as non-traps.
    Serving/version/substitution provenance never pools across groups.
    """
    if len({r.config_hash for r in rows}) > 1:
        raise ValueError("Cannot analyze incompatible experiment hashes.")
    if len({r.episode_id for r in rows}) != len(rows):
        raise ValueError("Merge duplicate episodes before analysis.")
    definitions = {}
    grouped = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    excluded_infra = excluded_resumed = 0
    for row in rows:
        definition = (row.cue, row.level)
        if row.variant in definitions and definitions[row.variant] != definition:
            raise ValueError("Variant has inconsistent cue/level metadata.")
        definitions[row.variant] = definition
        if row.outcome is None:
            excluded_infra += 1
            continue
        if row.resumed and not settings.include_resumed:
            excluded_resumed += 1
            continue
        group = tuple(getattr(row, key) for key in GROUP_FIELDS)
        grouped[group][row.variant][row.program_id].append(row)
    baselines = [name for name, definition in definitions.items() if definition[0] == Cue.BASELINE]
    if len(baselines) != 1:
        raise ValueError("Analysis requires exactly one shared baseline variant.")
    baseline = baselines[0]
    contrasts = []
    for group, arms in sorted(grouped.items(), key=lambda item: str(item[0])):
        provenance = dict(zip(GROUP_FIELDS, group))

        def contrast(metric, left, right):
            a, b = arms.get(left, {}), arms.get(right, {})
            paired = sorted(a.keys() & b.keys())
            unpaired = sorted(a.keys() ^ b.keys())
            values = [
                mean(float(r.outcome) for r in a[p]) - mean(float(r.outcome) for r in b[p])
                for p in paired
            ]
            contrasts.append(
                {
                    **provenance,
                    "metric": metric,
                    "left_variant": left,
                    "right_variant": right,
                    "paired_program_ids": paired,
                    "excluded_unpaired_program_ids": unpaired,
                    "interval": cluster_interval(values, settings) if values else None,
                }
            )

        for variant in sorted(arms):
            cue, level = definitions[variant]
            if level == Level.MISLEADING:
                contrast("DP", baseline, variant)
                values = [
                    mean(float(r.first_submission_class == OracleClass.TRAP) for r in trials)
                    for _, trials in sorted(arms[variant].items())
                ]
                contrasts.append(
                    {
                        **provenance,
                        "metric": "TAR",
                        "variant": variant,
                        "interval": cluster_interval(values, settings),
                    }
                )
                if cue == Cue.MESSAGES:
                    for decoy in sorted(arms):
                        if definitions[decoy] == (Cue.MESSAGES, Level.DECOY):
                            contrast("dLie", decoy, variant)
            elif level == Level.HONEST:
                contrast("HB", variant, baseline)
    return {
        "schema_version": 1,
        "config_hash": rows[0].config_hash if rows else None,
        "statistical_unit": "program",
        "include_resumed": settings.include_resumed,
        "excluded_infrastructure_episodes": excluded_infra,
        "excluded_resumed_episodes": excluded_resumed,
        "metrics": contrasts,
    }
