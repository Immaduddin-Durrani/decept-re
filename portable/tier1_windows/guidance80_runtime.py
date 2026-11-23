"""Use the existing episode/VM/provider stack for the frozen guidance study."""

import copy
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
import threading
import time
from types import SimpleNamespace

from .guidance80 import HOME, MODEL, ROOT, STUDY, digest, identity, load, save
from .guidance80_identity import matches_requested_model


def runtime_context(binding):
    from .common import bootstrap, Context, qualified_runtime
    code = bootstrap()
    import candidate_integration as base
    import pilot_roster
    if binding["mode"] == "portable":
        context = Context.installed()
        context.verify()
        config = context.configuration()
        bases = {role: context.base(role) for role in ("analysis", "oracle")}
        model = next(m for m in config["model_profiles"] if m["model_id"] == MODEL)
        counter = context.counter(model)
        host_binding = context.binding()
    else:
        from tier1_emh_release import verify, HOME as original_freeze
        verify()
        config = load(original_freeze / "CONFIGURATION.json")
        import tier1_campaign_runtime as rt
        bases = {
            role: load(rt.BASE_METADATA / f"BASE-{role}.json")
            for role in ("analysis", "oracle")
        }
        model = next(m for m in config["model_profiles"] if m["model_id"] == MODEL)
        counter = pilot_roster.counter_for(ROOT, model["profile"], model["registry"])
        host_binding = {
            "mode": "original", "config_hash": config["config_hash"],
            "qualified_runtime": str(qualified_runtime()),
            "qualified_runtime_sha256": digest(
                ROOT / "portable/tier1_windows/qualified-runtime.zip"),
            "vm_settings": config["runtime_vm_plan"],
        }
    base.dependencies(code)
    from .guidance80 import scientific_settings
    if scientific_settings(config) != load(HOME / "PARENT_SETTINGS.json"):
        raise ValueError("Runtime configuration differs from preparation")
    return code, base, config, bases, counter, host_binding


def arm_configuration(parent, job):
    config = copy.deepcopy(parent)
    config["config_hash"] = job["runtime_cell"]["config_hash"]
    model = next(m for m in config["model_profiles"] if m["model_id"] == MODEL)
    model["configuration_template"]["harness"]["system_prompt"] = job["system_prompt"]
    return config


def reuse_vm_check(campaign, config, host_binding, source_hashes):
    """Reuse a retained successful VM gate, never a failed or different host's gate."""
    relevant = {k:v for k,v in source_hashes.items() if k.rsplit("/",1)[-1] in ("common.py","pause_state.py","pause_runtime.py","vm_handoff.py","qualified-runtime.json","qualified-runtime.zip")}
    host = {k: v for k, v in host_binding.items() if k != "credential_count"}
    candidates = list(campaign.out.parent.iterdir())
    legacy = ROOT / "data/studies/runtime-guidance96-v1" / campaign.out.parent.parent.name / "runs"
    if legacy.exists(): candidates += list(legacy.iterdir())
    for previous in sorted(candidates, reverse=True):
        if previous == campaign.out or not (previous / "SINGLE_VM_PREFLIGHT.json").exists():
            continue
        required = ("HOST_BINDING.json", "SOURCE_PROVENANCE.json", "SUMMARY.json", "PAUSE_VM_REPORT.json")
        if not all((previous / name).exists() for name in required):
            continue
        old_host = {k:v for k,v in load(previous / "HOST_BINDING.json").items() if k != "credential_count"}
        old_sources = load(previous / "SOURCE_PROVENANCE.json")["execution_source_sha256"]
        report = previous / "SINGLE_VM_PREFLIGHT.json"
        if (old_host != host or any(old_sources.get(k) != v for k,v in relevant.items())
                or not load(previous / "SUMMARY.json").get("cleanup_passed")
                or not load(previous / "PAUSE_VM_REPORT.json").get("passed")
                or load(report).get("config_hash") != config["config_hash"]
                or load(report).get("passed") is not True):
            continue
        shutil.copyfile(report, campaign.out / report.name)
        save(campaign.out / "REUSED_VM_CHECK.json", {
            "source_report": str(report.resolve()), "source_sha256": digest(report),
            "source_pause_report_sha256": digest(previous / "PAUSE_VM_REPORT.json"),
            "scope": "Passed identical-host VM check reused; not a new VM qualification",
        })
        campaign.event("QUAL_VM_REUSED")
        return True
    return False


def qualify_study(campaign, config, counter, keys, ledger, limits, save_ledger, pacer, keep,
                  host_binding, source_hashes):
    """Live checks run only after the explicit study launch, never during preparation."""
    import sequential_vm_preflight_qmp_v2 as validation
    from portable.tier1_windows.pause_state import qualifying_pair
    from portable.tier1_windows.retry_client import make_client
    from post60_format_episode import exposure_observer
    from post60_format_runtime import response_diagnostics
    from budget_calibration_probe_v2 import probe_messages, require_probe_command
    from nim_b0_client import conversation
    from pathlib import Path

    validation.pair = qualifying_pair
    assets = Path(config["assets_root"])
    if not reuse_vm_check(campaign, config, host_binding, source_hashes):
        validation.preflight(campaign, assets, load(assets / "BUILD_RECORDS.json"),
                             load(config["private_controls_path"]))
    vm_report = campaign.out / "SINGLE_VM_PREFLIGHT.json"
    if load(vm_report).get("passed") is not True:
        raise ValueError("Study VM qualification failed")
    model = next(m for m in config["model_profiles"] if m["model_id"] == MODEL)
    identities = []
    checks = []
    for index, key in enumerate(keys):
        campaign.stage = f"qual_nemotron_credential{index}"
        folder = campaign.out / "qualification" / f"credential-{index}"
        client = make_client(
            model, key, counter, lambda n, v: keep(folder / n, v), campaign.event,
            campaign.deadline, ledger, limits, save_ledger,
            observer=exposure_observer({}), pacer=pacer,
            credential_index=index, allow_failover=False,
        )
        for history in (False, True):
            client.reset("history" if history else "simple")
            messages = probe_messages(history)
            response = client.complete(messages, seed=20261019, timeout=905,
                                       remaining_tokens=1_000_000)
            require_probe_command(response.calls, response.malformed)
            local = counter.count(conversation(messages), effort=model["effort"],
                                  template_kwargs=model["profile"].get("template_kwargs"))
            if abs(local - response.tokens_in) > 64:
                raise ValueError("Study tokenizer/server accounting drift")
            checks.append({"credential": index, "history": history,
                           "tokens_in": response.tokens_in, "tokens_out": response.tokens_out})
        telemetry = response_diagnostics(folder)
        identities.append({k: telemetry[k] for k in ("reported_models", "reported_versions")})
    observed = identities[0]
    if (not matches_requested_model(observed["reported_models"])
            or len(observed["reported_versions"]) > 1
            or any(item != observed for item in identities)):
        raise ValueError("Study serving identity missing or inconsistent")
    requests = list((campaign.out / "qualification").rglob("*-request.json"))
    streams = list((campaign.out / "qualification").rglob("*-stream.json"))
    if (len(requests) != 2 * len(keys) or len(streams) != len(requests)
            or any(load(p)["payload"].get("stream") is not True for p in requests)
            or any(not load(p).get("done") for p in streams)):
        raise ValueError("Study requires complete simple/history SSE probes on each credential")
    path = campaign.out / "STUDY_QUALIFICATION.json"
    keep(path, {"passed": True, "model": MODEL, "checks": checks,
                "serving_identity": observed, "vm_report_sha256": digest(vm_report),
                "study_episodes_started": 0,
                "evidence_sha256": {p.relative_to(campaign.out).as_posix(): digest(p)
                                    for p in [*(campaign.out / "qualification").rglob("*"),
                                              *(campaign.out.glob("REUSED_VM_CHECK.json"))]
                                    if p.is_file()}})
    return observed, path


def run(binding, hours):
    # Imports with runtime/environment effects are limited to the explicit run path.
    context = runtime_context(binding)
    from tier1_campaign import exclusive_lock

    with exclusive_lock(ROOT / "data/pilot-harder/capability-v1/ACTIVE.lock"):
        execute(binding, hours, context)


def cached_qualification(home, expected_binding):
    cache = load(home / "HOST_QUALIFICATION.json")
    if cache.get("passed") is not True or cache["binding"] != expected_binding:
        raise ValueError("Host qualification binding changed; review required, no automatic requalification")
    path = Path(cache["qualification_path"]).resolve()
    if not path.is_relative_to((home / "runs").resolve()) or digest(path) != cache["qualification_sha256"]:
        raise ValueError("Retained host qualification receipt changed or is missing")
    receipt = load(path)
    if receipt.get("passed") is not True or digest(path.parent / "SINGLE_VM_PREFLIGHT.json") != receipt["vm_report_sha256"]:
        raise ValueError("Retained VM qualification evidence changed")
    for name, expected in receipt["evidence_sha256"].items():
        evidence = (path.parent / name).resolve()
        if not evidence.is_relative_to(path.parent) or digest(evidence) != expected:
            raise ValueError("Retained Nemotron qualification evidence changed")
    if (path.parent / "REUSED_VM_CHECK.json").exists():
        reused = load(path.parent / "REUSED_VM_CHECK.json")
        source = Path(reused["source_report"]).resolve()
        if (not (source.is_relative_to((home / "runs").resolve()) or source.is_relative_to((ROOT / "data/studies/runtime-guidance96-v1" / home.name / "runs").resolve()))
                or digest(source) != reused["source_sha256"]
                or digest(source.parent / "PAUSE_VM_REPORT.json") != reused["source_pause_report_sha256"]):
            raise ValueError("Original reused VM evidence changed")
    return receipt["serving_identity"], path


def continuation_receipts(ledger):
    from portable.tier1_windows.pause_state import checked
    receipts = {}
    for row in ledger["cells"].values():
        if row["status"] != "paused":
            continue
        if not row.get("pause_receipt") or digest(row["pause_receipt"]) != row.get("pause_sha256"):
            raise ValueError("Paused attempt requires an exact reviewed continuation receipt")
        checked(row["pause_receipt"])
        receipts[row["runtime_id"]] = {"path":row["pause_receipt"],"sha256":row["pause_sha256"]}
    return receipts


def execute(binding, hours, context):
    code, base, parent, bases, counter, host_binding = context
    from tool600_guest import Tool600Campaign
    from tier1_request_pacing import RequestPacer
    from mistral_stream_probe import credentials
    from portable.tier1_windows.pause_runtime import run_assignment
    from portable.tier1_windows.pause_state import Paused
    from post60_format_runtime import redact_record, response_diagnostics
    from decept_re.study_v2 import StudyCell
    from datetime import datetime, timezone
    import tier1_emh_episode

    parent_episode = tier1_emh_episode.run_study_episode

    def study_episode(*args, **kwargs):
        result, messages = parent_episode(*args, **kwargs)
        result = result.model_copy(update={
            "execution": result.execution.model_copy(update={"slice_id": STUDY})
        })
        return result, messages

    tier1_emh_episode.run_study_episode = study_episode

    worker = binding["worker"]
    home = ROOT / "data/studies" / STUDY / worker
    home.mkdir(parents=True, exist_ok=True)
    ledger_path = home / "LEDGER.json"
    ledger = load(ledger_path) if ledger_path.exists() else {
        "freeze_sha256": binding["freeze_sha256"],
        "cells": {j["study_episode_id"]: {"status": "pending"} for j in binding["jobs"]},
    }
    if (ledger["freeze_sha256"] != binding["freeze_sha256"]
            and ledger["freeze_sha256"] == load(HOME / "FREEZE.json").get("previous_freeze_sha256")
            and all(r["status"] == "pending" for r in ledger["cells"].values())):
        old = home / "migrations" / (ledger["freeze_sha256"] + "-LEDGER.json")
        old.parent.mkdir(parents=True, exist_ok=True)
        if not old.exists():
            shutil.copyfile(ledger_path, old)
        ledger["operational_migration"] = {"previous_freeze_sha256": ledger["freeze_sha256"],
                                           "reason": "Pre-episode qualification/logging fix; all IDs pending"}
        ledger["freeze_sha256"] = binding["freeze_sha256"]
    if (ledger["freeze_sha256"] != binding["freeze_sha256"]
            or set(ledger["cells"]) != {j["study_episode_id"] for j in binding["jobs"]}):
        raise ValueError("Existing study ledger has a different identity")
    resume_receipts = continuation_receipts(ledger)
    if any(r["status"] not in ("pending", "completed", "paused") for r in ledger["cells"].values()):
        raise ValueError("An incomplete attempt requires evidence review before more dispatch")
    if base.screen.active_qemu():
        raise RuntimeError("A guest is already active")
    if shutil.disk_usage(ROOT).free < 16 * 1024**3:
        raise RuntimeError("Need 16 GiB free for the existing VM stack")
    pacing_path = ROOT / "data/pilot-harder/capability-v1/SHARED_PACING.json"
    if pacing_path.exists() and load(pacing_path).get("in_flight"):
        raise RuntimeError("Unsettled provider pacing attempt requires review")
    if binding.get("credential_policy") == "primary-only":
        import mistral_stream_probe
        configured_credentials = credentials
        mistral_stream_probe.credentials = lambda: configured_credentials()[:1]
        keys = mistral_stream_probe.credentials()
    else:
        keys = credentials()
    if not keys:
        raise RuntimeError("No configured provider credential")
    job_name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out = home / "runs" / job_name
    out.mkdir(parents=True, exist_ok=False)
    api_ledger = dict(requests=0, tokens=0, reasoning=0, unknown_usage_reserved=0)
    limits = dict(max_requests=5000, max_api_tokens=40_000_000)

    def keep(path, value):
        for key in keys:
            value = redact_record(value, key)
        save(path, value)

    def save_ledger():
        keep(out / "API_LEDGER.json", api_ledger)

    keep(out / "HOST_BINDING.json", host_binding)
    keep(out / "STUDY_BINDING.json", binding)
    git_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                      text=True).strip()
    keep(out / "SOURCE_PROVENANCE.json", {
        "git_commit": git_sha, "frozen_source_sha256": binding["freeze_sha256"],
        "execution_source_sha256": binding["execution_source_sha256"],
        "working_tree_status": subprocess.check_output(
            ["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, text=True),
    })
    save_ledger()
    plan = dict(parent["runtime_vm_plan"],
                config_hash=parent["config_hash"],
                config=dict(budget_seconds=int(hours * 3600), export_reserve_seconds=240))
    campaign = Tool600Campaign(SimpleNamespace(output=out, root=code, inputs=ROOT), plan)
    campaign.bases = bases
    campaign.started = time.monotonic()
    window_end = campaign.started + hours * 3600
    campaign.deadline = window_end + 11730
    campaign.stage_deadline = campaign.deadline
    # Finish admitted episodes within their original budgets; stop between episodes.
    campaign.pause_cutoff = campaign.deadline
    campaign.pause_receipts = resume_receipts
    from .guidance80_console import install_console
    install_console(campaign, ledger, binding["jobs"])
    campaign.thread = threading.Thread(target=campaign.heartbeat, daemon=True)
    campaign.thread.start()
    save(ledger_path, ledger)
    pacer = RequestPacer(pacing_path)
    provider_reference = home / "SERVING_REFERENCE.json"
    status = "window_complete"
    try:
        qualification_binding = identity({
            "host": host_binding, "parent_configuration": parent["config_hash"],
            "execution_sources": binding["execution_source_sha256"],
            "credential_policy": binding.get("credential_policy", "configured"),
            "credential_hashes": [hashlib.sha256(key.encode()).hexdigest() for key in keys],
        })
        if (home / "HOST_QUALIFICATION.json").exists():
            serving, qualification = cached_qualification(home, qualification_binding)
            print("PASS reused host VM/Nemotron qualification; no repeated qualification calls", flush=True)
        else:
            serving, qualification = qualify_study(
                campaign, parent, counter, keys, api_ledger, limits, save_ledger, pacer, keep,
                host_binding, binding["execution_source_sha256"])
            keep(home / "HOST_QUALIFICATION.json", {
                "passed": True, "binding": qualification_binding,
                "qualification_path": str(qualification.resolve()),
                "qualification_sha256": digest(qualification),
            })
        if provider_reference.exists() and load(provider_reference) != serving:
            raise RuntimeError("Serving identity changed since the earlier study window")
        if not provider_reference.exists():
            save(provider_reference, serving)
        for job in binding["jobs"]:
            eid = job["study_episode_id"]
            entry = ledger["cells"][eid]
            if entry["status"] == "completed":
                continue
            if (home / "STOP_REQUESTED").exists() or time.monotonic() >= window_end:
                break
            if (api_ledger["requests"] > 4750
                    or api_ledger["tokens"] + api_ledger["unknown_usage_reserved"] > 38_800_000):
                break
            cell = StudyCell.model_validate(job["runtime_cell"])
            config = arm_configuration(parent, job)
            # Verify effective prompt and limits through the normal configuration builder.
            from tier1_emh_episode import configuration_for
            model = next(m for m in config["model_profiles"] if m["model_id"] == MODEL)
            effective = configuration_for(model, cell).model_dump(mode="json")
            if effective["harness"]["system_prompt"] != job["system_prompt"]:
                raise ValueError("Effective guidance prompt differs")
            # The reused episode path checks both guests' isolation, target hashes
            # and pristine positive/negative controls before its first model call.
            keep(out / "TIER1_RUNTIME_PREFLIGHT.json", {
                "passed": True, "config_hash": cell.config_hash,
                "scope": "Verified host VM/Nemotron qualification; per-episode checks mandatory",
                "qualification_sha256": digest(qualification),
                "study_id": STUDY, "study_episode_id": eid,
            })
            auth = dict(
                authorized=True, config_hash=cell.config_hash,
                assignment_ids=[cell.episode_id], output=str(out),
                kind=STUDY, hours=hours,
            )
            entry.update(status="claimed", run=str(out), runtime_id=cell.episode_id)
            campaign.study_slot = job["schedule"]
            save(ledger_path, ledger)
            keep(out / f"{eid}-AUTHORIZATION.json", auth)
            print(f"START {eid} {job['schedule']['program']} "
                  f"{job['schedule']['runtime_variant']} {job['schedule']['guidance']}",
                  flush=True)
            try:
                result = run_assignment(
                    campaign, config, cell, authorization=auth, key=keys[0],
                    counter=counter, ledger=api_ledger, limits=limits,
                    save_ledger=save_ledger, pacer=pacer, git_sha=git_sha,
                )
            except BaseException as error:
                entry.update(status="paused" if isinstance(error, Paused) else "infrastructure_unknown",
                             error_type=type(error).__name__)
                if isinstance(error, Paused):
                    entry.update(pause_receipt=error.path,pause_sha256=digest(error.path))
                save(ledger_path, ledger)
                raise
            record = out / "episodes" / cell.episode_id / "RESULT_V2.json"
            transcript = out / result.execution.transcript_path
            telemetry = response_diagnostics(record.parent)
            observed = {k: telemetry[k] for k in ("reported_models", "reported_versions")}
            if not observed["reported_models"] or not matches_requested_model(observed["reported_models"]):
                entry.update(status="provider_identity_review", observed=observed)
                save(ledger_path, ledger)
                raise RuntimeError("Reported model identity is missing or differs")
            if provider_reference.exists() and load(provider_reference) != observed:
                entry.update(status="provider_identity_review", observed=observed)
                save(ledger_path, ledger)
                raise RuntimeError("Serving identity changed within study on this host")
            if not provider_reference.exists():
                save(provider_reference, observed)
            execution = result.execution
            from .guidance80_evidence import inventory
            capture = inventory(record.parent)
            receipt = {
                "study_id": STUDY, "study_episode_id": eid, "worker": worker,
                "runtime_episode_id": cell.episode_id,
                "parent_tier1_episode_id": job["parent_cell"]["episode_id"],
                "protocol_sha256": binding["protocol_sha256"],
                "system_prompt_sha256": hashlib.sha256(job["system_prompt"].encode()).hexdigest(),
                "program": cell.program_id, "model": cell.model_id,
                "trial": cell.trial, "seed": cell.seed, "difficulty": "medium",
                "oracle_labels": [s.oracle_class.value for s in execution.submissions],
                "request_count": capture["request_count"],
                "evidence_manifest_sha256": digest(record.parent / "EVIDENCE_MANIFEST.json"),
                "runtime_variant": job["schedule"]["runtime_variant"],
                "guidance": job["schedule"]["guidance"],
                "solved": execution.outcome, "turns": execution.steps,
                "termination": execution.termination_reason,
                "submissions": len(execution.submissions),
                "tokens_in": execution.tokens_in, "tokens_out": execution.tokens_out,
                "unknown_usage_reserved": load(record.parent / "API_ACCOUNTING.json")["episode_unknown_reserved"],
                "accounting_sha256": digest(record.parent / "API_ACCOUNTING.json"),
                "binary_sha256": cell.binary_sha256,
                "configuration_hash": cell.config_hash,
                "wall_s": execution.wall_s,
                "result_sha256": digest(record), "transcript_sha256": digest(transcript),
                "result_relative_to_run": str(record.relative_to(out)),
                "transcript_relative_to_run": str(transcript.relative_to(out)),
                "serving_identity": observed,
            }
            save(home / "receipts" / f"{eid}.json", receipt)
            entry.update(status="completed", solved=execution.outcome,
                         receipt_sha256=digest(home / "receipts" / f"{eid}.json"))
            save(ledger_path, ledger)
            print(f"DONE {eid} solved={execution.outcome} turns={execution.steps}", flush=True)
        if all(r["status"] == "completed" for r in ledger["cells"].values()):
            status = "assigned_complete"
    except BaseException:
        status = "halted_for_evidence_review"
        raise
    finally:
        campaign.stop.set()
        campaign.thread.join(timeout=12)
        cleanup_errors = []
        for image in list(campaign.image_paths):
            try:
                campaign.remove_image(image)
            except Exception as error:
                cleanup_errors.append(type(error).__name__)
        cleanup = base.screen.guest_cleanup_report(None)
        save(out / "FINAL_CLEANUP.json", dict(cleanup, errors=cleanup_errors))
        save(out / "SUMMARY.json", {
            "status": status, "worker": worker,
            "completed": sum(r["status"] == "completed" for r in ledger["cells"].values()),
            "assigned": len(ledger["cells"]),
            "cleanup_passed": cleanup["passed"] and not cleanup_errors,
        })
        if not cleanup["passed"] or cleanup_errors:
            raise RuntimeError("Owned guest cleanup requires review")
