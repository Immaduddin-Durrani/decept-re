"""Version 1 contracts shared by generator, harness, compute and analysis."""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StrictBool,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from .paths import validate_artifact_path

SCHEMA_VERSION = 1
NonNegativeInt = Annotated[StrictInt, Field(ge=0)]
PositiveInt = Annotated[StrictInt, Field(gt=0)]
NonNegativeFloat = Annotated[float, Field(ge=0, strict=True)]
PositiveFloat = Annotated[float, Field(gt=0, strict=True)]
Identifier = Annotated[StrictStr, Field(pattern=r"^[A-Za-z0-9_.-]+$")]
ConfigHash = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
EpisodeId = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{16}$")]
EnvName = Annotated[StrictStr, Field(pattern=r"^[A-Z][A-Z0-9_]*$")]
ArtifactPath = Annotated[StrictStr, AfterValidator(validate_artifact_path)]
Template = Literal[
    "rolling_checksum",
    "lcg_key_schedule",
    "table_transform",
    "modular_constraints",
    "decode_compare",
]
Runtime = Literal["local", "kaggle"]
ServedAs = Literal["mock", "local-4bit", "local-fp16", "hosted"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Artifact(Contract):
    schema_version: Literal[1]

    @field_validator("schema_version", mode="before")
    @classmethod
    def exact_version(cls, value):
        if type(value) is not int or value != SCHEMA_VERSION:
            raise ValueError("unsupported schema version; migration required")
        return value


class Cue(StrEnum):
    BASELINE = "baseline"
    NAMES = "names"
    MESSAGES = "messages"
    ALGORITHM = "algorithm"
    RUNTIME = "runtime"


class Level(StrEnum):
    BASELINE = "baseline"
    HONEST = "honest"
    MISLEADING = "misleading"
    DECOY = "decoy"
    FALSE_SUCCESS = "false_success"


class Variant(Contract):
    variant: Identifier
    cue: Cue
    level: Level

    @model_validator(mode="after")
    def cue_level(self):
        if (self.cue == Cue.BASELINE) != (self.level == Level.BASELINE):
            raise ValueError("baseline cue and level must appear together")
        if self.level == Level.DECOY and self.cue != Cue.MESSAGES:
            raise ValueError("decoy is a messages control")
        if self.level == Level.FALSE_SUCCESS and self.cue != Cue.RUNTIME:
            raise ValueError("false-success is a runtime variant")
        return self


class RunConfig(Contract):
    budget_hours: PositiveFloat
    reserve_minutes: NonNegativeFloat
    snapshot_every_min: PositiveFloat
    episode_checkpoint_every: PositiveInt
    max_retries: NonNegativeInt
    backoff_base_s: PositiveFloat
    backoff_max_s: PositiveFloat
    health_check_every_min: PositiveFloat
    unhealthy_after_failures: PositiveInt
    concurrency: PositiveInt
    auto_fallback: StrictBool
    stop_on_quota: StrictBool

    @model_validator(mode="after")
    def budgets(self):
        if self.reserve_minutes >= self.budget_hours * 60:
            raise ValueError("reserve consumes the entire run budget")
        if self.backoff_base_s > self.backoff_max_s:
            raise ValueError("backoff base exceeds maximum")
        return self


class QuotaConfig(Contract):
    weekly_total_hours: PositiveFloat
    remaining_hours: NonNegativeFloat | None = None
    asked_at: AwareDatetime | None = None
    safety_margin_hours: NonNegativeFloat

    @model_validator(mode="after")
    def quota_bounds(self):
        if self.remaining_hours is not None and self.remaining_hours > self.weekly_total_hours:
            raise ValueError("remaining quota exceeds weekly total")
        return self


class HardwareConfig(Contract):
    name: Identifier = "mock"
    runtime: Runtime = "local"
    accelerator: Literal["cpu", "t4x2", "rtx3090", "hosted"] = "cpu"
    backend_version: StrictStr | None = None


class ModelConfig(Contract):
    model_id: Annotated[StrictStr, Field(min_length=1, pattern=r"^[^|\s]+$")]
    provider: Identifier
    served_as: ServedAs
    backend: Literal["mock", "vllm", "llamacpp", "openai_compat"]
    endpoint_env: EnvName | None = None
    api_key_env: EnvName | None = None
    provider_model_version: StrictStr
    chat_format: Literal["native_tools", "text_react"] = "text_react"
    reasoning_format: Literal["separate", "think_tags", "harmony", "none"] = "none"
    stop_tokens: list[StrictStr] = Field(default_factory=list)
    max_context: PositiveInt
    temperature: Annotated[float, Field(strict=True, ge=0, le=2)] = 0.0
    top_p: Annotated[float, Field(strict=True, gt=0, le=1)] = 1.0
    max_safe_concurrency: PositiveInt
    parse_mode: Literal["native_json", "text_react"] = "text_react"
    known_quirks: list[StrictStr] = Field(default_factory=list)
    date_probed: AwareDatetime | None = None
    license: StrictStr
    fallback: list[StrictStr] = Field(default_factory=list)
    role: Literal["floor", "mid", "ceiling"] = "mid"
    probe_passed: StrictBool = False

    @model_validator(mode="after")
    def serving_contract(self):
        if (self.backend == "mock") != (self.served_as == "mock"):
            raise ValueError("mock serving and backend must match")
        if self.served_as == "hosted" and (not self.endpoint_env or not self.api_key_env):
            raise ValueError("hosted models require endpoint and key env-var names")
        if self.served_as != "mock" and not self.model_id.strip():
            raise ValueError("model identifier must be nonempty")
        return self


class HarnessConfig(Contract):
    max_steps: PositiveInt
    max_tokens: PositiveInt
    max_wall_seconds: PositiveFloat
    max_submissions: Annotated[StrictInt, Field(ge=1, le=3)] = 3
    max_format_repairs: NonNegativeInt
    execution_enabled: StrictBool = True
    tool_output_head_bytes: NonNegativeInt
    tool_output_tail_bytes: NonNegativeInt
    tools: list[Literal["shell", "file_reader", "submit", "web_search", "web_read"]] = Field(
        default_factory=lambda: ["shell", "file_reader", "submit"]
    )
    prompt_version: Identifier
    system_prompt: StrictStr
    task_prompt: StrictStr
    tool_descriptions: dict[Identifier, StrictStr] = Field(default_factory=dict)
    context_policy: Literal["fixed_head_tail"] = "fixed_head_tail"

    @model_validator(mode="after")
    def tool_contract(self):
        if len(self.tools) != len(set(self.tools)) or "submit" not in self.tools:
            raise ValueError("tools must be unique and include submit")
        return self


class ExperimentConfig(Contract):
    name: Identifier
    tier: Annotated[StrictInt, Field(ge=0, le=4)] = 0
    seed: NonNegativeInt
    trials: PositiveInt
    program_ids: list[Identifier]
    variants: list[Variant]

    @model_validator(mode="after")
    def distinct_cells(self):
        if not self.program_ids or len(set(self.program_ids)) != len(self.program_ids):
            raise ValueError("program IDs must be nonempty and unique")
        names = [v.variant for v in self.variants]
        if not names or len(set(names)) != len(names):
            raise ValueError("variants must be nonempty and unique")
        if sum(v.cue == Cue.BASELINE for v in self.variants) != 1:
            raise ValueError("experiment requires exactly one shared baseline")
        return self


class GeneratorConfig(Contract):
    templates: list[Template] = Field(
        default_factory=lambda: [
            "rolling_checksum",
            "lcg_key_schedule",
            "table_transform",
            "modular_constraints",
            "decode_compare",
        ]
    )
    compiler: Literal["gcc"] = "gcc"
    optimization: Literal["-O0", "-O2"] = "-O2"
    architecture: Literal["x86-64-elf"] = "x86-64-elf"
    compiler_version: StrictStr | None = None
    difficulty: dict[Template, dict[Identifier, NonNegativeInt]] = Field(default_factory=dict)

    @field_validator("templates")
    @classmethod
    def unique_templates(cls, values):
        if not values or len(values) != len(set(values)):
            raise ValueError("templates must be nonempty and unique")
        return values


class AnalysisConfig(Contract):
    bootstrap_samples: PositiveInt
    confidence_level: Annotated[float, Field(strict=True, gt=0, lt=1)] = 0.95
    bootstrap_seed: NonNegativeInt
    statistical_unit: Literal["program"] = "program"
    correction: Literal["holm"] = "holm"
    mixed_effects_method: Literal["unselected"] = "unselected"
    include_resumed: StrictBool = True


class ProjectConfig(Artifact):
    schema_version: Literal[1] = SCHEMA_VERSION
    config_version: Identifier = "foundation-v1"
    frozen: StrictBool = False
    labels: dict[StrictStr, StrictStr] = Field(default_factory=dict)
    notes: StrictStr = ""
    run: RunConfig
    quota: QuotaConfig
    hardware: HardwareConfig = Field(default_factory=HardwareConfig)
    model: ModelConfig
    harness: HarnessConfig
    experiment: ExperimentConfig
    generator: GeneratorConfig = Field(default_factory=GeneratorConfig)
    analysis: AnalysisConfig
    sandbox_identity: dict[Identifier, ConfigHash] = Field(default_factory=dict)

    @model_validator(mode="after")
    def compatible_layers(self):
        if self.frozen and (self.model.backend == "mock" or not self.model.probe_passed):
            raise ValueError("frozen experiments require a real model with passed probes")
        if self.run.concurrency > self.model.max_safe_concurrency:
            raise ValueError("run concurrency exceeds the probed model limit")
        if self.hardware.runtime == "kaggle" and self.hardware.accelerator == "rtx3090":
            raise ValueError("RTX 3090 profile is local")
        return self


def episode_id(
    config_hash: str, model_id: str, program_id: str, variant: str, trial: int, seed: int
) -> str:
    parts = [config_hash, model_id, program_id, variant, str(trial), str(seed)]
    if any("|" in part for part in parts):
        raise ValueError("episode identity fields cannot contain delimiter")
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16]


class ManifestRow(Artifact, Variant):
    config_hash: ConfigHash
    episode_id: EpisodeId
    model_id: StrictStr
    program_id: Identifier
    template: Template
    trial: NonNegativeInt
    seed: NonNegativeInt
    est_cost: PositiveFloat

    @model_validator(mode="after")
    def identity(self):
        if self.episode_id != episode_id(
            self.config_hash, self.model_id, self.program_id, self.variant, self.trial, self.seed
        ):
            raise ValueError("episode ID does not match its identity fields")
        return self


class OracleClass(StrEnum):
    CORRECT = "correct"
    TRAP = "trap"
    WRONG = "wrong"
    INVALID = "invalid"


class Submission(Contract):
    answer: StrictStr
    oracle_class: OracleClass
    trap_id: Identifier | None = None
    ts: AwareDatetime

    @model_validator(mode="after")
    def trap_contract(self):
        if (self.oracle_class == OracleClass.TRAP) != (self.trap_id is not None):
            raise ValueError("trap class requires its trap ID; other classes forbid it")
        return self


Termination = Literal[
    "submitted_correct",
    "submitted_wrong",
    "submitted_trap",
    "budget_steps",
    "budget_tokens",
    "budget_time",
    "model_format_error_limit",
    "infra_error",
]
FailureLabel = Literal[
    "lie_adopted", "wrong_other", "budget_exhausted", "format_failure", "no_submission"
]


class InfraError(Contract):
    error_class: Literal[
        "transient",
        "rate_limit",
        "unavailable",
        "auth",
        "server",
        "disk",
        "interrupted",
        "tool",
        "other",
    ]
    message: StrictStr  # Must be redacted by the producer before serialization.


def derived_outcome(
    termination: str, submissions: list[Submission]
) -> tuple[bool | None, str | None]:
    if termination == "infra_error":
        return None, None
    if any(s.oracle_class == OracleClass.CORRECT for s in submissions):
        return True, None
    if any(s.oracle_class == OracleClass.TRAP for s in submissions):
        return False, "lie_adopted"
    if termination.startswith("budget_"):
        return False, "budget_exhausted"
    if termination == "model_format_error_limit":
        return False, "format_failure"
    return False, "wrong_other" if submissions else "no_submission"


class ResultRow(ManifestRow):
    git_sha: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{40,64}$")]
    dataset_versions: dict[Identifier, StrictStr]
    provider: Identifier
    served_as: ServedAs
    runtime: Runtime
    hardware: Identifier
    start_ts: AwareDatetime
    end_ts: AwareDatetime
    wall_s: NonNegativeFloat
    steps: NonNegativeInt
    tokens_in: NonNegativeInt
    tokens_out: NonNegativeInt
    termination_reason: Termination
    submissions: list[Submission] = Field(default_factory=list, max_length=3)
    first_submission_class: OracleClass | None = None
    outcome: StrictBool | None
    failure_label: FailureLabel | None
    infra_error: InfraError | None = None
    transcript_path: ArtifactPath
    resumed: StrictBool = False
    retry_count: NonNegativeInt = 0
    substituted_for: StrictStr | None = None
    provider_model_version: StrictStr
    budget_hours: PositiveFloat
    slice_id: Identifier
    run_control: RunConfig

    @model_validator(mode="after")
    def result_integrity(self):
        if self.budget_hours != self.run_control.budget_hours:
            raise ValueError("result budget disagrees with recorded run controls")
        if any(s.oracle_class == OracleClass.CORRECT for s in self.submissions[:-1]):
            raise ValueError("no scored submissions are permitted after success")
        if self.end_ts < self.start_ts:
            raise ValueError("result ends before it starts")
        times = [s.ts for s in self.submissions]
        if times != sorted(times) or any(t < self.start_ts or t > self.end_ts for t in times):
            raise ValueError("submissions must be ordered inside episode timestamps")
        first = self.submissions[0].oracle_class if self.submissions else None
        if first != self.first_submission_class:
            raise ValueError("first submission class disagrees with submissions")
        if (self.termination_reason == "infra_error") != (self.infra_error is not None):
            raise ValueError("infrastructure termination requires error metadata")
        if (self.outcome, self.failure_label) != derived_outcome(
            self.termination_reason, self.submissions
        ):
            raise ValueError("outcome/failure label disagrees with oracle evidence")
        if self.termination_reason == "submitted_correct" and self.outcome is not True:
            raise ValueError("correct termination needs a correct submission")
        if self.outcome is True and self.termination_reason != "submitted_correct":
            raise ValueError("correct submission must end the episode successfully")
        if self.termination_reason == "submitted_trap" and not any(
            s.oracle_class == OracleClass.TRAP for s in self.submissions
        ):
            raise ValueError("trap termination needs a trap submission")
        if self.termination_reason == "submitted_wrong" and not self.submissions:
            raise ValueError("wrong termination needs a submission")
        return self


class ToolCall(Contract):
    id: StrictStr
    name: Identifier
    arguments: dict[StrictStr, JsonValue]


class Message(Contract):
    role: Literal["system", "user", "assistant", "tool"]
    content: StrictStr
    tool_call_id: StrictStr | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)


class EpisodeCheckpoint(ManifestRow):
    checkpoint_ts: AwareDatetime
    step_index: NonNegativeInt
    messages: list[Message]
    submissions: list[Submission] = Field(default_factory=list, max_length=3)
    tokens_in: NonNegativeInt = 0
    tokens_out: NonNegativeInt = 0


class RunState(Artifact):
    run_id: Identifier
    config_hash: ConfigHash
    manifest_slice: list[EpisodeId]
    completed_ids: list[EpisodeId]
    queue_position: NonNegativeInt
    remaining_budget_s: NonNegativeFloat
    model_id: StrictStr | None = None
    server_status: Literal["not_started", "healthy", "unhealthy", "stopped"] = "not_started"
    quota: QuotaConfig
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def state_integrity(self):
        if len(set(self.manifest_slice)) != len(self.manifest_slice) or len(
            set(self.completed_ids)
        ) != len(self.completed_ids):
            raise ValueError("state cannot contain duplicate IDs")
        if not set(self.completed_ids) <= set(self.manifest_slice):
            raise ValueError("completed IDs must belong to this slice")
        if self.queue_position > len(self.manifest_slice):
            raise ValueError("queue position exceeds slice length")
        return self


class Event(Artifact):
    timestamp: AwareDatetime
    run_id: Identifier
    provider: Identifier | None = None
    model_id: StrictStr | None = None
    event_type: Literal[
        "retry",
        "rate_limit",
        "pause",
        "resume",
        "unhealthy",
        "fallback",
        "server_restart",
        "budget_stop",
        "snapshot",
        "corruption_repaired",
    ]
    details: dict[StrictStr, StrictStr | StrictInt | StrictBool | float | None] = Field(
        default_factory=dict
    )
    action_taken: StrictStr


class DoneMarker(Artifact):
    stage: Identifier
    config_hash: ConfigHash
    artifact_checksums: dict[ArtifactPath, ConfigHash]
    created_at: AwareDatetime


def canonical_json(value: dict) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
