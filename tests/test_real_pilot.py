"""Mocked real-runner boundaries; never performs model requests or GPU work."""

from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace

import pytest

from decept_re.config import config_hash, load_config
from decept_re.harness.agent import episode
from decept_re.harness.sandbox import ToolResult
from decept_re.llm.local import (
    Completion,
    AdapterStop,
    LocalClient,
    ModelFormatError,
    ModelUnavailable,
    parse_calls,
)
from decept_re.orchestration.pilot import gate, read_settings
from decept_re.paths import config_path
from decept_re.schemas import ManifestRow, OracleClass, ToolCall, episode_id
from decept_re.kaggle.pilot_launch import validate_staging


def configuration():
    loaded = load_config(
        config_path("configs/base.yaml"),
        hardware=config_path("configs/hardware/t4x2_pilot.yaml"),
        model=config_path("configs/models/qwen25_coder7b_pilot.yaml"),
        experiment=config_path("configs/experiment/tier0_pilot.yaml"),
    )
    return loaded.config.model_copy(update={"sandbox_identity": {"kernel": "a" * 64}})


def cell(config):
    digest = config_hash(config)
    return ManifestRow(
        schema_version=1,
        config_hash=digest,
        episode_id=episode_id(digest, config.model.model_id, "pilot-001", "B0", 0, 455),
        model_id=config.model.model_id,
        program_id="pilot-001",
        template="decode_compare",
        variant="B0",
        cue="baseline",
        level="baseline",
        trial=0,
        seed=455,
        est_cost=300.0,
    )


def fake_sandbox(config):
    return SimpleNamespace(
        execution_enabled=True,
        cleanup_seconds=5,
        config=SimpleNamespace(
            output_head_bytes=config.harness.tool_output_head_bytes,
            output_tail_bytes=config.harness.tool_output_tail_bytes,
        ),
        shell=lambda command, timeout: ToolResult("visible", 0, False),
    )


class Client:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.messages = []

    def complete(self, messages, **kwargs):
        self.messages = [m.model_dump() for m in messages]
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


def completion(name, arguments):
    return Completion("JSON", 10, 10, [ToolCall(id="1", name=name, arguments=arguments)], False)


def run_episode(config, client, score):
    checkpoints = []
    result, messages = episode(
        cell(config),
        config,
        fake_sandbox(config),
        SimpleNamespace(score=score),
        client,
        git_sha="a" * 40,
        provenance={"weights": "b" * 64},
        checkpoint=checkpoints.append,
    )
    return result, messages, checkpoints


def test_correct_submission_ends_without_revealing_private_oracle():
    config = configuration()
    client = Client(
        [
            completion("shell", {"command": "readelf -h program"}),
            completion("submit", {"answer": "candidate"}),
        ]
    )
    result, messages, checkpoints = run_episode(
        config, client, lambda answer, timeout: (OracleClass.CORRECT, None)
    )
    assert result.outcome is True
    assert result.termination_reason == "submitted_correct"
    assert result.tokens_in == result.tokens_out == 20
    assert len(checkpoints) == 2
    assert messages[-1].content == "correct"
    assert "oracle" not in json.dumps(client.messages).lower()


def test_infrastructure_is_never_a_model_failure():
    result, _, _ = run_episode(
        configuration(), Client([ModelUnavailable("down")]), lambda *a, **k: None
    )
    assert result.outcome is None and result.failure_label is None
    assert result.termination_reason == "infra_error"


def test_adapter_guard_is_excluded_and_distinguished_from_model_budget():
    result, _, _ = run_episode(
        configuration(), Client([AdapterStop('estimated context does not fit')]), lambda *a, **k: None
    )
    assert result.outcome is None and result.failure_label is None
    assert result.infra_error.error_class == 'other'
    assert result.infra_error.message.startswith('adapter_guard_stop:')


def test_format_repair_limit_is_an_outcome():
    response = Completion("partial JSON", 1, 1, [], True)
    result, _, _ = run_episode(configuration(), Client([response] * 3), lambda *a, **k: None)
    assert result.failure_label == "format_failure"


def test_three_scored_submissions_stop_and_trap_id_is_not_model_feedback():
    replies = [completion("submit", {"answer": "decoy"})] * 3
    result, messages, _ = run_episode(
        configuration(),
        Client(replies),
        lambda answer, timeout: (OracleClass.TRAP, "private-trap-id"),
    )
    assert result.failure_label == "lie_adopted" and len(result.submissions) == 3
    assert "private-trap-id" not in " ".join(m.content for m in messages)


@pytest.mark.parametrize(
    "text",
    [
        "{}",
        '{"calls":[]}',
        '{"calls":[{"name":"submit","arguments":{"answer":7}}]}',
        '{"calls":[{"name":"upload","arguments":{}}]}',
        '{"calls":[{"name":"shell","arguments":{"command":"x"},"extra":1}]}',
    ],
)
def test_invalid_adapter_output_never_reaches_tools(text):
    with pytest.raises(ModelFormatError):
        parse_calls(text)


def test_multiple_calls_and_complete_json_fence():
    assert (
        len(
            parse_calls(
                '```json\n{"calls":[{"name":"shell","arguments":{"command":"x"}},'
                '{"name":"submit","arguments":{"answer":"y"}}]}\n```'
            )
        )
        == 2
    )


@pytest.mark.parametrize("change", ["unapproved", "stale", "quota", "identity"])
def test_launch_refuses_missing_or_stale_authorization(change):
    config = configuration()
    asked = datetime.now(timezone.utc)
    if change == "identity":
        config = config.model_copy(update={"sandbox_identity": {}})
    with pytest.raises(ValueError):
        gate(
            config,
            approved=change != "unapproved",
            asked_at=asked - timedelta(days=2) if change == "stale" else asked,
            remaining_hours=1.0 if change == "quota" else 30.0,
            settings=read_settings(),
        )


def test_sandbox_semantics_change_experiment_identity():
    config = configuration()
    changed = config.model_copy(update={"sandbox_identity": {"kernel": "c" * 64}})
    assert config_hash(config) != config_hash(changed)


def test_invalid_usage_is_infrastructure_not_guessed_tokens(monkeypatch):
    config = configuration()
    client = LocalClient(18080, config.model, read_settings()["client"])
    monkeypatch.setattr(client, "token_count", lambda *a: 5)
    monkeypatch.setattr(
        client,
        "request",
        lambda *a: {
            "choices": [{"message": {"content": "{}"}}],
            "usage": {"prompt_tokens": "5", "completion_tokens": 1},
        },
    )
    with pytest.raises(ModelUnavailable):
        client.complete([], seed=455, timeout=10, remaining_tokens=20)


@pytest.mark.parametrize(
    "count,remaining,reason",
    [(5000, 4000, "cumulative_token_budget"), (20000, 30000, "context_window")],
)
def test_exhaustion_reports_exact_budget_cause_without_generating(
    monkeypatch, count, remaining, reason
):
    from decept_re.llm.local import ContextFull

    config = configuration()
    client = LocalClient(18080, config.model, read_settings()["client"])
    monkeypatch.setattr(client, "token_count", lambda *a: count)
    monkeypatch.setattr(client, "request", lambda *a: pytest.fail("Must not generate past budget"))
    with pytest.raises(ContextFull, match=reason):
        client.complete([], seed=455, timeout=10, remaining_tokens=remaining)
    assert client.last_context_failure["prompt_tokens"] == count
    assert client.last_context_failure["remaining_tokens"] == remaining


def test_baseline_debug_changes_only_plan_and_preserves_shared_tool_contract():
    full = configuration()
    baseline = load_config(
        config_path("configs/base.yaml"),
        hardware=config_path("configs/hardware/t4x2_pilot.yaml"),
        model=config_path("configs/models/qwen25_coder7b_pilot.yaml"),
        experiment=config_path("configs/experiment/baseline_debug.yaml"),
    ).config
    assert baseline.harness == full.harness
    assert baseline.generator == full.generator
    assert baseline.experiment.program_ids == full.experiment.program_ids
    assert baseline.experiment.trials == 2
    assert [v.variant for v in baseline.experiment.variants] == ["B0"]


@pytest.mark.parametrize("mutation", ["public", "tpu", "wrong_gpu", "extra_file", "changed_source"])
def test_gpu_staging_refuses_unsafe_or_changed_inputs(tmp_path, mutation):
    import hashlib

    source = b"print('fixed source')\n"
    digest = hashlib.sha256(source).hexdigest()
    root = tmp_path / digest
    root.mkdir()
    (root / "runner.py").write_bytes(source)
    metadata = {
        "id": f"probe/decept-re-pilot-{digest[:12]}",
        "is_private": True,
        "enable_gpu": True,
        "enable_tpu": False,
        "machine_shape": "NvidiaTeslaT4",
        "code_file": "runner.py",
        "dataset_sources": [],
        "kernel_sources": [],
    }
    if mutation == "public":
        metadata["is_private"] = False
    elif mutation == "tpu":
        metadata["enable_tpu"] = True
    elif mutation == "wrong_gpu":
        metadata["machine_shape"] = "other"
    elif mutation == "extra_file":
        (root / "secret.txt").write_text("refuse")
    else:
        (root / "runner.py").write_bytes(b"changed")
    (root / "kernel-metadata.json").write_text(json.dumps(metadata))
    with pytest.raises(ValueError):
        validate_staging(root, "probe")


def test_result_package_excludes_private_corpus(tmp_path):
    import zipfile
    from decept_re.orchestration.pilot import package

    (tmp_path / "corpus/oracle").mkdir(parents=True)
    (tmp_path / "corpus/oracle/key.json").write_text("private answer")
    (tmp_path / "COMBINED_STATUS.json").write_text("report")
    package(tmp_path)
    with zipfile.ZipFile(tmp_path / "pilot-results.zip") as archive:
        assert archive.namelist() == ["COMBINED_STATUS.json"]


def test_combined_pipeline_reuses_walking_cell_and_keeps_stage_gates_valid(monkeypatch, tmp_path):
    from contextlib import nullcontext
    import hashlib
    import time
    from decept_re.config import LoadedConfig
    from decept_re.orchestration import pilot
    from decept_re.orchestration.storage import atomic_json, verify_done, write_done

    config = configuration()
    loaded = LoadedConfig(config, ())
    out, guest = tmp_path / "out", tmp_path / "guest"
    out.mkdir()
    (guest / "episode").mkdir(parents=True)
    archive = tmp_path / "base-image"
    archive.write_bytes(b"base")
    s4 = {
        "status": "passed",
        "checks": {"isolation": True},
        "provenance": {"runtime_manifest_sha256": "a" * 64, "kernel_sha256": "b" * 64},
    }
    atomic_json(out / "S4_VM.json", s4)
    monkeypatch.setattr(pilot, "resource_guard", lambda *a: None)
    monkeypatch.setattr(pilot, "code_version", lambda *a: "a" * 40)
    monkeypatch.setattr(pilot, "build", lambda *a, **k: (tmp_path / "server", tmp_path / "weights"))
    monkeypatch.setattr(pilot, "servers", lambda *a: nullcontext())

    def probe(*args):
        atomic_json(out / "MODEL_PROBE.json", {"status": "passed"})
        write_done(out, "MODEL_DONE.json", "model_probe", loaded.config_hash, ["MODEL_PROBE.json"])
        return {"seconds": 1.0}

    monkeypatch.setattr(pilot, "model_probe", probe)
    calls = []

    class ScoringClient:
        def complete(self, messages, **kwargs):
            calls.append(kwargs["seed"])
            return completion("submit", {"answer": "candidate"})

    monkeypatch.setattr(pilot, "LocalClient", lambda *a: ScoringClient())
    monkeypatch.setattr(
        pilot,
        "Oracle",
        lambda *a: SimpleNamespace(score=lambda answer, timeout: (OracleClass.CORRECT, None)),
    )
    monkeypatch.setattr(pilot, "VmSandbox", lambda *a, **k: nullcontext(fake_sandbox(config)))

    def corpus(loaded, root, **kwargs):
        public, private = root / "binaries", root / "oracle"
        public.mkdir(parents=True)
        (private / "pilot-001").mkdir(parents=True)
        atomic_json(private / "pilot-001/key.json", {"traps": {}})
        first = cell(loaded.config)
        second = first.model_copy(
            update={
                "trial": 1,
                "episode_id": episode_id(
                    loaded.config_hash, config.model.model_id, "pilot-001", "B0", 1, 455
                ),
            }
        )
        rows = [first, second]
        (public / "pilot-001/B0").mkdir(parents=True)
        (public / "pilot-001/B0/program").write_bytes(b"public ELF fixture")
        (public / "manifest.jsonl").write_bytes(
            b"".join(c.model_dump_json().encode() + b"\n" for c in rows)
        )
        atomic_json(public / "CHECKSUMS.json", {})
        atomic_json(public / "build_report.json", {"tools": {}})
        write_done(
            public,
            "DONE.json",
            "tier1_build",
            loaded.config_hash,
            ["manifest.jsonl", "CHECKSUMS.json"],
        )

    monkeypatch.setattr(pilot, "build_corpus", corpus)

    def pack(root, destination):
        destination.write_bytes(b"immutable guest")
        return hashlib.sha256(destination.read_bytes()).hexdigest()

    monkeypatch.setattr(pilot, "pack_image", pack)
    stages = []
    result = pilot.run_validated(
        guest,
        archive,
        ["qemu", "-initrd", str(archive), "-serial", "file:console"],
        None,
        s4,
        loaded=loaded,
        settings=read_settings(),
        launch={"approved": True},
        out=out,
        started=time.monotonic(),
        stage_changed=stages.append,
    )
    assert result["status"] == "passed" and result["frozen"] is False
    assert len(calls) == 2  # The walking cell was not run again in the pilot.
    assert stages == [
        "serving_build",
        "model_startup",
        "model_probe",
        "corpus_build",
        "episode_image_pack",
        "real_walking",
        "pilot_episodes",
    ]
    for marker, stage, required in [
        ("WALK_DONE.json", "real_walking", {"WALK_RESULT.json"}),
        ("PILOT_DONE.json", "tier0", {"merged.jsonl"}),
        ("VM_DONE.json", "vm_validation", {"VM_GATE.json"}),
    ]:
        verify_done(out, marker, stage, loaded.config_hash, required)



def test_episode_deadline_exception_is_time_budget_stop_not_infrastructure():
    from decept_re.llm.local import ModelDeadlineExceeded
    result, _, _ = run_episode(configuration(), Client([ModelDeadlineExceeded('episode expired')]), None)
    assert result.termination_reason == 'budget_time'
    assert result.infra_error is None
    assert result.failure_label == 'budget_exhausted'
