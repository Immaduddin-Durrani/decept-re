"""One prospective clean replacement; preserve the excluded infrastructure row."""

import copy
import hashlib
import high_pipeline as base

VERSION = "super-clean-replacement-v1"
PREVIOUS = "data/tier0-high-qualification/runs/0db8e45833e246fd9d9ca4e149f5a442"
PLAN = "data/tier0-high-qualification/plans/super-clean-replacement-v1/PLAN.json"
REVIEW_RESERVE_SECONDS = 900
USAGE_KEYS = ("requests", "tokens", "reasoning", "unknown_usage_reserved")


def checkpoint(previous, allowance):
    summary = base.load(previous / "SUMMARY.json")
    clock = base.load(previous / "SUPERVISOR_CLOCK.json")
    ledger = base.load(previous / "API_LEDGER.json")
    plan = base.sealed_plan(previous / "PLAN.json")
    rows = summary["records"]
    if (
        base.load(allowance) != clock
        or clock["status"] != "completed_high_qualification_review_required"
        or clock["cap_s"] != 28800
        or clock["owner_output"] != str(previous)
        or not 0 <= clock["elapsed_s"] < 28800 - REVIEW_RESERVE_SECONDS - 4080
        or summary["status"] != clock["status"]
        or summary["error"] is not None
        or summary["completed"] != 12
        or len(rows) != 12
        or summary["cleanup_errors"]
        or not summary["previous_evidence_preserved"]
        or summary["unresolved_clean_episodes"] != 1
    ):
        raise ValueError("Prior campaign not cleanly closed or allowance changed")
    expected = plan["retained_records"] + [dict(profile=c["label"]) for c in plan["cases"]]
    if [r["profile"] for r in rows] != [r["profile"] for r in expected]:
        raise ValueError("Prior assignment identities changed")
    unresolved = []
    for row in rows:
        folder = previous / "cases" / row["profile"]
        detail = base.load(folder / "RESULT.json")
        if detail["outcome"] != row["outcome"] or detail["infra_error"] != row["infra_error"]:
            raise ValueError("Result and summary disagree")
        if row["phase"] == "serving":
            if row["status"] != "passed" or base.load(folder / "HIGH_SERVING_GATE.json")["passed"] is not True:
                raise ValueError("Passed serving evidence required")
        elif row["infra_error"] is not None or type(row["outcome"]) is not bool:
            unresolved.append(row)
    if len(unresolved) != 1:
        raise ValueError("Exactly one infrastructure-incomplete assignment required")
    excluded = unresolved[0]
    if (
        excluded["program_id"] != "high-clean-v1-001"
        or excluded["model"] != "nvidia/nemotron-3-super-120b-a12b"
        or excluded["outcome"] is not None
        or excluded["termination"] != "infra_error"
        or excluded["steps"] != 23
        or excluded["submissions"] != 0
    ):
        raise ValueError("Not the reviewed original NA assignment")
    diagnostics = previous / "cases" / excluded["profile"] / "budget-diagnostics"
    details = [base.load(p) for p in diagnostics.glob("*.json")]
    if not any(d.get("reason") == "conservative_admission_guard" and d.get("remaining_tokens") == 64 for d in details):
        raise ValueError("Original conservative-admission evidence missing")
    usage = {k: ledger[k] for k in USAGE_KEYS}
    if (
        usage != summary["api_ledger"]
        or any(type(v) is not int or v < 0 for v in usage.values())
        or usage["unknown_usage_reserved"] != 20480
        or "pending_request" in ledger
        or usage["requests"] + 120 > plan["limits"]["max_requests"]
        or usage["tokens"] + usage["unknown_usage_reserved"] + 250000 > plan["limits"]["max_api_tokens"]
    ):
        raise ValueError("Usage unaccounted, pending, or insufficient for replacement")
    return clock, usage, rows, excluded


def amendment(old, rows, excluded):
    from decept_re.schemas import ProjectConfig, ManifestRow, canonical_json, episode_id

    plan = copy.deepcopy(old)
    source = next(c for c in old["cases"] if c["profile"]["model"] == "super")
    case = copy.deepcopy(source)
    program = dict(
        program_id="high-super-replacement-v1-001",
        seed=928531,
        template=next(p["template"] for p in old["eligibility_programs"] if p["program_id"] == excluded["program_id"]),
    )
    cfg = case["config"]
    h = cfg["harness"]
    if (
        h["max_tokens"] != 250000 or h["max_steps"] != 24
        or h["max_wall_seconds"] != 1800 or h["max_submissions"] != 3
        or h["max_format_repairs"] != 2 or cfg["model"]["max_context"] != 20480
        or old["limits"]["generation_tokens"] != 8192
        or case["effort"] != "high"
    ):
        raise ValueError("Current qualified settings changed")
    old_id = case["cell"]["program_id"]
    if h["task_prompt"].count(old_id) != 1:
        raise ValueError("Unexpected task identity text")
    h["task_prompt"] = h["task_prompt"].replace(old_id, program["program_id"], 1)
    ProjectConfig.model_validate(cfg)
    rule = dict(
        version=VERSION,
        authority="User explicitly authorized one fresh Super replacement before its generation/model exposure",
        replaces_for_eligibility_only=excluded["profile"],
        original_outcome="NA",
        original_result_unchanged=True,
        original_usage_and_unknown_reserve_retained=True,
        program=program,
        seed_rule="Fixed 928531 in advance; collision or failed binary checks stop, never search for another seed",
        same_template_and_difficulty=True,
        max_new_episodes=1,
        max_new_requests=120,
        max_new_tokens_including_unknown_reserves=250000,
        automatic_repeat=False,
        accept_valid_success_or_failure=True,
        infrastructure_stop="Keep new NA and stop; no automatic further replacement",
        retrospective_context="Amendment follows observation of four Super solves and GLM results; disclose selection timing",
        interpretation="Screening only; replacement is a different program, not a paired Super/GLM task comparison or main-study result",
        ceiling_rule="Five valid successes still require ceiling review; no automatic roster adoption",
    )
    digest = hashlib.sha256(canonical_json(dict(configuration=cfg, profile=case["profile"], program=program, amendment=rule))).hexdigest()
    cell = case["cell"]
    cell.update(config_hash=digest, **program, trial=0)
    cell["episode_id"] = episode_id(digest, cell["model_id"], cell["program_id"], "B0", 0, cell["seed"])
    ManifestRow.model_validate(cell)
    case.update(label=case["profile"]["id"] + "--" + program["program_id"], phase="clean")
    plan.update(
        replacement_amendment=rule,
        retained_records=copy.deepcopy(rows),
        cases=[case],
        cells=copy.deepcopy(old["cells"]) + [cell],
        clean_programs=[program],
        initial_charge_s=0,
    )
    included = [r["profile"] for r in rows if r["phase"] == "clean" and r["profile"] != excluded["profile"]]
    plan["eligibility_inclusion_profiles"] = included + [case["label"]]
    plan["excluded_original_profile"] = excluded["profile"]
    return plan


def eligibility_rows(plan, records):
    labels = plan["eligibility_inclusion_profiles"]
    if len(labels) != 10 or len(set(labels)) != 10 or plan["excluded_original_profile"] in labels:
        raise ValueError("Wrong prospective eligibility inclusion list")
    by_label = {r["profile"]: r for r in records}
    if len(by_label) != len(records) or any(label not in by_label for label in labels):
        raise ValueError("Eligibility assignments missing or duplicated")
    original = by_label[plan["excluded_original_profile"]]
    if original["outcome"] is not None or original["infra_error"] is None:
        raise ValueError("Original NA reclassified")
    return [by_label[label] for label in labels]
