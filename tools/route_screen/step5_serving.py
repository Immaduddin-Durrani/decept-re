"""Single Step5 serving gate; separate allowance, no historical case replay."""

import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

input_root = (
    Path(sys.argv[sys.argv.index("--inputs") + 1])
    if "--inputs" in sys.argv
    else Path(__file__).resolve().parents[2]
)
sys.path.insert(0, str(input_root / "scripts"))
import serving_validation as serving  # noqa: E402 - explicit input-root bootstrap
import step5_runtime  # noqa: E402 - snapshot counter before shared imports alter sys.path

base = serving.base


def prepare(args):
    if args.plan.exists():
        raise FileExistsError("Never overwrite a Step5 plan")
    parent = args.inputs / "data/tier0-candidate-serving/runs/f0610e9154004ecfa7c2cea9256f9e09"
    old = base.sealed_plan(parent / "PLAN.json")
    if base.load(parent / "SUMMARY.json")["status"] != "passed_current_two_profiles_only":
        raise ValueError("Original two-profile serving must remain completed")
    changed = {
        str((Path(__file__).parent / n).resolve())
        for n in ["serving_validation.py", "candidate_integration.py"]
    }
    base.verify_files({p: h for p, h in old["protected_sha256"].items() if p not in changed})
    settings_path = args.inputs / "configs/nim_step5_serving_profile.json"
    settings = base.load(settings_path)
    if (
        settings["entry"]["model_id"] != "stepfun-ai/step-5-preview"
        or settings["limits"]["budget_seconds"] != 1800
    ):
        raise ValueError("Unreviewed Step5 scope")
    serving.imports(args.root, args.inputs)
    from decept_re.schemas import ProjectConfig, ManifestRow, episode_id, canonical_json

    cfg = copy.deepcopy(old["cases"][0]["config"])
    cfg["model"].update(
        model_id=settings["entry"]["model_id"],
        license=settings["entry"]["license"],
        known_quirks=["Pinned Step5 text protocol, provider-default thinking; calibration only"],
        date_probed=None,
    )
    config = ProjectConfig.model_validate(cfg)
    spec = settings["profile"]
    counter = step5_runtime.Step5Counter(settings["entry"])
    from nim_b0_client import conversation

    counts = {
        str(history): counter.count(
            conversation(serving.probe_messages(history)), template_kwargs={}
        )
        for history in [False, True]
    }
    if any(n + 4096 + 64 >= 16384 for n in counts.values()):
        raise ValueError("Probe exceeds selected context budget")
    cfg_hash = hashlib.sha256(canonical_json(config.model_dump(mode="json"))).hexdigest()
    cell = copy.deepcopy(old["cases"][0]["cell"])
    cell.update(
        model_id=settings["entry"]["model_id"],
        config_hash=cfg_hash,
        episode_id=episode_id(
            cfg_hash,
            settings["entry"]["model_id"],
            cell["program_id"],
            cell["variant"],
            cell["trial"],
            cell["seed"],
        ),
    )
    ManifestRow.model_validate(cell)
    own = [
        Path(__file__),
        Path(__file__).parent / "step5_runtime.py",
        Path(__file__).parent / "serving_validation.py",
        Path(__file__).parent / "candidate_integration.py",
        Path(__file__).parent / "screen_composition.py",
        Path(__file__).parent / "screen_runner.py",
        settings_path,
        args.inputs / "scripts/deploy_and_monitor_step5_serving.ps1",
        args.inputs / "scripts/watch_step5_serving.ps1",
    ]
    sources = {str(p.resolve()): base.SHA(p) for p in own}
    files = {p: h for p, h in old["protected_sha256"].items() if p not in changed}
    files.update(serving.inventory(parent))
    for name in [
        "data/tier0-candidate-serving/runs/ALLOWANCE.json",
        "data/nim-endpoint-health/selection-20261018-6e89aedc59b04974b0747e8e303e76ce/LEDGER.json",
    ]:
        target = args.inputs / name
        files[str(target)] = base.SHA(target)
    for name in settings["entry"]["tokenizer"]["files"]:
        target = args.inputs / settings["entry"]["tokenizer_directory"] / name
        files[str(target)] = base.SHA(target)
    files.update(sources)
    plan = dict(
        version="step5-serving-v1",
        code_root=str(args.root.resolve()),
        inputs=str(args.inputs.resolve()),
        config=dict(budget_seconds=1800, export_reserve_seconds=180),
        limits=settings["limits"],
        initial_charge_s=60,
        initial_charge_note="Local tokenizer/profile/repair checks reserved within separate30min cap",
        expected_total=1,
        passed_status="passed_step5_serving_only",
        scope="one_step5_calibration_episode_not_eligibility",
        cases=[
            dict(
                label=spec["id"],
                effort="none",
                config=config.model_dump(mode="json"),
                cell=cell,
                profile=spec,
            )
        ],
        cells=[cell],
        registry=dict(step5=settings["entry"]),
        environment=old["environment"],
        integration=old["integration"],
        binary=old["binary"],
        baseline_sha256=old["baseline_sha256"],
        git_provenance=base.capture_git(args.root, old["git_provenance"]["executable"]),
        protected_sha256=files,
        prepared_source_sha256=sources,
        parent_serving=str(parent),
        source_amendment={
            p: dict(previous=old["prepared_source_sha256"][p], current=sources[p]) for p in changed
        },
        final_roster=False,
        eligibility=False,
        study_ready=False,
        candidate_adopted=True,
    )
    args.plan.parent.mkdir(parents=True, exist_ok=True)
    with args.plan.open("x", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)
    args.plan.with_suffix(".sha256").write_text(base.SHA(args.plan) + "\n", encoding="ascii")
    base.SAVE(
        args.plan.parent / "LOCAL_CHECKS.json",
        dict(
            status="prepared_not_launched",
            token_counts=counts,
            unchanged_system_prompt=True,
            old_results_pinned=True,
            diagnostic_api_calls=0,
            tokenizer_revision=settings["entry"]["tokenizer"]["revision"],
        ),
    )
    print(
        json.dumps(dict(status="prepared_not_launched", plan=str(args.plan), token_counts=counts))
    )


def prior_evidence(previous, allowed):
    previous = Path(previous).resolve()
    if previous == allowed or not previous.is_relative_to(allowed):
        raise ValueError("Invalid Step5 predecessor")
    old = base.sealed_plan(previous / "PLAN.json")
    summary = base.load(previous / "SUMMARY.json")
    clock = base.load(allowed / "ALLOWANCE.json")
    api = base.load(previous / "API_LEDGER.json")
    values = {k: api[k] for k in ["requests", "tokens", "reasoning", "unknown_usage_reserved"]}
    if (
        clock != base.load(previous / "SUPERVISOR_CLOCK.json")
        or clock["cap_s"] != 1800
        or Path(clock["owner_output"]).resolve() != previous
        or clock["status"] != "failed"
        or summary["completed"] != 0
        or summary["records"]
        or summary["cleanup_errors"]
        or not summary["error"].startswith("ResourceStop: Insufficient physical/commit headroom")
        or not summary["previous_evidence_preserved"]
        or api.get("pending_request")
        or values != dict(requests=2, tokens=1361, reasoning=0, unknown_usage_reserved=0)
        or summary["api_ledger"] != values
    ):
        raise ValueError("Review only covers the unstarted Step5 episode after memory stop")
    events = [
        json.loads(line)
        for line in (previous / "PROGRESS.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    if any(e["event"] == "VM_START" for e in events) or list(
        (previous / "cases").rglob("RESULT.json")
    ):
        raise ValueError("Never replay an attempted episode")
    label = old["cases"][0]["label"]
    transport = base.load(previous / "cases" / label / "TRANSPORT_PREFLIGHT.json")
    if transport["status"] != "passed" or [r["history"] for r in transport["records"]] != [
        False,
        True,
    ]:
        raise ValueError("Both original probes must already have passed")
    return old, clock, values, transport["records"]


def reviewed_continuation(plan, allowed, previous):
    review = plan.get("continuation")
    if not review or previous is None or str(Path(previous).resolve()) != review["previous"]:
        raise ValueError("Explicit matching Step5 continuation required")
    old, clock, values, probes = prior_evidence(previous, allowed)
    if (
        base.SHA(allowed / "ALLOWANCE.json") != review["previous_allowance_sha256"]
        or serving.inventory(Path(previous)) != review["frozen_previous_files"]
        or plan["initial_api_ledger"] != values
        or plan["reused_probes"] != probes
        or plan["cases"] != old["cases"]
        or plan["limits"] != old["limits"]
        or plan["registry"] != old["registry"]
        or plan["environment"] != old["environment"]
        or plan["config"] != old["config"]
        or review["prior_charged_s"] != clock["elapsed_s"] + 30
        or review["diagnostic_reserved_s"] != 30
    ):
        raise ValueError("Original evidence/probes/profile/budget changed")
    return review["prior_charged_s"]


def prepare_continuation(args):
    if args.plan.exists():
        raise FileExistsError("Never overwrite a plan")
    previous = args.continue_from.resolve()
    allowed = args.inputs / "data/tier0-step5-serving/runs"
    old, clock, values, probes = prior_evidence(previous, allowed)
    changed = {
        str((Path(__file__).parent / name).resolve())
        for name in ["step5_serving.py", "serving_validation.py", "candidate_integration.py"]
    }
    changed.add(str((args.inputs / "scripts/deploy_and_monitor_step5_serving.ps1").resolve()))
    base.verify_files({p: h for p, h in old["protected_sha256"].items() if p not in changed})
    plan = copy.deepcopy(old)
    for path in changed:
        plan["protected_sha256"][path] = base.SHA(Path(path))
        plan["prepared_source_sha256"][path] = base.SHA(Path(path))
    plan["protected_sha256"].update(serving.inventory(previous))
    plan.update(
        initial_charge_s=0,
        initial_api_ledger=values,
        reused_probes=probes,
        probe_reuse_source_case=old["cases"][0]["label"],
        continuation=dict(
            previous=str(previous),
            previous_allowance_sha256=base.SHA(allowed / "ALLOWANCE.json"),
            frozen_previous_files=serving.inventory(previous),
            diagnostic_reserved_s=30,
            prior_charged_s=clock["elapsed_s"] + 30,
        ),
    )
    reviewed_continuation(plan, allowed, previous)
    args.plan.parent.mkdir(parents=True, exist_ok=True)
    with args.plan.open("x", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)
    args.plan.with_suffix(".sha256").write_text(base.SHA(args.plan) + "\n", encoding="ascii")
    print(
        json.dumps(
            dict(
                status="prepared_continuation_not_launched",
                plan=str(args.plan),
                prior_s=clock["elapsed_s"] + 30,
                probes_reused=2,
                api_ledger=values,
            )
        )
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ["prepare", "worker", "run"]:
        p.add_argument("--" + flag, action="store_true")
    for name in ["root", "inputs", "plan", "output", "continue-from"]:
        p.add_argument("--" + name, type=Path, required=name in ["root", "inputs", "plan"])
    args = p.parse_args()
    if args.prepare:
        if args.continue_from:
            return prepare_continuation(args) or 0
        return prepare(args) or 0
    if args.worker:
        return serving.worker(args)
    if args.run:
        args.campaign_namespace = "tier0-step5-serving"
        args.worker_entry = "step5_serving.py"
        args.continuation_validator = reviewed_continuation
        return base.supervise(args)
    p.error("Choose prepare,worker or run")


if __name__ == "__main__":
    raise SystemExit(main())
