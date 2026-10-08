"""Measured calibration costs must not treat infrastructure as model outcomes."""

from types import SimpleNamespace

from decept_re.analysis.pilot_cost import estimate


def row(name, wall, tokens, *, outcome=True, infra=None):
    return SimpleNamespace(
        episode_id=name,
        wall_s=wall,
        tokens_in=tokens,
        tokens_out=0,
        outcome=outcome,
        infra_error=infra,
    )


def test_measured_workload_scaling_excludes_infra_and_keeps_model_failures():
    rows = [
        row("correct", 100, 1000),
        row("wrong", 200, 2000, outcome=False),
        row("infra", 900, 9000, outcome=None, infra="timeout"),
    ]
    report = estimate(
        rows,
        {"correct": 20, "wrong": 40, "infra": 900},
        [{"programs": 15, "conditions": 10, "models": 3, "trials": 2}],
        workers=2,
        reserve_minutes=15,
        setup_seconds=1600,
    )
    assert report["completed_model_outcomes"] == 2
    assert report["success_rate"] == 0.5
    assert report["excluded_infrastructure_rows"] == 1
    assert report["mean_episode_plus_boot_seconds"] == 180
    plan = report["plans"][0]
    assert plan["evaluation_episodes"] == 900
    assert plan["estimated_tokens"] == 1350000
    assert plan["episode_worker_hours"] == 45
    assert plan["ideal_episode_wall_hours"] == 22.5
    assert report["measured_pilot_setup_seconds"] == 1600


def test_failure_before_episodes_never_invents_cost_measurements():
    report = estimate(
        [],
        {},
        [{"programs": 12, "conditions": 10, "models": 3, "trials": 3}],
        workers=2,
        reserve_minutes=15,
    )
    assert report["status"] == "insufficient_completed_episodes"
    assert report["plans"][0]["evaluation_episodes"] == 1080
    assert report["plans"][0]["estimated_tokens"] is None
    assert report["plans"][0]["ideal_episode_wall_hours"] is None


def test_missing_boot_measurements_do_not_invent_episode_wall_cost():
    report = estimate([row("one", 100, 1000)], {}, [], workers=2, reserve_minutes=15)
    assert report["mean_agent_wall_seconds"] == 100
    assert report["mean_episode_plus_boot_seconds"] is None
