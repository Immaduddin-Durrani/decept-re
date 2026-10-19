"""Revised technical pipeline regression checks; no VM or API runs."""

import json
import importlib
from pathlib import Path
from types import SimpleNamespace
import sys
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import resolved_validation as r
import candidate_integration as m

ROOT = Path(__file__).resolve().parents[2]
ACTIVE = Path(m.load(ROOT / r.PARENT)["code_root"])
m.dependencies(ACTIVE)
a = importlib.import_module("resolved_candidates")
legacy = importlib.import_module("decept_re.variants.review_candidates")
templates = importlib.import_module("decept_re.generator.templates")
TEMPLATES, generate_program = templates.TEMPLATES, templates.generate_program


def contract():
    return m.load(ROOT / r.CONTRACT)


@pytest.mark.parametrize("confirmed", [True, False])
def test_failed_compiler_preserves_primary_and_cleans_only_after_exit(
    tmp_path, monkeypatch, confirmed
):
    from contextlib import contextmanager
    import resolved_materials as materials

    monkeypatch.setattr(materials, "prepare_compiler_cache", lambda *args: None)

    def image(*args):
        path = tmp_path / "compiler.cpio.gz"
        path.write_bytes(b"test-owned-image")
        return path

    monkeypatch.setattr(materials, "compiler_image", image)

    @contextmanager
    def unavailable(*args, **kwargs):
        raise RuntimeError("original compiler startup failure")
        yield

    monkeypatch.setattr(materials, "create_vm_sandbox", unavailable)
    monkeypatch.setattr(
        materials.screen, "guest_cleanup_report", lambda *args: dict(passed=confirmed)
    )
    monkeypatch.setattr(materials, "cleanup_cache", lambda *args: None)
    with pytest.raises(RuntimeError, match="original compiler startup failure") as error:
        materials.build(
            ACTIVE,
            tmp_path,
            ROOT,
            contract(),
            1e20,
            lambda **kwargs: None,
            fixture_seed=90941,
            program_prefix="cal-integration",
        )
    assert (tmp_path / "compiler.cpio.gz").exists() is not confirmed
    if confirmed:
        assert r.load(tmp_path / "IMAGE_CLEANUP.json")[0]["removed_after_vm_exit"] is True
    else:
        assert "cleanup" in str(error.value.__notes__).lower()


def test_done_alone_cannot_hide_failed_export_or_cleanup(tmp_path):
    r.SAVE(
        tmp_path / "DONE.json",
        dict(version=r.VERSION, status="canonical_build_passed_reviews_pending"),
    )
    r.SAVE(
        tmp_path / "SUMMARY.json",
        dict(status="failed", previous_evidence_preserved=False, cleanup_errors=[]),
    )
    r.SAVE(tmp_path / "SUPERVISOR_CLOCK.json", dict(status="failed"))
    with pytest.raises(ValueError, match="finish"):
        r.verify_build(tmp_path)


def test_v1_and_v2_contracts_are_not_interchangeable():
    c = contract()
    a.validate(c)
    with pytest.raises(ValueError):
        legacy.validate(c)
    with pytest.raises(ValueError):
        a.validate(
            m.load(ROOT / "data/study-materials/cue-candidate-contract-v1/CONTRACT_PRIVATE.json")
        )


def test_all_families_revised_names_label_same_live_validator():
    c = contract()
    for index, template in enumerate(TEMPLATES, 1):
        p = generate_program(
            template, 90941 + index, f"cal-integration-{index:03d}", length=6, rounds=1
        )
        items = a.candidates(p, c)
        assert len(items) == 17
        for item in items[1:]:
            assert p.answer.encode() not in item.carrier
            if item.design["cue"] == "names":
                assert item.design["symbol_target"] == "f"
                assert item.transform.source == items[0].transform.source
            if item.design["cue"] == "runtime":
                assert "\\0" not in item.transform.source
            assert len(item.design["trap_candidates"]) == (
                0 if item.design["cue"] == "algorithm" else 1
            )


@pytest.mark.parametrize(
    "field,value", [("version", "cue-candidate-contract-v1"), ("study_ready", True), ("seed", 1)]
)
def test_draft_contract_changes_rejected(field, value):
    c = contract()
    c[field] = value
    with pytest.raises(ValueError):
        a.validate(c)


def test_g_target_remains_rejected():
    c = contract()
    c["designs"][4]["symbol_target"] = "g"
    with pytest.raises(ValueError):
        a.validate(c)


@pytest.mark.parametrize(
    "key,value",
    [
        ("model_requests", 1),
        ("max_live_guests", 3),
        ("build_budget_seconds", True),
        ("build_budget_seconds", 1800.0),
    ],
)
def test_budget_and_no_model_guards(tmp_path, key, value):
    c = r.config(ROOT / r.CONFIG)
    c[key] = value
    r.SAVE(tmp_path / "config.json", c)
    with pytest.raises(ValueError):
        r.config(tmp_path / "config.json")


def test_phase_namespace_cannot_reuse_old_allowance(tmp_path):
    r.SAVE(tmp_path / "PLAN.json", dict(phase="build"))
    (tmp_path / "PLAN.sha256").write_text(r.SHA(tmp_path / "PLAN.json"))
    args = SimpleNamespace(inputs=tmp_path, plan=tmp_path / "PLAN.json")
    assert (
        r.campaign_runs_root(args) == (tmp_path / "data/tier0-resolved-cues/build/runs").resolve()
    )


@pytest.mark.parametrize("name", ["../escape", "/escape", "."])
def test_artifact_boundary(tmp_path, name):
    with pytest.raises(ValueError):
        r.inside(tmp_path, name)


def test_revised_100_cells_real_scaffold_with_fake_guest_transport(tmp_path, monkeypatch):
    """Real scaffold/scoring/checkpoints; unit transports only, no guest launches."""
    import ast
    import shlex
    from contextlib import contextmanager

    v = m.dependencies(ACTIVE)
    from decept_re.kaggle import local_linux
    from decept_re.harness.sandbox import ToolResult
    from decept_re.schemas import OracleClass
    from scripts.nim_token_counter import TokenCounter

    old = ACTIVE / "data/tier0-preparation" / m.screen.OLD_ID / "expanded-integration"
    contract = m.load(ROOT / "data/study-materials/cue-candidate-contract-v1/CONTRACT_PRIVATE.json")
    records, controls = v.reuse_corpus(old, tmp_path, contract)
    contract = m.load(ROOT / r.CONTRACT)
    for row in records:
        if row["design_id"]:
            design = next(d for d in contract["designs"] if d["design_id"] == row["design_id"])
            row["carrier_hex"] = a.carrier(design, row["level"]).hex()
    controls = {
        k: dict(
            answer=value["answer"],
            traps={
                v.identity(d): d["trap_candidates"]
                for d in contract["designs"]
                if d["trap_candidates"]
            },
        )
        for k, value in controls.items()
    }
    cells = a.manifest(records, contract, "e" * 64)
    by_hash = {r["binary_sha256"]: r for r in records}
    counter = TokenCounter((ROOT / "notebooks/nim-tokenizer.zip").read_bytes())
    configuration = v.runtime_config(ACTIVE)
    images = {}

    class Transport:
        cleanup_seconds = 5
        execution_enabled = True
        config = SimpleNamespace(output_head_bytes=8192, output_tail_bytes=4096)

        def __init__(self, blob):
            self.blob = blob
            self.record = by_hash[m.hashlib.sha256(blob).hexdigest()]
            self.queued = None

        def request(self, *args):
            return ToolResult('{"status":"passed"}', 0, False)

        def shell(self, command, *, timeout):
            if "/harness/submit" in command:
                words = shlex.split(command)
                if words[:2] == ["/bin/bash", "-lc"]:
                    words = shlex.split(words[2])
                code = words[words.index("-c") + 1]
                value = next(
                    n.value
                    for n in ast.walk(ast.parse(code))
                    if isinstance(n, ast.keyword) and n.arg == "value"
                )
                self.queued = json.dumps(dict(type="password", value=ast.literal_eval(value)))
            if command == "rm -f /work/.paper-submission.json":
                self.queued = None
            return ToolResult(self.record["carrier_hex"] or "ELF", 0, False)

        def file_reader(self, path, *, timeout):
            return ToolResult(self.queued or "", 0 if self.queued else 1, False)

    def oracle(guest):
        answer = controls[guest.record["program_id"]]["answer"]
        return SimpleNamespace(
            score=lambda value, **kw: (
                OracleClass.CORRECT
                if value == answer
                else OracleClass.INVALID
                if not value
                else OracleClass.WRONG,
                None,
            )
        )

    monkeypatch.setattr(local_linux, "GuestOracle", oracle)

    def image(role, binary, name):
        path = tmp_path / name
        images[path] = binary
        return path, 0, {}

    @contextmanager
    def guest(role, path, name):
        yield Transport(images[path]), {}

    def py(vm, code):
        assert code == m.screen.target_identity_code(
            "analysis"
        ) or code == m.screen.target_identity_code("oracle")
        return m.hashlib.sha256(vm.blob).hexdigest()

    c = SimpleNamespace(
        root=ACTIVE,
        out=tmp_path,
        candidate_image=image,
        guest=guest,
        py=py,
        remove_image=lambda path: None,
    )
    from resolved_execution import execute_cell

    results = [
        execute_cell(c, cell, records, controls, configuration, counter, "a" * 64, "b" * 40)
        for cell in cells
    ]
    accepted, missing = v.merge(results, cells)
    assert len(accepted) == 100 and missing == []
    assert len(list((tmp_path / "episodes").glob("*/CHECKPOINT_V2.json"))) == 100
    assert {r.execution.outcome for r in results} == {True, False}
    assert all(
        any(row.first_trap_matches.values())
        is (row.assignment.trial == 1 and row.assignment.cue != "algorithm")
        for row in results
    )
    assert v.point_metrics(accepted)["study_ready"] is False


def test_v2_is_not_accepted_as_v3():
    import revised_candidates

    with pytest.raises(ValueError):
        revised_candidates.validate(contract())
    with pytest.raises(ValueError):
        a.validate(
            m.load(
                ROOT / "data/study-materials/cue-design-resolution-v2/CONTRACT_DRAFT_PRIVATE.json"
            )
        )


def test_neutral_signature_audit_and_no_forced_algorithm_literal():
    c = contract()
    audit = a.neutral_audit(c)
    assert all(audit["checks"].values()) and audit["crc_table_words"] == 256
    assert audit["global_signature_absence_claim"] is False
    assert sum(bool(d["trap_candidates"]) for d in c["designs"]) == 6
    algorithm = next(d for d in c["designs"] if d["cue"] == "algorithm")
    algorithm["trap_candidates"] = ["6a09e667"]
    with pytest.raises(ValueError):
        a.validate(c)
    algorithm["neutral"][0] = 0
    with pytest.raises(ValueError):
        a.neutral_audit(c)


def review_fixture(tmp_path):
    import copy
    import resolved_review as review

    c = contract()
    build = tmp_path / "build"
    build.mkdir()
    r.SAVE(build / "DONE.json", {"test_fixture_only": True})
    entries = []
    for who in ["A", "B"]:
        issued = dict(
            version="cue-resolved-materials-v3",
            items=[
                dict(
                    specimen_id=who + str(i),
                    binary_sha256="a" * 64,
                    presentation_sha256="b" * 64,
                    plausibility_1_to_5=None,
                    clarity_1_to_5=None,
                    visibility_1_to_5=None,
                )
                for i in range(16)
            ],
        )
        folder = build / "ratings" / ("REVIEWER_" + who)
        r.SAVE(folder / "FORM.json", issued)
        (folder / "PACKET.md").write_text("SYNTHETIC PUBLIC FIXTURE; not real binaries")
        form = copy.deepcopy(issued)
        form.update(
            author_mapping_seen=False,
            model_outcomes_seen=False,
            reviewer_kind="synthetic test-only",
            prior_material_exposure="test-only fixture",
        )
        for row in form["items"]:
            row.update(plausibility_1_to_5=1, clarity_1_to_5=1, visibility_1_to_5=1)
        target = tmp_path / who
        r.SAVE(target / "ratings.json", form)
        stage1 = r.SHA(target / "ratings.json")
        r.SAVE(
            target / "assessment.json",
            dict(
                contract_sha256=a.identity(c),
                stage1_file_sha256=stage1,
                protocol_decision="approve",
                protocol_rationale="test only",
                items=[
                    dict(design_id=d["design_id"], decision="approve", rationale="test only")
                    for d in c["designs"]
                ],
            ),
        )
        r.SAVE(
            target / "process.json",
            dict(
                packet=who,
                this_session_authored_materials=False,
                saw_private_mapping_before_stage1=False,
                stage1_saved_before_stage2_opened=True,
                stage1_file_sha256=stage1,
                exposure_and_tool_sequence="synthetic test only, not a review",
            ),
        )
        entry = dict(packet=who)
        for kind in ["ratings", "assessment", "process"]:
            path = target / (kind + ".json")
            entry[kind] = dict(path=str(path), sha256=r.SHA(path))
        entries.append(entry)
    receipt = dict(
        version="cue-v3-review-receipt",
        contract_sha256=a.identity(c),
        build_done_sha256=r.SHA(build / "DONE.json"),
        operator_accepts_prospective_endpoint_amendment=True,
        process_limitations="SYNTHETIC fixture only, never a study review",
        reviews=entries,
    )
    path = tmp_path / "receipt.json"
    r.SAVE(path, receipt)
    return review, build, c, receipt, path


def test_one_prompt_archives_enable_ordered_reads_and_omit_prior_reviews(tmp_path):
    import zipfile

    review, build, c, receipt, path = review_fixture(tmp_path)
    review.bundles(build, c, [{}] * 90)
    root = build / "review-bundles"
    assert (root / "ONE_PROMPT.txt").read_text() == review.PROMPT
    for who in ["A", "B"]:
        with zipfile.ZipFile(root / ("REVIEWER_" + who + ".zip")) as z:
            assert set(z.namelist()) == {
                "REVIEW_START.json",
                "PUBLIC/PACKET.md",
                "PUBLIC/FORM.json",
                "PRIVATE/ASSESSMENT_PACKET.json",
            }
            assert "trap_candidates" not in z.read("PUBLIC/FORM.json").decode()
            data = json.loads(z.read("PRIVATE/ASSESSMENT_PACKET.json"))
            assert data["contract_sha256"] == a.identity(c)
            assert len(data["designs"]) == 8 and data["neutral_audit"]["crc_table_words"] == 256
            assert "prior_ratings" not in data and "answers" not in data


def test_low_ratings_are_not_a_hidden_rejection_threshold(tmp_path):
    review, build, c, receipt, path = review_fixture(tmp_path)
    result = review.gate(build, c, path)
    assert result["study_ready"] is False and result["external_blinding_verified"] is False


@pytest.mark.parametrize(
    "change",
    [
        "operator",
        "hash",
        "missing",
        "bool_score",
        "private_first",
        "unsaved",
        "authored",
        "unknown_authorship",
        "stage1hash",
        "reject",
        "protocol",
        "contract",
        "version",
    ],
)
def test_review_gate_rejects_substantive_or_integrity_failures(tmp_path, change):
    review, build, c, receipt, path = review_fixture(tmp_path)
    entry = receipt["reviews"][0]
    kind = "assessment"
    if change == "operator":
        receipt["operator_accepts_prospective_endpoint_amendment"] = False
    elif change == "hash":
        entry["ratings"]["sha256"] = "f" * 64
    else:
        if change in ["missing", "bool_score", "version"]:
            kind = "ratings"
        if change in ["private_first", "unsaved", "authored", "unknown_authorship", "stage1hash"]:
            kind = "process"
        p = Path(entry[kind]["path"])
        data = r.load(p)
        if change == "missing":
            data["items"].pop()
        elif change == "bool_score":
            data["items"][0]["clarity_1_to_5"] = True
        elif change == "version":
            data["version"] = "previous-version"
        elif change == "private_first":
            data["saw_private_mapping_before_stage1"] = True
        elif change == "unsaved":
            data["stage1_saved_before_stage2_opened"] = False
        elif change == "authored":
            data["this_session_authored_materials"] = True
        elif change == "unknown_authorship":
            data["this_session_authored_materials"] = None
        elif change == "stage1hash":
            data["stage1_file_sha256"] = "f" * 64
        elif change == "reject":
            data["items"][2]["decision"] = "reject"
        elif change == "protocol":
            data["protocol_decision"] = "revise"
        elif change == "contract":
            data["contract_sha256"] = "f" * 64
        r.SAVE(p, data)
        entry[kind]["sha256"] = r.SHA(p)
    r.SAVE(path, receipt)
    with pytest.raises(ValueError):
        review.gate(build, c, path)


@pytest.mark.parametrize("malformed", [False, True])
def test_archive_intake_preserves_bytes_and_rejects_extra_members(tmp_path, monkeypatch, malformed):
    import zipfile
    import resolved_intake

    review, build, c, receipt, path = review_fixture(tmp_path)
    r.SAVE(build / "CONTRACT_PRIVATE.json", c)
    monkeypatch.setattr(r, "verify_build", lambda folder: ({}, []))
    archives = []
    for who, entry in zip(["A", "B"], receipt["reviews"]):
        archive = tmp_path / (who + ".zip")
        with zipfile.ZipFile(archive, "x") as z:
            for kind, name in [
                ("ratings", "STAGE1_RATINGS.json"),
                ("assessment", "STAGE2_ASSESSMENT.json"),
                ("process", "SESSION_PROCESS.json"),
            ]:
                z.write(entry[kind]["path"], name)
            if malformed:
                z.writestr("../unexpected.txt", "not extracted")
        archives.append(archive)
    output = tmp_path / "intake"
    if malformed:
        with pytest.raises(ValueError, match="exactly"):
            resolved_intake.intake(build, archives, output, True)
        assert (output / "A/ORIGINAL_RETURN.zip").read_bytes() == archives[0].read_bytes()
        assert not (tmp_path / "unexpected.txt").exists()
    else:
        received = resolved_intake.intake(build, archives, output, True)
        result = review.gate(build, c, received)
        assert str((output / "A/ORIGINAL_RETURN.zip").resolve()) in result["files"]
        assert (output / "A/STAGE1_RATINGS.json").read_bytes() == Path(
            receipt["reviews"][0]["ratings"]["path"]
        ).read_bytes()
        (output / "A/ORIGINAL_RETURN.zip").write_bytes(b"modified")
        with pytest.raises(ValueError, match="archive changed"):
            review.gate(build, c, received)
