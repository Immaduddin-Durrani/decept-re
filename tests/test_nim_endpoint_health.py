"""Health-check parsing, deadlines and accounting: offline only."""

import json
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_nim_endpoints as h


def test_streamed_capacity_error_preserves_bounded_fields_and_is_not_generic_parse_error():
    error = dict(
        message="ResourceExhausted: Worker local total request limit reached (16/16)",
        type="internal_server_error",
        code=500,
        private_extra="discard",
    )
    lines = [b"data: " + json.dumps(dict(error=error)).encode()]
    with pytest.raises(h.StreamProviderError) as exc:
        h.parse_stream(lines, time.monotonic() + 10)
    assert h.stream_error_status(exc.value.detail) == "provider_capacity_exhausted"
    assert "16/16" in exc.value.detail["message"]
    assert "private_extra" not in exc.value.detail


def test_catalogue_slugs_match_api_punctuation_without_substituting_versions():
    chosen, missing, rest = h.select(
        [
            "z-ai/glm-5.3-flash",
            "poolside/laguna-xs-2-1",
            "deepseek-ai/deepseek-v4-flash",
            "bad\nentry",
        ],
        ["glm-5-3", "laguna-xs-2.1", "deepseek-v4.1-flash"],
    )
    assert chosen == ["poolside/laguna-xs-2-1", "z-ai/glm-5.3-flash"]
    assert missing == ["deepseek-v4.1-flash"]
    assert rest == ["deepseek-ai/deepseek-v4-flash"]


def stream(content="391", finish="stop", done=True, reasoning=""):
    chunks = [
        dict(choices=[dict(delta=dict(reasoning_content=reasoning), finish_reason=None)]),
        dict(choices=[dict(delta=dict(content=content), finish_reason=finish)]),
        dict(choices=[], usage=dict(total_tokens=100)),
    ]
    return [b"data: " + json.dumps(c).encode() for c in chunks] + (
        [b"data: [DONE]"] if done else []
    )


def test_stream_requires_complete_final_answer_and_records_usage():
    result = h.parse_stream(stream(reasoning="internal text"), time.monotonic() + 10)
    assert result["status"] == "responded_correct"
    assert result["usage"] == dict(total_tokens=100)
    assert result["reasoning_seen"] and "internal text" not in json.dumps(result)
    assert (
        h.parse_stream(stream(done=False), time.monotonic() + 10)["status"] == "incomplete_stream"
    )
    assert (
        h.parse_stream(stream(content="", finish="length"), time.monotonic() + 10)["status"]
        == "responded_truncated"
    )
    assert (
        h.parse_stream(stream(content="392"), time.monotonic() + 10)["status"]
        == "responded_wrong_answer"
    )


def test_subprocess_total_deadline_is_enforced(monkeypatch):
    def timeout(*a, **kw):
        assert kw["timeout"] == 1
        raise subprocess.TimeoutExpired(a[0], 1)

    monkeypatch.setattr(h.subprocess, "run", timeout)
    assert h.invoke("probe", "test/model", 1)["status"] == "total_request_deadline"


def test_separate_budget_counts_discovery_and_keeps_unknown_usage(tmp_path, monkeypatch):
    monkeypatch.setattr(h, "ROOT", tmp_path)
    monkeypatch.setattr(h, "key", lambda: "test-only")
    sent = []

    def invoke(kind, model, seconds):
        sent.append((kind, model))
        return (
            dict(status="listed", ids=["x/model-a", "x/model-b"])
            if kind == "list"
            else dict(status="total_request_deadline", usage=None)
        )

    monkeypatch.setattr(h, "invoke", invoke)
    args = SimpleNamespace(
        max_requests=2,
        max_tokens=65536,
        max_seconds=60,
        workers=1,
        request_seconds=10,
        output=tmp_path / "data/nim-endpoint-health/test",
        update_architecture=False,
    )
    h.run(args, dict(families=["model"]))
    report = json.loads((args.output / "SUMMARY.json").read_bytes())
    assert len(sent) == 2 and sent[0][0] == "list"
    assert report["ledger"]["unknown_usage_reserved"] == 32768
    assert report["ledger"]["requests"] == 2
    assert sum(r["status"] == "not_attempted_budget" for r in report["results"]) == 1


def test_architecture_updates_append_history_and_preserve_final_section(tmp_path, monkeypatch):
    monkeypatch.setattr(h, "ROOT", tmp_path)
    path = tmp_path / "PROMPTS (DON'T DELETE)/architecture.txt"
    path.parent.mkdir()
    original = "0. HOW TO USE AND MAINTAIN THIS DOCUMENT\n---------------------------------------------------------------------\n24. FINAL SECTION\nKEEP EXACTLY\n"
    path.write_text(original, encoding="utf-8")
    h.update_architecture(
        tmp_path,
        dict(checked_at="2026-10-18", results=[dict(model="x/model", status="transport_timeout")]),
    )
    h.update_architecture(
        tmp_path,
        dict(checked_at="2026-10-19", results=[dict(model="x/model", status="responded_correct")]),
    )
    text = path.read_text(encoding="utf-8")
    assert text.count("NIM ENDPOINT HEALTH OBSERVATION") == 2
    assert text.endswith(original[original.index("24.") :])
