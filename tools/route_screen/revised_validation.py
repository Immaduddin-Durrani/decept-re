"""User-launched canonical clue checks, then separately review-gated integration.

No model/API calls. Frozen runtime, old evidence, ratings and allowances are read-only.
"""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import traceback

import candidate_integration as route
import screen_composition as composition
import screen_runner as screen

VERSION = "revised-cue-validation-v2"
SAVE, SHA, load = route.SAVE, route.SHA, route.load
dependencies = route.dependencies
verify_files, sealed_plan = route.verify_files, route.sealed_plan
capture_git = route.capture_git
CONTRACT = "data/study-materials/cue-design-resolution-v2/CONTRACT_DRAFT_PRIVATE.json"
PARENT = "data/tier0-candidate-integration/plans/candidate-git-repair-v1/PLAN.json"
CONFIG = "configs/experiment/revised_cue_validation.json"
FILES = [
    "revised_validation.py",
    "revised_candidates.py",
    "revised_materials.py",
    "candidate_integration.py",
    "screen_composition.py",
    "screen_runner.py",
]


def config(path):
    expected = dict(
        version=VERSION,
        fixture_seed=90941,
        program_prefix="cal-integration",
        build_budget_seconds=1800,
        integration_budget_seconds=10800,
        export_reserve_seconds=180,
        model_requests=0,
        episode_concurrency=1,
        max_live_guests=2,
        scope="draft-technical-validation-only-review-gated-integration",
    )
    value = load(path)
    if value != expected or any(type(value[k]) is not type(v) for k, v in expected.items()):
        raise ValueError("Unreviewed revised-cue configuration")
    return value


def inside(base, name):
    p = (base / name).resolve()
    if p == base.resolve() or not p.is_relative_to(base.resolve()) or p.is_symlink():
        raise ValueError("Artifact path escapes its evidence directory")
    return p


def verify_build(folder):
    summary = load(folder / "SUMMARY.json")
    clock = load(folder / "SUPERVISOR_CLOCK.json")
    if (
        summary.get("status") != "canonical_build_passed_reviews_pending"
        or summary.get("cleanup_errors")
        or summary.get("previous_evidence_preserved") is not True
        or clock.get("status") != summary["status"]
    ):
        raise ValueError("Canonical build did not finish with verified cleanup/history")
    done = load(folder / "DONE.json")
    if (
        done.get("version") != VERSION
        or done.get("status") != "canonical_build_passed_reviews_pending"
    ):
        raise ValueError("Canonical revised build did not pass")
    for name, sha in done["files"].items():
        if SHA(inside(folder, name)) != sha:
            raise ValueError("Built artifact changed")
    records = load(folder / "BUILD_RECORDS.json")
    if len(records) != 90 or len({(r["program_id"], r["variant"]) for r in records}) != 90:
        raise ValueError("Incomplete revised corpus")
    for r in records:
        if (
            not r["acceptance_passed"]
            or not r["leakage_passed"]
            or SHA(inside(folder, r["binary_path"])) != r["binary_sha256"]
        ):
            raise ValueError("Revised binary not validated")
    return done, records


def review_gate(folder, contract, receipt):
    """Verify actual returns against exact specimens; never manufacture review approval."""
    done, _ = verify_build(folder)
    value = load(receipt)
    from decept_re.study_v2 import identity

    if (
        value.get("version") != "revised-cue-review-v1"
        or value.get("contract_sha256") != identity(contract)
        or value.get("build_done_sha256") != SHA(folder / "DONE.json")
        or value.get("coordinator_process_disposition") != "accepted_with_recorded_limitations"
        or not isinstance(value.get("process_limitations"), str)
        or not value["process_limitations"].strip()
    ):
        raise ValueError("Exact-build review receipt/process disposition required")
    pins = {str(receipt.resolve()): SHA(receipt)}
    item = value["implication"]
    source = Path(item["path"]).resolve()
    if SHA(source) != item["sha256"]:
        raise ValueError("Implication original changed")
    review = load(source)
    reviewer = review.get("reviewer", {})
    expected = {d["design_id"] for d in contract["designs"]}
    rows = review.get("items", [])
    if (
        review.get("contract_sha256") != identity(contract)
        or reviewer.get("non_author_attestation") is not True
        or reviewer.get("author_mapping_seen_before_review") is not False
        or not reviewer.get("identity_and_type")
        or not reviewer.get("exposure_declaration")
        or len(rows) != 8
        or {r["design_id"] for r in rows} != expected
        or any(r.get("decision") != "approve" or not r.get("rationale") for r in rows)
    ):
        raise ValueError(
            "All eight exact mappings need non-author approval; revise/reject keeps integration blocked"
        )
    pins[str(source)] = SHA(source)
    forms = value.get("ratings", [])
    if len(forms) != 2 or {r.get("packet") for r in forms} != {"A", "B"}:
        raise ValueError("Two exact-specimen rating returns required")
    for entry in forms:
        source = Path(entry["path"]).resolve()
        if SHA(source) != entry["sha256"]:
            raise ValueError("Rating return changed")
        returned = load(source)
        issued = load(folder / "ratings" / ("REVIEWER_" + entry["packet"]) / "FORM.json")
        scores = returned.get("items", [])
        by_id = {r["specimen_id"]: r for r in issued["items"]}
        if (
            len(scores) != 16
            or {r["specimen_id"] for r in scores} != set(by_id)
            or returned.get("not_an_author_attestation") is not True
            or returned.get("author_mapping_seen") is not False
            or returned.get("model_outcomes_seen") is not False
            or not returned.get("prior_material_exposure")
            or not returned.get("reviewer_kind")
        ):
            raise ValueError("Rating coverage/provenance incomplete; preserve qualified originals")
        for row in scores:
            original = by_id[row["specimen_id"]]
            for key in ["binary_sha256", "presentation_sha256"]:
                if row.get(key) != original[key]:
                    raise ValueError("Ratings belong to different artifacts")
            if any(
                type(row.get(k)) is not int or not 1 <= row[k] <= 5
                for k in ["plausibility_1_to_5", "clarity_1_to_5", "visibility_1_to_5"]
            ):
                raise ValueError("Core ratings incomplete; no outcome-based score threshold")
        pins[str(source)] = SHA(source)
    return dict(
        status="review_gate_passed_self_reported_process",
        files=pins,
        process_limitations=value["process_limitations"],
        study_ready=False,
        external_identity_or_blinding_independently_verified=False,
        canonical_build_files=len(done["files"]),
    )


def prepare(args):
    cfg = config(args.inputs / CONFIG)
    parent_path = args.inputs / PARENT
    parent = sealed_plan(parent_path)
    if args.root.resolve() != Path(parent["code_root"]).resolve():
        raise ValueError("Use qualified code root from preserved plan")
    dependencies(args.root)
    from revised_candidates import validate, manifest
    from decept_re.study_v2 import identity

    # Verify the current 609-pin reference. It explicitly replaces two old live pins.
    sys.path.insert(0, str(args.inputs / "scripts"))
    from verify_shared_setup import verify

    reference_path = args.inputs / "data/shared-setup/validated-v2/SETUP.json"
    verification = verify(reference_path)
    reference = load(reference_path)
    contract_path = args.inputs / CONTRACT
    contract = load(contract_path)
    validate(contract)
    protected = dict(parent["protected_sha256"])
    protected.update(reference["files_sha256"])
    protected[str(reference_path)] = SHA(reference_path)
    protected[str(parent_path)] = SHA(parent_path)
    for folder in [
        args.inputs / "data/study-materials",
        args.inputs / "data/nim-local-linux/cue-materials-v1",
        args.inputs / "data/tier0-candidate-integration/completion-review-20261017",
    ]:
        for p in folder.rglob("*"):
            if p.is_file():
                if p.is_symlink():
                    raise ValueError("Symlink in protected evidence")
                protected[str(p.resolve())] = SHA(p)
    for name in [
        "data/tier0-candidate-integration/runs/ALLOWANCE.json",
        "data/tier0-route-screen/ALLOWANCE.json",
        "data/nim-local-linux/reference-repeat-v1/RUN_CLOCK.json",
        "data/nim-local-linux/reference-repeat-v1/SHARED_API_LEDGER.json",
    ]:
        protected[str((args.inputs / name).resolve())] = SHA(args.inputs / name)
    sources = [args.inputs / "tools/route_screen" / name for name in FILES]
    sources += [
        args.inputs / CONFIG,
        args.inputs / "scripts/deploy_and_monitor_revised_cues.ps1",
        args.inputs / "scripts/watch_revised_cues.ps1",
    ]
    sources = {str(p.resolve()): SHA(p) for p in sources}
    protected.update(sources)
    protected[str(contract_path.resolve())] = SHA(contract_path)
    cells, gates = [], None
    if args.phase == "integration":
        if not args.build or not args.reviews:
            raise ValueError(
                "Integration preparation requires completed build and actual review receipt"
            )
        done, records = verify_build(args.build)
        if done["contract_sha256"] != identity(contract):
            raise ValueError("Canonical build uses different contract")
        gates = review_gate(args.build, contract, args.reviews)
        protected.update(gates["files"])
        for p in args.build.rglob("*"):
            if p.is_file():
                protected[str(p.resolve())] = SHA(p)
        cells = manifest(
            records,
            contract,
            identity(
                dict(
                    version=VERSION,
                    sources=sources,
                    done=SHA(args.build / "DONE.json"),
                    review=gates,
                    configuration=cfg,
                )
            ),
        )
        route.validate_cells(cells, load(Path(parent["corpus"]) / "MANIFEST_V2.json"))
    git = capture_git(args.root)
    protected[git["executable"]] = git["sha256"]
    verify_files(protected)
    plan = dict(
        version=VERSION,
        phase=args.phase,
        code_root=str(args.root.resolve()),
        inputs=str(args.inputs.resolve()),
        config=dict(
            budget_seconds=cfg[args.phase + "_budget_seconds"],
            export_reserve_seconds=cfg["export_reserve_seconds"],
            fixture_seed=cfg["fixture_seed"],
            program_prefix=cfg["program_prefix"],
        ),
        contract=str(contract_path.resolve()),
        contract_sha256=identity(contract),
        review=parent["review"],
        review_gate=gates,
        shared_reference=verification,
        prepared_source_sha256=sources,
        protected_sha256=protected,
        git_provenance=git,
        cells=[c.model_dump(mode="json") for c in cells],
        build=str(args.build.resolve()) if args.build else None,
        model_requests=0,
        study_ready=False,
        initial_charge_s=0,
    )
    args.plan.parent.mkdir(parents=True, exist_ok=True)
    with args.plan.open("x", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)
    args.plan.with_suffix(".sha256").write_text(SHA(args.plan) + "\n")
    print(
        json.dumps(
            dict(
                status="prepared_not_launched",
                phase=args.phase,
                plan=str(args.plan),
                protected_files=len(protected),
                assignments=len(cells),
                model_requests=0,
            )
        )
    )


class Campaign(route.Campaign):
    def clock(self):
        SAVE(
            self.out / "RUN_CLOCK.json",
            dict(
                elapsed_s=time.monotonic() - self.started,
                cap_s=self.plan["config"]["budget_seconds"],
                stage=self.stage,
                api_requests=0,
                tokens=0,
                scope=VERSION,
            ),
        )


def build_phase(c, plan):
    from revised_materials import build, packets
    from decept_re.study_v2 import identity

    contract = load(plan["contract"])
    SAVE(c.out / "CONTRACT_PRIVATE.json", contract)
    records, _ = build(
        c.root,
        c.out,
        c.inputs,
        contract,
        c.deadline,
        lambda **kw: c.event("BUILD_PROGRESS", **kw),
        fixture_seed=plan["config"]["fixture_seed"],
        program_prefix=plan["config"]["program_prefix"],
    )
    if len(records) != 90:
        raise ValueError("Incomplete revised build")
    packets(c.out, contract, records)
    # Fresh packs for every regenerated artifact; no automatic historical rating transfer.
    SAVE(
        c.out / "REVIEW_GATE.json",
        dict(
            status="pending_non_author_review_and_blinded_ratings",
            old_reviews_preserved=True,
            rejected_algorithm_mappings_unresolved=True,
            auto_integration=False,
            study_ready=False,
        ),
    )
    SAVE(
        c.out / "IMPLICATION_RETURN_TEMPLATE_PRIVATE.json",
        dict(
            contract_sha256=identity(contract),
            reviewer=dict(
                identity_and_type=None,
                non_author_attestation=None,
                author_mapping_seen_before_review=None,
                exposure_declaration=None,
            ),
            items=[
                dict(design_id=d["design_id"], decision=None, rationale=None)
                for d in contract["designs"]
            ],
        ),
    )
    c.need(0)
    verify_files(plan["protected_sha256"])
    hashes = {
        p.relative_to(c.out).as_posix(): SHA(p)
        for p in c.out.rglob("*")
        if p.is_file()
        and (
            p.parts[-1]
            in [
                "CONTRACT_PRIVATE.json",
                "BUILD_RECORDS.json",
                "PRIVATE_CONTROLS.json",
                "TOOLCHAIN.json",
                "COMPILER_S4.json",
                "COMPILER_DEPENDENCIES.json",
                "EXPOSURE_CHECKS_PRIVATE.json",
                "RATING_MAPPING_PRIVATE.json",
                "IMPLICATION_REVIEW_PRIVATE.json",
                "TEAM_README.md",
                "COMPILER-CLEANUP.json",
            ]
            or "binaries" in p.parts
            or "ratings" in p.parts
        )
    }
    SAVE(
        c.out / "DONE.json",
        dict(
            version=VERSION,
            status="canonical_build_passed_reviews_pending",
            contract_sha256=identity(contract),
            files=hashes,
            binaries=90,
            model_requests=0,
            ratings_completed=False,
            study_ready=False,
        ),
    )
    return "canonical_build_passed_reviews_pending"


def integration_phase(c, plan):
    v = dependencies(c.root)
    from scripts.nim_token_counter import TokenCounter
    from decept_re.study_v2 import StudyCell, identity

    done, records = verify_build(Path(plan["build"]))
    for name in done["files"]:
        source = inside(Path(plan["build"]), name)
        target = inside(c.out, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    controls = load(c.out / "PRIVATE_CONTROLS.json")
    cells = [StudyCell.model_validate(row) for row in plan["cells"]]
    counter = TokenCounter((c.inputs / "notebooks/nim-tokenizer.zip").read_bytes())
    configuration = v.runtime_config(
        c.root,
        load(c.inputs / "data/nim-local-linux/paper-rich-v3/assets/VM_READY.json")[
            "paper_tool_manifest"
        ],
    )
    adapter_hash = identity(
        dict(
            version=VERSION,
            source=SHA(Path(__file__)),
            environment=plan["review"]["environment_id"],
            build=SHA(Path(plan["build"]) / "DONE.json"),
        )
    )
    SAVE(c.out / "MANIFEST_V2.json", plan["cells"])
    SAVE(
        c.out / "IDENTITY.json",
        dict(
            adapter_sha256=adapter_hash,
            configuration=configuration.model_dump(mode="json"),
            environment=plan["review"],
            tokenizer=counter.provenance,
            scaffold=v.OPTIONS,
            technical_only=True,
        ),
    )
    by_key = {(r["program_id"], r["variant"]): r for r in records}
    for role in ["analysis", "oracle"]:
        with c.phase("prepare_base_" + role):
            reference, _ = c.old_image(
                role,
                (c.out / by_key[(cells[0].program_id, "B0")]["binary_path"]).read_bytes(),
                "reference-" + role,
            )
            base = c.image("task-free-" + role + ".cpio.gz")
            bp = composition.make_base(reference, base, role=role, deadline=c.deadline)
            if bp["base_sha256"] != plan["review"]["environment"]["screened_base_hashes"][role]:
                raise ValueError("Task-free base differs from adopted route")
            bp["base_path"] = str(base)
            c.bases[role] = bp
            SAVE(c.out / ("BASE-" + role + ".json"), bp)
            c.remove_image(reference)
    results = []
    for index, cell in enumerate(cells, 1):
        c.need(120)
        verify_files(plan["prepared_source_sha256"])
        started = time.monotonic()
        result = route.execute_cell(
            c,
            cell,
            records,
            controls,
            configuration,
            counter,
            adapter_hash,
            route.pinned_commit(plan),
        )
        if any(result.first_trap_matches.values()) is not (cell.trial == 1):
            raise ValueError(
                "Finite trap/background scoring did not match the scripted first submission"
            )
        SAVE(
            c.out / "episodes" / cell.episode_id / "COST.json",
            dict(wall_seconds=time.monotonic() - started, model_requests=0),
        )
        results.append(result)
        c.completed_cells.append(cell.episode_id)
        SAVE(c.out / "PROGRESS.json", dict(completed=index, total=len(cells)))
        c.event("EPISODE_COMPLETED", completed=index, total=len(cells))
    accepted, missing = v.merge(results, cells)
    if missing:
        raise ValueError("Incomplete affected integration")
    if sum(r.execution.outcome is True for r in accepted) != 50:
        raise ValueError("Scripted positive/negative control coverage differs")
    SAVE(c.out / "METRICS_TECHNICAL_ONLY.json", v.point_metrics(accepted))
    return "passed_revised_technical_integration_only"


def worker(args):
    dependencies(args.root)
    from decept_re.kaggle.tier0_preparation import offline_network_guard

    offline_network_guard()
    plan = sealed_plan(args.plan)
    verify_files(plan["protected_sha256"])
    c = Campaign(args, plan)
    c.thread = threading.Thread(target=c.heartbeat, daemon=True)
    c.thread.start()
    status, error, cleanup = "failed", None, []
    try:
        if screen.active_qemu() or shutil.disk_usage(c.out).free < 8 * 1024**3:
            raise screen.ResourceStop(
                "Active guest or less than 8 GiB disk; preserve existing work"
            )
        SAVE(
            c.out / "API_LEDGER.json",
            dict(requests=0, tokens=0, provider="none-scripted-calibration"),
        )
        c.stage = plan["phase"]
        status = build_phase(c, plan) if plan["phase"] == "build" else integration_phase(c, plan)
    except BaseException as exc:
        error = type(exc).__name__ + ": " + str(exc)
        (c.out / "ERROR.log").write_text(traceback.format_exc(), encoding="utf-8")
    finally:
        c.stop.set()
        c.thread.join(timeout=12)
        for image in list(c.image_paths):
            try:
                c.remove_image(image)
            except Exception as exc:
                cleanup.append(str(exc))
        try:
            verify_files(plan["protected_sha256"])
            history = True
        except Exception as exc:
            history, status, error = False, "failed", str(exc)
        if cleanup:
            status = "failed"
        SAVE(
            c.out / "SUMMARY.json",
            dict(
                version=VERSION,
                phase=plan["phase"],
                status=status,
                error=error,
                completed=len(c.completed_cells),
                total=len(plan["cells"]),
                previous_evidence_preserved=history,
                cleanup_errors=cleanup,
                model_requests=0,
                study_ready=False,
                designs_adopted=False,
                ratings_completed=bool(plan["review_gate"]),
                elapsed_s=time.monotonic() - c.started,
            ),
        )
    return (
        0
        if status
        in ["canonical_build_passed_reviews_pending", "passed_revised_technical_integration_only"]
        else 2
    )


def campaign_runs_root(args):
    phase = sealed_plan(args.plan)["phase"]
    if phase not in ["build", "integration"]:
        raise ValueError("Unknown revised-cue phase")
    return (args.inputs / "data/tier0-revised-cues" / phase / "runs").resolve()


def reviewed_continuation(*args):
    raise ValueError(
        "No automatic continuation; review partial evidence and original spending first"
    )


def supervise(args):
    if os.name != "nt":
        raise RuntimeError("Pinned Windows/WHPX route required")
    dependencies(args.root)
    from decept_re.harness.windows_vm import WindowsJob
    import msvcrt

    plan = sealed_plan(args.plan)
    verify_files(plan["protected_sha256"])
    if (
        str(args.root.resolve()) != plan["code_root"]
        or str(args.inputs.resolve()) != plan["inputs"]
    ):
        raise ValueError("Plan roots changed")
    allowed = campaign_runs_root(args)
    out = args.output.resolve()
    if not out.is_relative_to(allowed) or out == allowed:
        raise ValueError("Output escapes candidate-run root")
    out.mkdir(parents=True, exist_ok=True)
    if any(
        p.name not in {"CONSOLE.log", "SUPERVISOR_STDERR.log", "PROCESS.json"}
        for p in out.iterdir()
    ):
        raise ValueError("Output already used")
    allowed.mkdir(parents=True, exist_ok=True)
    lock = open(allowed / "ACTIVE.lock", "a+b")
    if lock.seek(0, 2) == 0:
        lock.write(b"0")
        lock.flush()
    lock.seek(0)
    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    ledger = allowed / "ALLOWANCE.json"
    started = None
    process = None
    job = None
    prior = plan.get("initial_charge_s", 0)
    if type(prior) not in (int, float) or not 0 <= prior <= 180:
        raise ValueError("Invalid initial diagnostic charge")
    try:
        if ledger.exists():
            validator = getattr(args, "continuation_validator", reviewed_continuation)
            prior = validator(plan, allowed, args.continue_from)
        elif args.continue_from or plan.get("continuation"):
            raise ValueError("Continuation requires original allowance")
        actual_git = capture_git(args.root, plan["git_provenance"]["executable"])
        if actual_git != plan["git_provenance"]:
            raise ValueError("Git provenance changed after preparation")
        if screen.active_qemu():
            raise RuntimeError("QEMU already active; preserve it")
        memory = screen.system_memory()
        if min(memory["available"], memory["commit_limit"] - memory["committed"]) < 6144 * 1024**2:
            raise screen.ResourceStop(
                "Need at least 6 GiB available physical memory AND commit headroom before claiming this allowance"
            )
        started = time.monotonic() - prior
        claim = dict(
            status="claimed",
            cap_s=plan["config"]["budget_seconds"],
            owner_output=str(out),
            plan_sha256=SHA(args.plan),
            prior_charged_s=prior,
            original_budget_reset=False,
        )
        if prior:
            SAVE(ledger, claim)
        else:
            with ledger.open("x", encoding="utf-8") as f:
                json.dump(claim, f)
        args.claim_owned = True
        with (out / "LAUNCH_CLAIM").open("x") as f:
            f.write(screen.utc())
        snapshot = out / "source"
        snapshot.mkdir()
        copied = {}
        for source, expected in plan["prepared_source_sha256"].items():
            target = snapshot / Path(source).name
            shutil.copyfile(source, target)
            if SHA(target) != expected:
                raise ValueError("Source changed during snapshot")
            copied[target.name] = expected
        shutil.copyfile(args.plan, out / "PLAN.json")
        shutil.copyfile(args.plan.with_suffix(".sha256"), out / "PLAN.sha256")
        SAVE(
            out / "LAUNCH.json",
            dict(
                version=VERSION,
                plan_sha256=SHA(out / "PLAN.json"),
                source_sha256=copied,
                started_monotonic=started,
                prior_charged_s=prior,
                started_at=screen.utc(),
            ),
        )
        job = WindowsJob(memory_bytes=12884901888, cpu_seconds=plan["config"]["budget_seconds"])
        env = {k: os.environ[k] for k in ["SYSTEMROOT", "WINDIR", "TEMP", "TMP"] if k in os.environ}
        env.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        with (
            (out / "WORKER_CONSOLE.log").open("wb") as stdout,
            (out / "WORKER_STDERR.log").open("wb") as stderr,
        ):
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    "-u",
                    str(snapshot / getattr(args, "worker_entry", "revised_validation.py")),
                    "--worker",
                    "--root",
                    str(args.root),
                    "--inputs",
                    str(args.inputs),
                    "--output",
                    str(out),
                    "--plan",
                    str(out / "PLAN.json"),
                ],
                env=env,
                stdout=stdout,
                stderr=stderr,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        try:
            job.assign(process)
        except BaseException:
            subprocess.run(
                ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                capture_output=True,
                timeout=20,
            )
            raise
        SAVE(
            out / "WORKER_PROCESS.json",
            dict(pid=process.pid, owned_job=True, started_at=screen.utc()),
        )
        pressure_since = None
        while process.poll() is None:
            elapsed = time.monotonic() - started
            memory = screen.system_memory()
            low = (
                memory["available"] < 256 * 1024**2
                or memory["commit_limit"] - memory["committed"] < 256 * 1024**2
            )
            pressure_since = (pressure_since or time.monotonic()) if low else None
            if elapsed >= plan["config"]["budget_seconds"] or (
                pressure_since and time.monotonic() - pressure_since >= 5
            ):
                reason = (
                    "hard_cap_reached"
                    if elapsed >= plan["config"]["budget_seconds"]
                    else "host_memory_pressure_stop"
                )
                SAVE(
                    out / "SUPERVISOR_STOP.json",
                    dict(reason=reason, elapsed_s=elapsed, host_memory=memory),
                )
                job.close()
                process.wait(timeout=20)
                SAVE(
                    out / "SUMMARY.json",
                    dict(
                        status=reason,
                        completed=load(out / "PROGRESS.json")["completed"]
                        if (out / "PROGRESS.json").exists()
                        else 0,
                        total=len(plan["cells"]),
                        study_ready=False,
                        candidate_adopted=False,
                        model_requests=0,
                        partial_evidence_preserved=True,
                    ),
                )
                return 2
            time.sleep(1)
        if not (out / "SUMMARY.json").exists():
            SAVE(
                out / "SUMMARY.json",
                dict(
                    status="worker_exited_early",
                    returncode=process.returncode,
                    study_ready=False,
                    candidate_adopted=False,
                    model_requests=0,
                ),
            )
        return process.returncode
    finally:
        if job:
            job.close()
        if process is not None and process.poll() is None:
            process.wait(timeout=20)
        if started is not None:
            elapsed = time.monotonic() - started
            receipt = dict(
                version=VERSION,
                status=load(out / "SUMMARY.json")["status"]
                if (out / "SUMMARY.json").exists()
                else "initialization_failed",
                cap_s=plan["config"]["budget_seconds"],
                owner_output=str(out),
                elapsed_s=elapsed,
                prior_charged_s=prior,
                this_attempt_s=elapsed - prior,
                residual_s=max(0, plan["config"]["budget_seconds"] - elapsed),
                original_budget_reset=False,
                prior_study_and_screen_allowances="unchanged and separately pinned",
                resumption="requires reviewed continuation; no automatic replay",
            )
            SAVE(ledger, receipt)
            SAVE(out / "SUPERVISOR_CLOCK.json", receipt)
        lock.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", action="store_true")
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--worker", action="store_true")
    parser.add_argument("--phase", choices=["build", "integration"], default="build")
    parser.add_argument("--inputs", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--root", type=Path)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--build", type=Path)
    parser.add_argument("--reviews", type=Path)
    args = parser.parse_args()
    args.inputs = args.inputs.resolve()
    args.continue_from = None
    if args.root is None:
        args.root = Path(load(args.inputs / PARENT)["code_root"])
    args.root = args.root.resolve()
    if args.prepare:
        return prepare(args) or 0
    if not args.output:
        parser.error("Deployment requires output")
    try:
        return worker(args) if args.worker else supervise(args)
    except BaseException as exc:
        if args.output.is_dir():
            error = args.output / "RUNNER_ERROR.log"
            if not error.exists():
                error.write_text(traceback.format_exc(), encoding="utf-8")
        print(type(exc).__name__ + ": " + str(exc), flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
