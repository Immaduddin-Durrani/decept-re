"""Offline qualification tests: no real guest, compiler, credentials or model calls."""

import copy
from pathlib import Path
from types import SimpleNamespace
import sys
import time
import pytest
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import qualification_pipeline as pipeline
import qualification_statistics as stats
import qualification_runtime as runtime

ROOT = Path(__file__).resolve().parents[2]
PARENT = pipeline.sealed_plan(ROOT / pipeline.INTEGRATION / "PLAN.json")
runtime.imports(Path(PARENT["code_root"]), ROOT)


def test_h1_requires_same_model_not_four_cherry_picked_bounds():
    bounds = np.array([[1, 1, 1, -1], [-1, 1, 1, 1], [1, -1, 1, 1.0]])
    assert not stats.h1_positive(bounds.reshape(-1)).any()
    bounds[1, 0] = 1
    assert stats.h1_positive(bounds.reshape(-1)).tolist() == [False, True, False]


def test_shared_baseline_direct_pairs_and_honest_contrasts():
    arms = np.full((12, 3, 10), 0.8)
    arms[:, :, 2] = 0.2
    arms[:, :, 4] = 0.5
    arms[:, :, 6] = 0.6
    arms[:, :, 8] = 0.7
    contrasts = stats.differences(arms)
    assert {k: x.shape[1] for k, x in contrasts.items()} == stats.FAMILIES
    assert np.allclose(contrasts["DP"][:, 0], 0.6)
    assert np.allclose(contrasts["direct"][:, 0], 0.3)
    assert np.allclose(contrasts["HB"], 0)
    arms[0, 0, 0] = np.nan
    with pytest.raises(ValueError):
        stats.differences(arms)


def test_resampling_keeps_program_template_mass_and_shared_clusters():
    w = stats.bootstrap_weights(12, 1000, 37)
    assert np.allclose(w.sum(1), 1)
    for t in range(5):
        assert np.allclose(w[:, np.arange(12) % 5 == t].sum(1), sum(np.arange(12) % 5 == t) / 12)
    assert np.array_equal(w, stats.bootstrap_weights(12, 1000, 37))


def test_guard_widens_not_narrows_bootstrap_and_retains_boundary_uncertainty():
    w = stats.bootstrap_weights(12, 1000, 5)
    result = stats.intervals(np.zeros((12, 12)), w, 12)
    low, high = result["paired_stratified_program_percentile"]
    gl, gh = result["hoeffding_guarded_percentile"]
    assert np.allclose(low, 0) and np.allclose(high, 0)
    assert np.all(gl <= low) and np.all(gh >= high)
    assert np.all(gl < -0.1) and np.all(gh > 0.1)


@pytest.mark.parametrize(
    "count,status",
    [
        (0, "floor_review"),
        (1, "eligible_prescreen"),
        (4, "eligible_prescreen"),
        (5, "ceiling_review"),
    ],
)
def test_predeclared_midcap_screen_and_uncertainty(count, status):
    rows = [
        dict(model="m", program_id=str(i), outcome=i < count, infra_error=None) for i in range(5)
    ]
    result = stats.eligibility(rows, ["m"])[0]
    assert result["status"] == status and result["successes"] == count
    assert result["wilson95"][1] - result["wilson95"][0] > 0.4
    rows[0]["infra_error"] = {"message": "synthetic transport failure"}
    rows[0]["outcome"] = None
    assert stats.eligibility(rows, ["m"])[0]["status"] == "incomplete_infrastructure"
    assert stats.eligibility(rows[:4], ["m"])[0]["status"] == "incomplete"


def test_disjoint_clean_and_reserved_sets_reject_history_and_overlap():
    p = [dict(program_id="new", seed=123)]
    history = dict(program_ids=["old"], seeds=[9])
    pipeline.assert_disjoint(p, history, [dict(program_id="reserved", seed=456)])
    for hist, reserved in [
        (dict(program_ids=["new"], seeds=[]), []),
        (dict(program_ids=[], seeds=[123]), []),
        (history, p),
    ]:
        with pytest.raises(ValueError):
            pipeline.assert_disjoint(p, hist, reserved)


def test_quota_requires_explicit_matching_plan_and_fresh_caps(tmp_path):
    plan = tmp_path / "PLAN.json"
    plan.write_text("{}")
    args = SimpleNamespace(output=tmp_path, plan=plan)
    value = dict(
        confirmed=True,
        plan_sha256=pipeline.SHA(plan),
        requests=360,
        tokens=3000000,
        quota_basis="user_confirmed_fresh_available_quota",
    )
    pipeline.SAVE(tmp_path / "AUTHORIZATION.json", value)
    pipeline.verify_authorization(args, {})
    for field, bad in [
        ("confirmed", False),
        ("requests", 359),
        ("tokens", 2999999),
        ("plan_sha256", "wrong"),
        ("quota_basis", "assumed"),
    ]:
        changed = dict(value)
        changed[field] = bad
        pipeline.SAVE(tmp_path / "AUTHORIZATION.json", changed)
        with pytest.raises(ValueError):
            pipeline.verify_authorization(args, {})


def test_finite_simulation_does_not_freeze_or_force_a_sample_size():
    config = pipeline.load(ROOT / pipeline.CONFIG)["statistics"]
    config = copy.deepcopy(config)
    config.update(program_counts=[12], trials=[2], simulations=8, bootstrap_samples=1000)
    reports = {}
    result = stats.validate_and_size(
        config,
        lambda name, value: reports.update({name: copy.deepcopy(value)}),
        lambda *a, **kw: None,
        time.monotonic() + 60,
        dict(
            median_episode_seconds=600,
            median_episode_tokens=100000,
            observed_clean_rates=[0.25, 0.5, 0.75],
        ),
    )
    assert result["status"] == "no_candidate_meets_predeclared_targets"
    assert result["recommended_candidate"] is None and result["estimator_adopted"] is False
    assert result["study_ready"] is False and len(result["reports"]) == 14
    assert reports["STATISTICS_PARTIAL.json"]["scenarios_completed"] == 7
    assert all(r["families"]["DP"]["monte_carlo_se"] >= 0 for r in result["reports"])
    with pytest.raises(TimeoutError):
        stats.validate_and_size(
            config, lambda *a: None, lambda *a, **kw: None, time.monotonic(), {}
        )


def test_drift_guard_does_not_issue_probe_or_retry():
    from decept_re.llm.local import AdapterStop

    class Fake:
        def __init__(self, tokens):
            self.previous_wire = ["actual request"]
            self.counter = lambda wire: 100
            self.tokens = tokens
            self.calls = 0

        def complete(self, *a, **kw):
            self.calls += 1
            return SimpleNamespace(tokens_in=self.tokens)

    cls = runtime.checked_client_class(Fake)
    ok = cls(164)
    ok.complete()
    assert ok.calls == 1
    bad = cls(165)
    with pytest.raises(AdapterStop):
        bad.complete()
    assert bad.calls == 1


def test_history_inventory_skips_unit_artifacts_and_keeps_hashes(tmp_path):
    pipeline.SAVE(
        tmp_path / "real/BUILD_RECORDS.json", [dict(program_id="p", seed=9, binary_sha256="a" * 64)]
    )
    pipeline.SAVE(tmp_path / "local-unit-checks/PLAN.json", dict(program_id="synthetic", seed=10))
    pipeline.SAVE(tmp_path / "real/PRIVATE_CONTROLS.json", dict(p=dict(answer="private-test-only")))
    result = pipeline.historical_inventory([tmp_path])
    assert result["program_ids"] == ["p"] and result["seeds"] == [9]
    assert len(result["answer_hashes"]) == 1 and len(result["files"]) == 2


def test_full_worker_runs_fifteen_cases_then_cleans_before_statistics(tmp_path, monkeypatch):
    from contextlib import contextmanager
    import threading
    import qualification_materials
    from decept_re.schemas import episode_id
    from decept_re.kaggle import local_linux, scaffold_context
    from decept_re.harness import agent
    import nim_b0_client

    settings = pipeline.load(ROOT / pipeline.CONFIG)
    serving = pipeline.sealed_plan(
        ROOT / "data/tier0-candidate-serving/runs/f0610e9154004ecfa7c2cea9256f9e09/PLAN.json"
    )
    step = pipeline.sealed_plan(
        ROOT / "data/tier0-step5-serving/runs/8f63f21666104b96b9712ec0618fc896/PLAN.json"
    )
    originals = serving["cases"] + step["cases"]
    templates = [
        "rolling_checksum",
        "lcg_key_schedule",
        "table_transform",
        "modular_constraints",
        "decode_compare",
    ]
    cases = []
    for i, template in enumerate(templates):
        for j in range(3):
            case = copy.deepcopy(originals[(i + j) % 3])
            cell = case["cell"]
            cell.update(program_id=f"unit-clean-{i}", seed=77700 + i, template=template)
            cell["episode_id"] = episode_id(
                cell["config_hash"], cell["model_id"], cell["program_id"], "B0", 0, cell["seed"]
            )
            case["label"] += f"-{i}"
            cases.append(case)
    plan = dict(
        limits=settings["budgets"],
        config=dict(budget_seconds=27000),
        cases=cases,
        clean_programs=[
            dict(program_id=f"unit-clean-{i}", seed=77700 + i, template=t)
            for i, t in enumerate(templates)
        ],
        environment=dict(
            environment_id="e" * 64,
            environment=dict(screened_base_hashes=dict(analysis="base", oracle="base")),
        ),
        protected_sha256={},
        registry={**serving["registry"], **step["registry"]},
        serving_evidence=["synthetic"],
        selected_models=[dict(model_id=c["config"]["model"]["model_id"]) for c in originals],
        eligibility_rules=settings["eligibility"],
        statistics=settings["statistics"],
        git_provenance=dict(commit="a" * 40),
    )
    path = tmp_path / "PLAN.json"
    pipeline.SAVE(path, plan)
    path.with_suffix(".sha256").write_text(pipeline.SHA(path))
    args = SimpleNamespace(plan=path, inputs=ROOT, root=Path(PARENT["code_root"]), output=tmp_path)
    images = {}
    seen = []
    instances = []

    class Campaign:
        def __init__(self, args, plan):
            self.out = tmp_path
            self.root = args.root
            self.plan = plan
            self.started = time.monotonic()
            self.live = {}
            self.image_paths = set()
            self.bases = {}
            self.stop = threading.Event()
            instances.append(self)

        def heartbeat(self):
            pass

        def event(self, *a, **kw):
            pass

        def need(self, *a):
            pass

        @contextmanager
        def phase(self, name):
            yield

        def image(self, name):
            p = tmp_path / name
            self.image_paths.add(p)
            return p

        def old_image(self, role, blob, name):
            return self.image(name), 0

        def candidate_image(self, role, blob, name):
            p = self.image(name)
            images[p] = blob
            return p, 0, {}

        def remove_image(self, path):
            self.image_paths.remove(path)

        @contextmanager
        def guest(self, role, path, name):
            assert len(self.live) < 2
            self.live[role] = True
            try:
                yield SimpleNamespace(blob=images[path]), {}
            finally:
                self.live.pop(role)

        def py(self, vm, code):
            return pipeline.hashlib.sha256(vm.blob).hexdigest()

    def build(c, programs):
        records = []
        controls = {}
        for p in programs:
            target = tmp_path / ("binary-" + p["program_id"])
            target.write_bytes(p["program_id"].encode())
            records.append(dict(**p, binary_path=target.name, binary_sha256=pipeline.SHA(target)))
            controls[p["program_id"]] = dict(answer="test-answer")
        pipeline.SAVE(tmp_path / "PRIVATE_CONTROLS.json", controls)
        return records

    class Client:
        def __init__(self, *a, **kw):
            pass

        def reset(self, *a):
            pass

    def episode(cell, cfg, *a, **kw):
        assert len(instances[0].live) == 2 and cell.variant == "B0"
        seen.append(cell.episode_id)
        # A scored model failure with NO submission is valid screening evidence.
        row = SimpleNamespace(
            infra_error=None,
            outcome=cell.program_id.endswith("-0"),
            termination_reason="budget_steps",
            submissions=[],
            steps=24,
            tokens_in=100,
            tokens_out=20,
            model_dump=lambda **kw: dict(test_only=True, episode_id=cell.episode_id),
        )
        return row, []

    def statistics(settings, save, event, deadline, costs):
        assert len(seen) == 15 and len(set(seen)) == 15
        assert instances[0].live == {} and instances[0].image_paths == set()
        assert costs["median_episode_tokens"] == 120
        return dict(status="no_candidate_meets_predeclared_targets")

    monkeypatch.setattr(runtime, "ServingCampaign", Campaign)
    monkeypatch.setattr(runtime, "credential", lambda inputs: "unit-test-placeholder")
    monkeypatch.setattr(runtime, "counters", lambda *a: SimpleNamespace(tokenizer=None))
    monkeypatch.setattr(runtime.base, "pinned_commit", lambda plan: "a" * 40)
    monkeypatch.setattr(runtime.base.screen, "active_qemu", lambda: [])
    monkeypatch.setattr(qualification_materials, "build", build)
    monkeypatch.setattr(runtime.composition, "make_base", lambda *a, **kw: dict(base_sha256="base"))
    monkeypatch.setattr(nim_b0_client, "NimClient", Client)
    monkeypatch.setattr(
        local_linux,
        "GuestOracle",
        lambda vm: SimpleNamespace(
            score=lambda value: ("correct" if value == "test-answer" else "wrong", None)
        ),
    )
    monkeypatch.setattr(scaffold_context, "ScaffoldContext", lambda *a, **kw: object())
    monkeypatch.setattr(agent, "episode", episode)
    monkeypatch.setattr(stats, "validate_and_size", statistics)
    monkeypatch.setattr(runtime.imports(args.root, args.inputs), "check_isolation", lambda *a: None)
    assert runtime.worker(args) == 0
    summary = pipeline.load(tmp_path / "SUMMARY.json")
    assert summary["completed"] == 15 and summary["statistical_validation_completed"] is True
    assert summary["study_ready"] is False and summary["api_ledger"]["requests"] == 0


@pytest.mark.parametrize("confirmed", [True, False])
def test_clean_builder_preserves_startup_failure_and_requires_exit_for_cleanup(
    tmp_path, monkeypatch, confirmed
):
    from contextlib import contextmanager
    import qualification_materials
    import resolved_materials as materials

    monkeypatch.setattr(materials, "prepare_compiler_cache", lambda *a: None)

    def image(*a):
        path = tmp_path / "compiler.cpio.gz"
        path.write_bytes(b"owned-unit-image")
        return path

    @contextmanager
    def guest(*a, **kw):
        raise RuntimeError("synthetic original compiler startup failure")
        yield

    monkeypatch.setattr(materials, "compiler_image", image)
    monkeypatch.setattr(materials, "create_vm_sandbox", guest)
    monkeypatch.setattr(materials.screen, "guest_cleanup_report", lambda *a: dict(passed=confirmed))
    monkeypatch.setattr(materials, "cleanup_cache", lambda *a: None)
    c = SimpleNamespace(inputs=ROOT, out=tmp_path, root=Path(PARENT["code_root"]), deadline=1e20)
    with pytest.raises(RuntimeError, match="synthetic original compiler startup failure"):
        qualification_materials.build(c, [])
    assert (tmp_path / "compiler.cpio.gz").exists() is not confirmed
