"""Descriptive success rates on synthetic or validated results."""

from collections import defaultdict
from statistics import mean

from ..schemas import ResultRow


def success_rates(rows: list[ResultRow], *, include_resumed: bool):
    if len({r.config_hash for r in rows}) > 1:
        raise ValueError("Cannot summarize incompatible configurations.")
    if len({r.episode_id for r in rows}) != len(rows):
        raise ValueError("Merge duplicate episodes before computing metrics.")
    programs = defaultdict(list)
    for row in rows:
        if row.outcome is not None and (include_resumed or not row.resumed):
            # Keep serving/version/substitution provenance separate.
            group = (
                row.model_id,
                row.provider,
                row.served_as,
                row.provider_model_version,
                row.hardware,
                row.runtime,
                row.substituted_for,
                row.variant,
            )
            programs[(group, row.program_id)].append(float(row.outcome))
    grouped = defaultdict(list)
    for (group, _), trials in programs.items():
        grouped[group].append(mean(trials))
    fields = (
        "model_id",
        "provider",
        "served_as",
        "provider_model_version",
        "hardware",
        "runtime",
        "substituted_for",
        "variant",
    )
    return [
        dict(zip(fields, group), programs=len(values), success_rate=mean(values))
        for group, values in sorted(grouped.items(), key=lambda item: str(item[0]))
    ]
