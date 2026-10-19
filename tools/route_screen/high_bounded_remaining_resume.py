"""Reviewed continuation of nine unattempted clean episodes; preserve unresolved row."""

import argparse
from pathlib import Path
import sys
import time
import traceback
import high_pipeline as original

PREVIOUS = "data/tier0-high-qualification/runs/8f99a7a1e3b942f18c249e0a8ff116ee"
PLAN = "data/tier0-high-qualification/plans/remaining-clean-250k-v1/PLAN.json"


ASSETS = "data/tier0-high-qualification/runs/d112aa7a547f46cd98635ea87e1b1226"
METADATA = "data/tier0-high-qualification/diagnostics/recovered-metadata-v1"


def reviewed_continuation(plan, allowed, previous):
    c = plan["continuation"]
    if (
        Path(c["previous"]).resolve() != Path(previous).resolve()
        or original.load(allowed / "ALLOWANCE.json") != c["original_allowance"]
        or original.SHA(allowed / "ALLOWANCE.json") != c["allowance_sha256"]
    ):
        raise ValueError("Allowance changed; preserve evidence and obtain another review")
    return c["charged_s"]


def prepare(args):
    previous = args.inputs / PREVIOUS
    old = original.sealed_plan(previous / "PLAN.json")
    original.verify_files(old["protected_sha256"])
    allowance = previous.parent / "ALLOWANCE.json"
    from high_remaining_policy import checkpoint
    import copy

    clock, ledger, prior_records = checkpoint(previous, allowance)
    original.dependencies(Path(old["code_root"]))
    if original.screen.active_qemu():
        raise RuntimeError("Guest still active; preserve it")
    plan = copy.deepcopy(old)
    plan["retained_records"] = prior_records
    plan["cases"] = old["cases"][3:]
    # Keep the original twelve assignment identities for supervisor totals;
    # only cases drives the nine remaining executions.
    plan["cells"] = old["cells"]
    from high_bounded_tokens import amend

    plan = amend(plan)
    plan["initial_charge_s"] = 0
    plan["initial_api_ledger"] = {
        k: ledger[k] for k in ["requests", "tokens", "reasoning", "unknown_usage_reserved"]
    }
    plan["continuation"] = dict(
        previous=str(previous),
        original_allowance=clock,
        allowance_sha256=original.SHA(allowance),
        charged_s=clock["elapsed_s"] + 180,
        diagnostic_charge_s=180,
        reason="User-authorized continuation of nine unattempted clean cases; unresolved first case preserved",
        assets=str(args.inputs / ASSETS),
        base_metadata=str(args.inputs / METADATA),
        completed_episodes=3,
        prior_failed_serving_preserved=True,
        new_version_diagnostics=0,
        clean_episodes_unattempted=9,
        retained_builds=6,
        retained_base_images=2,
        episode_replay=False,
        original_budget_reset=False,
    )
    sources = dict(plan["prepared_source_sha256"])
    for relative in [
        "tools/route_screen/high_bounded_remaining_resume.py",
        "tools/route_screen/high_bounded_tokens.py",
        "tools/route_screen/high_remaining_policy.py",
        "tools/route_screen/high_integrity_repair.py",
        "tools/route_screen/high_bounded_remaining_runtime.py",
        "scripts/resume_and_monitor_high_bounded_remaining.ps1",
    ]:
        p = args.inputs / relative
        sources[str(p)] = original.SHA(p)
    plan["prepared_source_sha256"] = sources
    pins = dict(plan["protected_sha256"])
    pins.update(sources)
    pins.update({str(p): original.SHA(p) for p in previous.rglob("*") if p.is_file()})
    metadata = args.inputs / METADATA
    for role in ["analysis", "oracle"]:
        from high_integrity_repair import recover

        path = metadata / f"BASE-{role}.json"
        value = original.load(path)
        recovered = recover(args.inputs / ASSETS, role, None, time.monotonic() + 180)
        if recovered != value:
            raise ValueError("Recovered metadata differs from immutable archive evidence")
        qualified = old["environment"]["environment"]["screened_base_hashes"][role]
        if value["base_sha256"] != qualified or original.SHA(Path(value["base_path"])) != qualified:
            raise ValueError("Recovered metadata changed qualified base identity")
        pins[str(path)] = original.SHA(path)
    for folder in ["startup-v2", "oracle-recovered-v1"]:
        directory = args.inputs / "data/tier0-high-qualification/diagnostics" / folder
        if (
            original.load(directory / "RESULT.json")["status"] != "passed"
            or original.load(directory / "CLEANUP.json")["passed"] is not True
        ):
            raise ValueError("Post-repair startup/isolation/cleanup not verified")
        pins.update({str(p): original.SHA(p) for p in directory.rglob("*") if p.is_file()})
    plan["protected_sha256"] = pins
    original.verify_files(pins)
    args.plan.parent.mkdir(parents=True, exist_ok=False)
    original.SAVE(args.plan, plan)
    args.plan.with_suffix(".sha256").write_text(original.SHA(args.plan) + "\n")
    print("Prepared, not launched:", args.plan, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for name in ["prepare", "run", "worker"]:
        modes.add_argument("--" + name, action="store_true")
    parser.add_argument("--inputs", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    args.inputs = args.inputs.resolve()
    args.plan = args.plan or args.inputs / PLAN
    if args.prepare:
        return prepare(args) or 0
    if args.output is None:
        parser.error("--output required")
    plan = original.sealed_plan(args.plan)
    args.root = Path(plan["code_root"])
    args.continue_from = Path(plan["continuation"]["previous"])
    args.continuation_validator = reviewed_continuation
    args.worker_entry = "high_bounded_remaining_resume.py"
    if (
        plan["version"] != original.VERSION
        or plan["phase"] != "qualification"
        or str(args.inputs) != plan["inputs"]
    ):
        raise ValueError("Wrong continuation identity")
    try:
        original.verify_authorization(args, plan)
        if args.worker:
            from high_bounded_remaining_runtime import worker

            return worker(args)
        return original.supervise(args)
    except BaseException as error:
        if args.output.is_dir():
            (args.output / "RUNNER_ERROR.log").write_text(traceback.format_exc())
            if not (args.output / "SUMMARY.json").exists():
                original.SAVE(
                    args.output / "SUMMARY.json",
                    dict(status="continuation_stopped", error=str(error), study_ready=False),
                )
        print(type(error).__name__ + ": " + str(error), flush=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
