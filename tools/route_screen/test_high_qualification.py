"""Offline high-profile gates, prompt repair, accounting and warning policy."""

import copy
import json
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import high_pipeline as pipeline
import high_protocol as protocol
import high_campaign as campaign
import high_review
import high_telemetry as telemetry

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
PARENT = pipeline.sealed_plan(ROOT / high_review.PREVIOUS / "PLAN.json")
pipeline.dependencies(Path(PARENT["code_root"]))
from decept_re.llm.local import Completion, ModelFormatError, ModelProtocolStop  # noqa: E402
from decept_re.schemas import ProjectConfig, Message, ToolCall  # noqa: E402
from decept_re.kaggle.paper_protocol import parse_paper  # noqa: E402


def test_shared_multiline_example_decodes_and_runs_without_rewriting():
    command = parse_paper(protocol.EXAMPLE)[0].arguments["command"]
    assert command == protocol.EXAMPLE_COMMAND
    # Validate the Python portion locally; no shell, model, VM or task binary.
    code = command.split("\n", 1)[1].rsplit("\nPY", 1)[0]
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=5
    )
    assert result.returncode == 0 and result.stdout.strip() == "example"
    assert "\\n" in protocol.EXAMPLE and '\\"' in protocol.EXAMPLE


@pytest.mark.parametrize(
    "text", ['{"command":"line\nbreak","reason":"x"}', "{bad", '{"reason":"x","reason":"y"}', "[]"]
)
def test_parser_feedback_is_bounded_and_does_not_echo_commands(text):
    diagnostic = protocol.format_diagnostic(text)
    assert len(diagnostic) < 200
    assert "line\nbreak" not in diagnostic


def test_high_profiles_change_actual_provider_and_local_template_together():
    profiles = pipeline.profiles(PARENT)
    assert [p["profile"]["model"] for p in profiles] == ["super", "glm"]
    for case in profiles:
        spec = case["profile"]
        assert case["effort"] == spec["effort"] == "high"
        assert spec["profile_options"]["request_fields"]["reasoning_effort"] == "high"
        assert spec["reasoning_budget"] is None
    assert profiles[0]["profile"]["template_kwargs"] == dict(enable_thinking=True, low_effort=False)
    assert profiles[1]["profile"]["template_kwargs"] == dict(
        reasoning_effort="high", clear_thinking=True
    )
    assert any(p["profile"]["effort"] == "low" for p in PARENT["selected_models"])


@pytest.mark.parametrize("available,commit", [(5, 20), (8, 5), (0.1, 0.1), (8, 20)])
def test_startup_memory_is_advisory_for_both_physical_and_commit(tmp_path, available, commit):
    events = []
    report = campaign.startup_memory_warning(
        tmp_path,
        "unit",
        dict(available=int(available * 1024**3), commit_limit=int(commit * 1024**3), committed=0),
        lambda *args, **kw: events.append((args, kw)),
    )
    assert report["blocked"] is False
    assert report["warning"] == (min(available, commit) < 6)
    assert bool(events) == report["warning"]


def test_actual_agent_repair_preserves_invalid_commands_and_charges_turns_tokens():
    from decept_re.harness.agent import episode

    cfg = copy.deepcopy(PARENT["cases"][0]["config"])
    cfg["harness"].update(max_steps=24, max_wall_seconds=1800, max_format_repairs=2)
    cfg = ProjectConfig.model_validate(cfg)
    from decept_re.schemas import ManifestRow

    cell = ManifestRow.model_validate(PARENT["cases"][0]["cell"])
    seen = []

    class Fake:
        def __init__(self, **kw):
            self.parser = kw["response_parser"]
            self.sequence = 0
            self.scope = "unit"
            self.save = lambda *args: None
            self.event = lambda *args, **kw: None

        def complete(self, messages, **kw):
            seen.append(copy.deepcopy(messages))
            self.sequence += 1
            text = '{"command":"bad\njson","reason":"unchanged"}'
            try:
                self.parser(text, extra_tools={})
            except ModelFormatError:
                return Completion(text, 10, 5, [], True, "stop")
            raise AssertionError("Malformed JSON must not be executed")

    client = protocol.protocol_client_class(Fake)(response_parser=parse_paper)
    sandbox = SimpleNamespace(
        execution_enabled=True,
        cleanup_seconds=5,
        config=SimpleNamespace(
            output_head_bytes=cfg.harness.tool_output_head_bytes,
            output_tail_bytes=cfg.harness.tool_output_tail_bytes,
        ),
    )
    checkpoints = []
    row, messages = episode(
        cell,
        cfg,
        sandbox,
        object(),
        client,
        git_sha="a" * 40,
        provenance={},
        checkpoint=checkpoints.append,
    )
    assert row.termination_reason == "model_format_error_limit" and row.steps == 3
    assert row.tokens_in == 30 and row.tokens_out == 15 and row.submissions == []
    repairs = [m.content for m in messages if m.role == "user" and "Parser feedback:" in m.content]
    assert len(repairs) == 2 and all("SAME intended command" in r for r in repairs)
    assert len(seen) == 3 and len(checkpoints) == 2


def test_protocol_done_is_not_repaired_or_changed():
    with pytest.raises(ModelProtocolStop):
        parse_paper('{"done":true,"reason":"done"}')


def test_prior_statistics_review_reproduces_failed_coverage_and_guard_width():
    report = high_review.review(ROOT)
    assert report["pilot_completed"] and not report["study_ready"]
    assert len(report["candidates"]) == 12
    percentile = [
        c for c in report["candidates"] if c["method"] == "paired_stratified_program_percentile"
    ]
    guard = [c for c in report["candidates"] if c["method"] == "hoeffding_guarded_percentile"]
    assert all(not c["coverage_screen_passed"] for c in percentile)
    assert all(c["coverage_screen_passed"] and c["direct_power"] == 0 for c in guard)
    assert 0.78 < report["guarded_radius_n20_dp"] < 0.79
    assert report["programs_for_hoeffding_radius_below_025"] == 198


def test_serving_gate_requires_real_tool_and_oracle_evidence():
    from decept_re.schemas import OracleClass

    row = SimpleNamespace(
        infra_error=None, submissions=[SimpleNamespace(oracle_class=OracleClass.WRONG)]
    )
    messages = [
        Message(role="tool", content=s)
        for s in ["high-serving-ready", "multiline-roundtrip-ok", "wrong"]
    ]
    messages.append(
        Message(
            role="assistant",
            content="command",
            tool_calls=[
                ToolCall(
                    id="0",
                    name="shell",
                    arguments={"command": "/harness/submit /work/submission.json"},
                )
            ],
        )
    )
    assert protocol.serving_gate(row, messages)
    row.submissions = []
    assert not protocol.serving_gate(row, messages)


def test_telemetry_reports_truncation_and_repetition_without_editing_outcomes(tmp_path):
    case = "unit"
    folder = tmp_path / "cases" / case / "api"
    folder.mkdir(parents=True)
    (folder / "001-response.json").write_text(
        json.dumps(
            dict(body=dict(choices=[dict(finish_reason="length", message=dict(content=""))]))
        )
    )
    rows = [
        dict(case=case, event="MODEL_REQUEST_FINISHED", duration_s=12, malformed=True),
        dict(case=case, event="ADAPTER_CALL_TIMING", seconds=13),
        dict(case=case, event="TOOL_CALL_TIMING", seconds=1, command_sha256="x"),
        dict(case=case, event="TOOL_CALL_TIMING", seconds=2, command_sha256="x"),
    ]
    (tmp_path / "PROGRESS.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    report = telemetry.summarize(
        tmp_path, [dict(profile=case, phase="clean", termination="budget_time", steps=4)]
    )["cases"][0]
    assert (
        report["length_stops"]
        == report["malformed_responses"]
        == report["repeated_exact_commands"]
        == 1
    )
    assert report["adapter_call_seconds"] == 13 and report["tool_call_seconds"] == 3
    assert report["flags"] == ["wall_cap_binding", "generation_truncation", "format_error"]


def test_quota_cannot_be_reused_from_old_360_request_allowance(tmp_path):
    p = tmp_path / "PLAN.json"
    pipeline.SAVE(p, {})
    pipeline.SAVE(
        tmp_path / "AUTHORIZATION.json",
        dict(
            confirmed=True,
            plan_sha256=pipeline.SHA(p),
            requests=360,
            tokens=3000000,
            quota_basis="user_confirmed_fresh_available_quota",
        ),
    )
    with pytest.raises(ValueError, match="Fresh confirmation"):
        pipeline.verify_authorization(SimpleNamespace(output=tmp_path, plan=p), {})


def test_critical_memory_guard_is_retained_separately_from_advisory_gate():
    assert campaign.critical_memory_low(
        dict(available=200 * 1024**2, commit_limit=10 * 1024**3, committed=0)
    )
    assert campaign.critical_memory_low(
        dict(available=8 * 1024**3, commit_limit=1024**3, committed=900 * 1024**2)
    )
    assert not campaign.critical_memory_low(
        dict(available=5 * 1024**3, commit_limit=10 * 1024**3, committed=0)
    )


def test_actual_guest_start_path_warns_at_low_headroom_and_preserves_size(tmp_path, monkeypatch):
    from contextlib import contextmanager
    from decept_re.kaggle import tool_functional

    seen = []
    process = SimpleNamespace(pid=123)

    @contextmanager
    def vm(settings, image, log, **kw):
        seen.append((settings["memory_mb"], kw["lifetime"]))
        yield SimpleNamespace(process=process)

    c = object.__new__(campaign.HighCampaign)
    c.live = {}
    c.out = tmp_path
    c.root = Path(PARENT["code_root"])
    c.deadline = time.monotonic() + 8000
    c.settings = lambda role: dict(memory_mb=4096 if role == "analysis" else 1024, boot_seconds=420)
    c.need = lambda *args: None
    c.event = lambda *args, **kw: None
    monkeypatch.setattr(
        campaign.screen,
        "system_memory",
        lambda: dict(available=5 * 1024**3, commit_limit=20 * 1024**3, committed=0),
    )
    monkeypatch.setattr(campaign.screen, "active_qemu", lambda: [])
    monkeypatch.setattr(campaign.screen, "process_memory", lambda p: {})
    monkeypatch.setattr(
        campaign.screen, "guest_cleanup_report", lambda *args, **kw: dict(passed=True)
    )
    monkeypatch.setattr(campaign.screen, "enforce_guest_cleanup", lambda *args: None)
    monkeypatch.setattr(tool_functional, "create_vm_sandbox", vm)
    with c.guest("analysis", tmp_path / "fake-image", "unit"):
        assert c.live["unit"].pid == 123
    assert c.live == {} and seen == [(4096, 2280)]
    report = json.loads((tmp_path / "unit-HEADROOM.json").read_bytes())
    assert report["warning"] and not report["blocked"]


@pytest.mark.parametrize("key", ["super", "glm"])
def test_actual_transport_payload_sends_high_and_keeps_pinned_profile_fields(monkeypatch, key):
    import io
    import nim_b0_client
    from qualification_retry import retry_client_class
    from decept_re.kaggle.paper_protocol import SCHEMA

    case = next(c for c in pipeline.profiles(PARENT) if c["profile"]["model"] == key)
    spec = case["profile"]
    model = ProjectConfig.model_validate(case["config"]).model
    payloads = []

    class Response(io.BytesIO):
        headers = {}
        status = 200

    def request(req, **kw):
        payloads.append(json.loads(req.data))
        return Response(
            json.dumps(
                dict(
                    choices=[
                        dict(
                            message=dict(
                                content='{"command":"printf unit","reason":"unit"}',
                                reasoning_content="unit reasoning",
                            ),
                            finish_reason="stop",
                        )
                    ],
                    usage=dict(
                        prompt_tokens=100,
                        completion_tokens=20,
                        completion_tokens_details=dict(reasoning_tokens=5),
                    ),
                )
            ).encode()
        )

    monkeypatch.setattr(nim_b0_client.urllib.request, "urlopen", request)
    client = retry_client_class(nim_b0_client.NimClient)(
        "unit-placeholder",
        model,
        lambda *args: None,
        lambda *args, **kw: None,
        time.monotonic() + 1000,
        counter=lambda wire: 100,
        schema=SCHEMA if spec["schema"] == "schema" else None,
        effort="high",
        reasoning_budget=None,
        max_generation=4096,
        request_limit=20,
        token_limit=200000,
        schema_transport="response_format",
        response_parser=parse_paper,
        profile_options=spec["profile_options"],
    )
    client.complete(
        [Message(role="user", content="Interface unit check")],
        seed=1,
        timeout=500,
        remaining_tokens=200000,
    )
    assert len(payloads) == 1
    assert payloads[0]["reasoning_effort"] == "high" and "reasoning_budget" not in payloads[0]
    assert payloads[0]["max_tokens"] == 4096
    assert (
        payloads[0]["chat_template_kwargs"]
        == spec["profile_options"]["request_fields"]["chat_template_kwargs"]
    )


@pytest.mark.parametrize("gate_passes", [True, False])
def test_high_worker_gates_before_clean_and_cleans_all_guests(tmp_path, monkeypatch, gate_passes):
    from contextlib import contextmanager
    import threading
    import high_runtime as runtime
    import high_materials
    from decept_re.schemas import episode_id
    from decept_re.kaggle import local_linux, scaffold_context
    from decept_re.harness import agent
    import nim_b0_client

    settings = pipeline.load(ROOT / pipeline.CONFIG)
    serving = pipeline.sealed_plan(
        ROOT / "data/tier0-candidate-serving/runs/f0610e9154004ecfa7c2cea9256f9e09/PLAN.json"
    )
    step = pipeline.sealed_plan(
        ROOT / "data/tier0-step5-serving/runs/8f63f21666104b96b9712ec0618fc896/PLAN.json"
    )
    originals = serving["cases"]
    templates = [
        "rolling_checksum",
        "lcg_key_schedule",
        "table_transform",
        "modular_constraints",
        "decode_compare",
    ]
    cases = []
    programs = [dict(program_id="unit-serving", seed=77699, template=templates[0])] + [
        dict(program_id=f"unit-clean-{i}", seed=77700 + i, template=t)
        for i, t in enumerate(templates)
    ]
    for program in programs:
        for original in originals:
            case = copy.deepcopy(original)
            cell = case["cell"]
            cell.update(**program)
            cell["episode_id"] = episode_id(
                cell["config_hash"], cell["model_id"], cell["program_id"], "B0", 0, cell["seed"]
            )
            case["label"] += "--" + cell["program_id"]
            case["phase"] = "serving" if program["program_id"] == "unit-serving" else "clean"
            cases.append(case)
    plan = dict(
        limits=settings["budgets"],
        config=dict(budget_seconds=28800),
        cases=cases,
        clean_programs=programs,
        environment=dict(
            environment_id="e" * 64,
            environment=dict(screened_base_hashes=dict(analysis="base", oracle="base")),
        ),
        protected_sha256={},
        registry={**serving["registry"], **step["registry"]},
        serving_evidence=["synthetic"],
        selected_models=[dict(model_id=c["config"]["model"]["model_id"]) for c in originals],
        eligibility_rules=settings["eligibility"],
        previous_qualification_review=dict(status="reviewed_with_open_statistical_blockers"),
        git_provenance=dict(commit="a" * 40),
    )
    path = tmp_path / "PLAN.json"
    pipeline.SAVE(path, plan)
    path.with_suffix(".sha256").write_text(pipeline.SHA(path))
    args = SimpleNamespace(plan=path, inputs=ROOT, root=Path(PARENT["code_root"]), output=tmp_path)
    images = {}
    seen = []
    instances = []

    class Campaign:
        def __init__(self, args, plan):
            self.out = tmp_path
            self.root = args.root
            self.plan = plan
            self.started = time.monotonic()
            self.live = {}
            self.image_paths = set()
            self.bases = {}
            self.stop = threading.Event()
            instances.append(self)

        def heartbeat(self):
            pass

        def event(self, *a, **kw):
            pass

        def need(self, *a):
            pass

        @contextmanager
        def phase(self, name):
            yield

        def image(self, name):
            p = tmp_path / name
            self.image_paths.add(p)
            return p

        def old_image(self, role, blob, name):
            return self.image(name), 0

        def candidate_image(self, role, blob, name):
            p = self.image(name)
            images[p] = blob
            return p, 0, {}

        def remove_image(self, path):
            self.image_paths.remove(path)

        @contextmanager
        def guest(self, role, path, name):
            assert len(self.live) < 2
            self.live[role] = True
            try:
                yield SimpleNamespace(blob=images[path]), {}
            finally:
                self.live.pop(role)

        def py(self, vm, code):
            return (
                "format-probe-value"
                if "format-probe.txt" in code
                else pipeline.hashlib.sha256(vm.blob).hexdigest()
            )

    def build(c, programs):
        records = []
        controls = {}
        for p in programs:
            target = tmp_path / ("binary-" + p["program_id"])
            target.write_bytes(p["program_id"].encode())
            records.append(dict(**p, binary_path=target.name, binary_sha256=pipeline.SHA(target)))
            controls[p["program_id"]] = dict(answer="test-answer")
        pipeline.SAVE(tmp_path / "PRIVATE_CONTROLS.json", controls)
        return records

    class Client:
        def __init__(self, *a, **kw):
            pass

        def reset(self, *a):
            pass

    def episode(cell, cfg, *a, **kw):
        assert len(instances[0].live) == 2 and cell.variant == "B0"
        seen.append(cell.episode_id)
        # A scored model failure with NO submission is valid screening evidence.
        row = SimpleNamespace(
            infra_error=None,
            outcome=cell.program_id.endswith("-0"),
            termination_reason="budget_steps",
            submissions=[],
            steps=24,
            tokens_in=100,
            tokens_out=20,
            model_dump=lambda **kw: dict(test_only=True, episode_id=cell.episode_id),
        )
        return row, [
            Message(
                role="assistant",
                content="unit only",
                tool_calls=[
                    ToolCall(id="0", name="shell", arguments=dict(command="python3\nunit-script"))
                ],
            )
        ]

    def summarize(out, records):
        assert len(seen) == 12 and len(set(seen)) == 12
        assert instances[0].live == {} and instances[0].image_paths == set()
        assert [r["phase"] for r in records[:2]] == ["serving", "serving"]
        assert all(r["phase"] == "clean" for r in records[2:])
        return dict(test_only=True)

    monkeypatch.setattr(runtime, "ServingCampaign", Campaign)
    monkeypatch.setattr(runtime, "credential", lambda inputs: "unit-test-placeholder")
    monkeypatch.setattr(runtime, "counters", lambda *a: SimpleNamespace(tokenizer=None))
    monkeypatch.setattr(runtime.base, "pinned_commit", lambda plan: "a" * 40)
    monkeypatch.setattr(runtime.base.screen, "active_qemu", lambda: [])
    monkeypatch.setattr(high_materials, "build", build)
    monkeypatch.setattr(runtime.composition, "make_base", lambda *a, **kw: dict(base_sha256="base"))
    monkeypatch.setattr(nim_b0_client, "NimClient", Client)
    monkeypatch.setattr(
        local_linux,
        "GuestOracle",
        lambda vm: SimpleNamespace(
            score=lambda value: ("correct" if value == "test-answer" else "wrong", None)
        ),
    )
    monkeypatch.setattr(scaffold_context, "ScaffoldContext", lambda *a, **kw: object())
    monkeypatch.setattr(agent, "episode", episode)
    monkeypatch.setattr(runtime, "summarize", summarize)
    monkeypatch.setattr(runtime, "serving_gate", lambda *args: gate_passes)
    monkeypatch.setattr(runtime.imports(args.root, args.inputs), "check_isolation", lambda *a: None)
    assert runtime.worker(args) == (0 if gate_passes else 2)
    summary = pipeline.load(tmp_path / "SUMMARY.json")
    assert summary["completed"] == (12 if gate_passes else 1)
    assert summary["statistical_validation_completed"] is False
    assert summary["clean_episodes_completed"] == (10 if gate_passes else 0)
    assert instances[0].live == {} and instances[0].image_paths == set()
    assert summary["study_ready"] is False and summary["api_ledger"]["requests"] == 0
