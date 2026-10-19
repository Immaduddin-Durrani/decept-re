"""Review an exhausted conservative episode allowance without reclassifying it."""

import high_pipeline as base


def checkpoint(previous, allowance):
    summary = base.load(previous / "SUMMARY.json")
    clock = base.load(previous / "SUPERVISOR_CLOCK.json")
    ledger = base.load(previous / "API_LEDGER.json")
    plan = base.sealed_plan(previous / "PLAN.json")
    rows = summary["records"]
    if (
        base.load(allowance) != clock
        or clock["status"] != "failed"
        or clock["cap_s"] != 28800
        or clock["owner_output"] != str(previous)
        or not 0 <= clock["elapsed_s"] < 28800 - 2280
        or len(rows) != 3
        or summary["completed"] != 3
        or summary["cleanup_errors"]
        or not summary["previous_evidence_preserved"]
    ):
        raise ValueError("Unexpected saved evidence or changed allowance")
    for row, case in zip(rows, plan["cases"]):
        if row["profile"] != case["label"]:
            raise ValueError("Saved rows do not match original assignments")
    for row in rows[:2]:
        if row["phase"] != "serving" or row["status"] != "passed" or row["infra_error"] is not None:
            raise ValueError("Both serving checks must already have passed")
        if (
            base.load(previous / "cases" / row["profile"] / "HIGH_SERVING_GATE.json")["passed"]
            is not True
        ):
            raise ValueError("Missing live serving gate evidence")
    row = rows[2]
    folder = previous / "cases" / row["profile"]
    detail = base.load(next((folder / "budget-diagnostics").glob("*.json")))
    if (
        row["phase"] != "clean"
        or row["outcome"] is not None
        or row["termination"] != "infra_error"
        or row["steps"] != 23
        or row["submissions"] != 0
        or detail["reason"] != "conservative_admission_guard"
        or detail["remaining_tokens"] != 64
        or row["tokens"] + 20480 != 200000 - 64
    ):
        raise ValueError("Not the reviewed exhausted conservative token allowance")
    usage = summary["api_ledger"]
    if (
        any(
            ledger.get(k) != usage[k]
            for k in ["requests", "tokens", "reasoning", "unknown_usage_reserved"]
        )
        or usage != dict(requests=58, tokens=386023, reasoning=85196, unknown_usage_reserved=20480)
        or "pending_request" in ledger
    ):
        raise ValueError("Usage reconciliation changed; no allowance reset")
    if any(
        c["phase"] != "clean" or (previous / "cases" / c["label"]).exists()
        for c in plan["cases"][3:]
    ):
        raise ValueError("Remaining episodes are not all unattempted")
    return clock, usage, rows
