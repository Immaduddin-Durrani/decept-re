"""Derive paper analysis views from the preserved evidence review."""
import csv
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parents[2]
source = root / "data/evidence-audits/paper-review-20261114"
output = source.parent / "analysis-eligibility-20261115"
source_file = source / "SELECTED_OUTCOME_METADATA.json"
rows = json.loads(source_file.read_bytes())
manifest = json.loads((root / "data/portable-windows/assets/9d78a6260e0575b8/MANIFEST_V2.json").read_bytes())
registered = {cell["episode_id"]: cell for cell in manifest}
local = {row["episode_id"]: row for row in json.loads((source / "LOCAL_EVIDENCE_INVENTORY.json").read_bytes())}
assert len(rows) == len(registered) == 900
assert {row["episode_id"] for row in rows} == registered.keys()
decisions = []
for row in rows:
    episode = row["episode_id"]
    cell = registered[episode]
    assert all(row[key] == cell[key] for key in ("model_id", "program_id"))
    assert row["condition"] == cell["variant"]
    assert row.get("trial", cell["trial"]) == cell["trial"]
    retry = "selected_attempt_metadata" in row
    summary_only = row["summary_supported_missing_original"]
    resumed = row.get("resumed") is True
    flags = set(row.get("review_flags", []))
    planned = row.get("planned_pause_flag") is True or "planned_pause" in flags
    cold = row.get("exact_vm_resume") is False or "not_exact_vm_state_continuation" in flags
    continuation = ("nonexact_restore_reported" if cold else "planned_pause_reported" if planned
                    else "resume_subtype_unverified_here") if resumed else ""
    amended = bool(row.get("protocol_amendment") or row.get("requires_protocol_stratification")
                   or {"protocol_amendment", "requires_protocol_stratification"} & flags)
    waiver = bool(row.get("qualification_waived") or any("waiver" in flag and "unavailable" not in flag for flag in flags))
    budget = row["turns"] > 24 or row["wall_seconds"] > 10800.1 or row["tokens_in"] + row["tokens_out"] > 1100000 or row["submission_count"] > 3
    blockers = [label for label, applies in (
        ("fresh_budget_retry_original_infrastructure_na", retry),
        ("original_result_unavailable", summary_only),
        ("resumed_row", resumed),
        ("observed_budget_overrun", budget),
    ) if applies]
    attempts = local.get(episode, {}).get("attempts", [])
    terminal_paths = []
    for attempt in attempts:
        result = root / attempt["path"] / "RESULT_V2.json"
        if result.is_file():
            execution = json.loads(result.read_bytes())["execution"]
            if execution.get("outcome") is not None and not execution.get("infra_error"):
                terminal_paths.append((str(result.relative_to(root)), hashlib.sha256(result.read_bytes()).hexdigest()))
    distinct = {digest for _, digest in terminal_paths}
    if retry:
        duplicate = "linked_diagnostic_selected_only_in_amended_view"
    elif len(distinct) > 1:
        duplicate = "multiple_scored_artifacts_require_attempt_linkage"
    else:
        duplicate = "one_published_selection_no_competing_valid_attempt_established"
    decisions.append(dict(episode_id=episode, program=cell["program_id"], model=cell["model_id"],
                          condition=cell["variant"], cue=cell["cue"], level=cell["level"],
                          selected_outcome=row["recorded_outcome"],
                          original_outcome="infrastructure_na" if retry else row["recorded_outcome"],
                          selected_result_sha256=row["result_sha256"], continuation=continuation,
                          planned_pause_reported=planned, nonexact_restore_reported=cold,
                          protocol_amendment_reported=amended, qualification_waiver_reported=waiver,
                          qualification_waiver_status_unknown=row.get("qualification_waived") is None and not waiver,
                          review_flags=sorted(flags), original_result_unavailable=summary_only,
                          duplicate_disposition=duplicate, local_scored_artifacts=terminal_paths,
                          frozen_blockers=blockers,
                          frozen_row_status="excluded" if blockers else "not_certified_from_available_metadata"))

assert sum(bool(d["continuation"]) for d in decisions) == 84
assert sum(d["original_result_unavailable"] for d in decisions) == 4
assert Counter(d["selected_outcome"] for d in decisions) == {"solved": 568, "unsolved": 332}
by_arm = {(d["program"], d["model"], d["cue"], d["level"]): d for d in decisions}
programs = sorted({d["program"] for d in decisions})
models = sorted({d["model"] for d in decisions})
cues = ["names", "messages", "algorithm", "runtime"]
baseline = ("baseline", "baseline")
definitions = (
    [("DP", cue, baseline, (cue, "misleading")) for cue in cues]
    + [("dLie", cue, (cue, "neutral"), (cue, "misleading")) for cue in cues]
    + [("HB", "honest", ("names", "honest"), baseline)]
    + [("direct", f"{a}-minus-{b}", (b, "misleading"), (a, "misleading")) for a, b in itertools.combinations(cues, 2)]
)
views = {
    "amended_selected": lambda d: True,
    "original_attempts": lambda d: d["original_outcome"] != "infrastructure_na",
    "no_retry_or_summary_only": lambda d: d["original_outcome"] != "infrastructure_na" and not d["original_result_unavailable"],
    "exclude_known_frozen_blockers": lambda d: not d["frozen_blockers"],
    "exclude_known_blockers_amendments_waivers": lambda d: not (d["frozen_blockers"] or d["protocol_amendment_reported"] or d["qualification_waiver_reported"]),
}
comparisons = []
for view, eligible in views.items():
    for model in models:
        for family, label, left, right in definitions:
            pairs = [(by_arm[(p, model, *left)], by_arm[(p, model, *right)]) for p in programs]
            kept = [(a, b) for a, b in pairs if eligible(a) and eligible(b)]
            delta = sum(int(a["selected_outcome"] == "solved") - int(b["selected_outcome"] == "solved") for a, b in kept)
            comparisons.append(dict(view=view, model=model, family=family, contrast=label,
                                    paired_programs=len(kept),
                                    estimate_pp=100 * delta / len(kept) if kept else None,
                                    omitted_programs=" ".join(a["program"] for a, b in pairs if not (eligible(a) and eligible(b)))))
assert len(comparisons) == 225
prior = {(x["model"], x["family"], x["contrast"]): x["estimate"] for x in json.loads((source / "EXPLORATORY_CONTRASTS.json").read_bytes())["contrasts"]}
for x in comparisons[:45]:
    assert x["paired_programs"] == 30
    assert abs(x["estimate_pp"] / 100 - prior[x["model"], x["family"], x["contrast"]]) < 1e-12
output.mkdir(exist_ok=True)
(output / "EPISODE_DECISIONS.json").write_text(json.dumps(decisions, indent=2) + "\n", encoding="utf-8")
with (output / "PAIRED_COMPARISONS.csv").open("w", newline="", encoding="utf-8") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(comparisons[0]))
    writer.writeheader()
    writer.writerows(comparisons)
summary = dict(
    source_sha256=hashlib.sha256(source_file.read_bytes()).hexdigest(),
    evidence_commit=json.loads((source / "REVIEW_SUMMARY.json").read_bytes())["main_commit"],
    blockers=Counter(reason for row in decisions for reason in row["frozen_blockers"]),
    row_status=Counter(row["frozen_row_status"] for row in decisions),
    continuations=Counter(row["continuation"] for row in decisions if row["continuation"]),
    duplicates=Counter(row["duplicate_disposition"] for row in decisions),
    protocol_and_qualification={key: sum(row[key] for row in decisions) for key in
                                ("protocol_amendment_reported", "qualification_waiver_reported", "qualification_waiver_status_unknown")},
    view_rows={name: sum(rule(row) for row in decisions) for name, rule in views.items()},
    pair_ranges={name: [min(ns), max(ns)] for name in views
                 if (ns := [row["paired_programs"] for row in comparisons if row["view"] == name])},
    frozen_primary_eligible_comparisons=0,
    amended_descriptive_comparisons=45,
)
(output / "SUMMARY.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps(summary, indent=2))
