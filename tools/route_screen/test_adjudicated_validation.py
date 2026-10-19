"""Prospective adjudication regressions; all guest/API launch paths excluded."""

import copy
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import test_resolved_validation as old
import adjudicated_validation as runner
import adjudicated_review as review
import adjudicated_intake as intake

ROOT = Path(__file__).resolve().parents[2]
DECISION = ROOT / "data/study-materials/resolved-review-disposition-v1/ADJUDICATION_PRIVATE.json"
BUILD = ROOT / "data/tier0-resolved-cues/build/runs/4260160265c84b149a42a0025807505d"


def fixture(tmp_path, monkeypatch):
    _, build, contract, receipt, path = old.review_fixture(tmp_path)
    doc = copy.deepcopy(runner.load(DECISION))
    doc.update(
        build_done_sha256=runner.SHA(build / "DONE.json"),
        contract_sha256=old.a.identity(contract),
        reviews=[],
        original_decisions={},
        issues=[],
    )
    for entry in receipt["reviews"]:
        packet = entry["packet"]
        process_path = Path(entry["process"]["path"])
        process = runner.load(process_path)
        process["packet_label"] = process.pop("packet")
        runner.SAVE(process_path, process)
        entry["process"]["sha256"] = runner.SHA(process_path)
        assessment_path = Path(entry["assessment"]["path"])
        assessment = runner.load(assessment_path)
        if packet == "A":
            assessment["protocol_decision"] = "approved_with_requested_changes"
        else:
            assessment["items"][0]["decision"] = "revise"
        assessment["items"][0]["requested_changes"] = [
            "Describe bundled semantics; do not assert causal isolation"
        ]
        runner.SAVE(assessment_path, assessment)
        entry["assessment"]["sha256"] = runner.SHA(assessment_path)
        archive = tmp_path / (packet + "-original.zip")
        archive.write_bytes(b"synthetic provenance fixture only")
        entry["original_archive"] = dict(path=str(archive), sha256=runner.SHA(archive))
        doc["reviews"].append(
            dict(
                packet=packet,
                files={
                    name: entry[kind]
                    for kind, name in [
                        ("ratings", "STAGE1_RATINGS.json"),
                        ("assessment", "STAGE2_ASSESSMENT.json"),
                        ("process", "SESSION_PROCESS.json"),
                        ("original_archive", "ORIGINAL_RETURN.zip"),
                    ]
                },
            )
        )
        doc["original_decisions"][packet] = dict(
            protocol=assessment["protocol_decision"],
            items={x["design_id"]: x["decision"] for x in assessment["items"]},
        )
        for scope, obj in [("protocol", assessment)] + [
            (x["design_id"], x) for x in assessment["items"]
        ]:
            for field in (
                ["protocol_rationale"]
                if scope == "protocol"
                else ["rationale", "neutral_concerns", "requested_changes"]
            ):
                values = obj.get(field, [])
                if isinstance(values, str):
                    values = [values]
                for i, text in enumerate(values):
                    doc["issues"].append(
                        dict(
                            issue_id=f"{packet}/{scope}/{field}/{i}",
                            source_text=text,
                            source_text_sha256=review.hashlib.sha256(text.encode()).hexdigest(),
                            disposition="addressed_by_scope_or_reporting",
                            response="Synthetic scope response only",
                            binary_change=False,
                            independent_reviewer_reapproval_claimed=False,
                        )
                    )
    decision = tmp_path / "adjudication.json"
    runner.SAVE(decision, doc)
    monkeypatch.setattr(review, "APPROVED_ADJUDICATION_SHA256", runner.SHA(decision))
    receipt.update(
        version="cue-v3-adjudicated-review-receipt-v1",
        delegated_endpoint_adoption_recorded=True,
        adjudication=dict(path=str(decision), sha256=runner.SHA(decision)),
    )
    runner.SAVE(path, receipt)
    return build, contract, receipt, path, decision


def test_alias_conflict_is_not_silently_resolved():
    assert review.packet_label({"packet_label": "A"}) == "A"
    assert review.packet_label({"packet": "A", "packet_label": "A"}) == "A"
    for value in [
        {},
        {"packet_label": None},
        {"packet": "B", "packet_label": "A"},
        {"packet_label": "C"},
    ]:
        with pytest.raises(ValueError):
            review.packet_label(value)


def test_adjudication_retains_original_revise_and_conditional_decisions(tmp_path, monkeypatch):
    build, c, receipt, path, decision = fixture(tmp_path, monkeypatch)
    before = {
        r[k]["path"]: Path(r[k]["path"]).read_bytes()
        for r in receipt["reviews"]
        for k in ["ratings", "assessment", "process", "original_archive"]
    }
    result = review.gate(build, c, path)
    assert result["original_reviewer_decisions"]["B"]["items"]["A-names"] == "revise"
    assert (
        result["original_reviewer_decisions"]["A"]["protocol"] == "approved_with_requested_changes"
    )
    assert result["independent_unanimous_approval"] is False
    assert result["study_ready"] is False
    assert result["interpretation_limits"]["algorithm_trap_rate"] == "not_applicable"
    assert all(Path(p).read_bytes() == raw for p, raw in before.items())


@pytest.mark.parametrize(
    "change",
    [
        "unregistered",
        "missing_issue",
        "changed_issue",
        "empty_response",
        "claim_reapproval",
        "change_binary",
        "zero_algorithm",
        "rewrite_decisions",
        "wrong_build",
        "wrong_contract",
        "exposure",
        "conflict",
        "hash",
        "reject",
        "no_delegation",
    ],
)
def test_adjudication_is_not_a_blanket_override(tmp_path, monkeypatch, change):
    build, c, receipt, path, decision = fixture(tmp_path, monkeypatch)
    doc = runner.load(decision)
    if change == "missing_issue":
        doc["issues"].pop()
    elif change == "changed_issue":
        doc["issues"][0]["source_text"] = "changed"
    elif change == "empty_response":
        doc["issues"][0]["response"] = ""
    elif change == "claim_reapproval":
        doc["issues"][0]["independent_reviewer_reapproval_claimed"] = True
    elif change == "change_binary":
        doc["constraints"]["binary_changes"] = True
    elif change == "zero_algorithm":
        doc["constraints"]["algorithm_trap_rate"] = "zero"
    elif change == "rewrite_decisions":
        doc["original_decisions"]["B"]["items"]["A-names"] = "approve"
    elif change == "wrong_build":
        doc["build_done_sha256"] = "f" * 64
    elif change == "wrong_contract":
        doc["contract_sha256"] = "f" * 64
    elif change == "no_delegation":
        doc["authority"]["type"] = "self_appointed"
    elif change in ["exposure", "conflict", "hash", "reject"]:
        entry = receipt["reviews"][0]
        kind = "assessment" if change == "reject" else "process"
        p = Path(entry[kind]["path"])
        value = runner.load(p)
        if change == "exposure":
            value["saw_private_mapping_before_stage1"] = True
        elif change == "conflict":
            value["packet"] = "B"
        elif change == "hash":
            value["stage1_file_sha256"] = "f" * 64
        else:
            value["items"][0]["decision"] = "reject"
        runner.SAVE(p, value)
        entry[kind]["sha256"] = runner.SHA(p)
    if change == "unregistered":
        doc["date"] = "a different decision"
    runner.SAVE(decision, doc)
    receipt["adjudication"]["sha256"] = runner.SHA(decision)
    if change != "unregistered":
        monkeypatch.setattr(review, "APPROVED_ADJUDICATION_SHA256", runner.SHA(decision))
    runner.SAVE(path, receipt)
    with pytest.raises(ValueError):
        review.gate(build, c, path)


def test_actual_archives_pass_without_rewriting_originals(tmp_path):
    source = ROOT / "data/study-materials/resolved-review-returns-20261018/review-01"
    archives = [source / ("REVIEWER_" + p) / "ORIGINAL_RETURN.zip" for p in ["A", "B"]]
    receipt = intake.intake(BUILD, archives, tmp_path / "intake", True, DECISION)
    result = runner.review_gate(BUILD, runner.load(BUILD / "CONTRACT_PRIVATE.json"), receipt)
    assert result["status"] == "v3_owner_adjudicated_for_scoped_technical_integration"
    assert result["original_reviewer_decisions"]["B"]["items"]["B-messages"] == "revise"
    done, records = runner.verify_build(BUILD)
    cells = old.a.manifest(records, runner.load(BUILD / "CONTRACT_PRIVATE.json"), "f" * 64)
    assert len(cells) == 100 and {x.cue for x in cells} >= {
        "names",
        "messages",
        "runtime",
        "algorithm",
    }
    for who, archive in zip(["A", "B"], archives):
        assert (
            tmp_path / "intake" / who / "ORIGINAL_RETURN.zip"
        ).read_bytes() == archive.read_bytes()


def test_old_gate_remains_strict():
    assert old.r.VERSION == "resolved-cue-validation-v3"
    assert runner.VERSION != old.r.VERSION
    assert runner.BUILD_VERSION == old.r.VERSION


def test_early_supervisor_failure_gets_monitorable_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "runner",
            "--run",
            "--plan",
            str(tmp_path / "unused"),
            "--root",
            str(ROOT),
            "--output",
            str(tmp_path),
        ],
    )

    def stop(args):
        raise runner.screen.ResourceStop("synthetic preclaim headroom stop")

    monkeypatch.setattr(runner, "supervise", stop)
    assert runner.main() == 2
    assert runner.load(tmp_path / "SUMMARY.json")["status"] == "initialization_stopped"
    assert not (tmp_path / "ALLOWANCE.json").exists()
