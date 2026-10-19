"""Reviewed continuation of the exact pre-episode memory stop; never resets spending."""

import argparse
import json
from pathlib import Path
import shutil
import traceback

import adjudicated_validation as runner

FAILURE = "ResourceStop: Insufficient physical/commit headroom for the unchanged 4+1 GiB guest pair; close applications before a reviewed continuation"
PREVIOUS_ID = "7f8a5ae71a364fcea8d8724b522b1687"
RESERVE = 60


def inventory(folder):
    return {str(p.resolve()): runner.SHA(p) for p in folder.rglob("*") if p.is_file()}


def validate_previous(previous, allowed, ledger):
    previous = previous.resolve()
    if previous.name != PREVIOUS_ID or previous.parent != allowed.resolve():
        raise ValueError("Only the reviewed pre-episode memory stop is eligible")
    summary = runner.load(previous / "SUMMARY.json")
    clock = runner.load(previous / "SUPERVISOR_CLOCK.json")
    if (
        summary.get("status") != "failed"
        or summary.get("completed") != 0
        or summary.get("total") != 100
        or summary.get("error") != FAILURE
        or summary.get("cleanup_errors") != []
        or summary.get("previous_evidence_preserved") is not True
        or summary.get("model_requests") != 0
        or clock != runner.load(ledger)
        or clock.get("cap_s") != 10800
        or clock.get("status") != "failed"
        or Path(clock["owner_output"]).resolve() != previous
    ):
        raise ValueError("Prior outcome, cleanup, ownership or spending differs from review")
    if any(p.is_file() for p in (previous / "episodes").rglob("*")):
        raise ValueError("Episode artifacts exist; resumption requires a different review")
    events = [json.loads(line) for line in (previous / "PROGRESS.jsonl").read_text().splitlines()]
    if any(e.get("event") in ["VM_START", "VM_READY", "EPISODE_COMPLETED"] for e in events):
        raise ValueError("Episode/guest execution detected; replay forbidden")
    if {e.get("stage") for e in events if e.get("event") == "STAGE_COMPLETED"} != {
        "prepare_base_analysis",
        "prepare_base_oracle",
    }:
        raise ValueError("Unexpected completed setup stages")
    if runner.load(previous / "API_LEDGER.json").get("requests") != 0:
        raise ValueError("Unexpected API spending")
    if any(p.is_file() for p in (previous / "images").rglob("*")):
        raise ValueError("Unexpected surviving image; preserve and review")
    elapsed = clock["elapsed_s"]
    if type(elapsed) not in [int, float] or not 0 < elapsed + RESERVE < 10800 - 780:
        raise ValueError("Invalid remaining time")
    return clock


def continuation_validator(plan, allowed, previous):
    review = plan.get("continuation", {})
    if previous is None or str(Path(previous).resolve()) != review.get("previous"):
        raise ValueError("Wrong continuation predecessor")
    ledger = allowed / "ALLOWANCE.json"
    if runner.SHA(ledger) != review.get("previous_allowance_sha256"):
        raise ValueError("Allowance changed since review; no repeat continuation")
    clock = validate_previous(Path(previous), allowed, ledger)
    if inventory(Path(previous)) != review.get("frozen_previous_files"):
        raise ValueError("Previous evidence inventory changed")
    if (
        review.get("diagnostic_reserved_s") != RESERVE
        or review.get("prior_charged_s") != clock["elapsed_s"] + RESERVE
        or plan["config"]["budget_seconds"] != 10800
        or plan["config"]["export_reserve_seconds"] != 180
    ):
        raise ValueError("Continuation cannot reset or extend the original budget")
    original = runner.sealed_plan(Path(previous) / "PLAN.json")
    if plan["cells"] != original["cells"]:
        raise ValueError("Continuation changed unattempted assignments")
    return review["prior_charged_s"]


def prepare(args):
    previous = args.previous.resolve()
    allowed = args.inputs / "data/tier0-resolved-cues/integration/runs"
    ledger = allowed / "ALLOWANCE.json"
    clock = validate_previous(previous, allowed, ledger)
    if runner.screen.active_qemu():
        raise ValueError("Guest active; preserve it")
    original = runner.sealed_plan(previous / "PLAN.json")
    runner.verify_files(original["protected_sha256"])
    if (
        runner.capture_git(Path(original["code_root"]), original["git_provenance"]["executable"])
        != original["git_provenance"]
    ):
        raise ValueError("Qualified checkout changed")
    plan = dict(original)
    plan["protected_sha256"] = dict(original["protected_sha256"])
    plan["prepared_source_sha256"] = dict(original["prepared_source_sha256"])
    new_sources = [
        Path(__file__).resolve(),
        args.inputs / "scripts/resume_and_monitor_adjudicated_integration.ps1",
    ]
    for source in new_sources:
        plan["prepared_source_sha256"][str(source.resolve())] = runner.SHA(source)
        plan["protected_sha256"][str(source.resolve())] = runner.SHA(source)
    files = inventory(previous)
    plan["protected_sha256"].update(files)
    plan["continuation"] = dict(
        previous=str(previous),
        previous_allowance_sha256=runner.SHA(ledger),
        frozen_previous_files=files,
        diagnostic_reserved_s=RESERVE,
        prior_charged_s=clock["elapsed_s"] + RESERVE,
        reason="reviewed_pre_episode_headroom_stop",
        reuse="All 100 assignments unattempted and unchanged. Canonical binaries/reviews reused; cleaned temporary base images must be recreated and hash-checked against adopted route. No completed validation or episode replay.",
    )
    # Preserve original mutable-ledger bytes privately; the live ledger will advance on claim.
    args.plan.parent.mkdir(parents=True, exist_ok=False)
    snapshot = args.plan.parent / "ORIGINAL_ALLOWANCE.json"
    shutil.copyfile(ledger, snapshot)
    plan["protected_sha256"][str(snapshot.resolve())] = runner.SHA(snapshot)
    continuation_validator(plan, allowed, previous)
    runner.SAVE(args.plan, plan)
    args.plan.with_suffix(".sha256").write_text(runner.SHA(args.plan) + "\n")
    print(
        json.dumps(
            dict(
                status="reviewed_continuation_prepared_not_launched",
                plan=str(args.plan),
                original_cap_s=10800,
                prior_spending_s=clock["elapsed_s"],
                diagnostic_reserved_s=RESERVE,
                prior_charged_s=plan["continuation"]["prior_charged_s"],
                remaining_s=10800 - plan["continuation"]["prior_charged_s"],
                assignments=len(plan["cells"]),
                protected_files=len(plan["protected_sha256"]),
            )
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", action="store_true")
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--worker", action="store_true")
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--root", type=Path)
    args = parser.parse_args()
    args.inputs = args.inputs.resolve()
    if args.prepare:
        if args.previous is None:
            parser.error("Preparation requires predecessor")
        return prepare(args)
    plan = runner.sealed_plan(args.plan)
    args.root = Path(plan["code_root"]) if args.root is None else args.root.resolve()
    args.continue_from = Path(plan["continuation"]["previous"])
    args.continuation_validator = continuation_validator
    args.worker_entry = "adjudicated_resume.py"
    if args.output is None:
        parser.error("Run requires output")
    try:
        return runner.worker(args) if args.worker else runner.supervise(args)
    except BaseException as exc:
        if args.output.is_dir():
            (args.output / "RUNNER_ERROR.log").write_text(traceback.format_exc(), encoding="utf-8")
            if not (args.output / "SUMMARY.json").exists():
                runner.SAVE(
                    args.output / "SUMMARY.json",
                    dict(
                        status="continuation_stopped",
                        error=str(exc),
                        study_ready=False,
                        note="No automatic retry; inspect allowance and original clock.",
                    ),
                )
        print(type(exc).__name__ + ": " + str(exc), flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
