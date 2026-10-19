"""Offline replacement, provenance and budget invariants; no provider or VM calls."""

import copy
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import high_retry_policy as policy
import high_retry_resume as resume
from qualification_statistics import eligibility

ROOT = Path(__file__).resolve().parents[2]
PREVIOUS = ROOT / policy.PREVIOUS


@pytest.fixture
def prior(tmp_path):
    allowance = tmp_path / "ALLOWANCE.json"
    policy.base.SAVE(allowance, policy.base.load(PREVIOUS / "SUPERVISOR_CLOCK.json"))
    return allowance


def test_prior_closed_ledger_and_original_na_are_retained(prior):
    clock, usage, rows, excluded = policy.checkpoint(PREVIOUS, prior)
    assert len(rows) == 12 and excluded["outcome"] is None
    assert usage == dict(requests=138, tokens=758405, reasoning=133124, unknown_usage_reserved=20480)
    assert clock["cap_s"] == 28800
    assert clock["elapsed_s"] > 6427
    policy.base.SAVE(prior, dict(status="claimed"))
    with pytest.raises(ValueError, match="allowance changed"):
        policy.checkpoint(PREVIOUS, prior)


@pytest.fixture
def amended(prior):
    old = policy.base.sealed_plan(PREVIOUS / "PLAN.json")
    policy.base.dependencies(Path(old["code_root"]))
    _, _, rows, excluded = policy.checkpoint(PREVIOUS, prior)
    before = copy.deepcopy(old)
    plan = policy.amendment(old, rows, excluded)
    assert old == before
    return old, rows, plan


def test_same_binary_program_preserves_settings_and_history(amended):
    old, rows, plan = amended
    source = next(c for c in old["cases"] if c["profile"]["model"] == "super")
    case = plan["cases"][0]
    assert len(plan["cases"]) == 1 and len(plan["cells"]) == 13
    assert plan["cells"][:12] == old["cells"]
    assert plan["retained_records"] == rows
    assert plan["limits"] == old["limits"] and plan["config"] == old["config"]
    assert case["cell"]["seed"] == 928511
    assert case["cell"]["program_id"] == rows[2]["program_id"]
    assert plan["replacement_amendment"]["amended_retry"] is True
    assert plan["replacement_amendment"]["independent_new_program"] is False
    assert case["cell"]["template"] == old["eligibility_programs"][0]["template"]
    assert case["cell"]["episode_id"] not in {c["episode_id"] for c in old["cells"]}
    config = copy.deepcopy(case["config"])
    config["harness"]["task_prompt"] = config["harness"]["task_prompt"].replace(case["cell"]["program_id"], source["cell"]["program_id"])
    assert config == source["config"] and case["profile"] == source["profile"]
    assert plan["replacement_amendment"]["automatic_repeat"] is False


@pytest.mark.parametrize("outcome,infra,expected", [
    (True, None, "ceiling_review"),
    (False, None, "eligible_prescreen"),
    (None, {"message": "provider error"}, "incomplete_infrastructure"),
])
def test_one_predeclared_sample_accepts_success_failure_or_unknown(amended, outcome, infra, expected):
    _, rows, plan = amended
    original = copy.deepcopy(rows)
    case = plan["cases"][0]
    replacement = dict(profile=case["label"], phase="clean", program_id=case["cell"]["program_id"],
        model=case["cell"]["model_id"], outcome=outcome, infra_error=infra)
    included = policy.eligibility_rows(plan, rows + [replacement])
    decisions = eligibility(included, [replacement["model"]])
    assert decisions[0]["status"] == expected
    assert rows == original and rows[2]["outcome"] is None
    assert len(included) == 10


def test_no_silent_exclusion_or_result_reclassification(amended):
    _, rows, plan = amended
    case = plan["cases"][0]
    record = dict(profile=case["label"], outcome=False, infra_error=None)
    records = rows + [record]
    bad = copy.deepcopy(plan)
    bad["eligibility_inclusion_profiles"][0] = plan["excluded_original_profile"]
    with pytest.raises(ValueError, match="inclusion list"):
        policy.eligibility_rows(bad, records)
    with pytest.raises(ValueError, match="missing or duplicated"):
        policy.eligibility_rows(plan, rows)
    corrupted = copy.deepcopy(records)
    corrupted[2]["outcome"] = False
    with pytest.raises(ValueError, match="NA reclassified"):
        policy.eligibility_rows(plan, corrupted)


def test_changed_settings_require_another_review(amended):
    old, rows, _ = amended
    source = next(c for c in old["cases"] if c["profile"]["model"] == "super")
    source["config"]["harness"]["max_tokens"] = 300000
    with pytest.raises(ValueError, match="settings changed"):
        policy.amendment(old, rows, rows[2])


def test_continuation_preserves_charges_and_refuses_changed_allowance(tmp_path):
    clock = policy.base.load(PREVIOUS / "SUPERVISOR_CLOCK.json")
    path = tmp_path / "ALLOWANCE.json"
    policy.base.SAVE(path, clock)
    plan = dict(continuation=dict(previous=str(PREVIOUS), original_allowance=clock,
        allowance_sha256=policy.base.SHA(path), charged_s=clock["elapsed_s"] + policy.REVIEW_RESERVE_SECONDS))
    assert resume.reviewed_continuation(plan, tmp_path, PREVIOUS) > clock["elapsed_s"]
    plan["continuation"]["charged_s"] = 0
    with pytest.raises(ValueError):
        resume.reviewed_continuation(plan, tmp_path, PREVIOUS)


def test_runtime_reuses_exact_elf_and_bases_without_compiler_or_api(tmp_path):
    from contextlib import contextmanager
    from high_retry_runtime import reuse_saved

    previous = tmp_path / "prior"
    previous.mkdir()
    binary = previous / "binaries" / "original" / "B0" / "program"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"exact-ELF-fixture")
    record = dict(program_id="original", binary_path="binaries/original/B0/program", binary_sha256=policy.base.SHA(binary))
    policy.base.SAVE(previous / "PRIVATE_CONTROLS.json", {"original": {"answer": "private"}, "unused": {"answer": "other"}})
    metadata = tmp_path / "metadata"
    metadata.mkdir()
    expected = {}
    for role in ["analysis", "oracle"]:
        image = tmp_path / (role + ".gz")
        image.write_bytes(role.encode())
        expected[role] = policy.base.SHA(image)
        policy.base.SAVE(metadata / ("BASE-" + role + ".json"), dict(base_path=str(image), base_sha256=expected[role]))

    class Campaign:
        def __init__(self):
            self.out = tmp_path / "output"
            self.out.mkdir()
            self.bases = {}
            self.events = []

        def need(self, seconds):
            assert seconds == 2100

        @contextmanager
        def phase(self, name):
            self.events.append(name)
            yield

        def image(self, name):
            return self.out / name

    campaign = Campaign()
    plan = dict(continuation=dict(previous=str(previous), base_metadata=str(metadata)), retry_binary_record=record,
        environment=dict(environment=dict(screened_base_hashes=expected)))
    result = reuse_saved(campaign, plan, policy.base.SAVE)
    assert result == {"original": record}
    assert (campaign.out / record["binary_path"]).read_bytes() == binary.read_bytes()
    assert policy.base.load(campaign.out / "PRIVATE_CONTROLS.json") == {"original": {"answer": "private"}}
    assert campaign.events == ["reuse_original_canonical_binary", "reuse_qualified_bases"]
    binary.write_bytes(b"tampered")
    campaign2 = Campaign.__new__(Campaign)
    campaign2.out = tmp_path / "output2"
    campaign2.out.mkdir()
    campaign2.bases = {}
    campaign2.events = []
    with pytest.raises(ValueError, match="ELF changed"):
        reuse_saved(campaign2, plan, policy.base.SAVE)

