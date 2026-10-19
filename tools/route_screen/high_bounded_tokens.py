"""Prospective bounded 250K allowance; never extend a stopped episode."""

import copy
import hashlib


def amend(plan):
    from decept_re.schemas import canonical_json, episode_id, ProjectConfig, ManifestRow

    result = copy.deepcopy(plan)
    result["cumulative_token_amendment"] = dict(
        version="remaining-clean-250k-v1",
        previous_cap=200000,
        max_tokens=250000,
        applies_to="nine unattempted clean cases only",
        reported_and_unknown_reserved_included=True,
        original_case_not_replayed=True,
        original_campaign_caps_retained=True,
        automatic_escalation=False,
    )
    result["limits"]["episode_tokens"] = 250000
    result["settings"]["episode"]["max_tokens"] = 250000
    for case in result["cases"]:
        cfg = case["config"]
        if case["phase"] != "clean" or cfg["harness"]["max_tokens"] != 200000:
            raise ValueError("Only untouched 200K clean assignments can be amended")
        task = cfg["harness"]["task_prompt"]
        if task.count("200000 cumulative tokens") != 1:
            raise ValueError("Unexpected displayed token budget")
        cfg["harness"]["max_tokens"] = 250000
        cfg["harness"]["task_prompt"] = task.replace(
            "200000 cumulative tokens", "250000 cumulative tokens", 1
        )
        ProjectConfig.model_validate(cfg)
        cell = case["cell"]
        digest = hashlib.sha256(
            canonical_json(
                dict(
                    previous_config_hash=cell["config_hash"],
                    configuration=cfg,
                    amendment=result["cumulative_token_amendment"],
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
        case["label"] += "--250k-v1"
    # Twelve assigned rows overall, three retained unchanged and nine amended.
    result["cells"] = plan["cells"][:3] + [case["cell"] for case in result["cases"]]
    return result
