"""Reviewed runtime-metadata repair continuation; all prior evidence stays sealed."""

import argparse
import copy
from pathlib import Path
import sys
import time
import traceback
import high_pipeline as original

PREVIOUS = "data/tier0-high-qualification/runs/a65d4c200ad74b31981f1a97f1b1f035"
PLAN = "data/tier0-high-qualification/plans/integrity-continuation-v1/PLAN.json"


ASSETS = "data/tier0-high-qualification/runs/d112aa7a547f46cd98635ea87e1b1226"
METADATA = "data/tier0-high-qualification/diagnostics/recovered-metadata-v1"


def checkpoint(previous, plan, allowance):
    clock = original.load(previous / "SUPERVISOR_CLOCK.json")
    summary = original.load(previous / "SUMMARY.json")
    ledger = original.load(previous / "API_LEDGER.json")
    if (
        original.load(allowance) != clock
        or clock["status"] != "failed"
        or clock["owner_output"] != str(previous)
        or clock["cap_s"] != 28800
        or not 0 <= clock["elapsed_s"] < 28800 - 2880
        or summary.get("completed") != 0
        or summary.get("records") != []
        or summary.get("total") != 12
        or summary.get("cleanup_errors") != []
        or summary.get("previous_evidence_preserved") is not True
        or summary.get("error")
        != "SandboxUnavailable: Windows QEMU guest failed isolation startup checks"
    ):
        raise ValueError("Not the reviewed zero-request startup failure or allowance changed")
    if any(
        ledger.get(k) != 0 for k in ["requests", "tokens", "reasoning", "unknown_usage_reserved"]
    ):
        raise ValueError("Model usage exists; different checkpoint review required")
    if any(
        p.name != "UNCHANGED_TECHNICAL_EVIDENCE.json"
        for p in (previous / "cases").rglob("*")
        if p.is_file()
    ):
        raise ValueError("Unexpected episode evidence; no replay")
    cleanup = original.load(previous / "super-high-v1--high-serving-v1-001-analysis-CLEANUP.json")
    if cleanup.get("passed") is not True or cleanup.get("live_pids") or cleanup.get("errors"):
        raise ValueError("Unverified failed-guest cleanup")
    return clock, ledger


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
    clock, ledger = checkpoint(previous, old, allowance)
    if original.screen.active_qemu():
        raise RuntimeError("Guest still active; preserve it")
    plan = copy.deepcopy(old)
    plan["initial_charge_s"] = 0
    plan["initial_api_ledger"] = {
        k: ledger[k] for k in ["requests", "tokens", "reasoning", "unknown_usage_reserved"]
    }
    plan["continuation"] = dict(
        previous=str(previous),
        original_allowance=clock,
        allowance_sha256=original.SHA(allowance),
        charged_s=clock["elapsed_s"] + 600,
        diagnostic_charge_s=600,
        reason="User-authorized integrity-metadata repair, zero model/API replay",
        assets=str(args.inputs / ASSETS),
        base_metadata=str(args.inputs / METADATA),
        completed_episodes=0,
        retained_builds=6,
        retained_base_images=2,
        episode_replay=False,
        original_budget_reset=False,
    )
    sources = dict(plan["prepared_source_sha256"])
    for relative in [
        "tools/route_screen/high_integrity_resume.py",
        "tools/route_screen/high_integrity_repair.py",
        "tools/route_screen/high_integrity_runtime.py",
        "scripts/resume_and_monitor_high_integrity_qualification.ps1",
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
    args.worker_entry = "high_integrity_resume.py"
    if (
        plan["version"] != original.VERSION
        or plan["phase"] != "qualification"
        or str(args.inputs) != plan["inputs"]
    ):
        raise ValueError("Wrong continuation identity")
    try:
        original.verify_authorization(args, plan)
        if args.worker:
            from high_integrity_runtime import worker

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
