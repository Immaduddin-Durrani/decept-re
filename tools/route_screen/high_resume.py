"""Reviewed pre-model memory-stop continuation; original sources stay sealed."""

import argparse
import copy
from pathlib import Path
import sys
import traceback
import high_pipeline as original

PREVIOUS = "data/tier0-high-qualification/runs/d112aa7a547f46cd98635ea87e1b1226"
PLAN = "data/tier0-high-qualification/plans/memory-continuation-v1/PLAN.json"


def checkpoint(previous, plan, allowance):
    clock = original.load(previous / "SUPERVISOR_CLOCK.json")
    summary = original.load(previous / "SUMMARY.json")
    ledger = original.load(previous / "API_LEDGER.json")
    if (
        original.load(allowance) != clock
        or clock["status"] != "host_memory_pressure_stop"
        or clock["owner_output"] != str(previous)
        or clock["cap_s"] != 28800
        or not 0 <= clock["elapsed_s"] < 28800 - 2340
        or summary.get("completed") != 0
        or summary.get("total") != 12
    ):
        raise ValueError("Not the reviewed pre-model memory stop or allowance changed")
    if any(
        ledger.get(k) != 0 for k in ["requests", "tokens", "reasoning", "unknown_usage_reserved"]
    ):
        raise ValueError("Model usage exists; requires a different checkpoint review")
    if any(
        p.name != "UNCHANGED_TECHNICAL_EVIDENCE.json"
        for p in (previous / "cases").rglob("*")
        if p.is_file()
    ):
        raise ValueError("Unexpected episode/checkpoint evidence; no automatic replay")
    if not original.load(previous / "COMPILER-CLEANUP.json").get("passed"):
        raise ValueError("Compiler cleanup was not verified")
    records = original.load(previous / "BUILD_RECORDS.json")
    controls = original.load(previous / "PRIVATE_CONTROLS.json")
    expected = {p["program_id"]: p for p in plan["clean_programs"]}
    if (
        len(records) != 6
        or {r["program_id"] for r in records} != set(expected)
        or set(controls) != set(expected)
    ):
        raise ValueError("Incomplete canonical build evidence")
    for r in records:
        path = (previous / r["binary_path"]).resolve()
        if (
            not path.is_relative_to(previous.resolve())
            or original.SHA(path) != r["binary_sha256"]
            or any(r[k] is not True for k in ["acceptance_passed", "leakage_passed", "clean"])
            or any(r[k] != expected[r["program_id"]][k] for k in ["seed", "template"])
        ):
            raise ValueError("Canonical binary/check evidence changed")
    for role in ["analysis", "oracle"]:
        bp = original.load(previous / f"BASE-{role}.json")
        path = Path(bp["base_path"]).resolve()
        expected_hash = plan["environment"]["environment"]["screened_base_hashes"][role]
        if (
            not path.is_relative_to(previous.resolve())
            or bp["role"] != role
            or bp["base_sha256"] != expected_hash
            or original.SHA(path) != expected_hash
        ):
            raise ValueError("Qualified base image changed")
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
        charged_s=clock["elapsed_s"] + 60,
        diagnostic_charge_s=60,
        reason="User-authorized pre-model memory-stop continuation",
        completed_episodes=0,
        retained_builds=6,
        retained_base_images=2,
        episode_replay=False,
        original_budget_reset=False,
    )
    sources = dict(plan["prepared_source_sha256"])
    for relative in [
        "tools/route_screen/high_resume.py",
        "tools/route_screen/high_resume_runtime.py",
        "scripts/resume_and_monitor_high_qualification.ps1",
    ]:
        p = args.inputs / relative
        sources[str(p)] = original.SHA(p)
    plan["prepared_source_sha256"] = sources
    pins = dict(plan["protected_sha256"])
    pins.update(sources)
    pins.update({str(p): original.SHA(p) for p in previous.rglob("*") if p.is_file()})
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
    args.worker_entry = "high_resume.py"
    if (
        plan["version"] != original.VERSION
        or plan["phase"] != "qualification"
        or str(args.inputs) != plan["inputs"]
    ):
        raise ValueError("Wrong continuation identity")
    try:
        original.verify_authorization(args, plan)
        if args.worker:
            from high_resume_runtime import worker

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
