"""Prospective 8K output amendment; preserve old input capacity and all outer caps."""

import copy
import hashlib
import high_pipeline as base

VERSION = "high-generation-8192-v1"
CONFIG = "configs/experiment/high_generation_amendment_v1.json"


def amend(old, settings):
    if (
        settings["version"] != VERSION
        or settings["generation_tokens"] != 8192
        or settings["context_tokens"] != 20480
    ):
        raise ValueError("Unreviewed generation/context amendment")
    from decept_re.schemas import canonical_json, episode_id, ProjectConfig, ManifestRow

    plan = copy.deepcopy(old)
    plan["generation_amendment"] = copy.deepcopy(settings)
    plan["limits"].update(generation_tokens=8192, context_tokens=20480)
    plan["settings"]["episode"].update(generation_tokens=8192, context_tokens=20480)
    for case in plan["cases"]:
        case["config"]["model"]["max_context"] = 20480
        case["profile"]["id"] = case["profile"]["model"] + "-high-gen8k-v1"
        case["label"] = case["profile"]["id"] + "--" + case["cell"]["program_id"]
        cfg = ProjectConfig.model_validate(case["config"])
        digest = hashlib.sha256(
            canonical_json(
                dict(
                    previous_config_hash=case["cell"]["config_hash"],
                    configuration=cfg.model_dump(mode="json"),
                    profile=case["profile"],
                    amendment=settings,
                )
            )
        ).hexdigest()
        cell = case["cell"]
        cell["config_hash"] = digest
        cell["episode_id"] = episode_id(
            digest,
            cell["model_id"],
            cell["program_id"],
            cell["variant"],
            cell["trial"],
            cell["seed"],
        )
        ManifestRow.model_validate(cell)
    for model in plan["selected_models"]:
        model["profile"] = copy.deepcopy(
            next(
                c["profile"]
                for c in plan["cases"]
                if c["config"]["model"]["model_id"] == model["model_id"]
            )
        )
    plan["cells"] = [c["cell"] for c in plan["cases"]]
    return plan


def checkpoint(previous, allowance):
    clock = base.load(previous / "SUPERVISOR_CLOCK.json")
    summary = base.load(previous / "SUMMARY.json")
    ledger = base.load(previous / "API_LEDGER.json")
    records = summary.get("records", [])
    if (
        base.load(allowance) != clock
        or clock["owner_output"] != str(previous)
        or clock["status"] != "failed"
        or clock["cap_s"] != 28800
        or not 0 <= clock["elapsed_s"] < 28800 - 2400
        or summary.get("cleanup_errors") != []
        or summary.get("previous_evidence_preserved") is not True
        or summary.get("completed") != 1
        or len(records) != 1
    ):
        raise ValueError("Not the reviewed terminal serving failure or allowance changed")
    row = records[0]
    if (
        row["phase"] != "serving"
        or row["status"] != "incomplete"
        or row["infra_error"] is not None
        or row["termination"] != "model_format_error_limit"
        or row["steps"] != 4
        or row["submissions"] != 0
    ):
        raise ValueError("Unexpected saved serving result; do not replay")
    folder = previous / "cases" / row["profile"]
    responses = [base.load(p)["body"] for p in sorted((folder / "api").glob("*-response.json"))]
    if len(responses) != 4:
        raise ValueError("Unexpected request history")
    if any(
        r["choices"][0]["finish_reason"] != "length"
        or r["choices"][0]["message"].get("content") not in (None, "")
        or r["usage"]["completion_tokens"] != 4096
        for r in responses[1:]
    ):
        raise ValueError("Not the reviewed truncation evidence")
    usage = dict(
        requests=4,
        tokens=sum(r["usage"]["total_tokens"] for r in responses),
        reasoning=sum(
            r["usage"]["completion_tokens_details"]["reasoning_tokens"] for r in responses
        ),
        unknown_usage_reserved=0,
    )
    if (
        any(ledger.get(k) != v for k, v in usage.items())
        or summary["api_ledger"] != usage
        or "pending_request" in ledger
    ):
        raise ValueError("Usage differs from saved per-request evidence")
    return clock, usage, records
