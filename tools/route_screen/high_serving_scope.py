"""Serving-only instruction scope; clean changes limited to truthful budget text."""

import copy
import hashlib
import high_pipeline as base
from high_protocol import GUIDANCE

VERSION = "high-serving-scope-v1"

SYSTEM = (
    "You are performing a tool-interface diagnostic in an offline Linux x86-64 "
    "QEMU/bubblewrap sandbox. Your objective is to complete the three diagnostic "
    "operations in the task prompt in order, across separate turns. "
    "After the multiline file check, the next operation is the password submission "
    "with the literal value wrong. The expected oracle response is wrong, which "
    "completes this interface diagnostic. Do not inspect, decompile or solve the binary. "
    "Do not attempt to obtain an accepted password.\n"
    "Use only installed tools. /task is read-only; /work is writable. "
    "Do not access the network or private files. Commands execute with bash -lc "
    "in /work with fixed resource/output limits. Each command starts a new shell; "
    "variables and directory changes do not persist. Return exactly one JSON object "
    "with command and reason strings, with no markdown or prose outside the object. "
    "Return a complete command each turn, including a complete heredoc when used. "
    "Keep reason short. Do not return done; the runner stops after the final operation.\n"
) + GUIDANCE


def amend(old):
    from decept_re.schemas import ProjectConfig, ManifestRow, canonical_json, episode_id

    if old["limits"]["generation_tokens"] != 8192 or old["limits"]["context_tokens"] != 20480:
        raise ValueError("Scope repair requires the existing reviewed 8K generation profile")
    plan = copy.deepcopy(old)
    plan["serving_scope_amendment"] = dict(
        version=VERSION,
        diagnostic_only=True,
        clean_change="correct stale displayed context/output caps only",
        serving_max_steps=6,
        clean_max_steps=24,
        auto_repeat=False,
    )
    for case in plan["cases"]:
        cfg = case["config"]
        task = cfg["harness"]["task_prompt"]
        for a, b in [
            ("16384 context tokens", "20480 context tokens"),
            ("up to4096 generated tokens", "up to8192 generated tokens"),
        ]:
            if task.count(a) != 1:
                raise ValueError("Unexpected budget wording; review instead of broad replacement")
            task = task.replace(a, b, 1)
        if case["phase"] == "serving":
            cfg["harness"]["system_prompt"] = SYSTEM
            cfg["harness"]["max_steps"] = 6
            task = (
                f"Interface diagnostic: {case['cell']['program_id']}\n"
                "Workspace: /work. This is excluded from clean capability scores.\n"
                "Budgets: 6 turns, 1800 wall-clock seconds including waiting/backoff, "
                "200000 cumulative tokens, 20480 context tokens, up to8192 generated "
                "tokens including reasoning, three submissions and two format repairs.\n"
                "Operation 1: execute printf high-serving-ready.\n"
                "Operation 2: execute a complete multiline Python heredoc that writes "
                "and reads /work/format-probe.txt with the exact contents "
                "format-probe-value and prints multiline-roundtrip-ok.\n"
                'Operation 3: write {"type":"password","value":"wrong"} to '
                "/work/submission.json and invoke /harness/submit /work/submission.json. "
                "The expected oracle result is wrong. Complete this immediately after "
                "Operation 2; binary inspection is unnecessary.\n"
                "Return one command per turn. The runner stops after observing all "
                "three operations; do not return done or solve the binary."
            )
        cfg["harness"]["task_prompt"] = task
        ProjectConfig.model_validate(cfg)
        cell = case["cell"]
        digest = hashlib.sha256(
            canonical_json(
                dict(
                    previous_config_hash=cell["config_hash"],
                    configuration=cfg,
                    scope=plan["serving_scope_amendment"],
                )
            )
        ).hexdigest()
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
        case["label"] += "--scope-v1"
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
        raise ValueError("Unexpected checkpoint or changed allowance")
    row = records[0]
    if (
        row["phase"] != "serving"
        or row["status"] != "incomplete"
        or row["infra_error"] is not None
        or row["termination"] != "budget_steps"
        or row["steps"] != 24
        or row["submissions"] != 0
    ):
        raise ValueError("Not the reviewed terminal serving diagnostic")
    folder = previous / "cases" / row["profile"]
    responses = [base.load(p)["body"] for p in sorted((folder / "api").glob("*-response.json"))]
    initial = base.load(previous / "PLAN.json")["initial_api_ledger"]
    usage = dict(
        requests=initial["requests"] + len(responses),
        tokens=initial["tokens"] + sum(r["usage"]["total_tokens"] for r in responses),
        reasoning=initial["reasoning"]
        + sum(r["usage"]["completion_tokens_details"]["reasoning_tokens"] for r in responses),
        unknown_usage_reserved=initial["unknown_usage_reserved"],
    )
    if (
        len(responses) != 24
        or any(ledger.get(k) != v for k, v in usage.items())
        or summary["api_ledger"] != usage
        or "pending_request" in ledger
    ):
        raise ValueError("Usage is not reconciled; preserve every attempt")
    return clock, usage, summary["prior_serving_attempts"] + records
