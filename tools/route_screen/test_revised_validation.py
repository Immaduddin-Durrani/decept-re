"""Revised technical pipeline regression checks; no VM or API runs."""

import json
import importlib
from pathlib import Path
from types import SimpleNamespace
import sys
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import revised_validation as r
import candidate_integration as m

ROOT = Path(__file__).resolve().parents[2]
ACTIVE = Path(m.load(ROOT / r.PARENT)["code_root"])
m.dependencies(ACTIVE)
a = importlib.import_module("revised_candidates")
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
    import revised_materials as materials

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
            assert len(item.design["trap_candidates"]) == 1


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
    assert r.campaign_runs_root(args) == (tmp_path / "data/tier0-revised-cues/build/runs").resolve()


@pytest.mark.parametrize("name", ["../escape", "/escape", "."])
def test_artifact_boundary(tmp_path, name):
    with pytest.raises(ValueError):
        r.inside(tmp_path, name)


def review_fixture(tmp_path):
    from decept_re.study_v2 import identity

    c = contract()
    build = tmp_path / "build"
    build.mkdir()
    r.SAVE(
        build / "DONE.json",
        dict(version=r.VERSION, status="canonical_build_passed_reviews_pending", files={}),
    )
    implication = dict(
        contract_sha256=identity(c),
        reviewer=dict(
            non_author_attestation=True,
            author_mapping_seen_before_review=False,
            identity_and_type="Test-only fake reviewer",
            exposure_declaration="Synthetic fixture",
        ),
        items=[
            dict(design_id=d["design_id"], decision="approve", rationale="Synthetic gate test")
            for d in c["designs"]
        ],
    )
    r.SAVE(tmp_path / "implication.json", implication)
    forms = []
    for packet in ["A", "B"]:
        form = dict(
            not_an_author_attestation=True,
            author_mapping_seen=False,
            model_outcomes_seen=False,
            prior_material_exposure="Synthetic fixture",
            reviewer_kind="test-only fake",
            items=[
                dict(
                    specimen_id=str(i),
                    binary_sha256="a" * 64,
                    presentation_sha256="b" * 64,
                    plausibility_1_to_5=3,
                    clarity_1_to_5=3,
                    visibility_1_to_5=3,
                )
                for i in range(16)
            ],
        )
        r.SAVE(build / "ratings" / ("REVIEWER_" + packet) / "FORM.json", form)
        path = tmp_path / ("return" + packet + ".json")
        r.SAVE(path, form)
        forms.append(dict(packet=packet, path=str(path), sha256=r.SHA(path)))
    receipt = dict(
        version="revised-cue-review-v1",
        contract_sha256=identity(c),
        build_done_sha256=r.SHA(build / "DONE.json"),
        coordinator_process_disposition="accepted_with_recorded_limitations",
        process_limitations="Synthetic test only. Never real approvals.",
        implication=dict(
            path=str(tmp_path / "implication.json"), sha256=r.SHA(tmp_path / "implication.json")
        ),
        ratings=forms,
    )
    r.SAVE(tmp_path / "receipt.json", receipt)
    return build, c, receipt


def test_review_gate_requires_exact_build_and_actual_complete_returns(tmp_path, monkeypatch):
    build, c, receipt = review_fixture(tmp_path)
    monkeypatch.setattr(r, "verify_build", lambda p: (dict(files={}), []))
    assert r.review_gate(build, c, tmp_path / "receipt.json")["study_ready"] is False
    receipt["build_done_sha256"] = "f" * 64
    r.SAVE(tmp_path / "receipt.json", receipt)
    with pytest.raises(ValueError):
        r.review_gate(build, c, tmp_path / "receipt.json")


@pytest.mark.parametrize(
    "mutation", ["reject", "revise", "missing", "exposed", "different_contract"]
)
def test_rejected_or_unsupported_implications_block_integration(tmp_path, monkeypatch, mutation):
    build, c, receipt = review_fixture(tmp_path)
    monkeypatch.setattr(r, "verify_build", lambda p: (dict(files={}), []))
    p = tmp_path / "implication.json"
    review = r.load(p)
    if mutation in ["reject", "revise"]:
        review["items"][2]["decision"] = mutation
    elif mutation == "missing":
        review["items"].pop()
    elif mutation == "exposed":
        review["reviewer"]["non_author_attestation"] = False
    else:
        review["contract_sha256"] = "d" * 64
    r.SAVE(p, review)
    receipt["implication"]["sha256"] = r.SHA(p)
    r.SAVE(tmp_path / "receipt.json", receipt)
    with pytest.raises(ValueError):
        r.review_gate(build, c, tmp_path / "receipt.json")


@pytest.mark.parametrize("mutation", ["hash", "missing", "bool_score", "exposed"])
def test_wrong_or_incomplete_ratings_block_integration(tmp_path, monkeypatch, mutation):
    build, c, receipt = review_fixture(tmp_path)
    monkeypatch.setattr(r, "verify_build", lambda p: (dict(files={}), []))
    p = Path(receipt["ratings"][0]["path"])
    form = r.load(p)
    if mutation == "hash":
        form["items"][0]["binary_sha256"] = "f" * 64
    elif mutation == "missing":
        form["items"].pop()
    elif mutation == "bool_score":
        form["items"][0]["clarity_1_to_5"] = True
    else:
        form["author_mapping_seen"] = True
    r.SAVE(p, form)
    receipt["ratings"][0]["sha256"] = r.SHA(p)
    r.SAVE(tmp_path / "receipt.json", receipt)
    with pytest.raises(ValueError):
        r.review_gate(build, c, tmp_path / "receipt.json")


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
            traps={v.identity(d): d["trap_candidates"] for d in contract["designs"]},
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
    results = [
        m.execute_cell(c, cell, records, controls, configuration, counter, "a" * 64, "b" * 40)
        for cell in cells
    ]
    accepted, missing = v.merge(results, cells)
    assert len(accepted) == 100 and missing == []
    assert len(list((tmp_path / "episodes").glob("*/CHECKPOINT_V2.json"))) == 100
    assert {r.execution.outcome for r in results} == {True, False}
    assert all(
        any(row.first_trap_matches.values()) is (row.assignment.trial == 1) for row in results
    )
    assert v.point_metrics(accepted)["study_ready"] is False
