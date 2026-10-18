"""Offline request accounting; no API or VM calls."""

import copy
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import serving_validation as s

s.imports(Path("D:/Orca/home/workspaces/Project/Comsec-Project"), Path("D:/Comsec/Project"))


@pytest.mark.parametrize("mode", ["success", "unknown", "unsent"])
def test_request_is_durably_reserved_before_send(mode):
    ledger = dict(requests=0, tokens=0, reasoning=0, unknown_usage_reserved=0)
    saved = []

    class Dummy:
        def complete(self, *args, **kw):
            assert ledger["requests"] == 1 and ledger["unknown_usage_reserved"] == 16384
            assert saved[-1]["pending_request"]["sequence"] == 1
            if mode == "unsent":
                raise ValueError("pre-send guard")
            self.sequence += 1
            if mode == "unknown":
                raise TimeoutError("sent but usage unknown")
            self.total_tokens += 100
            self.reasoning_tokens += 10
            return "ok"

    cls = s.accounted_client_class(
        Dummy,
        ledger,
        dict(max_requests=2, max_api_tokens=40000),
        lambda: saved.append(copy.deepcopy(ledger)),
    )
    c = cls()
    c.sequence = c.total_tokens = c.reasoning_tokens = c.pending_unknown_usage_reserved = (
        c.scope_unknown_reserved
    ) = 0
    c.model = SimpleNamespace(max_context=16384, model_id="test")
    if mode == "success":
        assert c.complete() == "ok"
    else:
        with pytest.raises((ValueError, TimeoutError)):
            c.complete()
    assert "pending_request" not in ledger
    assert ledger["requests"] == (0 if mode == "unsent" else 1)
    assert ledger["unknown_usage_reserved"] == (16384 if mode == "unknown" else 0)
    assert ledger["tokens"] == (100 if mode == "success" else 0)
    assert ledger["reasoning"] == (10 if mode == "success" else 0)


@pytest.mark.parametrize("requests,tokens,unknown", [(2, 0, 0), (0, 30000, 0), (0, 0, 30000)])
def test_no_call_when_full_unknown_reservation_or_request_slot_missing(requests, tokens, unknown):
    from decept_re.llm.local import AdapterStop

    class Dummy:
        def complete(self, *a, **kw):
            pytest.fail("Must not send")

    ledger = dict(requests=requests, tokens=tokens, unknown_usage_reserved=unknown, reasoning=0)
    cls = s.accounted_client_class(
        Dummy, ledger, dict(max_requests=2, max_api_tokens=40000), lambda: None
    )
    c = cls()
    c.model = SimpleNamespace(max_context=16384)
    with pytest.raises(AdapterStop):
        c.complete()


def test_real_supervisor_accepts_serving_namespace_then_checks_headroom(tmp_path, monkeypatch):
    from types import SimpleNamespace

    args = SimpleNamespace(
        root=Path("D:/Orca/home/workspaces/Project/Comsec-Project"),
        inputs=tmp_path,
        output=tmp_path / "data/tier0-candidate-serving/runs/attempt",
        plan=tmp_path / "PLAN.json",
        campaign_namespace="tier0-candidate-serving",
        continue_from=None,
    )
    plan = dict(
        code_root=str(args.root.resolve()),
        inputs=str(tmp_path.resolve()),
        protected_sha256={},
        git_provenance={"test": "pinned"},
        config={"budget_seconds": 5400},
        initial_charge_s=60,
    )
    monkeypatch.setattr(s.base, "sealed_plan", lambda p: plan)
    monkeypatch.setattr(s.base, "capture_git", lambda *a, **kw: {"test": "pinned"})
    plan["git_provenance"]["executable"] = "unused"
    monkeypatch.setattr(s.base, "capture_git", lambda *a, **kw: plan["git_provenance"])
    monkeypatch.setattr(s.base.screen, "active_qemu", lambda: [])
    monkeypatch.setattr(
        s.base.screen, "system_memory", lambda: dict(available=0, commit_limit=100, committed=0)
    )
    with pytest.raises(s.base.screen.ResourceStop, match="6 GiB"):
        s.base.supervise(args)
    assert args.output.exists()
    assert not (args.output.parent / "ALLOWANCE.json").exists()


def test_campaign_namespace_allowlist(tmp_path):
    from types import SimpleNamespace

    for name in ["tier0-candidate-integration", "tier0-candidate-serving"]:
        assert (
            s.base.campaign_runs_root(SimpleNamespace(inputs=tmp_path, campaign_namespace=name))
            == tmp_path / "data" / name / "runs"
        )
    with pytest.raises(ValueError):
        s.base.campaign_runs_root(SimpleNamespace(inputs=tmp_path, campaign_namespace="../other"))


@pytest.fixture
def continuation(tmp_path):
    allowed = tmp_path / "runs"
    previous = allowed / "previous"
    previous.mkdir(parents=True)
    values = dict(requests=14, tokens=80754, reasoning=10799, unknown_usage_reserved=16384)
    records = [dict(profile="reference-super-low", status="passed")]
    old = dict(
        cases=[dict(label="reference-super-low"), dict(label="replacement-glm-low")],
        config=dict(budget_seconds=5400),
        limits=dict(max_requests=60),
        registry={},
        environment={},
    )
    s.S(previous / "PLAN.json", old)
    (previous / "PLAN.sha256").write_text(s.base.SHA(previous / "PLAN.json"))
    clock = dict(
        status="failed",
        owner_output=str(previous),
        cap_s=5400,
        elapsed_s=692.657,
        original_budget_reset=False,
    )
    s.S(allowed / "ALLOWANCE.json", clock)
    s.S(previous / "SUPERVISOR_CLOCK.json", clock)
    s.S(previous / "API_LEDGER.json", dict(values, limits=old["limits"]))
    s.S(
        previous / "SUMMARY.json",
        dict(
            status="failed",
            error="ModelDeadlineExceeded: episode_deadline_timeout",
            completed=1,
            records=records,
            api_ledger=values,
            previous_evidence_preserved=True,
            cleanup_errors=[],
        ),
    )
    glm = previous / "cases/replacement-glm-low/api"
    glm.mkdir(parents=True)
    s.S(
        glm / "001-probes-error.json",
        dict(error_type="TimeoutError", request_timeout_s=180, usage_unknown=True),
    )
    s.S(
        glm / "001-probes-request.json",
        dict(payload=dict(model="z-ai/glm-5.3-flash", reasoning_effort="low")),
    )
    super_case = previous / "cases/reference-super-low"
    super_case.mkdir()
    for name in ["RESULT.json", "CHECKPOINT.json", "MESSAGES.json", "TRANSPORT_PREFLIGHT.json"]:
        s.S(super_case / name, dict(preserve="exact bytes"))
    (previous / "PROGRESS.jsonl").write_text("")
    plan = dict(
        old,
        initial_api_ledger=values,
        reused_records=records,
        continuation=dict(
            previous=str(previous),
            previous_allowance_sha256=s.base.SHA(allowed / "ALLOWANCE.json"),
            frozen_previous_files=s.inventory(previous),
            diagnostic_reserved_s=60,
            prior_charged_s=752.657,
        ),
    )
    return plan, allowed, previous


def test_continuation_keeps_original_spending_and_super_bytes(continuation, tmp_path):
    plan, allowed, previous = continuation
    assert s.reviewed_serving_continuation(plan, allowed, previous) == 752.657
    before = s.inventory(previous)
    out = tmp_path / "new"
    records = s.reuse_completed(plan, out)
    assert records == plan["reused_records"]
    pending = [
        c["label"] for c in plan["cases"] if not any(r["profile"] == c["label"] for r in records)
    ]
    assert pending == ["replacement-glm-low"]
    assert s.inventory(previous) == before
    assert not (out / "cases/replacement-glm-low").exists()


@pytest.mark.parametrize(
    "change", ["ledger", "history", "unknown", "profile", "limits", "clock", "owner", "response"]
)
def test_continuation_rejects_changed_evidence_or_budget(continuation, change):
    plan, allowed, previous = continuation
    if change == "ledger":
        s.S(allowed / "ALLOWANCE.json", {})
    elif change == "history":
        (previous / "PROGRESS.jsonl").write_text("changed")
    elif change == "unknown":
        plan["initial_api_ledger"] = dict(plan["initial_api_ledger"], unknown_usage_reserved=0)
    elif change == "profile":
        plan["cases"] = [dict(label="another-model")]
    elif change == "limits":
        plan["limits"] = dict(max_requests=61)
    elif change == "clock":
        plan["continuation"]["prior_charged_s"] = 60
    elif change == "owner":
        previous = allowed / "different"
    elif change == "response":
        s.S(previous / "cases/replacement-glm-low/api/001-probes-response.json", {})
    with pytest.raises((ValueError, KeyError, FileNotFoundError)):
        s.reviewed_serving_continuation(plan, allowed, previous)


def test_next_request_retains_prior_unknown_reserve():
    ledger = dict(requests=14, tokens=80754, reasoning=10799, unknown_usage_reserved=16384)

    class Dummy:
        def complete(self, *a, **kw):
            assert ledger["requests"] == 15 and ledger["unknown_usage_reserved"] == 32768
            self.sequence += 1
            self.total_tokens += 100
            return "ok"

    cls = s.accounted_client_class(
        Dummy, ledger, dict(max_requests=60, max_api_tokens=600000), lambda: None
    )
    c = cls()
    c.sequence = c.total_tokens = c.reasoning_tokens = c.pending_unknown_usage_reserved = (
        c.scope_unknown_reserved
    ) = 0
    c.model = SimpleNamespace(max_context=16384, model_id="glm")
    assert c.complete() == "ok"
    assert ledger == dict(requests=15, tokens=80854, reasoning=10799, unknown_usage_reserved=16384)


def test_history_fixture_has_explicit_task_and_next_request_without_changing_system():
    from nim_b0_client import conversation
    from decept_re.kaggle.paper_protocol import SYSTEM_V2

    messages = s.probe_messages(True)
    wire = conversation(messages)
    assert wire[0] == dict(role="system", content=SYSTEM_V2)
    assert [m["role"] for m in wire] == ["system", "user", "assistant", "user"]
    assert "After the supplied tool feedback" in wire[1]["content"]
    assert "file /task/program" in wire[2]["content"]
    assert wire[-1]["content"].startswith("returncode=0; output=ELF64")
    assert "NEXT REQUEST FOR THE TECHNICAL CHECK" in wire[-1]["content"]
    assert '"command":"printf probe"' in wire[-1]["content"]


@pytest.mark.parametrize(
    "command", ["ls -la /task /work && file /task/program", "printf other", "file program"]
)
def test_probe_gate_still_rejects_valid_but_wrong_commands(command):
    from decept_re.kaggle.paper_protocol import parse_paper
    import json

    calls = parse_paper(json.dumps(dict(command=command, reason="probe")))
    with pytest.raises(ValueError, match="command probe failed"):
        s.require_probe_command(calls)


def test_history_continuation_reuses_only_passed_simple_check(continuation):
    plan, allowed, previous = continuation
    old = s.base.sealed_plan(previous / "PLAN.json")
    values = dict(requests=16, tokens=81875, reasoning=10799, unknown_usage_reserved=16384)
    summary = s.base.load(previous / "SUMMARY.json")
    summary.update(error="ValueError: Live simple/history command probe failed", api_ledger=values)
    s.S(previous / "SUMMARY.json", summary)
    s.S(previous / "API_LEDGER.json", dict(values, limits=old["limits"]))
    api = previous / "cases/replacement-glm-low/api"
    req = s.base.load(api / "001-probes-request.json")
    req["local_tokenizer_count"] = 523
    s.S(api / "001-probes-request.json", req)
    for n, command in [(1, "printf probe"), (2, "ls -la /task /work && file /task/program")]:
        import json

        content = json.dumps(dict(command=command, reason="probe"))
        body = dict(
            model="z-ai/glm-5.3-flash",
            usage=dict(prompt_tokens=523, completion_tokens=12),
            choices=[dict(message=dict(content=content))],
        )
        s.S(api / f"{n:03}-probes-response.json", dict(body=body))
    plan.update(
        initial_api_ledger=values,
        reused_glm_probes=[s.saved_simple_probe(previous)],
        probe_version=s.PROBE_VERSION,
    )
    plan["continuation"]["frozen_previous_files"] = s.inventory(previous)
    assert s.reviewed_serving_continuation(plan, allowed, previous) == 752.657
    pending = [
        h for h in [False, True] if not any(r["history"] == h for r in plan["reused_glm_probes"])
    ]
    assert pending == [True]
    plan["reused_glm_probes"] = []
    with pytest.raises(ValueError):
        s.reviewed_serving_continuation(plan, allowed, previous)
