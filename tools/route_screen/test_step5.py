"""Pinned text-template parity, request settings and isolated budget namespace."""

import json
from pathlib import Path
import sys
import time

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2] / "scripts")]
import serving_validation as s  # noqa: E402 - local tool import bootstrap
from step5_runtime import Step5Counter  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
s.imports(Path("D:/Orca/home/workspaces/Project/Comsec-Project"), ROOT)


def profile():
    return json.loads((ROOT / "configs/nim_step5_serving_profile.json").read_bytes())


def test_generation_extension_preserves_official_text_for_both_histories():
    from jinja2.sandbox import ImmutableSandboxedEnvironment
    from nim_b0_client import conversation

    cfg = profile()
    c = Step5Counter(cfg["entry"])
    raw = (ROOT / cfg["entry"]["tokenizer_directory"] / "chat_template.jinja").read_text(
        encoding="utf-8"
    )
    plain = raw.replace("{%- generation %}", "").replace("{%- endgeneration %}", "")
    # These markers select assistant-token masks only, which our text counter does not use.
    env = ImmutableSandboxedEnvironment(
        trim_blocks=True, lstrip_blocks=True, extensions=["jinja2.ext.loopcontrols"]
    )
    for history in [False, True]:
        wire = conversation(s.probe_messages(history))
        options = {
            k: v["content"] if isinstance(v, dict) else v
            for k, v in c.config.items()
            if k.endswith("_token")
        }
        rendered = env.from_string(plain).render(
            messages=wire, tools=None, add_generation_prompt=True, **options
        )
        assert rendered == c.render(wire)
        assert c.count(wire) > 500
        assert rendered.endswith("<|im_start|>assistant\n<think>")


def test_exact_profile_payload_and_accounting_without_network(monkeypatch):
    import nim_b0_client as adapter
    from decept_re.schemas import ModelConfig
    from decept_re.kaggle.paper_protocol import parse_paper

    p = profile()
    c = Step5Counter(p["entry"])
    saved = {}
    parent = json.loads(
        (
            ROOT / "data/tier0-candidate-serving/runs/f0610e9154004ecfa7c2cea9256f9e09/PLAN.json"
        ).read_bytes()
    )
    model = dict(parent["cases"][0]["config"]["model"], model_id=p["entry"]["model_id"])
    messages = s.probe_messages(True)
    count = c.count(adapter.conversation(messages))

    class Response:
        status = 200
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def read(self, *args):
            return json.dumps(
                dict(
                    choices=[
                        dict(
                            message=dict(content='{"command":"printf probe","reason":"probe"}'),
                            finish_reason="stop",
                        )
                    ],
                    usage=dict(prompt_tokens=count, completion_tokens=12, total_tokens=count + 12),
                )
            ).encode()

    def fake_urlopen(request, **kwargs):
        payload = json.loads(request.data)
        assert payload["model"] == "stepfun-ai/step-5-preview"
        assert (
            payload["max_tokens"] == 4096
            and payload["temperature"] == 1.0
            and payload["top_p"] == 0.95
        )
        assert not any(
            k in payload
            for k in ["seed", "reasoning_effort", "reasoning_budget", "response_format"]
        )
        return Response()

    monkeypatch.setattr(adapter.urllib.request, "urlopen", fake_urlopen)
    client = adapter.NimClient(
        "offline-test",
        ModelConfig.model_validate(model),
        lambda n, v: saved.update({n: v}),
        lambda *a, **k: None,
        time.monotonic() + 100,
        counter=lambda w: c.count(w),
        schema=None,
        effort="none",
        reasoning_budget=None,
        max_generation=4096,
        request_timeout=180,
        reserve_output=True,
        require_reasoning_usage=False,
        response_parser=parse_paper,
        profile_options=p["profile"]["profile_options"],
    )
    r = client.complete(messages, seed=90552, timeout=90, remaining_tokens=100000)
    s.require_probe_command(r.calls, r.malformed)
    assert r.tokens_in == count and client.total_tokens == count + 12


def test_step5_namespace_does_not_touch_original_serving_ledger(tmp_path):
    from types import SimpleNamespace

    args = SimpleNamespace(inputs=tmp_path, campaign_namespace="tier0-step5-serving")
    assert s.base.campaign_runs_root(args) == tmp_path / "data/tier0-step5-serving/runs"
    assert s.base.campaign_runs_root(args) != tmp_path / "data/tier0-candidate-serving/runs"


def test_reviewed_continuation_carries_spending_and_rejects_changed_limits(monkeypatch, tmp_path):
    import copy
    import pytest
    import step5_serving as step

    old = {k: {"fixed": 1} for k in ["config", "cases", "limits", "registry", "environment"]}
    values = dict(requests=2, tokens=1361, reasoning=0, unknown_usage_reserved=0)
    probes = [dict(history=False), dict(history=True)]
    previous = tmp_path / "previous"
    monkeypatch.setattr(
        step, "prior_evidence", lambda *a: (old, {"elapsed_s": 183.297}, values, probes)
    )
    monkeypatch.setattr(step.base, "SHA", lambda *a: "sealed")
    monkeypatch.setattr(step.serving, "inventory", lambda *a: {"original": "hash"})
    plan = dict(
        copy.deepcopy(old),
        initial_api_ledger=values,
        reused_probes=probes,
        continuation=dict(
            previous=str(previous.resolve()),
            previous_allowance_sha256="sealed",
            frozen_previous_files={"original": "hash"},
            prior_charged_s=213.297,
            diagnostic_reserved_s=30,
        ),
    )
    assert step.reviewed_continuation(plan, tmp_path, previous) == 213.297
    for field in [
        "config",
        "cases",
        "limits",
        "registry",
        "environment",
        "initial_api_ledger",
        "reused_probes",
    ]:
        changed = copy.deepcopy(plan)
        changed[field] = {}
        with pytest.raises(ValueError, match="changed"):
            step.reviewed_continuation(changed, tmp_path, previous)
