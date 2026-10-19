"""Offline prospective profile identities, real adapter payload and retained usage."""

import copy
import io
import json
from pathlib import Path
import sys
import time
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import high_generation_policy as policy
import high_generation_resume as resume
import serving_validation as serving

ROOT = Path(__file__).resolve().parents[2]
OLD = policy.base.sealed_plan(ROOT / resume.PREVIOUS / "PLAN.json")
serving.imports(Path(OLD["code_root"]), ROOT)
SETTINGS = policy.base.load(ROOT / policy.CONFIG)


def test_amendment_preserves_outer_limits_and_task_assignments_changes_all_ids():
    before = copy.deepcopy(OLD)
    plan = policy.amend(OLD, SETTINGS)
    assert OLD == before
    assert plan["config"] == OLD["config"]
    assert plan["limits"]["max_requests"] == 1440 and plan["limits"]["max_api_tokens"] == 3000000
    assert 16384 - 4096 - 64 == 20480 - 8192 - 64 == 12224
    for a, b in zip(OLD["cases"], plan["cases"]):
        assert a["cell"]["episode_id"] != b["cell"]["episode_id"]
        assert a["cell"]["config_hash"] != b["cell"]["config_hash"]
        for key in ["seed", "program_id", "template", "trial", "variant"]:
            assert a["cell"][key] == b["cell"][key]
        assert a["config"]["harness"] == b["config"]["harness"]
        assert b["config"]["model"]["max_context"] == 20480
        assert b["profile"]["effort"] == "high"
        assert b["profile"]["reasoning_budget"] is None
    assert len({c["cell"]["episode_id"] for c in plan["cases"]}) == 12
    assert sum(c["phase"] == "clean" for c in plan["cases"]) == 10
    assert {m["profile"]["id"] for m in plan["selected_models"]} == {
        "super-high-gen8k-v1",
        "glm-high-gen8k-v1",
    }


@pytest.mark.parametrize("key,value", [("generation_tokens", 16384), ("context_tokens", 16384)])
def test_unreviewed_escalation_is_rejected(key, value):
    settings = dict(SETTINGS, **{key: value})
    with pytest.raises(ValueError, match="Unreviewed"):
        policy.amend(OLD, settings)


def test_actual_saved_terminal_failure_and_usage_are_retained(tmp_path):
    previous = ROOT / resume.PREVIOUS
    allowance = tmp_path / "ALLOWANCE.json"
    policy.base.SAVE(allowance, policy.base.load(previous / "SUPERVISOR_CLOCK.json"))
    clock, ledger, records = policy.checkpoint(previous, allowance)
    assert clock["elapsed_s"] > 1636
    assert ledger == dict(requests=4, tokens=19224, reasoning=13537, unknown_usage_reserved=0)
    assert len(records) == 1 and records[0]["termination"] == "model_format_error_limit"


@pytest.mark.parametrize(
    "finish,content,outgoing",
    [("stop", '{"command":"printf ok","reason":"test"}', 8000), ("length", None, 8192)],
)
def test_real_adapter_sends_8k_and_charges_prior_plus_new_usage(
    monkeypatch, finish, content, outgoing
):
    from nim_b0_client import NimClient
    from qualification_retry import retry_client_class
    from decept_re.schemas import ProjectConfig, Message
    from decept_re.kaggle.paper_protocol import parse_paper
    import urllib.request

    case = policy.amend(OLD, SETTINGS)["cases"][0]
    cfg = ProjectConfig.model_validate(case["config"])
    ledger = dict(requests=4, tokens=19224, reasoning=13537, unknown_usage_reserved=0)
    payloads = []

    def fake(request, timeout):
        payloads.append(json.loads(request.data))
        assert ledger["unknown_usage_reserved"] == 20480 and ledger["requests"] == 5
        body = dict(
            model=cfg.model.model_id,
            choices=[
                dict(
                    finish_reason=finish,
                    message=dict(content=content, reasoning_content="synthetic diagnostic"),
                )
            ],
            usage=dict(
                prompt_tokens=128,
                completion_tokens=outgoing,
                total_tokens=128 + outgoing,
                completion_tokens_details=dict(
                    reasoning_tokens=outgoing - 20 if content else outgoing
                ),
            ),
        )
        response = io.BytesIO(json.dumps(body).encode())
        response.headers = {}
        response.status = 200
        return response

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    client = retry_client_class(
        serving.accounted_client_class(
            NimClient, ledger, dict(max_requests=1440, max_api_tokens=3000000), lambda: None
        )
    )(
        "synthetic-key",
        cfg.model,
        lambda *a: None,
        lambda *a, **kw: None,
        time.monotonic() + 600,
        counter=lambda wire: 128,
        effort="high",
        reasoning_budget=None,
        max_generation=8192,
        reserve_output=True,
        response_parser=parse_paper,
        request_timeout=300,
        profile_options=case["profile"]["profile_options"],
    )
    result = client.complete(
        [Message(role="system", content="test"), Message(role="user", content="test")],
        remaining_tokens=200000,
        timeout=300,
        seed=1,
    )
    assert payloads[0]["max_tokens"] == 8192
    assert "reasoning_budget" not in payloads[0]
    assert result.malformed == (finish == "length")
    assert ledger["tokens"] == 19224 + 128 + outgoing and ledger["requests"] == 5
    assert ledger["unknown_usage_reserved"] == 0
