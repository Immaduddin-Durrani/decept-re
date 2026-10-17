"""Small offline tests: no guest, endpoint or deployment is launched."""

import json
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import sys
import time
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import candidate_integration as m

ROOT = Path("D:/Comsec/Project")
ACTIVE = Path("D:/Orca/home/workspaces/Project/Comsec-Project")


def cfg():
    return m.config(ROOT / "configs/experiment/candidate_route_integration.json")


@pytest.mark.parametrize(
    "field,value",
    [
        ("budget_seconds", 20000),
        ("budget_seconds", True),
        ("episode_concurrency", True),
        ("max_live_guests", 3),
        ("model_requests", 1),
        ("scope", "study"),
        ("unknown", 1),
    ],
)
def test_changed_config_is_rejected(tmp_path, field, value):
    value_map = cfg()
    value_map[field] = value
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(value_map))
    with pytest.raises(ValueError):
        m.config(path)


def test_sealed_plan_rejects_changes(tmp_path):
    p = tmp_path / "PLAN.json"
    p.write_text('{"scope":"technical"}')
    p.with_suffix(".sha256").write_text(m.SHA(p))
    assert m.sealed_plan(p)["scope"] == "technical"
    p.write_text('{"scope":"changed"}')
    with pytest.raises(ValueError):
        m.sealed_plan(p)


def test_protected_history_is_read_only(tmp_path):
    p = tmp_path / "result"
    p.write_text("preserved")
    m.verify_files({str(p): m.SHA(p)})
    p.write_text("changed")
    with pytest.raises(ValueError):
        m.verify_files({str(p): "0" * 64})


def test_actual_frozen_manifest_has_new_ids_and_all_100_cells():
    v = m.dependencies(ACTIVE)
    corpus = ACTIVE / "data/tier0-preparation" / m.screen.OLD_ID / "expanded-integration"
    contract = m.load(ROOT / "data/study-materials/cue-candidate-contract-v1/CONTRACT_PRIVATE.json")
    cells = v.manifest(m.load(corpus / "BUILD_RECORDS.json"), contract, "d" * 64)
    old = m.load(corpus / "MANIFEST_V2.json")
    m.validate_cells(cells, old)
    with pytest.raises(ValueError):
        m.validate_cells(cells[:-1], old)
    with pytest.raises(ValueError):
        m.validate_cells(cells, [c.model_dump(mode="json") for c in cells])


def test_preparation_phase_uses_global_deadline_not_screen_stage_names(tmp_path):
    campaign = m.Campaign(
        SimpleNamespace(output=tmp_path, root=ACTIVE, inputs=ROOT), {"config": cfg()}
    )
    with campaign.phase("prepare_base_analysis"):
        pass
    assert campaign.completed == ["prepare_base_analysis"]
    assert campaign.stage_deadline == campaign.deadline
    with pytest.raises(ValueError):
        with campaign.phase("failed_stage"):
            raise ValueError("test")
    assert campaign.completed == ["prepare_base_analysis"]


def test_worker_clock_includes_supervisor_preparation(tmp_path):
    m.SAVE(tmp_path / "LAUNCH.json", {"started_monotonic": time.monotonic() - 60})
    c = m.Campaign(SimpleNamespace(output=tmp_path, root=ACTIVE, inputs=ROOT), {"config": cfg()})
    assert 59 < time.monotonic() - c.started < 62
    assert c.deadline == c.started + 10800 - 180


@pytest.fixture
def fake_vm_pair(tmp_path, monkeypatch):
    m.dependencies(ACTIVE)
    from decept_re.kaggle import tool_functional

    c = m.Campaign(SimpleNamespace(output=tmp_path, root=ACTIVE, inputs=ROOT), {"config": cfg()})
    monkeypatch.setattr(m.screen, "active_qemu", lambda: [p.pid for p in c.live.values()])
    monkeypatch.setattr(
        m.screen,
        "system_memory",
        lambda: {"available": 10 * 1024**3, "commit_limit": 24 * 1024**3, "committed": 6 * 1024**3},
    )
    monkeypatch.setattr(m.screen, "process_memory", lambda p: {"peak_rss": 1})
    calls = []

    @contextmanager
    def create(settings, image, console, **kwargs):
        calls.append(settings["memory_mb"])
        process = SimpleNamespace(pid=100 + len(calls), wait=lambda timeout: 0)
        yield SimpleNamespace(process=process)

    monkeypatch.setattr(tool_functional, "create_vm_sandbox", create)
    return c, calls


def test_owned_pair_is_allowed_but_third_guest_rejected(fake_vm_pair):
    c, calls = fake_vm_pair
    with c.guest("analysis", Path("unused"), "analysis"):
        with c.guest("oracle", Path("unused"), "oracle"):
            with pytest.raises(RuntimeError):
                with c.guest("oracle", Path("unused"), "third"):
                    pass
        assert len(c.live) == 1
    assert c.live == {} and calls == [4096, 1024]
    assert all(
        m.load(c.out / (name + "-CLEANUP.json"))["passed"] for name in ["analysis", "oracle"]
    )


def test_foreign_vm_not_killed_or_ignored(fake_vm_pair, monkeypatch):
    c, calls = fake_vm_pair
    monkeypatch.setattr(m.screen, "active_qemu", lambda: [99999])
    with pytest.raises(RuntimeError):
        with c.guest("analysis", Path("unused"), "analysis"):
            pass
    assert calls == []


def test_memory_headroom_refuses_unchanged_pair(fake_vm_pair, monkeypatch):
    c, calls = fake_vm_pair
    monkeypatch.setattr(
        m.screen,
        "system_memory",
        lambda: {"available": 5 * 1024**3, "commit_limit": 24 * 1024**3, "committed": 6 * 1024**3},
    )
    with pytest.raises(m.screen.ResourceStop):
        with c.guest("analysis", Path("unused"), "analysis"):
            pass
    assert calls == []


def test_guest_cleanup_preserves_original_error(fake_vm_pair):
    c, calls = fake_vm_pair
    with pytest.raises(ValueError, match="original"):
        with c.guest("analysis", Path("unused"), "analysis"):
            raise ValueError("original")
    assert not c.live
    assert m.load(c.out / "analysis-CLEANUP.json")["passed"]


def test_all_100_assignments_through_actual_adapter_with_fake_transport(tmp_path, monkeypatch):
    """Real scaffold/scoring/checkpoints; unit transports only, no guest launches."""
    import ast
    import shlex
    from contextlib import contextmanager

    v = m.dependencies(ACTIVE)
    from decept_re.kaggle import local_linux
    from decept_re.harness.sandbox import ToolResult
    from decept_re.schemas import OracleClass
    from scripts.nim_token_counter import TokenCounter

    old = ACTIVE / "data/tier0-preparation" / m.screen.OLD_ID / "expanded-integration"
    contract = m.load(ROOT / "data/study-materials/cue-candidate-contract-v1/CONTRACT_PRIVATE.json")
    records, controls = v.reuse_corpus(old, tmp_path, contract)
    cells = v.manifest(records, contract, "e" * 64)
    by_hash = {r["binary_sha256"]: r for r in records}
    counter = TokenCounter((ROOT / "notebooks/nim-tokenizer.zip").read_bytes())
    configuration = v.runtime_config(ACTIVE)
    images = {}

    class Transport:
        cleanup_seconds = 5
        execution_enabled = True
        config = SimpleNamespace(output_head_bytes=8192, output_tail_bytes=4096)

        def __init__(self, blob):
            self.blob = blob
            self.record = by_hash[m.hashlib.sha256(blob).hexdigest()]
            self.queued = None

        def request(self, *args):
            return ToolResult('{"status":"passed"}', 0, False)

        def shell(self, command, *, timeout):
            if "/harness/submit" in command:
                words = shlex.split(command)
                if words[:2] == ["/bin/bash", "-lc"]:
                    words = shlex.split(words[2])
                code = words[words.index("-c") + 1]
                value = next(
                    n.value
                    for n in ast.walk(ast.parse(code))
                    if isinstance(n, ast.keyword) and n.arg == "value"
                )
                self.queued = json.dumps(dict(type="password", value=ast.literal_eval(value)))
            if command == "rm -f /work/.paper-submission.json":
                self.queued = None
            return ToolResult(self.record["carrier_hex"] or "ELF", 0, False)

        def file_reader(self, path, *, timeout):
            return ToolResult(self.queued or "", 0 if self.queued else 1, False)

    def oracle(guest):
        answer = controls[guest.record["program_id"]]["answer"]
        return SimpleNamespace(
            score=lambda value, **kw: (
                OracleClass.CORRECT
                if value == answer
                else OracleClass.INVALID
                if not value
                else OracleClass.WRONG,
                None,
            )
        )

    monkeypatch.setattr(local_linux, "GuestOracle", oracle)

    def image(role, binary, name):
        path = tmp_path / name
        images[path] = binary
        return path, 0, {}

    @contextmanager
    def guest(role, path, name):
        yield Transport(images[path]), {}

    def py(vm, code):
        assert code == m.screen.target_identity_code(
            "analysis"
        ) or code == m.screen.target_identity_code("oracle")
        return m.hashlib.sha256(vm.blob).hexdigest()

    c = SimpleNamespace(
        root=ACTIVE,
        out=tmp_path,
        candidate_image=image,
        guest=guest,
        py=py,
        remove_image=lambda path: None,
    )
    results = [
        m.execute_cell(c, cell, records, controls, configuration, counter, "a" * 64, "b" * 40)
        for cell in cells
    ]
    accepted, missing = v.merge(results, cells)
    assert len(accepted) == 100 and missing == []
    assert len(list((tmp_path / "episodes").glob("*/CHECKPOINT_V2.json"))) == 100
    assert {r.execution.outcome for r in results} == {True, False}
    assert v.point_metrics(accepted)["study_ready"] is False


def test_pinned_git_metadata_needs_no_external_command(monkeypatch):
    monkeypatch.setattr(
        m.subprocess, "check_output", lambda *a, **kw: pytest.fail("Worker must not invoke Git")
    )
    assert m.pinned_commit({"git_provenance": {"commit": "a" * 40}}) == "a" * 40
    with pytest.raises(ValueError):
        m.pinned_commit({"git_provenance": {"commit": "not-a-commit"}})


def test_git_resolution_is_absolute_and_early(tmp_path, monkeypatch):
    git = tmp_path / "git.exe"
    git.write_bytes(b"unit executable")
    monkeypatch.setattr(m.shutil, "which", lambda name: str(git))

    def command(argv, **kw):
        assert Path(argv[0]).is_absolute() and argv[1:] == ["rev-parse", "HEAD"]
        assert kw["timeout"] == 15
        return "a" * 40 + "\n"

    monkeypatch.setattr(m.subprocess, "check_output", command)
    assert m.capture_git(tmp_path)["commit"] == "a" * 40
    with pytest.raises(FileNotFoundError):
        m.capture_git(tmp_path, "relative-git")


@pytest.fixture
def git_failure_receipt(tmp_path):
    allowed = tmp_path / "runs"
    previous = allowed / "failed"
    previous.mkdir(parents=True)
    clock = dict(status="failed", owner_output=str(previous), cap_s=10800, elapsed_s=133.25)
    m.SAVE(allowed / "ALLOWANCE.json", clock)
    m.SAVE(previous / "SUPERVISOR_CLOCK.json", clock)
    m.SAVE(
        previous / "SUMMARY.json",
        dict(
            status="failed",
            completed=0,
            error="FileNotFoundError: [WinError 2] The system cannot find the file specified",
        ),
    )
    (previous / "ERROR.log").write_text("git_sha = subprocess.check_output")
    (previous / "PROGRESS.jsonl").write_text('{"event":"STAGE_COMPLETED"}\n')
    review = dict(
        previous=str(previous),
        previous_allowance_sha256=m.SHA(allowed / "ALLOWANCE.json"),
        diagnostic_reserved_s=60,
        prior_charged_s=193.25,
        frozen_previous_files={str(p.resolve()): m.SHA(p) for p in previous.iterdir()},
    )
    return {"continuation": review}, allowed, previous


def test_git_continuation_keeps_original_clock_without_writes(git_failure_receipt):
    plan, allowed, previous = git_failure_receipt
    before = (allowed / "ALLOWANCE.json").read_bytes()
    assert m.reviewed_continuation(plan, allowed, previous) == 193.25
    assert (allowed / "ALLOWANCE.json").read_bytes() == before


@pytest.mark.parametrize(
    "change",
    ["prior_file", "ledger", "extra_file", "vm_started", "bad_charge", "wrong_predecessor"],
)
def test_git_continuation_rejects_unreviewed_state(git_failure_receipt, change):
    plan, allowed, previous = git_failure_receipt
    target = previous
    if change == "prior_file":
        (previous / "ERROR.log").write_text("changed")
    elif change == "ledger":
        m.SAVE(allowed / "ALLOWANCE.json", {})
    elif change == "extra_file":
        (previous / "unexpected").write_text("unreviewed")
    elif change == "vm_started":
        (previous / "PROGRESS.jsonl").write_text('{"event":"VM_START"}\n')
    elif change == "bad_charge":
        plan["continuation"]["diagnostic_reserved_s"] = -1
    elif change == "wrong_predecessor":
        target = allowed / "other"
    with pytest.raises((ValueError, KeyError, FileNotFoundError)):
        m.reviewed_continuation(plan, allowed, target)
