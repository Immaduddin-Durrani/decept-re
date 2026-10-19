"""Exact coverage, paired inference, provenance and bounded CPU-only smoke checks."""

import copy
import itertools
import json
import math
import os
from pathlib import Path
import sys
import time
import subprocess
import pytest
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import statistical_repair_math as stats
import statistical_repair_sim as simulation
import statistical_repair_intake as intake
import statistical_repair as runner

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("n", [1, 2, 5, 10, 50])
@pytest.mark.parametrize("family", [1, 5, 18])
def test_exact_binomial_coverage_and_multiplicity(n, family):
    k = np.arange(n + 1)
    low, high = stats.kl_interval(2 * k / n - 1, n, family)
    for p in np.linspace(0, 1, 21):
        probability = np.array([math.comb(n, int(j)) * p**j * (1-p)**(n-j) for j in k])
        covered = (low <= 2*p-1+1e-12) & (high >= 2*p-1-1e-12)
        coverage = probability[covered].sum()
        assert coverage >= 1-0.05/family-1e-12
        assert coverage**family >= 0.95-1e-12


@pytest.mark.parametrize("bounded", [False, True])
def test_exact_nonidentical_independent_programs(bounded):
    probabilities = np.array([0.03, 0.2, 0.7, 0.96])
    supports = np.array([[0, .2], [.1, .8], [.4, 1], [.15, .7]]) if bounded else np.tile([0, 1], (4, 1))
    target = np.mean((1-probabilities)*supports[:, 0] + probabilities*supports[:, 1])
    coverage = 0
    for pattern in itertools.product([0, 1], repeat=4):
        pattern = np.array(pattern)
        observations = supports[np.arange(4), pattern]
        weight = np.prod(np.where(pattern, probabilities, 1-probabilities))
        low, high = stats.kl_interval(2*observations.mean()-1, 4, 1)
        coverage += weight * bool(low <= 2*target-1 <= high)
    assert coverage >= .95-1e-12


def test_kl_endpoints_outward_nonzero_and_tighter_than_hoeffding():
    mean = np.linspace(-1, 1, 101)
    for n in [12, 30, 160]:
        low, high = stats.kl_interval(mean, n, 12)
        radius = math.sqrt(2*math.log(480)/n)
        assert np.all(low <= mean) and np.all(high >= mean)
        assert np.all(high > low)
        assert np.all(low >= np.maximum(-1, mean-radius)-1e-12)
        assert np.all(high <= np.minimum(1, mean+radius)+1e-12)
    assert np.isinf(stats.bernoulli_kl(0, 1))
    assert stats.bernoulli_kl(0, 0) == 0
    assert stats.bernoulli_kl(1, 1) == 0


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -0.1, 1.1])
def test_invalid_kl_data_rejected(value):
    with pytest.raises(ValueError):
        stats.bernoulli_kl(value, .5)
    with pytest.raises(ValueError):
        stats.bernoulli_kl(.5, value)


@pytest.mark.parametrize("n,family", [(0,1),(1,0),(True,1),(1.5,1),(1,False)])
def test_invalid_counts_rejected(n, family):
    with pytest.raises(ValueError):
        stats.kl_interval(0, n, family)


def test_fast_lattice_matches_general_interval_and_rejects_off_grid():
    rng = np.random.default_rng(8)
    for n, trials, family in [(7, 3, 12), (30, 2, 18)]:
        x = rng.integers(-trials, trials+1, (8, n, family))/trials
        actual = stats.lookup_intervals(x, stats.lattice_table(n, trials, family, .05), n, trials)
        expected = stats.intervals(x, family)
        for method in expected:
            for a, b in zip(actual[method], expected[method]):
                np.testing.assert_allclose(a, b, rtol=0, atol=2e-12)
        with pytest.raises(ValueError, match="lattice"):
            stats.lookup_intervals(np.full_like(x, .123456), stats.lattice_table(n, trials, family, .05), n, trials)


def test_paired_difference_order_and_shared_baseline():
    x = np.zeros((1, 2, 3, 10))
    x[:, :, :, 0] = 1
    x[:, :, :, 1] = .75
    for cue in range(4):
        x[:, :, :, 2+2*cue] = .1*cue
        x[:, :, :, 3+2*cue] = .5
    d = stats.differences(x)
    np.testing.assert_allclose(d["DP"][0,0,:4], [1,.9,.8,.7])
    np.testing.assert_allclose(d["dLie"][0,0,:4], [.5,.4,.3,.2])
    np.testing.assert_allclose(d["direct"][0,0,:6], [.1,.2,.3,.1,.2,.1])
    np.testing.assert_allclose(d["HB"], -.25)


def test_synthetic_truth_and_no_false_h1_targets_at_null():
    for models in [2, 3]:
        t = stats.truth("homogeneous_null", 15, 2, models, [.8]*models)
        assert all(np.allclose(v, 0) for v in t.values())
        t = stats.truth("clean_rate_anchored_effect", 30, 2, models, [.8]*models)
        np.testing.assert_allclose(t["DP"], .25, atol=1e-12)


@pytest.fixture
def settings():
    return runner.load(ROOT / runner.CONFIG)


def test_actual_intake_preserves_na_and_measured_rosters(settings):
    sources = {}
    for label, path in settings["inputs"].items():
        source, pins = intake.intake(ROOT / path, label, verify_history=False)
        sources[label] = source
        assert pins
    assert [p["successes"] for p in sources["previous_low"]["profiles"]] == [3,0,5]
    assert [p["successes"] for p in sources["current_high"]["profiles"]] == [5,5]
    assumed = intake.roster_source(sources["previous_low"], sources["current_high"], runner.load(ROOT / settings["roster_disposition"]))
    assert assumed["assumptions_only"] is True
    step = assumed["profiles"][-1]
    assert step["current_settings_observed_programs"] == 0
    assert step["current_settings_observed_successes"] is None
    assert "successes" not in step


def test_sequential_input_evaluator_smoke_power_and_no_forced_design(settings):
    s = copy.deepcopy(settings)
    s.update(program_counts=[15], trials=[2], simulations=16)
    source = dict(label="mock", profiles=[{}, {}, {}], anchor=[.8]*3, lower_anchor=[.6]*3, episode_seconds=1800)
    saved = {}
    result = simulation.evaluate(s, source, lambda name, value: saved.update({name:value}), lambda *a,**k:None, time.monotonic()+60)
    assert len(result["reports"]) == len(s["scenarios"])*2
    assert result["synthetic_only"] and not result["study_ready"]
    assert result["recommended_candidate"] is None
    assert result["candidates"][0]["episodes"] == 15*2*10*3
    ordered = next(r for r in result["reports"] if r["scenario"] == "ordered_effects")
    direct = ordered["families"]["direct"]
    assert direct["meaningful_contrast_power_wilson_lower_min"] <= direct["meaningful_contrast_power_min"] <= direct["meaningful_contrast_power"]
    assert len(direct["per_contrast_directional_power"]) == 18


def test_deadline_keeps_partial_and_cannot_recommend(settings):
    s = copy.deepcopy(settings)
    s.update(program_counts=[15], trials=[2], simulations=16)
    source = dict(label="mock", profiles=[{},{}], anchor=[.8,.8], lower_anchor=[.6,.6])
    saved = {}
    with pytest.raises(TimeoutError):
        simulation.evaluate(s, source, lambda n,v:saved.update({n:v}), lambda *a,**k:None, time.monotonic())
    assert saved["PARTIAL.json"]["status"] == "incomplete_time_limit"
    assert "RESULT.json" not in saved


def test_unreviewed_parallelism_refused(settings):
    runner.validate_settings(settings)
    settings["workers"] = 8
    with pytest.raises(ValueError):
        runner.validate_settings(settings)


@pytest.mark.skipif(os.name != "nt", reason="Qualified local execution is Windows")
def test_three_cpu_workers_share_one_memory_job_and_export_results(tmp_path):
    from statistical_repair_limits import CalculationJob

    env = {k:os.environ[k] for k in ("SYSTEMROOT","WINDIR","TEMP","TMP") if k in os.environ}
    env.update(OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1")
    job = CalculationJob(1610612736, 60, 3)
    process = None
    try:
        with (tmp_path / "OUTPUT.log").open("wb") as log:
            process = subprocess.Popen([sys.executable,"-B",str(Path(__file__).with_name("statistical_repair_smoke.py")),str(tmp_path)],env=env,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
            job.assign(process)
            (tmp_path / "OWNED_JOB.json").write_text("{}")
            assert process.wait(timeout=60) == 0, (tmp_path / "OUTPUT.log").read_text()
        assert 0 < job.peak_committed_bytes() < 1610612736
        result = runner.load(tmp_path / "SMOKE.json")
        assert len(result["inputs"]) == 3 and result["model_api_calls"] == result["vm_launches"] == 0
    finally:
        job.close()
        if process is not None and process.poll() is None:
            process.wait(timeout=10)
