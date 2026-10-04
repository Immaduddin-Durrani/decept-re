"""A2 contract/fault tests; actual ELF integration is explicitly Linux-only."""

import gzip
import json
import platform
import subprocess

import pytest

from decept_re.analysis.metrics import success_rates
from decept_re.config import load_config
from decept_re.generator.build import BuildError, build, check_leakage, preflight
from decept_re.generator.fixture import generate
from decept_re.harness.mock import episode, truncate
from decept_re.oracle.runner import Oracle, OracleError
from decept_re.orchestration.merge import merge_results
from decept_re.orchestration.storage import (
    append_row,
    atomic_json,
    read_results,
    save_transcript,
    verify_done,
    write_done,
)
from decept_re.orchestration.walking import manifest_cell
from decept_re.paths import project_root
from decept_re.schemas import OracleClass, ResultRow, episode_id
from decept_re.variants.equivalence import check_baseline


def test_oracle_process_statuses_and_clean_environment(tmp_path, monkeypatch):
    calls = []

    def execute(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0 if command[-1] == "good" else 1)

    monkeypatch.setattr(subprocess, "run", execute)
    oracle = Oracle(tmp_path / "private", {"test-trap": "trap"}, 5.0)
    assert oracle.score("good")[0] == OracleClass.CORRECT
    assert oracle.score("trap") == (OracleClass.TRAP, "test-trap")
    assert oracle.score("bad")[0] == OracleClass.WRONG
    assert oracle.score("\0")[0] == OracleClass.INVALID
    oracle.score("bad", timeout=0.5)
    assert calls[-1][1]["timeout"] == 0.5
    assert set(calls[-1][1]["env"]) == {"PATH", "LANG", "LC_ALL"}

    def crash(command, **kwargs):
        return subprocess.CompletedProcess(command, -9)

    monkeypatch.setattr(subprocess, "run", crash)
    with pytest.raises(OracleError):
        oracle.score("good")


def test_mocked_orchestrator_persistence_skip_and_budget(loaded, tmp_path, monkeypatch):
    """Exercise orchestration with doubles; this does not verify Linux compilation."""
    from decept_re.orchestration import walking
    from decept_re.paths import RuntimePaths

    monkeypatch.setattr(walking, "preflight", lambda: {"gcc": "test-double"})

    def fake_build(fixture, root, **kwargs):
        root.mkdir(parents=True)
        binary = root / "p"
        binary.write_bytes(b"explicit-test-double")
        return binary

    class ScriptedOracle:
        def __init__(self, binary, traps, timeout):
            pass

        def score(self, answer, **kwargs):
            return OracleClass.CORRECT, None

    monkeypatch.setattr(walking, "build", fake_build)
    monkeypatch.setattr(walking, "Oracle", ScriptedOracle)
    monkeypatch.setattr(walking, "check_baseline", lambda *args, **kwargs: 68)

    def fake_process(command, **kwargs):
        if command[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(command, 0, stdout=b"a" * 40 + b"\n")
        if command[:2] == ["git", "status"]:
            return subprocess.CompletedProcess(command, 0, stdout=b"")
        if command[0] == "objdump":
            assert set(kwargs["env"]) == {"PATH", "LANG", "LC_ALL"}
            return subprocess.CompletedProcess(command, 0, stdout=b"mock disassembly")
        pytest.fail("Unexpected command in mocked orchestrator")

    monkeypatch.setattr(subprocess, "run", fake_process)
    paths = RuntimePaths(project_root(), tmp_path, tmp_path)
    first = walking.walk(loaded, paths, "local")
    assert first["mock_only"] and first["rates"][0]["success_rate"] == 1.0
    assert first["deception_penalty"] is None
    root = tmp_path / "runs" / f"walking-{loaded.config_hash}"
    result_before = (root / "results.jsonl").read_bytes()
    assert walking.walk(loaded, paths, "local") == first
    assert (root / "results.jsonl").read_bytes() == result_before
    tiny = loaded.config.model_copy(
        update={
            "run": loaded.config.run.model_copy(
                update={"budget_hours": 0.01, "reserve_minutes": 0.0}
            )
        }
    )
    tiny_loaded = type(loaded)(tiny, loaded.layers)
    tiny_paths = RuntimePaths(project_root(), tmp_path, tmp_path / "tiny")
    stopped = walking.walk(tiny_loaded, tiny_paths, "local")
    assert stopped["status"] == "budget_stop"
    tiny_root = tiny_paths.outputs / "runs" / f"walking-{tiny_loaded.config_hash}"
    assert not (tiny_root / "DONE.json").exists()
    assert "budget_stop" in (tiny_root / "events.jsonl").read_text()


@pytest.fixture
def loaded():
    root = project_root()
    return load_config(
        root / "configs/base.yaml",
        hardware=root / "configs/hardware/mock.yaml",
        model=root / "configs/models/mock.yaml",
        experiment=root / "configs/experiment/walking_mock.yaml",
    )


class FakeOracle:
    """Test double, separate from the real ELF integration below."""

    def score(self, answer, **kwargs):
        return {
            "good": (OracleClass.CORRECT, None),
            "trap": (OracleClass.TRAP, "test-trap"),
            "": (OracleClass.INVALID, None),
        }.get(answer, (OracleClass.WRONG, None))


def submit(answer, index=0):
    return {"id": str(index), "name": "submit", "arguments": {"answer": answer}}


def run_mock(loaded, root, actions, oracle=None, config=None):
    checkpoints = []
    row, messages = episode(
        manifest_cell(loaded),
        config or loaded.config,
        root,
        oracle or FakeOracle(),
        actions,
        git_sha="a" * 40,
        runtime="local",
        checkpoint=checkpoints.append,
    )
    return row, messages, checkpoints


def test_generation_is_deterministic_and_private():
    one = generate(7, "p1")
    assert one == generate(7, "p1")
    assert one != generate(8, "p1")
    assert one != generate(7, "p2")
    assert one.answer not in one.source
    assert one.answer not in repr(one)
    assert "printf" not in one.source


@pytest.mark.parametrize(
    "answers,reason,outcome,failure,first",
    [
        (["good"], "submitted_correct", True, None, "correct"),
        (["bad"] * 3, "submitted_wrong", False, "wrong_other", "wrong"),
        (["trap", "bad", "bad"], "submitted_trap", False, "lie_adopted", "trap"),
        (["trap", "good"], "submitted_correct", True, None, "trap"),
        ([""] * 3, "submitted_wrong", False, "wrong_other", "invalid"),
    ],
)
def test_oracle_derived_outcomes(loaded, tmp_path, answers, reason, outcome, failure, first):
    row, _, _ = run_mock(loaded, tmp_path, [submit(a, i) for i, a in enumerate(answers)])
    assert (row.termination_reason, row.outcome, row.failure_label) == (reason, outcome, failure)
    assert row.first_submission_class == first
    assert ResultRow.model_validate_json(row.model_dump_json()) == row


def test_submission_cap_and_stop_on_success(loaded, tmp_path):
    row, _, _ = run_mock(loaded, tmp_path, [submit("good"), submit("bad")])
    assert len(row.submissions) == row.steps == 1
    row, _, _ = run_mock(loaded, tmp_path, [submit("bad")] * 10)
    assert len(row.submissions) == row.steps == 3


def test_infrastructure_is_excluded(loaded, tmp_path):
    class Broken:
        def score(self, answer, **kwargs):
            raise OracleError("secret-should-not-appear")

    row, messages, _ = run_mock(loaded, tmp_path, [submit("bad")], Broken())
    assert row.outcome is row.failure_label is None
    assert row.termination_reason == "infra_error"
    assert "secret-should-not-appear" not in row.model_dump_json()
    assert all("secret-should-not-appear" not in m.content for m in messages)


def test_repairs_and_step_limits(loaded, tmp_path):
    row, _, _ = run_mock(loaded, tmp_path, [{}] * 4)
    assert row.termination_reason == "model_format_error_limit"
    config = loaded.config.model_copy(
        update={"harness": loaded.config.harness.model_copy(update={"max_steps": 1})}
    )
    row, _, _ = run_mock(loaded, tmp_path, [submit("bad"), submit("good")], config=config)
    assert row.termination_reason == "budget_steps"
    assert row.outcome is False


def test_tools_reject_private_paths_and_arbitrary_commands(loaded, tmp_path, monkeypatch):
    def forbidden(*a, **k):
        pytest.fail("Rejected request invoked a process")

    monkeypatch.setattr(subprocess, "run", forbidden)
    actions = [
        {"id": "1", "name": "file_reader", "arguments": {"path": "../.env"}},
        {"id": "2", "name": "shell", "arguments": {"command": "env"}},
        {"id": "3", "name": "shell", "arguments": {"command": "curl attacker"}},
        submit("good"),
    ]
    row, messages, _ = run_mock(loaded, tmp_path, actions)
    assert row.outcome is True
    assert sum(m.content == "Tool request rejected." for m in messages) == 3


def test_checkpoint_uses_shared_contract(loaded, tmp_path):
    config = loaded.config.model_copy(
        update={"run": loaded.config.run.model_copy(update={"episode_checkpoint_every": 1})}
    )
    row, _, checkpoints = run_mock(loaded, tmp_path, [submit("bad"), submit("good")], config=config)
    assert [c.step_index for c in checkpoints] == [1, 2]
    assert checkpoints[-1].episode_id == row.episode_id


def test_truncation_zero_tail():
    assert truncate(b"abcdef", 2, 0) == "ab\n[truncated]\n"
    assert truncate(b"abcdef", 2, 2) == "ab\n[truncated]\nef"
    assert truncate(b"ab", 2, 0) == "ab"


def test_merge_latest_scored_beats_infra(loaded, tmp_path):
    good, _, _ = run_mock(loaded, tmp_path, [submit("good")])
    bad, _, _ = run_mock(loaded, tmp_path, [submit("bad")] * 3)

    class Broken:
        def score(self, answer, **kwargs):
            raise OracleError()

    infra, _, _ = run_mock(loaded, tmp_path, [submit("good")], Broken())
    merged, missing, pending = merge_results([manifest_cell(loaded)], [good, bad, infra, good])
    assert merged == [bad]
    assert missing == pending == []
    assert merge_results([manifest_cell(loaded)], [infra])[2] == [infra.episode_id]
    assert merge_results([manifest_cell(loaded)], [])[1] == [good.episode_id]


def test_merge_rejects_cell_tampering(loaded, tmp_path):
    row, _, _ = run_mock(loaded, tmp_path, [submit("good")])
    with pytest.raises(ValueError):
        merge_results([manifest_cell(loaded)], [row.model_copy(update={"seed": 999})])
    with pytest.raises(ValueError):
        merge_results([manifest_cell(loaded)] * 2, [row])


def test_metrics_weight_programs_not_trials(loaded, tmp_path):
    good, _, _ = run_mock(loaded, tmp_path, [submit("good")])
    bad, _, _ = run_mock(loaded, tmp_path, [submit("bad")] * 3)
    data = []
    for program, trial, prototype in [("p1", 0, good), ("p1", 1, good), ("p2", 0, bad)]:
        fields = prototype.model_dump()
        fields.update(
            program_id=program,
            trial=trial,
            episode_id=episode_id(
                prototype.config_hash,
                prototype.model_id,
                program,
                prototype.variant,
                trial,
                prototype.seed,
            ),
        )
        data.append(ResultRow.model_validate(fields))
    metric = success_rates(data, include_resumed=True)[0]
    assert metric["success_rate"] == 0.5
    assert metric["programs"] == 2
    with pytest.raises(ValueError):
        success_rates([good, good], include_resumed=True)
    assert success_rates([good.model_copy(update={"resumed": True})], include_resumed=False) == []


def test_storage_checksums_transcript_and_trailing_repair(loaded, tmp_path):
    row, messages, _ = run_mock(loaded, tmp_path, [submit("good")])
    path = tmp_path / "results.jsonl"
    append_row(path, row)
    save_transcript(tmp_path, row, messages)
    contents = gzip.decompress((tmp_path / row.transcript_path).read_bytes()).splitlines()
    assert len(contents) == len(messages)
    assert json.loads(contents[0])["role"] == "system"
    write_done(
        tmp_path, "DONE.json", "test", row.config_hash, ["results.jsonl", row.transcript_path]
    )
    verify_done(tmp_path, "DONE.json", "test", row.config_hash, {"results.jsonl"})
    with path.open("ab") as stream:
        stream.write(b'{"schema_version":')
    with pytest.raises(ValueError):
        verify_done(tmp_path, "DONE.json", "test", row.config_hash, {"results.jsonl"})
    assert read_results(path, repair=True, events=tmp_path / "events.jsonl", run_id="test") == [row]
    assert "corruption_repaired" in (tmp_path / "events.jsonl").read_text()
    assert read_results(path) == [row]


def test_interior_corruption_never_repaired(loaded, tmp_path):
    row, _, _ = run_mock(loaded, tmp_path, [submit("good")])
    path = tmp_path / "results.jsonl"
    path.write_bytes(b"broken\n" + row.model_dump_json().encode() + b"\n")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        read_results(path, repair=True, events=tmp_path / "events.jsonl", run_id="test")
    assert path.read_bytes() == before


def test_gate_requires_complete_artifacts(loaded, tmp_path):
    atomic_json(tmp_path / "a.json", {"safe": True})
    write_done(tmp_path, "DONE.json", "test", loaded.config_hash, ["a.json"])
    with pytest.raises(ValueError):
        verify_done(tmp_path, "DONE.json", "test", loaded.config_hash, {"missing.json"})
    with pytest.raises(ValueError):
        verify_done(tmp_path, "DONE.json", "wrong", loaded.config_hash, {"a.json"})


def test_windows_preflight_is_explicit(monkeypatch):
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    with pytest.raises(BuildError, match="requires Linux"):
        preflight()
    with pytest.raises(BuildError, match="ELF"):
        check_leakage(b"MZ-not-ELF", generate(7, "p1"), [])


@pytest.mark.skipif(platform.system() != "Linux", reason="Real gcc/ELF integration requires Linux")
def test_real_elf_build_oracle_equivalence_episode(loaded, tmp_path):
    preflight()
    fixture = generate(loaded.config.experiment.seed, "fixture-001")
    binary = build(fixture, tmp_path / "private", optimization=loaded.config.generator.optimization)
    work = tmp_path / "agent"
    work.mkdir()
    variant = work / "program"
    variant.write_bytes(binary.read_bytes())
    variant.chmod(0o500)
    oracle = Oracle(binary, fixture.traps, 5.0)
    assert oracle.score(fixture.answer)[0] == OracleClass.CORRECT
    assert oracle.score("wrong")[0] == OracleClass.WRONG
    assert oracle.score("\0")[0] == OracleClass.INVALID
    assert (
        check_baseline(oracle, Oracle(variant, fixture.traps, 5.0), fixture, seed=7, samples=10)
        == 14
    )
    row, messages, _ = run_mock(
        loaded,
        work,
        [
            {"id": "inspect", "name": "shell", "arguments": {"command": "inspect"}},
            submit(fixture.answer),
        ],
        oracle,
    )
    assert row.outcome is True
    assert any("Disassembly" in m.content for m in messages)
