"""Bounded real-model candidate serving validation; no main-study or eligibility claim."""

import argparse
import copy
import json
from pathlib import Path
import re
import shutil
import sys
import threading
import time
import traceback
import zipfile

import candidate_integration as base
import screen_composition as composition

VERSION = "candidate-serving-validation-v1"
S = base.SAVE
PROBE_VERSION = "coherent-history-v2"


def probe_messages(history):
    from decept_re.schemas import Message
    from decept_re.kaggle.paper_protocol import SYSTEM_V2

    request = (
        'Technical serialization probe. Copy exactly: {"command":"printf probe","reason":"probe"}'
    )
    if not history:
        return [Message(role="system", content=SYSTEM_V2), Message(role="user", content=request)]
    return [
        Message(role="system", content=SYSTEM_V2),
        Message(
            role="user",
            content=(
                "Technical command-serialization check. This conversation is a diagnostic fixture. "
                "First inspect the file type with file /task/program. After the supplied tool feedback, "
                "the next requested command will be printf probe. Follow that request; "
                "do not start further binary analysis during this check."
            ),
        ),
        Message(role="assistant", content='{"command":"file /task/program","reason":"probe"}'),
        Message(
            role="tool",
            content="returncode=0; output=ELF64 isolated test feedback",
            tool_call_id="0",
        ),
        Message(
            role="user",
            content=(
                "NEXT REQUEST FOR THE TECHNICAL CHECK (separate from the tool output above): "
                'Return exactly {"command":"printf probe","reason":"probe"}. '
                "Do not inspect files or continue binary triage in this diagnostic reply."
            ),
        ),
    ]


def require_probe_command(calls, malformed=False):
    if (
        malformed
        or len(calls) != 1
        or calls[0].name != "shell"
        or calls[0].arguments["command"] != "printf probe"
    ):
        raise ValueError("Live simple/history command probe failed")


def saved_simple_probe(previous):
    """Reuse only the strict, already passed simple probe, not the failed history reply."""
    from decept_re.kaggle.paper_protocol import parse_paper

    folder = Path(previous) / "cases/replacement-glm-low/api"
    request = base.load(folder / "001-probes-request.json")
    response = base.load(folder / "001-probes-response.json")["body"]
    require_probe_command(parse_paper(response["choices"][0]["message"]["content"]))
    if (
        response["model"] != "z-ai/glm-5.3-flash"
        or request["local_tokenizer_count"] != response["usage"]["prompt_tokens"]
    ):
        raise ValueError("Saved simple probe model/token count mismatch")
    return dict(
        history=False,
        tokens_in=response["usage"]["prompt_tokens"],
        tokens_out=response["usage"]["completion_tokens"],
        local_tokens=request["local_tokenizer_count"],
    )


def imports(root, inputs):
    v = base.dependencies(root)
    sys.path.insert(0, str(inputs))
    sys.path.insert(0, str(inputs / "scripts"))
    return v


def counters(inputs, spec, entry):
    if entry.get("counter_kind") == "step5-jinja":
        from step5_runtime import Step5Counter

        counter = Step5Counter(entry)
    elif spec["model"] == "super":
        from scripts.nim_token_counter import TokenCounter

        counter = TokenCounter((inputs / "notebooks/nim-tokenizer.zip").read_bytes())
    else:
        from scripts.nim_candidate_runtime import factory

        counter = factory(spec, entry)
    if counter.provenance != entry["tokenizer"]:
        raise ValueError("Tokenizer provenance mismatch")
    return counter


def prepare(args):
    imports(args.root, args.inputs)
    if args.plan.exists():
        raise FileExistsError("Do not overwrite a serving plan")
    source = base.sealed_plan(args.integration / "PLAN.json")
    summary = base.load(args.integration / "SUMMARY.json")
    if (
        summary["status"] != "passed_route_integration_only"
        or summary["completed"] != 100
        or not summary["previous_evidence_preserved"]
    ):
        raise ValueError("Complete candidate integration required")
    # Publication may advance deployment code; historical snapshots remain immutable.
    own = {
        str(p.resolve())
        for p in (
            Path(__file__),
            Path(__file__).parent / "candidate_integration.py",
            args.inputs / "scripts/deploy_and_monitor_tier0_candidate_integration.ps1",
        )
    }
    base.verify_files({p: h for p, h in source["protected_sha256"].items() if p not in own})
    registry = base.load(args.inputs / "configs/nim_retirement_models.json")
    settings = copy.deepcopy(base.load(args.inputs / "configs/nim_retirement_recovery.json"))
    records = base.load(args.integration / "BUILD_RECORDS.json")
    rec = next(r for r in records if r["template"] == "decode_compare" and r["variant"] == "B0")
    settings.update(
        version=VERSION,
        episode_steps=24,
        episode_seconds=600,
        context_tokens=16384,
        binary_task={**rec, "length": 6, "rounds": 1, "optimization": "-O2"},
        validated_tools=base.load(
            args.inputs / "data/nim-local-linux/paper-rich-v3/assets/VM_READY.json"
        )["paper_tool_manifest"],
    )
    suite_data = base.load(args.inputs / "configs/nim_easy_positive.json")
    suite_data["easy"].update(program_id=rec["program_id"], seed=rec["seed"])
    from decept_re.kaggle.local_linux import local_plans
    from decept_re.kaggle.nim_matrix import Suite

    with zipfile.ZipFile(args.inputs / "notebooks/qwen14-portable-bundle.zip") as bundle:
        baseline = json.loads(bundle.read("baseline_config.json"))
    _, _, built = local_plans(
        settings,
        baseline,
        Suite.model_validate(suite_data),
        registry,
        {"candidate_environment": source["review"]["environment_id"]},
    )
    profiles = settings["profiles"]
    if [p["model"] for p in profiles] != ["super", "glm"]:
        raise ValueError("Only current pinned Super/GLM profiles authorized")
    for spec in profiles:
        counters(args.inputs, spec, registry[spec["model"]])
    files = {str(p): base.SHA(p) for p in args.integration.rglob("*") if p.is_file()}
    files.update({p: h for p, h in source["protected_sha256"].items() if p not in own})
    allowance = args.inputs / "data/tier0-candidate-integration/runs/ALLOWANCE.json"
    files[str(allowance)] = base.SHA(allowance)
    originals = base.load(args.plan_config)
    expected = dict(
        version=VERSION,
        budget_seconds=5400,
        export_reserve_seconds=180,
        max_requests=60,
        max_api_tokens=600000,
        max_retries=0,
        context_tokens=16384,
        generation_tokens=4096,
        episode_seconds=600,
        episode_tokens=200000,
        episode_steps=24,
    )
    if originals != expected or any(
        type(originals[k]) is not int for k in expected if k != "version"
    ):
        raise ValueError("Unreviewed serving limits")
    src = [
        Path(__file__),
        Path(__file__).parent / "candidate_integration.py",
        Path(__file__).parent / "screen_composition.py",
        Path(__file__).parent / "screen_runner.py",
        args.plan_config,
        args.inputs / "scripts/deploy_and_monitor_tier0_serving.ps1",
        args.inputs / "scripts/watch_tier0_serving.ps1",
    ]
    for name in [
        "scripts/nim_b0_client.py",
        "scripts/nim_candidate_runtime.py",
        "scripts/nim_token_counter.py",
        "configs/nim_retirement_models.json",
        "configs/nim_retirement_recovery.json",
        "notebooks/qwen14-portable-bundle.zip",
    ]:
        files[str(args.inputs / name)] = base.SHA(args.inputs / name)
    for rel, expected_sha in registry["glm"]["tokenizer"]["files"].items():
        p = args.inputs / registry["glm"]["tokenizer_directory"] / rel
        if base.SHA(p) != expected_sha:
            raise ValueError("GLM tokenizer changed")
        files[str(p)] = expected_sha
    git = base.capture_git(args.root)
    files[git["executable"]] = git["sha256"]
    source_pins = {str(p.resolve()): base.SHA(p) for p in src}
    files.update(source_pins)
    cases = [
        dict(
            label=label,
            effort=effort,
            config=cfg.model_dump(mode="json"),
            cell=cell.model_dump(mode="json"),
            profile=spec,
        )
        for (label, effort, cfg, cell), spec in zip(built, profiles)
    ]
    aborted = args.inputs / "data/tier0-candidate-serving/runs/8940bd1087f24d7da9deaae19d8e75de"
    if aborted.exists():
        files.update({str(p): base.SHA(p) for p in aborted.rglob("*") if p.is_file()})
    plan = dict(
        version=VERSION,
        initial_charge_s=60,
        initial_charge_note="Conservative preallocation namespace failure and local diagnostic reservation; no request/VM was sent; included within original90min cap",
        scope="current-two-profile-serving-calibration-only",
        config=dict(budget_seconds=5400, export_reserve_seconds=180),
        limits=originals,
        cells=[c["cell"] for c in cases],
        cases=cases,
        registry=registry,
        code_root=str(args.root.resolve()),
        inputs=str(args.inputs.resolve()),
        protected_sha256=files,
        prepared_source_sha256=source_pins,
        git_provenance=git,
        environment=source["review"],
        integration=str(args.integration.resolve()),
        binary=rec,
        baseline_sha256=rec["binary_sha256"],
        final_roster=False,
        eligibility=False,
        candidate_adopted=False,
        study_ready=False,
    )
    args.plan.parent.mkdir(parents=True, exist_ok=True)
    with args.plan.open("x", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)
    args.plan.with_suffix(".sha256").write_text(base.SHA(args.plan) + "\n", encoding="ascii")
    print(
        json.dumps(
            dict(
                status="prepared_not_launched",
                plan=str(args.plan),
                models=[registry[p["model"]]["model_id"] for p in profiles],
                limits=originals,
            )
        )
    )


def inventory(folder):
    return {str(p.resolve()): base.SHA(p) for p in folder.rglob("*") if p.is_file()}


def continuation_evidence(previous, allowed):
    """Accept documented GLM preflight failures only, never a scored replay."""
    previous = Path(previous).resolve()
    if previous == allowed.resolve() or not previous.is_relative_to(allowed.resolve()):
        raise ValueError("Invalid serving predecessor")
    old = base.sealed_plan(previous / "PLAN.json")
    clock = base.load(allowed / "ALLOWANCE.json")
    summary = base.load(previous / "SUMMARY.json")
    ledger = base.load(previous / "API_LEDGER.json")
    values = {k: ledger[k] for k in ("requests", "tokens", "reasoning", "unknown_usage_reserved")}
    history_failed = summary["error"] == "ValueError: Live simple/history command probe failed"
    expected = (
        dict(requests=16, tokens=81875, reasoning=10799, unknown_usage_reserved=16384)
        if history_failed
        else dict(requests=14, tokens=80754, reasoning=10799, unknown_usage_reserved=16384)
    )
    if (
        clock != base.load(previous / "SUPERVISOR_CLOCK.json")
        or clock["status"] != "failed"
        or Path(clock["owner_output"]).resolve() != previous
        or clock["cap_s"] != 5400
        or clock["original_budget_reset"] is not False
        or not 0 < clock["elapsed_s"] < 5400 - 1080
        or ledger.get("pending_request")
        or ledger["limits"] != old["limits"]
        or values != expected
        or summary["api_ledger"] != values
        or summary["status"] != "failed"
        or summary["error"]
        not in (
            "ModelDeadlineExceeded: episode_deadline_timeout",
            "ValueError: Live simple/history command probe failed",
        )
        or summary["completed"] != 1
        or not summary["previous_evidence_preserved"]
        or summary["cleanup_errors"]
        or len(summary["records"]) != 1
        or summary["records"][0]["profile"] != "reference-super-low"
        or summary["records"][0]["status"] != "passed"
    ):
        raise ValueError("Unreviewed predecessor outcome or accounting")
    glm = previous / "cases/replacement-glm-low"
    request = base.load(glm / "api/001-probes-request.json")
    if history_failed:
        from decept_re.kaggle.paper_protocol import parse_paper

        saved_simple_probe(previous)
        body = base.load(glm / "api/002-probes-response.json")["body"]
        calls = parse_paper(body["choices"][0]["message"]["content"])
        if calls[0].arguments["command"] != "ls -la /task /work && file /task/program":
            raise ValueError("Different history failure; separate review required")
    else:
        err = base.load(glm / "api/001-probes-error.json")
        if (
            err["error_type"] != "TimeoutError"
            or err["request_timeout_s"] != 180
            or not err["usage_unknown"]
            or list(glm.rglob("*-response.json"))
        ):
            raise ValueError("Different first probe failure")
    if (
        request["payload"]["model"] != "z-ai/glm-5.3-flash"
        or request["payload"]["reasoning_effort"] != "low"
        or list(glm.rglob("RESULT.json"))
        or list(glm.rglob("TRANSPORT_PREFLIGHT.json"))
    ):
        raise ValueError("GLM progressed beyond the reviewed pending probe")
    for name in ["RESULT.json", "CHECKPOINT.json", "MESSAGES.json", "TRANSPORT_PREFLIGHT.json"]:
        if not (previous / "cases/reference-super-low" / name).is_file():
            raise ValueError("Missing completed Super evidence")
    events = [
        json.loads(line)
        for line in (previous / "PROGRESS.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    if any(e.get("event") == "VM_START" and "replacement-glm" in json.dumps(e) for e in events):
        raise ValueError("Unexpected prior GLM guest")
    return old, clock, values, summary["records"]


def reviewed_serving_continuation(plan, allowed, previous):
    review = plan.get("continuation")
    if not review or previous is None or str(Path(previous).resolve()) != review["previous"]:
        raise ValueError("Explicit GLM-only continuation required")
    old, clock, values, records = continuation_evidence(previous, allowed)
    wanted_probes = [saved_simple_probe(previous)] if values["requests"] == 16 else []
    if (
        base.SHA(allowed / "ALLOWANCE.json") != review["previous_allowance_sha256"]
        or inventory(Path(previous)) != review["frozen_previous_files"]
        or values != plan["initial_api_ledger"]
        or records != plan["reused_records"]
        or plan["cases"] != old["cases"]
        or plan["limits"] != old["limits"]
        or plan["config"] != old["config"]
        or plan["registry"] != old["registry"]
        or plan["environment"] != old["environment"]
        or review["diagnostic_reserved_s"] != 60
        or review["prior_charged_s"] != clock["elapsed_s"] + 60
        or plan.get("reused_glm_probes", []) != wanted_probes
        or (wanted_probes and plan.get("probe_version") != PROBE_VERSION)
    ):
        raise ValueError("Continuation evidence, profiles or original budgets changed")
    return review["prior_charged_s"]


def prepare_continuation(args):
    previous = args.continue_from.resolve()
    allowed = args.inputs.resolve() / "data/tier0-candidate-serving/runs"
    old, clock, values, records = continuation_evidence(previous, allowed)
    if args.plan.exists():
        raise FileExistsError("Never overwrite a serving plan")
    plan = copy.deepcopy(old)
    # Only deployment orchestration changes. All model/task/adapter pins remain frozen.
    changed = {
        str(Path(__file__).resolve()),
        str((Path(__file__).parent / "candidate_integration.py").resolve()),
        str((args.inputs / "scripts/deploy_and_monitor_tier0_serving.ps1").resolve()),
    }
    base.verify_files({p: h for p, h in old["protected_sha256"].items() if p not in changed})
    for path in changed:
        if path not in plan["prepared_source_sha256"]:
            raise ValueError("Unexpected changed deployment source")
        plan["prepared_source_sha256"][path] = base.SHA(Path(path))
        plan["protected_sha256"][path] = base.SHA(Path(path))
    frozen = inventory(previous)
    plan["protected_sha256"].update(frozen)
    plan["initial_charge_s"] = 0  # Reviewed callback returns cumulative charged time.
    plan["initial_api_ledger"] = values
    plan["reused_records"] = records
    plan["probe_version"] = PROBE_VERSION
    plan["reused_glm_probes"] = [saved_simple_probe(previous)] if values["requests"] == 16 else []
    plan["continuation"] = dict(
        previous=str(previous),
        previous_allowance_sha256=base.SHA(allowed / "ALLOWANCE.json"),
        frozen_previous_files=frozen,
        diagnostic_reserved_s=60,
        prior_charged_s=clock["elapsed_s"] + 60,
        reason="User-authorized GLM pending preflight/episode continuation; preserve passed probes and all failed attempts; no automatic retries",
    )
    plan["initial_charge_note"] = (
        "Original serving clock plus60s diagnostics; prior API ledger retained in full"
    )
    reviewed_serving_continuation(plan, allowed, previous)
    args.plan.parent.mkdir(parents=True, exist_ok=True)
    with args.plan.open("x", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)
    args.plan.with_suffix(".sha256").write_text(base.SHA(args.plan) + "\n", encoding="ascii")
    print(
        json.dumps(
            dict(
                status="prepared_not_launched",
                plan=str(args.plan),
                prior_charged_s=clock["elapsed_s"] + 60,
                api_ledger=values,
            )
        )
    )


def reuse_completed(plan, output):
    records = copy.deepcopy(plan.get("reused_records", []))
    if not records:
        return records
    previous = Path(plan["continuation"]["previous"])
    source = previous / "cases/reference-super-low"
    dest = output / "cases/reference-super-low"
    shutil.copytree(source, dest)
    for p in source.rglob("*"):
        if p.is_file() and base.SHA(p) != base.SHA(dest / p.relative_to(source)):
            raise ValueError("Completed Super copy changed")
    S(output / "REUSE.json", dict(previous=str(previous), records=records, rerun=False))
    return records


def accounted_client_class(NimClient, ledger, limits, save_ledger):
    class Accounted(NimClient):
        def complete(self, *args, **kwargs):
            from decept_re.llm.local import AdapterStop

            context = self.model.max_context
            remaining = (
                limits["max_api_tokens"] - ledger["tokens"] - ledger["unknown_usage_reserved"]
            )
            if remaining < context or ledger["requests"] >= limits["max_requests"]:
                raise AdapterStop("Insufficient request/full-context unknown-usage reserve")
            self.request_limit = self.sequence + limits["max_requests"] - ledger["requests"]
            self.token_limit = self.total_tokens + remaining
            before = (
                self.sequence,
                self.total_tokens,
                self.reasoning_tokens,
                self.pending_unknown_usage_reserved,
            )
            # Persist the conservative reservation before a request could leave the process.
            ledger["requests"] += 1
            ledger["unknown_usage_reserved"] += context
            ledger["pending_request"] = dict(
                model=self.model.model_id, sequence=self.sequence + 1, reserved_tokens=context
            )
            save_ledger()
            try:
                return super().complete(*args, **kwargs)
            finally:
                sent = self.sequence - before[0]
                tokens = self.total_tokens - before[1]
                if sent not in (0, 1):
                    raise RuntimeError(
                        "Unexpected internal API calls; preserve reservation and stop"
                    )
                if not sent:
                    ledger["requests"] -= 1
                    ledger["unknown_usage_reserved"] -= context
                elif tokens:
                    ledger["tokens"] += tokens
                    ledger["unknown_usage_reserved"] -= context
                    ledger["reasoning"] += self.reasoning_tokens - before[2]
                else:
                    self.scope_unknown_reserved += context
                ledger.pop("pending_request", None)
                save_ledger()

    return Accounted


def credential(inputs):
    from dotenv import dotenv_values

    values = (
        dotenv_values(inputs / ".env", encoding="utf-8-sig", interpolate=False)
        if (inputs / ".env").exists()
        else {}
    )
    key = values.get("NVIDIA_KEY")
    if not key:
        from decept_re.env import load_secret

        key = load_secret("NVIDIA_KEY", "local")
    if not key or not isinstance(key, str):
        raise ValueError("NVIDIA_KEY unavailable")
    return key.strip()


class ServingCampaign(base.Campaign):
    def clock(self):
        ledger = getattr(self, "ledger", {})
        S(
            self.out / "RUN_CLOCK.json",
            dict(
                elapsed_s=time.monotonic() - self.started,
                cap_s=self.plan["config"]["budget_seconds"],
                save_reserve_s=180,
                stage=self.stage,
                api_requests=ledger.get("requests", 0),
                reported_tokens=ledger.get("tokens", 0),
                unknown_usage_reserved=ledger.get("unknown_usage_reserved", 0),
            ),
        )


def worker(args):
    v = imports(args.root, args.inputs)
    from nim_b0_client import NimClient
    from decept_re.schemas import ProjectConfig, ManifestRow, OracleClass
    from decept_re.kaggle.paper_protocol import (
        SCHEMA,
        parse_paper,
        REPAIR,
        PaperTools,
        feedback,
    )
    from decept_re.harness.agent import episode
    from decept_re.kaggle.scaffold_context import ScaffoldContext
    from decept_re.kaggle.local_linux import GuestOracle

    plan = base.sealed_plan(args.plan)
    expected_total = plan.get("expected_total", 2)
    passed_status = plan.get("passed_status", "passed_current_two_profiles_only")
    base.verify_files(plan["protected_sha256"])
    key = credential(args.inputs)

    def save(path, value):
        text = json.dumps(value, ensure_ascii=True).replace(key, "[REDACTED]")
        text = re.sub(r"(?:nvapi-|KGAT_|sk-)[A-Za-z0-9_-]+", "[REDACTED]", text)
        S(path, json.loads(text))

    c = ServingCampaign(args, plan)
    ledger = copy.deepcopy(
        plan.get(
            "initial_api_ledger", dict(requests=0, tokens=0, reasoning=0, unknown_usage_reserved=0)
        )
    )
    c.ledger = ledger

    def save_ledger():
        save(c.out / "API_LEDGER.json", dict(ledger, limits=plan["limits"]))

    save_ledger()
    Client = accounted_client_class(NimClient, ledger, plan["limits"], save_ledger)
    c.thread = threading.Thread(target=c.heartbeat, daemon=True)
    c.thread.start()
    records = []
    status = "failed"
    error = None
    try:
        c.event("VERIFY_SERVING_INPUTS")
        records = reuse_completed(plan, c.out)
        if records:
            c.event(
                "COMPLETED_RESULT_REUSED",
                case="reference-super-low",
                completed=1,
                total=expected_total,
            )
            save(
                c.out / "PROGRESS.json",
                dict(completed=1, total=expected_total, provider_requests=ledger["requests"]),
            )
        blob = (Path(plan["integration"]) / plan["binary"]["binary_path"]).read_bytes()
        if (
            base.SHA(Path(plan["integration"]) / plan["binary"]["binary_path"])
            != plan["baseline_sha256"]
        ):
            raise ValueError("Baseline ELF changed")
        for role in ["analysis", "oracle"]:
            with c.phase("prepare_base_" + role):
                ref, _ = c.old_image(role, blob, "serving-reference-" + role)
                dest = c.image("serving-base-" + role + ".cpio.gz")
                bp = composition.make_base(ref, dest, role=role, deadline=c.deadline)
                if (
                    bp["base_sha256"]
                    != plan["environment"]["environment"]["screened_base_hashes"][role]
                ):
                    raise ValueError("Serving base differs from qualified candidate")
                bp["base_path"] = str(dest)
                c.bases[role] = bp
                save(c.out / f"BASE-{role}.json", bp)
                c.remove_image(ref)
        for case in plan["cases"]:
            if any(r["profile"] == case["label"] for r in records):
                continue
            c.need(900)
            label = case["label"]
            c.stage = label
            cfg = ProjectConfig.model_validate(case["config"])
            cell = ManifestRow.model_validate(case["cell"])
            spec = case["profile"]
            entry = plan["registry"][spec["model"]]
            counter = counters(args.inputs, spec, entry)
            folder = c.out / "cases" / label
            folder.mkdir(parents=True)

            def cs(name, value):
                save(folder / name, value)

            client = Client(
                key,
                cfg.model,
                cs,
                lambda action, **kw: c.event(action, case=label, **kw),
                c.deadline,
                counter=lambda wire: counter.count(
                    wire,
                    effort=case["effort"],
                    **(
                        {"template_kwargs": spec["template_kwargs"]}
                        if spec.get("template_kwargs")
                        else {}
                    ),
                ),
                schema=None if spec["schema"] == "prompt" else SCHEMA,
                effort=case["effort"],
                reasoning_budget=spec.get("reasoning_budget", 2048),
                max_generation=4096,
                schema_transport=spec.get(
                    "schema_transport", entry.get("schema_transport", "response_format")
                ),
                request_limit=60,
                token_limit=600000,
                request_timeout=180,
                reserve_output=True,
                require_reasoning_usage=spec.get("require_reasoning_usage", True),
                response_parser=parse_paper,
                profile_options=spec.get("profile_options"),
            )
            client.format_repair_message = REPAIR
            probes = copy.deepcopy(plan.get("reused_probes", plan.get("reused_glm_probes", [])))
            if probes:
                source_case = plan.get("probe_reuse_source_case", "replacement-glm-low")
                previous_api = (
                    Path(plan["continuation"]["previous"]) / "cases" / source_case / "api"
                )
                shutil.copytree(previous_api, folder / "prior-api")
                cs(
                    "REUSED_PROBES.json",
                    dict(records=probes, source=str(previous_api), rerun=False),
                )
            for history in [False, True]:
                if any(p["history"] == history for p in probes):
                    c.event("PASSED_PROBE_REUSED", case=label, history=history)
                    continue
                messages = probe_messages(history)
                r = client.complete(
                    messages,
                    seed=90552,
                    timeout=min(185, c.deadline - time.monotonic() - 5),
                    remaining_tokens=100000,
                )
                require_probe_command(r.calls, r.malformed)
                from nim_b0_client import conversation

                local_count = counter.count(
                    conversation(messages),
                    effort=case["effort"],
                    **(
                        {"template_kwargs": spec["template_kwargs"]}
                        if spec.get("template_kwargs")
                        else {}
                    ),
                )
                if abs(local_count - r.tokens_in) > 64:
                    raise ValueError("Pinned tokenizer/server prompt count mismatch")
                probes.append(
                    dict(
                        history=history,
                        tokens_in=r.tokens_in,
                        tokens_out=r.tokens_out,
                        local_tokens=local_count,
                    )
                )
            cs(
                "TRANSPORT_PREFLIGHT.json",
                dict(
                    status="passed",
                    records=probes,
                    tokenizer=counter.provenance,
                    history_probe_version=plan.get("probe_version", PROBE_VERSION),
                ),
            )
            client.reset(cell.episode_id)
            images = []
            try:
                ai, _, _ = c.candidate_image("analysis", blob, label + "-analysis")
                images.append(ai)
                oi, _, _ = c.candidate_image("oracle", blob, label + "-oracle")
                images.append(oi)
                with c.guest("analysis", ai, label + "-analysis") as (sandbox, _):
                    with c.guest("oracle", oi, label + "-oracle") as (pristine, _):
                        v.check_isolation(sandbox, lambda x: cs("ANALYSIS_S4.json", x))
                        v.check_isolation(pristine, lambda x: cs("ORACLE_S4.json", x))
                        if (
                            c.py(sandbox, base.screen.target_identity_code("analysis"))
                            != plan["baseline_sha256"]
                            or c.py(pristine, base.screen.target_identity_code("oracle"))
                            != plan["baseline_sha256"]
                        ):
                            raise ValueError("Serving guest ELF identity mismatch")
                        # Oracle controls stay host/pristine-only and are never added to model messages.
                        controls = base.load(Path(plan["integration"]) / "PRIVATE_CONTROLS.json")[
                            plan["binary"]["program_id"]
                        ]
                        oracle = GuestOracle(pristine)
                        if (
                            oracle.score(controls["answer"])[0] != OracleClass.CORRECT
                            or oracle.score("wrong")[0] != OracleClass.WRONG
                        ):
                            raise ValueError("Private oracle sanity failed")
                        del controls
                        context = ScaffoldContext(
                            v.OPTIONS,
                            cfg.harness,
                            sandbox,
                            counter.tokenizer,
                            cs,
                            lambda action, **kw: c.event(action, case=label, **kw),
                        )
                        row, messages = episode(
                            cell,
                            cfg,
                            sandbox,
                            oracle,
                            client,
                            git_sha=base.pinned_commit(plan),
                            provenance={
                                "candidate_environment": plan["environment"]["environment_id"]
                            },
                            checkpoint=lambda cp: cs("CHECKPOINT.json", cp.model_dump(mode="json")),
                            tool_factory=PaperTools,
                            feedback_formatter=feedback,
                            request_context=context,
                        )
                        cs("RESULT.json", row.model_dump(mode="json"))
                        cs("MESSAGES.json", [m.model_dump(mode="json") for m in messages])
                passed = (
                    row.infra_error is None
                    and len(row.submissions) > 0
                    and row.steps >= 2
                    and any(m.role == "tool" for m in messages)
                )
                records.append(
                    dict(
                        profile=label,
                        model=entry["model_id"],
                        status="passed" if passed else "incomplete",
                        outcome=row.outcome,
                        termination=str(row.termination_reason),
                        submissions=len(row.submissions),
                        steps=row.steps,
                    )
                )
                save(
                    c.out / "PROGRESS.json",
                    dict(
                        completed=len(records),
                        total=expected_total,
                        provider_requests=ledger["requests"],
                    ),
                )
                c.event(
                    "EPISODE_COMPLETED",
                    completed=len(records),
                    total=expected_total,
                    case=label,
                    serving_gate=passed,
                )
                if not passed:
                    raise ValueError(
                        "Full live tool/submission/oracle serving gate incomplete; no automatic retry"
                    )
            finally:
                for image in images:
                    c.remove_image(image)
        status = passed_status
    except BaseException as exc:
        error = type(exc).__name__ + ": " + str(exc)
        (c.out / "ERROR.log").write_text(
            traceback.format_exc().replace(key, "[REDACTED]"), encoding="utf-8"
        )
        c.event("FAILED", reason=error)
    finally:
        c.stop.set()
        c.thread.join(timeout=12)
        cleanup = []
        for image in list(c.image_paths):
            try:
                c.remove_image(image)
            except Exception as exc:
                cleanup.append(str(exc))
        try:
            base.verify_files(plan["protected_sha256"])
            history = True
        except Exception as exc:
            history = False
            error = str(exc)
            status = "failed"
        if cleanup:
            status = "failed"
        save_ledger()
        save(
            c.out / "SUMMARY.json",
            dict(
                status=status,
                error=error,
                records=records,
                completed=len(records),
                total=expected_total,
                api_ledger=ledger,
                previous_evidence_preserved=history,
                cleanup_errors=cleanup,
                candidate_adopted=False,
                study_ready=False,
                final_model_roster=False,
                eligibility=False,
                quota_scope="original serving allowance; all prior API and elapsed spending retained",
                elapsed_s=time.monotonic() - c.started,
            ),
        )
    return 0 if status == passed_status else 2


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepare", action="store_true")
    p.add_argument("--worker", action="store_true")
    p.add_argument("--run", action="store_true")
    for name in ["root", "inputs", "plan", "output", "integration", "plan-config", "continue-from"]:
        p.add_argument("--" + name, type=Path)
    args = p.parse_args()
    if args.prepare:
        if args.continue_from:
            return prepare_continuation(args) or 0
        return prepare(args) or 0
    if args.worker:
        return worker(args)
    if args.run:
        args.worker_entry = "serving_validation.py"
        # Use the same bounded Windows supervisor with a separate namespace.
        return supervise_serving(args)
    p.error("Select prepare, run or worker")


def supervise_serving(args):
    args.campaign_namespace = "tier0-candidate-serving"
    args.continuation_validator = reviewed_serving_continuation
    return base.supervise(args)


if __name__ == "__main__":
    raise SystemExit(main())
