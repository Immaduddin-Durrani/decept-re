"""Combined new clean screening and synthetic statistics; prior runtime unchanged."""

import copy
import gc
import shutil
from pathlib import Path
import json
import re
import threading
import time
import traceback
import candidate_integration as base
import screen_composition as composition
from serving_validation import (
    imports,
    credential,
    counters,
    accounted_client_class,
    ServingCampaign,
)

S = base.SAVE


def checked_client_class(accounted):
    class Checked(accounted):
        def complete(self, *args, **kwargs):
            response = super().complete(*args, **kwargs)
            if (
                self.previous_wire is not None
                and abs(self.counter(self.previous_wire) - response.tokens_in) > 64
            ):
                from decept_re.llm.local import AdapterStop

                raise AdapterStop(
                    "Pinned local/server token count drift; preserve usage, infrastructure stop"
                )
            return response

    return Checked


def worker(args):
    v = imports(args.root, args.inputs)
    from nim_b0_client import NimClient
    from qualification_retry import retry_client_class
    from decept_re.schemas import ProjectConfig, ManifestRow, OracleClass, EpisodeCheckpoint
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
    expected_total = 15
    passed_status = "completed_clean_eligibility_and_statistics"
    base.verify_files(plan["protected_sha256"])
    key = credential(args.inputs)

    def save(path, value):
        text = json.dumps(value, ensure_ascii=True).replace(key, "[REDACTED]")
        text = re.sub(r"(?:nvapi-|KGAT_|sk-)[A-Za-z0-9_-]+", "[REDACTED]", text)
        S(path, json.loads(text))

    c = ServingCampaign(args, plan)
    c.deadline = c.started + plan["limits"]["eligibility_seconds"] - 180
    c.stage_deadline = c.deadline
    ledger = copy.deepcopy(
        plan.get(
            "initial_api_ledger", dict(requests=0, tokens=0, reasoning=0, unknown_usage_reserved=0)
        )
    )
    c.ledger = ledger

    def save_ledger():
        save(c.out / "API_LEDGER.json", dict(ledger, limits=plan["limits"]))

    save_ledger()
    Client = checked_client_class(
        retry_client_class(accounted_client_class(NimClient, ledger, plan["limits"], save_ledger))
    )
    c.thread = threading.Thread(target=c.heartbeat, daemon=True)
    c.thread.start()
    records = copy.deepcopy(plan["retained_records"])
    status = "failed"
    error = None
    try:
        previous = Path(plan["continuation"]["previous"])
        with c.phase("reuse_verified_clean_baselines"):
            clean_records = base.load(previous / "BUILD_RECORDS.json")
            for rec in clean_records:
                source = previous / rec["binary_path"]
                dest = c.out / rec["binary_path"]
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, dest)
                if base.SHA(dest) != rec["binary_sha256"]:
                    raise ValueError("Reused clean binary changed")
            shutil.copyfile(previous / "PRIVATE_CONTROLS.json", c.out / "PRIVATE_CONTROLS.json")
            save(c.out / "BUILD_RECORDS.json", clean_records)
            save(c.out / "REUSE.json", dict(previous=str(previous), rebuilt=False,
                 transport_amendment=plan["transport_amendment"], retained_records=records))
        by_program = {r["program_id"]: r for r in clean_records}
        blob = (c.out / clean_records[0]["binary_path"]).read_bytes()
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
            case_started = time.monotonic()
            label = case["label"]
            c.stage = label
            cfg = ProjectConfig.model_validate(case["config"])
            cell = ManifestRow.model_validate(case["cell"])
            rec = by_program[cell.program_id]
            blob = (c.out / rec["binary_path"]).read_bytes()
            if base.SHA(c.out / rec["binary_path"]) != rec["binary_sha256"]:
                raise ValueError("Clean canonical binary changed")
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
                counter=lambda wire, counter=counter, case=case, spec=spec: counter.count(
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
                request_limit=plan["limits"]["max_requests"],
                token_limit=plan["limits"]["max_api_tokens"],
                request_timeout=180,
                reserve_output=True,
                require_reasoning_usage=spec.get("require_reasoning_usage", True),
                response_parser=parse_paper,
                profile_options=spec.get("profile_options"),
            )
            client.format_repair_message = REPAIR
            cs(
                "SERVING_EVIDENCE_REUSED.json",
                dict(
                    source=plan["serving_evidence"],
                    same_profile=True,
                    new_model_probes=0,
                    episode_outcomes_reused=False,
                ),
            )
            client.reset(cell.episode_id)
            recovery = plan["checkpoint_recovery"] if label == plan["checkpoint_recovery"]["label"] else None
            resume_kwargs = {}
            if recovery:
                cp = EpisodeCheckpoint.model_validate(base.load(Path(recovery["checkpoint"])))
                client.sequence = recovery["sequence"]
                client.total_tokens = cp.tokens_in + cp.tokens_out
                client.reasoning_tokens = recovery["reasoning_tokens"]
                client.scope_unknown_reserved = recovery["unknown_usage_reserved"]
                resume_kwargs = dict(resume=cp, prior_wall_s=recovery["prior_wall_s"])
                cs("RECOVERY.json", recovery)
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
                            != rec["binary_sha256"]
                            or c.py(pristine, base.screen.target_identity_code("oracle"))
                            != rec["binary_sha256"]
                        ):
                            raise ValueError("Serving guest ELF identity mismatch")
                        # Oracle controls stay host/pristine-only and are never added to model messages.
                        controls = base.load(c.out / "PRIVATE_CONTROLS.json")[cell.program_id]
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
                            **resume_kwargs,
                        )
                        cs("RESULT.json", row.model_dump(mode="json"))
                        cs("MESSAGES.json", [m.model_dump(mode="json") for m in messages])
                passed = row.infra_error is None and type(row.outcome) is bool
                records.append(
                    dict(
                        profile=label,
                        program_id=cell.program_id,
                        seed=cell.seed,
                        infra_error=row.infra_error.model_dump(mode="json")
                        if row.infra_error
                        else None,
                        wall_seconds=time.monotonic() - case_started + (recovery["prior_case_wall_s"] if recovery else 0),
                        tokens=row.tokens_in + row.tokens_out,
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
                        "Infrastructure-incomplete clean episode; excluded from model failure, stop without retry"
                    )
            finally:
                for image in images:
                    c.remove_image(image)
            del client, counter, context, blob, messages
            gc.collect()
        for image in list(c.image_paths):
            c.remove_image(image)
        if c.live or base.screen.active_qemu():
            raise base.screen.ResourceStop(
                "Eligibility guests must be fully closed before statistics starts"
            )
        gc.collect()
        c.event("ELIGIBILITY_GUESTS_CLOSED")
        from qualification_statistics import eligibility, validate_and_size

        model_ids = [x["model_id"] for x in plan["selected_models"]]
        decisions = eligibility(records, model_ids)
        save(
            c.out / "ELIGIBILITY_REPORT.json",
            dict(
                rules=plan["eligibility_rules"],
                models=decisions,
                results_reused=False,
                study_ready=False,
            ),
        )
        c.stage = "statistics"
        c.deadline = min(
            c.started + plan["config"]["budget_seconds"] - 180,
            time.monotonic() + plan["limits"]["statistics_seconds"] - 180,
        )
        c.stage_deadline = c.deadline
        from statistics import median

        costs = dict(
            median_episode_seconds=median(r["wall_seconds"] for r in records),
            median_episode_tokens=median(r["tokens"] for r in records),
            observed_clean_rates=[(r["successes"] + 0.5) / 6 for r in decisions],
            model_order=model_ids,
        )
        stats = validate_and_size(
            plan["statistics"],
            lambda name, value: save(c.out / name, value),
            lambda action, **kw: c.event(action, **kw),
            c.deadline,
            costs,
        )
        save(
            c.out / "READINESS_GAPS.json",
            dict(
                eligibility=[r for r in decisions if r["status"] != "eligible_prescreen"],
                sizing=stats["status"],
                transport_comparability_review_required=True,
                estimator_adopted=False,
                frozen=False,
                tier1_authorized=False,
            ),
        )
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
                eligibility_screen_completed=len(records) == 15
                and all(r["infra_error"] is None and type(r["outcome"]) is bool for r in records),
                statistical_validation_completed=status == passed_status,
                quota_scope="reviewed retry amendment; original clean15 caps and spending retained",
                transport_amendment=plan["transport_amendment"],
                elapsed_s=time.monotonic() - c.started,
            ),
        )
    return 0 if status == passed_status else 2
