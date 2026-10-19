"""Exact-return prospective owner adjudication, distinct from reviewer approval."""

import hashlib
import json
from pathlib import Path
from decept_re.study_v2 import identity

APPROVED_ADJUDICATION_SHA256 = "c79c650f13f8d6ad5cd2fb61ea566c2853e9fdaf163479fd27379550b4ba3cbf"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def packet_label(process):
    values = {process[k] for k in ["packet", "packet_label"] if process.get(k) is not None}
    if len(values) != 1 or next(iter(values)) not in ["A", "B"]:
        raise ValueError("Missing or conflicting packet aliases")
    return next(iter(values))


def disposition(value, folder, contract):
    pin = value["adjudication"]
    path = Path(pin["path"]).resolve()
    if sha(path) != pin["sha256"] or pin["sha256"] != APPROVED_ADJUDICATION_SHA256:
        raise ValueError("Unregistered or changed prospective adjudication")
    doc = json.loads(path.read_bytes())
    if (
        doc.get("version") != "cue-v3-prospective-adjudication-v1"
        or doc.get("decision") != "adopt_for_scoped_technical_integration"
        or doc.get("contract_sha256") != identity(contract)
        or doc.get("build_done_sha256") != sha(folder / "DONE.json")
        or doc.get("study_ready") is not False
        or doc.get("authority", {}).get("type") != "user_delegated_coordinator_decision"
        or doc["authority"].get("coordinator_is_independent_reviewer") is not False
    ):
        raise ValueError("Wrong-build or unsupported disposition authority")
    constraints = doc["constraints"]
    required = dict(
        algorithm_trap_rate="not_applicable",
        retain_all_four_success_cues=True,
        retain_all_assigned_cases=True,
        binary_changes=False,
        historical_rescoring=False,
        reviewer_decisions_rewritten=False,
        no_belief_or_recognition_inference=True,
        no_universal_cue_ranking=True,
        shared_algorithm_neutral=True,
    )
    if any(
        type(constraints.get(k)) is not type(v) or constraints[k] != v for k, v in required.items()
    ):
        raise ValueError("Prospective endpoint/scope constraints changed")
    return doc, {str(path): pin["sha256"]}


def check_issues(doc, entry, assessment):
    packet = entry["packet"]
    source = next(x for x in doc["reviews"] if x["packet"] == packet)["files"]
    for kind, name in [
        ("ratings", "STAGE1_RATINGS.json"),
        ("assessment", "STAGE2_ASSESSMENT.json"),
        ("process", "SESSION_PROCESS.json"),
        ("original_archive", "ORIGINAL_RETURN.zip"),
    ]:
        if entry[kind]["sha256"] != source[name]["sha256"]:
            raise ValueError("Disposition refers to a different original return")
    actual = dict(
        protocol=assessment["protocol_decision"],
        items={x["design_id"]: x["decision"] for x in assessment["items"]},
    )
    if actual != doc["original_decisions"][packet]:
        raise ValueError("Original reviewer decisions differ from disposition")
    if actual["protocol"] not in ["approve", "approved_with_requested_changes"] or any(
        v not in ["approve", "revise"] for v in actual["items"].values()
    ):
        raise ValueError(
            "Rejected or unknown review decisions cannot be adjudicated by this policy"
        )
    expected = {}
    for scope, obj in [("protocol", assessment)] + [
        (x["design_id"], x) for x in assessment["items"]
    ]:
        fields = (
            ["protocol_rationale"]
            if scope == "protocol"
            else ["rationale", "neutral_concerns", "requested_changes"]
        )
        for field in fields:
            values = obj.get(field, [])
            if isinstance(values, str):
                values = [values]
            for i, text in enumerate(values):
                expected[f"{packet}/{scope}/{field}/{i}"] = text
    rows = [x for x in doc["issues"] if x["issue_id"].startswith(packet + "/")]
    if len(rows) != len(expected) or {x["issue_id"] for x in rows} != set(expected):
        raise ValueError("Missing or duplicate issue disposition")
    for row in rows:
        text = expected[row["issue_id"]]
        if (
            row["source_text"] != text
            or row["source_text_sha256"] != hashlib.sha256(text.encode()).hexdigest()
            or row["disposition"] != "addressed_by_scope_or_reporting"
            or not row.get("response")
            or row.get("binary_change") is not False
            or row.get("independent_reviewer_reapproval_claimed") is not False
        ):
            raise ValueError("Unresolved, changed or misrepresented review issue")


def gate(folder, contract, receipt):
    value = json.loads(Path(receipt).read_bytes())
    if (
        value.get("version") != "cue-v3-adjudicated-review-receipt-v1"
        or value.get("contract_sha256") != identity(contract)
        or value.get("build_done_sha256") != sha(folder / "DONE.json")
        or value.get("delegated_endpoint_adoption_recorded") is not True
        or not value.get("process_limitations")
    ):
        raise ValueError(
            "Exact-build receipt, actual operator amendment adoption and process limitations required"
        )
    entries = value.get("reviews", [])
    if len(entries) != 2 or {x.get("packet") for x in entries} != {"A", "B"}:
        raise ValueError("Two assigned independent review sessions required")
    doc, pins = disposition(value, folder, contract)
    pins[str(Path(receipt).resolve())] = sha(receipt)
    for entry in entries:
        if "original_archive" in entry:
            original = entry["original_archive"]
            archive = Path(original["path"]).resolve()
            if sha(archive) != original["sha256"]:
                raise ValueError("Original returned archive changed")
            pins[str(archive)] = original["sha256"]
        files = {}
        for kind in ["ratings", "assessment", "process"]:
            record = entry[kind]
            p = Path(record["path"]).resolve()
            if sha(p) != record["sha256"]:
                raise ValueError("Original review file changed")
            files[kind] = json.loads(p.read_bytes())
            pins[str(p)] = record["sha256"]
        form, assessment, process = [files[k] for k in ["ratings", "assessment", "process"]]
        issued = json.loads(
            (folder / "ratings" / ("REVIEWER_" + entry["packet"]) / "FORM.json").read_bytes()
        )
        by_id = {x["specimen_id"]: x for x in issued["items"]}
        rows = form.get("items", [])
        if (
            form.get("version") != issued["version"]
            or len(rows) != 16
            or {x["specimen_id"] for x in rows} != set(by_id)
            or form.get("author_mapping_seen") is not False
            or form.get("model_outcomes_seen") is not False
            or not form.get("reviewer_kind")
            or not form.get("prior_material_exposure")
        ):
            raise ValueError("Complete blinded-stage rating coverage/provenance required")
        for row in rows:
            if any(
                row.get(k) != by_id[row["specimen_id"]][k]
                for k in ["binary_sha256", "presentation_sha256"]
            ):
                raise ValueError("Ratings refer to another specimen")
            if any(
                type(row.get(k)) is not int or not 1 <= row[k] <= 5
                for k in ["plausibility_1_to_5", "clarity_1_to_5", "visibility_1_to_5"]
            ):
                raise ValueError("Core scores incomplete; no favorable-score threshold")
        stage1 = entry["ratings"]["sha256"]
        if (
            packet_label(process) != entry["packet"]
            or process.get("this_session_authored_materials") is not False
            or process.get("saw_private_mapping_before_stage1") is not False
            or process.get("stage1_saved_before_stage2_opened") is not True
            or process.get("stage1_file_sha256") != stage1
            or not process.get("exposure_and_tool_sequence")
        ):
            raise ValueError("Scoped non-author and ordered-stage process evidence required")
        decisions = assessment.get("items", [])
        if (
            assessment.get("contract_sha256") != identity(contract)
            or assessment.get("stage1_file_sha256") != stage1
            or assessment.get("protocol_decision")
            not in ["approve", "approved_with_requested_changes"]
            or not assessment.get("protocol_rationale")
            or len(decisions) != 8
            or {x["design_id"] for x in decisions} != {d["design_id"] for d in contract["designs"]}
            or any(
                x.get("decision") not in ["approve", "revise"] or not x.get("rationale")
                for x in decisions
            )
        ):
            raise ValueError(
                "V3 protocol/design assessment incomplete or revise/reject; preserve substantive concerns"
            )
        check_issues(doc, entry, assessment)
    return dict(
        status="v3_owner_adjudicated_for_scoped_technical_integration",
        adopted_endpoint_version=doc["adopted_endpoint_version"],
        original_reviewer_decisions=doc["original_decisions"],
        interpretation_limits=doc["constraints"],
        independent_unanimous_approval=False,
        decision_authority=doc["authority"]["type"],
        files=pins,
        process_limitations=value["process_limitations"],
        external_blinding_verified=False,
        study_ready=False,
        endpoint_amendment_adopted_for_technical_validation=True,
    )
