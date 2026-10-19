"""Retry the same binary under the amended settings; retain the original NA."""

import copy
from high_retry_policy import eligibility_rows
import gc
from high_campaign import HighCampaign as ServingCampaign
from high_protocol import protocol_client_class, serving_gate
from high_telemetry import measured_transport_class, timed_tools_class, summarize
import json
import threading
import time
import traceback
import candidate_integration as base
from serving_validation import (
    imports,
    credential,
    counters,
    accounted_client_class,
)

S = base.SAVE


def reuse_saved(c, plan, save):
    from pathlib import Path
    import shutil
    c.need(2100)
    previous = Path(plan["continuation"]["previous"])
    with c.phase("reuse_original_canonical_binary"):
        record = plan["retry_binary_record"]
        source = previous / record["binary_path"]
        target = c.out / record["binary_path"]
        target.parent.mkdir(parents=True, exist_ok=False)
        shutil.copyfile(source, target)
        if base.SHA(target) != record["binary_sha256"]:
            raise ValueError("Original canonical ELF changed during reuse")
        clean_records = [record]
        save(c.out / "BUILD_RECORDS.json", clean_records)
        controls = base.load(previous / "PRIVATE_CONTROLS.json")
        save(c.out / "PRIVATE_CONTROLS.json", {record["program_id"]: controls[record["program_id"]]})
    metadata = Path(plan["continuation"]["base_metadata"])
    with c.phase("reuse_qualified_bases"):
        for role in ["analysis", "oracle"]:
            bp = base.load(metadata / f"BASE-{role}.json")
            dest = c.image("serving-base-" + role + ".cpio.gz")
            shutil.copyfile(bp["base_path"], dest)
            expected = plan["environment"]["environment"]["screened_base_hashes"][role]
            if base.SHA(dest) != expected or bp["base_sha256"] != expected:
                raise ValueError("Qualified base changed during reuse")
            bp["base_path"] = str(dest)
            c.bases[role] = bp
            save(c.out / f"BASE-{role}.json", bp)
        save(c.out / "CONTINUATION_REUSE.json", dict(
            previous=plan["continuation"]["previous"], fresh_binaries=0, reused_canonical_binaries=1,
            bases=2, retained_episode_records=12, replayed_model_steps=0,
            original_budget_reset=False,
        ))
    return {r["program_id"]: r for r in clean_records}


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
    from decept_re.schemas import ProjectConfig, ManifestRow, OracleClass
    from decept_re.kaggle.paper_protocol import (
        SCHEMA,
        parse_paper,
        PaperTools,
        feedback,
    )
    from decept_re.harness.agent import episode
    from decept_re.kaggle.scaffold_context import ScaffoldContext
    from decept_re.kaggle.local_linux import GuestOracle

    plan = base.sealed_plan(args.plan)
    expected_total = 13
    passed_status = "completed_high_qualification_review_required"
    base.verify_files(plan["protected_sha256"])
    key = credential(args.inputs)

    def save(path, value):
        text = json.dumps(value, ensure_ascii=True).replace(key, "[REDACTED]")
        from high_integrity_repair import redact_tokens

        text = redact_tokens(text)
        S(path, json.loads(text))

    c = ServingCampaign(args, plan)
    c.deadline = c.started + plan["config"]["budget_seconds"] - 180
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
        protocol_client_class(
            retry_client_class(
                accounted_client_class(
                    measured_transport_class(NimClient), ledger, plan["limits"], save_ledger
                )
            )
        )
    )
    c.thread = threading.Thread(target=c.heartbeat, daemon=True)
    c.thread.start()
    records = copy.deepcopy(plan["retained_records"])
    status = "failed"
    error = None
    try:
        by_program = reuse_saved(c, plan, save)
        from pathlib import Path
        import shutil

        previous = Path(plan["continuation"]["previous"])
        for retained in records:
            source = previous / "cases" / retained["profile"]
            target = c.out / "cases" / retained["profile"]
            shutil.copytree(source, target)
            for path in source.rglob("*"):
                if path.is_file() and base.SHA(path) != base.SHA(target / path.relative_to(source)):
                    raise ValueError("Retained episode copy differs")
        save(
            c.out / "RETAINED_EPISODES.json",
            dict(
                previous=str(previous),
                records=records,
                replayed=False,
                unresolved_outcome_not_imputed=True,
                replacement_amendment=plan["replacement_amendment"],
                original_timing_source=str(previous / "PROGRESS.jsonl"),
            ),
        )
        save(c.out / "PROGRESS.json", dict(completed=len(records), total=expected_total))
        for case in plan["cases"]:
            c.need(2100)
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
                max_generation=plan["limits"]["generation_tokens"],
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
            cs(
                "UNCHANGED_TECHNICAL_EVIDENCE.json",
                dict(
                    source=plan["serving_evidence"],
                    same_profile=True,
                    actual_provider_effort="high",
                    reuse_scope="same HIGH profile/settings and passed serving; original binary checks reused, live isolation and private oracle sanity repeated",
                    new_model_probes=0,
                    episode_outcomes_reused=False,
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

                        def diagnostic_stop(messages, steps):
                            return (
                                case["phase"] == "serving"
                                and sum(m.role == "tool" for m in messages) >= 3
                                and any(m.role == "tool" and m.content == "wrong" for m in messages)
                                and any(
                                    "multiline-roundtrip-ok" in m.content
                                    for m in messages
                                    if m.role == "tool"
                                )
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
                            tool_factory=timed_tools_class(
                                PaperTools, lambda action, **kw: c.event(action, case=label, **kw)
                            ),
                            feedback_formatter=feedback,
                            request_context=context,
                            diagnostic_stop=diagnostic_stop,
                        )
                        cs("RESULT.json", row.model_dump(mode="json"))
                        cs("MESSAGES.json", [m.model_dump(mode="json") for m in messages])
                        gate = None
                        if case["phase"] == "serving":
                            file_ok = (
                                c.py(
                                    sandbox,
                                    "from pathlib import Path;p=Path('/work/format-probe.txt');print(p.read_text() if p.is_file() else 'missing')",
                                )
                                == "format-probe-value"
                            )
                            multiline = any(
                                "python3" in call.arguments.get("command", "")
                                and "\n" in call.arguments.get("command", "")
                                for m in messages
                                for call in m.tool_calls
                            )
                            gate = serving_gate(row, messages) and file_ok and multiline
                            cs(
                                "HIGH_SERVING_GATE.json",
                                dict(
                                    passed=gate,
                                    live_tool_roundtrip=True,
                                    wrong_submission_observed=bool(row.submissions),
                                    correct_control_checked_privately=True,
                                    qualified_for_clean_screen=gate,
                                    capability_score=False,
                                ),
                            )
                passed = (
                    gate
                    if case["phase"] == "serving"
                    else row.infra_error is None and type(row.outcome) is bool
                )
                records.append(
                    dict(
                        profile=label,
                        phase=case["phase"],
                        program_id=cell.program_id,
                        seed=cell.seed,
                        infra_error=row.infra_error.model_dump(mode="json")
                        if row.infra_error
                        else None,
                        wall_seconds=time.monotonic() - case_started,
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
                        "Serving gate failed or infrastructure-incomplete clean episode; stop and preserve without replay"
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
        from qualification_statistics import eligibility

        model_ids = [x["model_id"] for x in plan["selected_models"]]
        clean_only = eligibility_rows(plan, records)
        decisions = eligibility(clean_only, model_ids)
        save(
            c.out / "ELIGIBILITY_REPORT.json",
            dict(
                rules=plan["eligibility_rules"],
                models=decisions,
                serving_episodes_excluded=True,
                replacement_amendment=plan["replacement_amendment"],
                original_na_preserved_excluded=plan["excluded_original_profile"],
                included_profiles=plan["eligibility_inclusion_profiles"],
                amended_same_binary_retry=True,
                screening_comparison_limitation="Retry was authorized after earlier outcomes; do not claim an untouched independent qualification run",
                study_ready=False,
            ),
        )
        telemetry = summarize(c.out, records)
        telemetry["retained_episode_timing_source"] = str(previous / "PROGRESS.jsonl")
        telemetry["timing_events_scope"] = (
            "amended retry only; use original timing source for twelve retained rows"
        )
        save(c.out / "TELEMETRY_REVIEW.json", telemetry)
        save(
            c.out / "READINESS_GAPS.json",
            dict(
                eligibility=[r for r in decisions if r["status"] != "eligible_prescreen"],
                sizing="prior_statistical_coverage_and_power_blockers_remain_open",
                prior_review=plan["previous_qualification_review"]["status"],
                step5="changed interface/budget and ceiling review still required",
                high_reasoning_causal_effect="not identified; profiles, budget, prompt and clean tasks changed together",
                prompt_shared_across_models=True,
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
                prior_serving_attempts=plan["prior_serving_attempts"],
                generation_amendment=plan["generation_amendment"],
                serving_scope_amendment=plan["serving_scope_amendment"],
                cumulative_token_amendment=plan["cumulative_token_amendment"],
                replacement_amendment=plan["replacement_amendment"],
                completed=len(records),
                total=expected_total,
                api_ledger=ledger,
                previous_evidence_preserved=history,
                cleanup_errors=cleanup,
                candidate_adopted=False,
                study_ready=False,
                final_model_roster=False,
                eligibility_screen_completed=len(records) == 13
                and all(r["infra_error"] is None and type(r["outcome"]) is bool
                        for r in eligibility_rows(plan, records)),
                original_na_retained=True,
                replacement_completed=len(records) == 13,
                statistical_validation_completed=False,
                serving_checks_completed=sum(
                    r["phase"] == "serving" and r["status"] == "passed" for r in records
                ),
                unresolved_clean_episodes=sum(
                    r["phase"] == "clean"
                    and (r["infra_error"] is not None or type(r["outcome"]) is not bool)
                    for r in records
                ),
                retained_episode_count=len(plan["retained_records"]),
                clean_episodes_completed=sum(r["phase"] == "clean" for r in records),
                quota_scope="original HIGH campaign allowance continued; one explicitly authorized amended same-binary retry, no reset",
                elapsed_s=time.monotonic() - c.started,
            ),
        )
    return 0 if status == passed_status else 2
