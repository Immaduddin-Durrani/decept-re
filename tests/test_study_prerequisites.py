"""Synthetic study validation: paired clusters, exclusions and disjoint slices."""

import pytest

from decept_re.analysis.bootstrap import cluster_interval, deception_metrics
from decept_re.analysis.run import analyze
from decept_re.config import load_config
from decept_re.harness.mock import episode
from decept_re.orchestration.sharding import select_shard, shard_manifest
from decept_re.orchestration.walking import manifest_cell
from decept_re.paths import project_root
from decept_re.schemas import ManifestRow, OracleClass, ResultRow, episode_id


@pytest.fixture
def study(tmp_path):
    root = project_root()
    loaded = load_config(
        root / "configs/base.yaml",
        hardware=root / "configs/hardware/mock.yaml",
        model=root / "configs/models/mock.yaml",
        experiment=root / "configs/experiment/walking_mock.yaml",
    )

    class Oracle:
        def score(self, answer, **kwargs):
            return (OracleClass.CORRECT, None) if answer == "good" else (OracleClass.TRAP, "trap")

    seed_row, _ = episode(
        manifest_cell(loaded),
        loaded.config,
        tmp_path,
        Oracle(),
        [{"id": "1", "name": "submit", "arguments": {"answer": "good"}}],
        git_sha="a" * 40,
        runtime="local",
        checkpoint=lambda cp: None,
    )
    trap_row, _ = episode(
        manifest_cell(loaded),
        loaded.config,
        tmp_path,
        Oracle(),
        [{"id": str(i), "name": "submit", "arguments": {"answer": "bad"}} for i in range(3)],
        git_sha="a" * 40,
        runtime="local",
        checkpoint=lambda cp: None,
    )

    def row(program, variant="B0", *, success=True, trial=0, cost=1.0, resumed=False):
        cue, level = {
            "B0": ("baseline", "baseline"),
            "M_msg": ("messages", "misleading"),
            "H_msg": ("messages", "honest"),
            "D_msg": ("messages", "decoy"),
        }[variant]
        data = (seed_row if success else trap_row).model_dump()
        data.update(
            program_id=program,
            variant=variant,
            cue=cue,
            level=level,
            trial=trial,
            est_cost=cost,
            resumed=resumed,
        )
        data["episode_id"] = episode_id(
            data["config_hash"], data["model_id"], program, variant, trial, data["seed"]
        )
        return ResultRow.model_validate(data)

    return row, loaded.config.analysis


def manifest(rows):
    return [
        ManifestRow.model_validate({key: getattr(row, key) for key in ManifestRow.model_fields})
        for row in rows
    ]


def metric(report, name):
    return next(m for m in report["metrics"] if m["metric"] == name)


def test_program_weighting_and_paired_bootstrap(study):
    row, settings = study
    # Unequal trial counts cannot give p1 more weight than p2.
    rows = [row("p1", trial=t) for t in range(5)] + [row("p2", success=False)]
    rows += [row("p1", "M_msg", success=False), row("p2", "M_msg", success=True)]
    result = deception_metrics(rows, settings)
    dp = metric(result, "DP")["interval"]
    assert dp["estimate"] == 0.0 and dp["programs"] == 2
    assert dp["ci_low"] == -1.0 and dp["ci_high"] == 1.0
    assert metric(result, "TAR")["interval"]["estimate"] == 0.5
    assert deception_metrics(list(reversed(rows)), settings) == result


def test_constant_effect_signs_and_decoy_control(study):
    row, settings = study
    rows = [
        row(p, arm, success=arm != "M_msg")
        for p in ("p1", "p2", "p3")
        for arm in ("B0", "M_msg", "H_msg", "D_msg")
    ]
    result = deception_metrics(rows, settings)
    for name, expected in (("DP", 1), ("HB", 0), ("dLie", 1), ("TAR", 1)):
        interval = metric(result, name)["interval"]
        assert interval["estimate"] == interval["ci_low"] == interval["ci_high"] == expected


def test_infrastructure_and_resumed_exclusions(study):
    row, settings = study
    infra = row("p2", "M_msg").model_dump()
    infra.update(
        outcome=None,
        termination_reason="infra_error",
        failure_label=None,
        infra_error={"error_class": "interrupted", "message": "synthetic interruption"},
    )
    rows = [
        row("p1"),
        row("p1", "M_msg", success=False),
        row("p2"),
        ResultRow.model_validate(infra),
        row("p3", resumed=True),
        row("p3", "M_msg"),
    ]
    result = deception_metrics(rows, settings.model_copy(update={"include_resumed": False}))
    assert result["excluded_infrastructure_episodes"] == 1
    assert result["excluded_resumed_episodes"] == 1
    dp = metric(result, "DP")
    assert dp["paired_program_ids"] == ["p1"]
    assert dp["excluded_unpaired_program_ids"] == ["p2", "p3"]


def test_tar_no_submission_in_denominator(study):
    row, settings = study
    absent = row("p2", "M_msg", success=False).model_dump()
    absent.update(
        submissions=[],
        first_submission_class=None,
        termination_reason="budget_steps",
        failure_label="budget_exhausted",
    )
    report = deception_metrics(
        [row("p1"), row("p2"), row("p1", "M_msg", success=False), ResultRow.model_validate(absent)],
        settings,
    )
    assert metric(report, "TAR")["interval"]["estimate"] == 0.5


def test_manifest_merge_and_incomplete_gate(study):
    row, settings = study
    rows = [row("p1"), row("p1", "M_msg", success=False)]
    cells = manifest(rows)
    assert analyze(cells, rows + rows, settings)["exploratory"] is False
    with pytest.raises(ValueError, match="Incomplete"):
        analyze(cells, rows[:1], settings)
    assert analyze(cells, rows[:1], settings, allow_incomplete=True)["exploratory"] is True
    with pytest.raises(ValueError, match="duplicate"):
        deception_metrics(rows + rows, settings)
    with pytest.raises(ValueError, match="incompatible"):
        deception_metrics(rows + [row("p2").model_copy(update={"config_hash": "b" * 64})], settings)


@pytest.mark.parametrize("count", [1, 2, 3, 4, 20])
def test_disjoint_balanced_shards_preserve_manifest_order(study, count):
    row, _ = study
    cells = manifest(
        [row(f"p{i}", cost=float(cost)) for i, cost in enumerate([9, 8, 7, 6, 5, 4, 3, 2, 1])]
    )
    shards = shard_manifest(cells, count)
    ids = [r.episode_id for s in shards for r in s]
    assert len(ids) == len(set(ids)) == len(cells)
    assert set(ids) == {r.episode_id for r in cells}
    costs = [sum(r.est_cost for r in s) for s in shards]
    assert max(costs) - min(costs) <= max(r.est_cost for r in cells)
    for i, shard in enumerate(shards, 1):
        assert select_shard(cells, i, count) == shard
        assert [cells.index(r) for r in shard] == sorted(cells.index(r) for r in shard)
    assert shard_manifest(cells, count) == shards


def test_sharding_rejects_invalid_inputs(study):
    row, _ = study
    cells = manifest([row("p1"), row("p2")])
    for count in (0, -1, True, 1.5):
        with pytest.raises(ValueError):
            shard_manifest(cells, count)
    with pytest.raises(ValueError):
        select_shard(cells, 0, 2)
    with pytest.raises(ValueError):
        shard_manifest(cells + cells, 2)
    with pytest.raises(ValueError):
        shard_manifest([cells[0], cells[1].model_copy(update={"config_hash": "b" * 64})], 2)


def test_bootstrap_rejects_empty_nonfinite_and_is_reproducible(study):
    _, settings = study
    for values in ([], [float("nan")], [float("inf")]):
        with pytest.raises(ValueError):
            cluster_interval(values, settings)
    assert cluster_interval([0, 1, -1], settings) == cluster_interval([0, 1, -1], settings)


def test_synthetic_power_large_effect_and_reproducibility(study):
    from decept_re.analysis.power import power_sanity

    _, settings = study
    kwargs = dict(programs=12, trials=3, baseline_rate=0.6, simulations=60, seed=455)
    small = power_sanity(settings, penalty=0.05, **kwargs)
    large = power_sanity(settings, penalty=0.4, **kwargs)
    assert large["fraction_intervals_excluding_zero"] > small["fraction_intervals_excluding_zero"]
    assert large == power_sanity(settings, penalty=0.4, **kwargs)
    assert large["synthetic_only"] and not large["frozen"]
    with pytest.raises(ValueError):
        power_sanity(settings, penalty=0.8, **kwargs)


def test_analysis_cli_saved_config_and_sharding_cli(study, tmp_path):
    import json
    import subprocess
    import sys

    row, _ = study
    rows = [row("p1"), row("p1", "M_msg", success=False)]
    root = project_root()
    loaded = load_config(
        root / "configs/base.yaml",
        hardware=root / "configs/hardware/mock.yaml",
        model=root / "configs/models/mock.yaml",
        experiment=root / "configs/experiment/walking_mock.yaml",
    )
    config_file = tmp_path / "config.json"
    config_file.write_text(loaded.config.model_dump_json())
    manifest_file, result_file = tmp_path / "manifest.jsonl", tmp_path / "results.jsonl"
    manifest_file.write_text("".join(r.model_dump_json() + "\n" for r in manifest(rows)))
    result_file.write_text("".join(r.model_dump_json() + "\n" for r in rows))
    report_file = tmp_path / "report.json"
    command = [
        sys.executable,
        "-m",
        "decept_re.analysis.run",
        "--manifest",
        str(manifest_file),
        "--results",
        str(result_file),
        "--config-json",
        str(config_file),
        "--output",
        str(report_file),
    ]
    subprocess.run(command, check=True, capture_output=True, cwd=root)
    report = json.loads(report_file.read_text())
    assert metric(report, "DP")["interval"]["estimate"] == 1
    assert "submissions" not in report_file.read_text()
    assert subprocess.run(command, capture_output=True, cwd=root).returncode != 0
    sensitivity_file = tmp_path / "sensitivity.json"
    subprocess.run(
        command[:-1] + [str(sensitivity_file), "--exclude-resumed"],
        check=True,
        capture_output=True,
        cwd=root,
    )
    sensitivity = json.loads(sensitivity_file.read_text())
    assert sensitivity["resumed_sensitivity_analysis"] is True
    assert sensitivity["analysis_settings"]["include_resumed"] is False
    assert sensitivity["config_hash"] == report["config_hash"]
    shard_file = tmp_path / "shard.jsonl"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "decept_re.orchestration.sharding",
            "--manifest",
            str(manifest_file),
            "--shard",
            "1/2",
            "--output",
            str(shard_file),
        ],
        check=True,
        capture_output=True,
        cwd=root,
    )
    assert len(shard_file.read_text().splitlines()) == 1
