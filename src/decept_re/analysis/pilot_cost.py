"""Descriptive, explicitly conditional workload estimates from completed pilot rows."""

import statistics


def estimate(rows, boot_seconds, plans, *, workers, reserve_minutes, setup_seconds=None):
    valid = [row for row in rows if row.outcome is not None and row.infra_error is None]
    timed = [row for row in valid if row.episode_id in boot_seconds]
    mean_wall = statistics.mean(row.wall_s for row in valid) if valid else None
    mean_tokens = (
        statistics.mean(row.tokens_in + row.tokens_out for row in valid) if valid else None
    )
    mean_episode = (
        statistics.mean(row.wall_s + boot_seconds[row.episode_id] for row in timed)
        if timed
        else None
    )
    estimates = []
    for plan in plans:
        episodes = plan["programs"] * plan["conditions"] * plan["models"] * plan["trials"]
        work = episodes * mean_episode if mean_episode is not None else None
        estimates.append(
            {
                **plan,
                "evaluation_episodes": episodes,
                "estimated_tokens": episodes * mean_tokens if mean_tokens is not None else None,
                "episode_worker_hours": work / 3600 if work is not None else None,
                "ideal_episode_wall_hours": work / workers / 3600
                if work is not None and workers
                else None,
            }
        )
    return {
        "schema_version": 1,
        "status": "estimated" if timed else "insufficient_completed_episodes",
        "completed_model_outcomes": len(valid),
        "success_rate": sum(bool(row.outcome) for row in valid) / len(valid) if valid else None,
        "excluded_infrastructure_rows": len(rows) - len(valid),
        "episodes_with_boot_timings": len(timed),
        "mean_agent_wall_seconds": mean_wall,
        "mean_episode_plus_boot_seconds": mean_episode,
        "mean_tokens_per_episode": mean_tokens,
        "measured_pilot_setup_seconds": setup_seconds,
        "configured_workers": workers,
        "reserve_minutes_per_session": reserve_minutes,
        "plans": estimates,
        "limitations": [
            "Illustrative workload scaling of this one pilot model/hardware, not measured other-model performance.",
            "No quota charge prediction: ideal wall time excludes setup, queue imbalance, cleanup and session reserves.",
            "Capability runs, reruns and extensions require separate budgeting; evaluation plans are not frozen.",
            "Pilot rows are calibration only and never enter confirmatory study estimates.",
        ],
    }
