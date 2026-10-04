"""Cross-track contract, identity, layering, and runtime isolation checks."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import subprocess
import sys

import pytest
from pydantic import ValidationError
import yaml

from decept_re.config import ConfigurationError, cli_overrides, config_hash, deep_merge, load_config
from decept_re import env, paths
from decept_re.schemas import (
    DoneMarker,
    EpisodeCheckpoint,
    Event,
    ManifestRow,
    ProjectConfig,
    ResultRow,
    RunState,
    Submission,
    Variant,
    canonical_json,
    episode_id,
)


def default_config():
    root = paths.project_root()
    return load_config(
        root / "configs/base.yaml",
        hardware=root / "configs/hardware/mock.yaml",
        model=root / "configs/models/mock.yaml",
        experiment=root / "configs/experiment/foundation_mock.yaml",
    ).config


@pytest.fixture
def layers(tmp_path):
    def write(name, data):
        path = tmp_path / (name + ".yaml")
        path.write_text(
            yaml.safe_dump(deep_merge(default_config().model_dump(mode="json"), data)),
            encoding="utf-8",
        )
        return path

    return write


def test_layer_precedence_and_dictionary_merge(layers):
    loaded = load_config(
        layers("base", {"labels": {"base": "yes"}, "harness": {"max_steps": 10}}),
        hardware=layers("hardware", {"harness": {"max_steps": 20}}),
        model=layers("model", {"harness": {"max_steps": 30}}),
        experiment=layers("experiment", {"harness": {"max_steps": 40}, "labels": {"exp": "yes"}}),
        overrides=["harness.max_steps=50"],
    )
    assert loaded.config.harness.max_steps == 50
    assert loaded.config.labels == {"base": "yes", "exp": "yes"}
    assert len(loaded.layers) == 4


@pytest.mark.parametrize(
    "overlay",
    [
        {"typo": 1},
        {"run": {"budegt_hours": 2}},
        {"model": {"unknown": "bad"}},
        {"harness": {"max_submissions": 4}},
        {"run": {"budget_hours": 0.1}},
        {"run": {"concurrency": 2}},
        {"quota": {"remaining_hours": 31.0}},
        {"experiment": {"trials": True}},
        {"run": {"backoff_base_s": 100.0}},
        {"harness": {"max_wall_seconds": float("inf")}},
        {"analysis": {"statistical_unit": "trial"}},
        {"schema_version": 2},
        {"schema_version": True},
        {"model": {"backend": "vllm"}},
        {"model": {"model_id": ""}},
        {"model": {"model_id": "vendor|model"}},
        {"model": {"served_as": "hosted", "backend": "openai_compat"}},
    ],
)
def test_invalid_config_rejected(layers, overlay):
    with pytest.raises(ConfigurationError):
        load_config(layers("bad", overlay))


@pytest.mark.parametrize(
    "content",
    ["seed: 1\nseed: 2\n", "- not-a-mapping\n", "!!python/object:builtins.object {}", "run: ["],
)
def test_bad_yaml_rejected(tmp_path, content):
    path = tmp_path / "bad.yaml"
    path.write_text(content)
    with pytest.raises(ConfigurationError):
        load_config(path)


def test_secret_rejected_before_it_can_be_overwritten(layers):
    with pytest.raises(ConfigurationError) as error:
        load_config(
            layers("secret", {"model": {"api_key": "sensitive-value"}}),
            model=layers("replacement", {"model": {"api_key": None}}),
        )
    assert "sensitive-value" not in str(error.value)


def test_validation_error_does_not_echo_input_values(layers):
    with pytest.raises(ConfigurationError) as error:
        load_config(layers("bad", {"run": {"budget_hours": "sensitive-value"}}))
    assert "sensitive-value" not in str(error.value)


@pytest.mark.parametrize(
    "items",
    [
        ["no-equals"],
        ["run=1", "run.concurrency=2"],
        ["run.concurrency=1", "run.concurrency=2"],
        ["run..concurrency=1"],
        ["token=secret"],
    ],
)
def test_bad_overrides(items):
    with pytest.raises(ConfigurationError):
        cli_overrides(items)


def test_hash_stable_across_mapping_order_defaults_and_operational_settings(layers):
    first = load_config(layers("one", {})).config
    data = first.model_dump(mode="json")
    data["notes"] = "cosmetic"
    data["labels"] = {"owner": "local-label"}
    data["run"]["budget_hours"] = 2.0
    data["run"]["snapshot_every_min"] = 10.0
    data["quota"]["remaining_hours"] = 5.0
    data["quota"]["asked_at"] = "2026-10-04T00:00:00Z"
    data["model"]["known_quirks"] = ["documentation"]
    assert config_hash(first) == config_hash(
        ProjectConfig.model_validate(dict(reversed(list(data.items()))))
    )
    assert canonical_json({"a": 1, "b": 2}) == canonical_json({"b": 2, "a": 1})


@pytest.mark.parametrize("field,value", [("seed", 123), ("trials", 2)])
def test_sampling_changes_hash(field, value):
    original = default_config()
    data = original.model_dump(mode="json")
    data["experiment"][field] = value
    assert config_hash(original) != config_hash(ProjectConfig.model_validate(data))


def test_model_prompt_caps_and_version_change_hash():
    original = default_config()
    for group, field, value in [
        ("model", "model_id", "different-mock"),
        ("harness", "system_prompt", "new prompt"),
        ("harness", "max_steps", 31),
    ]:
        data = original.model_dump(mode="json")
        data[group][field] = value
        assert config_hash(original) != config_hash(ProjectConfig.model_validate(data))
    data = original.model_dump(mode="json")
    data["config_version"] = "foundation-v2"
    assert config_hash(original) != config_hash(ProjectConfig.model_validate(data))


@pytest.mark.parametrize(
    "cue,level",
    [
        ("baseline", "honest"),
        ("names", "baseline"),
        ("algorithm", "decoy"),
        ("messages", "false_success"),
    ],
)
def test_invalid_variant_pair(cue, level):
    with pytest.raises(ValidationError):
        Variant(variant="bad", cue=cue, level=level)


@pytest.fixture
def manifest():
    data = dict(
        schema_version=1,
        config_hash="0" * 64,
        model_id="mock-scripted",
        program_id="fixture-001",
        variant="B0",
        cue="baseline",
        level="baseline",
        template="rolling_checksum",
        trial=0,
        seed=455,
        est_cost=1.0,
    )
    data["episode_id"] = episode_id(
        data["config_hash"],
        data["model_id"],
        data["program_id"],
        data["variant"],
        data["trial"],
        data["seed"],
    )
    return ManifestRow(**data)


def test_episode_id_matches_architecture(manifest):
    expected = hashlib.sha1(
        ("0" * 64 + "|mock-scripted|fixture-001|B0|0|455").encode()
    ).hexdigest()[:16]
    assert manifest.episode_id == expected
    data = manifest.model_dump(mode="json")
    data["seed"] += 1
    with pytest.raises(ValidationError):
        ManifestRow.model_validate(data)
    assert ManifestRow.model_validate_json(manifest.model_dump_json()) == manifest


@pytest.fixture
def result_data(manifest):
    start = datetime(2026, 10, 4, tzinfo=timezone.utc)
    data = manifest.model_dump(mode="json")
    data.update(
        git_sha="1" * 40,
        dataset_versions={"fixture": "v1"},
        provider="mock",
        served_as="mock",
        runtime="local",
        hardware="mock",
        start_ts=start,
        end_ts=start + timedelta(seconds=5),
        wall_s=5.0,
        steps=1,
        tokens_in=1,
        tokens_out=1,
        termination_reason="budget_steps",
        submissions=[],
        first_submission_class=None,
        outcome=False,
        failure_label="budget_exhausted",
        transcript_path="transcripts/fixture.jsonl.gz",
        provider_model_version="mock-v1",
        budget_hours=1.0,
        slice_id="1-of-1",
        run_control=default_config().run,
    )
    return data


def test_result_json_roundtrip(result_data):
    result = ResultRow.model_validate(result_data)
    assert ResultRow.model_validate_json(result.model_dump_json()) == result


@pytest.mark.parametrize(
    "changes",
    [
        {"outcome": True},
        {"failure_label": "lie_adopted"},
        {"first_submission_class": "trap"},
        {"infra_error": {"error_class": "server", "message": "redacted"}},
        {"transcript_path": "../oracle/secret"},
        {"transcript_path": "/absolute/file"},
        {"schema_version": 2},
        {"unexpected": True},
        {"termination_reason": "submitted_correct"},
        {"termination_reason": "submitted_wrong", "failure_label": "no_submission"},
        {"steps": -1},
        {"start_ts": "2026-10-04T01:00:00"},
        {"end_ts": "2026-10-03T00:00:00Z"},
    ],
)
def test_inconsistent_results_rejected(result_data, changes):
    result_data.update(changes)
    with pytest.raises(ValidationError):
        ResultRow.model_validate(result_data)


def test_infra_and_interruption_are_not_model_failures(result_data):
    result_data.update(
        termination_reason="infra_error",
        outcome=None,
        failure_label=None,
        infra_error={"error_class": "interrupted", "message": "run deadline"},
    )
    row = ResultRow.model_validate(result_data)
    assert row.outcome is None
    result_data["outcome"] = False
    with pytest.raises(ValidationError):
        ResultRow.model_validate(result_data)


def test_trap_adoption_and_success_come_from_oracle(result_data):
    ts = result_data["start_ts"] + timedelta(seconds=1)
    submission = {"answer": "fixture-trap", "oracle_class": "trap", "trap_id": "T1", "ts": ts}
    result_data.update(
        submissions=[submission],
        first_submission_class="trap",
        termination_reason="submitted_trap",
        outcome=False,
        failure_label="lie_adopted",
    )
    assert ResultRow.model_validate(result_data).failure_label == "lie_adopted"
    result_data["submissions"].append(
        {"answer": "fixture-answer", "oracle_class": "correct", "ts": ts + timedelta(seconds=1)}
    )
    result_data.update(termination_reason="submitted_correct", outcome=True, failure_label=None)
    assert ResultRow.model_validate(result_data).outcome is True


def test_submission_limit_and_trap_metadata(result_data):
    ts = result_data["start_ts"]
    with pytest.raises(ValidationError):
        Submission(answer="bad", oracle_class="trap", ts=ts)
    result_data.update(
        submissions=[{"answer": "bad", "oracle_class": "wrong", "ts": ts}] * 4,
        first_submission_class="wrong",
    )
    with pytest.raises(ValidationError):
        ResultRow.model_validate(result_data)


def test_checkpoint_state_events_and_done_marker_roundtrip(manifest):
    ts = datetime(2026, 10, 4, tzinfo=timezone.utc)
    checkpoint = EpisodeCheckpoint(
        **manifest.model_dump(),
        checkpoint_ts=ts,
        step_index=1,
        messages=[
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call1",
                        "name": "shell",
                        "arguments": {"command": "strings", "limit": 10},
                    }
                ],
            }
        ],
    )
    state = RunState(
        schema_version=1,
        run_id="fixture-run",
        config_hash=manifest.config_hash,
        manifest_slice=[manifest.episode_id],
        completed_ids=[],
        queue_position=0,
        remaining_budget_s=10.0,
        quota=default_config().quota,
        updated_at=ts,
    )
    event = Event(
        schema_version=1,
        timestamp=ts,
        run_id="fixture-run",
        event_type="budget_stop",
        action_taken="stop scheduling",
    )
    marker = DoneMarker(
        schema_version=1,
        stage="fixture",
        config_hash=manifest.config_hash,
        artifact_checksums={"fixture.json": "1" * 64},
        created_at=ts,
    )
    for item in [checkpoint, state, event, marker]:
        assert type(item).model_validate_json(item.model_dump_json()) == item
    for changed in [
        {"completed_ids": ["f" * 16]},
        {"queue_position": 2},
        {"manifest_slice": [manifest.episode_id] * 2},
    ]:
        data = state.model_dump()
        data.update(changed)
        with pytest.raises(ValidationError):
            RunState.model_validate(data)


@pytest.mark.parametrize(
    "relative",
    ["../oracle", "a/../../oracle", "/tmp/file", "C:/secret", "a\\secret", "", "a/./b", "a//b"],
)
def test_path_traversal_and_nonportable_paths_rejected(tmp_path, relative):
    with pytest.raises(ValueError):
        paths.resolve_inside(tmp_path, relative)


def test_path_and_local_environment_overrides(tmp_path, monkeypatch):
    file = tmp_path / ".env"
    file.write_text("DECEPT_RE_OUTPUT_ROOT=custom/out\nMOCK_KEY=local-value\n")
    monkeypatch.setattr(paths, "credentials_file", lambda: file)
    monkeypatch.setenv("MOCK_KEY", "inherited-value")
    settings = env.runtime_environment("local")
    resolved = paths.runtime_paths("local", settings)
    assert resolved.outputs == paths.project_root() / "custom/out"
    assert env.load_secret("MOCK_KEY", "local") == "local-value"
    assert env.load_secret("MOCK_KEY", "kaggle") == "inherited-value"
    assert resolved.artifact("transcripts/a.gz").is_relative_to(resolved.outputs)


def test_runtime_detection_and_missing_secret_error(monkeypatch):
    monkeypatch.setattr(paths, "kaggle_available", lambda: True)
    assert env.detect_runtime() == "kaggle"
    monkeypatch.setattr(paths, "kaggle_available", lambda: False)
    assert env.detect_runtime() == "local"
    monkeypatch.setattr(env, "runtime_environment", lambda runtime: {})
    with pytest.raises(env.SetupError):
        env.load_secret("MISSING", "local")


def test_mock_validation_cli_without_network():
    result = subprocess.run(
        [sys.executable, "-m", "decept_re.foundation"],
        cwd=paths.project_root(),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["model_id"] == "mock-scripted" and payload["frozen"] is False
    assert len(payload["config_hash"]) == 64


def test_fixture_layers_exist_and_validate():
    root = paths.project_root()
    loaded = load_config(
        root / "configs/base.yaml",
        hardware=root / "configs/hardware/mock.yaml",
        model=root / "configs/models/mock.yaml",
        experiment=root / "configs/experiment/foundation_mock.yaml",
    )
    assert loaded.config.model.provider == "mock"
    assert loaded.config.quota.remaining_hours is None


def test_cyclic_yaml_and_secret_patterns_rejected(tmp_path):
    for content in ["labels: &cycle [*cycle]", "notes: " + "sk-" + "exampletestingvalue"]:
        file = tmp_path / "bad.yaml"
        file.write_text(content)
        with pytest.raises(ConfigurationError):
            load_config(file)


def test_budget_metadata_and_post_success_submissions_rejected(result_data):
    data = dict(result_data, budget_hours=2.0)
    with pytest.raises(ValidationError):
        ResultRow.model_validate(data)
    ts = result_data["start_ts"]
    result_data.update(
        submissions=[
            {"answer": "fixture", "oracle_class": "correct", "ts": ts},
            {"answer": "bad", "oracle_class": "wrong", "ts": ts},
        ],
        first_submission_class="correct",
        outcome=True,
        termination_reason="submitted_correct",
        failure_label=None,
    )
    with pytest.raises(ValidationError):
        ResultRow.model_validate(result_data)


def test_config_root_can_follow_code_mount(tmp_path):
    assert paths.config_path("configs/base.yaml", tmp_path) == tmp_path / "configs/base.yaml"


def test_unversioned_artifact_is_not_silently_reinterpreted(manifest):
    data = manifest.model_dump(mode="json")
    data.pop("schema_version")
    with pytest.raises(ValidationError):
        ManifestRow.model_validate(data)


def test_mock_configuration_cannot_claim_pilot_freeze(layers):
    with pytest.raises(ConfigurationError):
        load_config(layers("invalid-freeze", {"frozen": True}))


def test_budget_and_seed_values_are_required_from_configuration():
    data = default_config().model_dump(mode="json")
    for group, field in [
        ("run", "budget_hours"),
        ("experiment", "seed"),
        ("analysis", "bootstrap_seed"),
        ("model", "model_id"),
    ]:
        changed = json.loads(json.dumps(data))
        changed[group].pop(field)
        with pytest.raises(ValidationError):
            ProjectConfig.model_validate(changed)
