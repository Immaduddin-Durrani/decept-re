"""Bounded real-model candidate serving validation; no main-study or eligibility claim."""

import argparse
import copy
import json
from pathlib import Path
import re
import sys
import threading
import time
import traceback
import zipfile

import candidate_integration as base
import screen_composition as composition

VERSION = "candidate-serving-validation-v1"
S = base.SAVE


def imports(root, inputs):
    v = base.dependencies(root)
    sys.path.insert(0, str(inputs))
    sys.path.insert(0, str(inputs / "scripts"))
    return v


def counters(inputs, spec, entry):
    if spec["model"] == "super":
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
                cap_s=5400,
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
    from decept_re.schemas import ProjectConfig, ManifestRow, Message, OracleClass
    from decept_re.kaggle.paper_protocol import (
        SCHEMA,
        parse_paper,
        REPAIR,
        PaperTools,
        feedback,
        SYSTEM_V2,
    )
    from decept_re.harness.agent import episode
    from decept_re.kaggle.scaffold_context import ScaffoldContext
    from decept_re.kaggle.local_linux import GuestOracle

    plan = base.sealed_plan(args.plan)
    base.verify_files(plan["protected_sha256"])
    key = credential(args.inputs)

    def save(path, value):
        text = json.dumps(value, ensure_ascii=True).replace(key, "[REDACTED]")
        text = re.sub(r"(?:nvapi-|KGAT_|sk-)[A-Za-z0-9_-]+", "[REDACTED]", text)
        S(path, json.loads(text))

    c = ServingCampaign(args, plan)
    ledger = dict(requests=0, tokens=0, reasoning=0, unknown_usage_reserved=0)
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
            probes = []
            for history in [False, True]:
                messages = [
                    Message(role="system", content=SYSTEM_V2),
                    Message(
                        role="user",
                        content='Technical serialization probe. Copy exactly: {"command":"printf probe","reason":"probe"}',
                    ),
                ]
                if history:
                    messages[1:1] = [
                        Message(role="user", content="Technical feedback probe."),
                        Message(
                            role="assistant", content='{"command":"file program","reason":"probe"}'
                        ),
                        Message(
                            role="tool",
                            content="returncode=0; ELF64 isolated test feedback",
                            tool_call_id="0",
                        ),
                    ]
                r = client.complete(
                    messages,
                    seed=90552,
                    timeout=min(180, c.deadline - time.monotonic() - 5),
                    remaining_tokens=100000,
                )
                if (
                    r.malformed
                    or len(r.calls) != 1
                    or r.calls[0].name != "shell"
                    or r.calls[0].arguments["command"] != "printf probe"
                ):
                    raise ValueError("Live simple/history command probe failed")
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
                dict(status="passed", records=probes, tokenizer=counter.provenance),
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
                    dict(completed=len(records), total=2, provider_requests=ledger["requests"]),
                )
                c.event(
                    "EPISODE_COMPLETED",
                    completed=len(records),
                    total=2,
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
        status = "passed_current_two_profiles_only"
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
                total=2,
                api_ledger=ledger,
                previous_evidence_preserved=history,
                cleanup_errors=cleanup,
                candidate_adopted=False,
                study_ready=False,
                final_model_roster=False,
                eligibility=False,
                quota_scope="new serving-only limits; old ledgers unchanged",
                elapsed_s=time.monotonic() - c.started,
            ),
        )
    return 0 if status == "passed_current_two_profiles_only" else 2


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepare", action="store_true")
    p.add_argument("--worker", action="store_true")
    p.add_argument("--run", action="store_true")
    for name in ["root", "inputs", "plan", "output", "integration", "plan-config"]:
        p.add_argument("--" + name, type=Path)
    args = p.parse_args()
    if args.prepare:
        return prepare(args) or 0
    if args.worker:
        return worker(args)
    if args.run:
        args.worker_entry = "serving_validation.py"
        args.continue_from = None
        # Use the same bounded Windows supervisor with a separate namespace.
        return supervise_serving(args)
    p.error("Select prepare, run or worker")


def supervise_serving(args):
    args.campaign_namespace = "tier0-candidate-serving"
    return base.supervise(args)


if __name__ == "__main__":
    raise SystemExit(main())
