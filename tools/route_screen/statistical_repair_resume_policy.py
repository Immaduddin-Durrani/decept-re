"""Review saved complete cells and carry forward every previous time charge."""

import math
from pathlib import Path
import candidate_integration as base

PREVIOUS = "data/tier0-statistical-repair/runs/58769253515741c09403c6c37c071ca9"
PLAN = "data/tier0-statistical-repair/plans/file-continuation-v1/PLAN.json"
REVIEW_RESERVE = 600


def validate_reports(settings, reports):
    keys = [(n,t,s) for n in settings["program_counts"] for t in settings["trials"] for s in settings["scenarios"]]
    methods = settings["methods"]
    if len(reports) % len(methods) or len(reports) > len(keys)*len(methods):
        raise ValueError("Incomplete or excessive saved method-pair rows")
    for i, row in enumerate(reports):
        expected = keys[i//len(methods)]
        if ((row["programs"],row["trials"],row["scenario"]) != expected
            or row["method"] != methods[i%len(methods)]
            or row["simulations"] != settings["simulations"]):
            raise ValueError("Saved cells do not form the original complete prefix")
    return len(reports)//len(methods)


def checkpoint(previous, allowance):
    plan = base.sealed_plan(previous / "PLAN.json")
    clock = base.load(previous / "SUPERVISOR_CLOCK.json")
    summary = base.load(previous / "SUMMARY.json")
    if (base.load(allowance) != clock or clock["owner_output"] != str(previous)
        or clock["status"] != "completed_with_input_or_time_blockers"
        or summary["status"] != clock["status"] or summary["error"] is not None
        or clock["cap_s"] != 10800 or not math.isfinite(clock["elapsed_s"])
        or not 0 < clock["elapsed_s"] < 10800-REVIEW_RESERVE-210
        or summary["model_api_calls"] != 0 or summary["vm_launches"] != 0):
        raise ValueError("Unexpected stopped run or changed original allowance")
    import json
    progress = [json.loads(line) for line in (previous / "PROGRESS.jsonl").read_text().splitlines()]
    reports, charges, reuse = {}, {}, {}
    for label in plan["settings"]["execution_order"]:
        item = next(r for r in summary["inputs"] if r["input"] == label)
        if item["status"] != "failed_input" or "PermissionError" not in item["reason"] or "PROGRESS.json" not in item["reason"]:
            raise ValueError("Not the reviewed progress-file sharing failure")
        partial = base.load(previous / label / "PARTIAL.json")
        reports[label] = partial["reports"]
        count = validate_reports(plan["settings"], reports[label])
        if partial["scenarios_completed"] != count or partial["total"] != 162:
            raise ValueError("Partial count and complete reports disagree")
        starts = [r["elapsed_s"] for r in progress if r["stage"] == label and r["event"] == "INPUT_SUBMITTED"]
        ends = [r["elapsed_s"] for r in progress if r["stage"] == label and r["event"] == "INPUT_FINISHED"]
        if len(starts) != 1 or len(ends) != 1 or not 0 <= starts[0] <= ends[0] <= clock["elapsed_s"]:
            raise ValueError("Missing conservative input time charge")
        charges[label] = ends[0]-starts[0]+1
        reuse[label] = dict(completed_cells=count, remaining_cells=162-count,
            source_partial_sha256=base.SHA(previous / label / "PARTIAL.json"),
            prior_input_seconds_charged=charges[label],
            incomplete_cell_policy="Only incomplete cells restart from their original per-cell seed; old runtime remains charged. No unpersisted aggregate/RNG state is claimed as saved.")
    return plan, clock, reports, charges, reuse
