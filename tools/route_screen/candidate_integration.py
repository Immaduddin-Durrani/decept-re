"""Candidate route qualification: frozen v1 calibration only, never Tier 1 launch."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
import re
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import threading
import time
import traceback

import screen_composition as composition
import screen_runner as screen

VERSION = "candidate-route-integration-v1"
SAVE = screen.save
SHA = composition.file_sha


def load(path):
    return json.loads(Path(path).read_bytes())


def dependencies(root):
    sys.path[:0] = [str(root / "src"), str(root)]
    from decept_re.kaggle import study_v2_validation as v

    return v


def config(path):
    value = load(path)
    expected = {
        "version",
        "budget_seconds",
        "export_reserve_seconds",
        "episode_concurrency",
        "max_live_guests",
        "model_requests",
        "scope",
    }
    if (
        any(type(value.get(k)) is not int for k in expected - {"version", "scope"})
        or set(value) != expected
        or value
        != dict(
            version=VERSION,
            budget_seconds=10800,
            export_reserve_seconds=180,
            episode_concurrency=1,
            max_live_guests=2,
            model_requests=0,
            scope="frozen-v1-route-qualification-only",
        )
    ):
        raise ValueError("Unknown or unreviewed campaign configuration")
    return value


def sealed_plan(path):
    path = Path(path)
    if SHA(path) != path.with_suffix(".sha256").read_text().strip():
        raise ValueError("Prepared plan changed")
    return load(path)


def verify_files(files):
    for name, expected in files.items():
        p = Path(name)
        if p.is_symlink() or SHA(p) != expected:
            raise ValueError("Pinned evidence/source changed: " + str(p))


def screen_review(root, inputs, source):
    """Read-only appraisal, not final adoption or statistical efficacy evidence."""
    report = load(source / "SUMMARY.json")
    perf = load(source / "PERFORMANCE.json")
    required = [
        "profile_original",
        "host_composition",
        "fresh_isolation",
        "matched_performance",
        "functional_parity",
        "failure_handling",
    ]
    if (
        report.get("status") != "screen_passed_candidate_not_adopted"
        or report.get("completed_stages") != required
        or report.get("cleanup_errors")
        or not report.get("previous_evidence_preserved")
        or report.get("model_requests") != 0
    ):
        raise ValueError("Candidate screen did not pass all required gates")
    decision = screen.performance_decision(perf["rows"], perf["one_time_preparation_s"])
    if (
        not decision["useful"]
        or not perf["memory_gate"]
        or any(x["paging"].get("unavailable") for x in perf["rows"])
    ):
        raise ValueError("Candidate failed prospective performance/resource criteria")
    for value in load(source / "FUNCTIONAL.json").values():
        if value.get("passed") is not True:
            raise ValueError("Functional evidence incomplete")
    clean = list(source.glob("*-CLEANUP.json"))
    if not clean or any(not load(p).get("passed") for p in clean):
        raise ValueError("Owned VM cleanup not verified")
    from decept_re.kaggle.tier0_preparation import source_files

    active = load(source / "ACTIVE_SOURCE_CONFIG_SHA256.json")
    if source_files(root) != active:
        raise ValueError("Active source/config differs from screened setup")
    verify_files(load(source / "PROTECTED_SHA256.json"))
    for name in ["screen_composition.py"]:
        if SHA(Path(__file__).parent / name) != SHA(source / "source" / name):
            raise ValueError("Composer differs from screened source")
    files = {str(p): SHA(p) for p in source.rglob("*") if p.is_file()}
    files.update({str(root / name): digest for name, digest in active.items()})
    files.update(load(source / "PROTECTED_SHA256.json"))
    env = dict(
        platform="Windows/WHPX",
        packing="task-free-base+role-allowlisted-newc-payload",
        guest_settings={
            role: dependencies(root).settings(inputs, rich=role == "analysis")
            for role in ["analysis", "oracle"]
        },
        original_asset_hashes={
            role: load(
                Path(
                    dependencies(root).settings(inputs, rich=role == "analysis")["original_assets"]
                )
                / "VM_READY.json"
            )["files"]
            for role in ["analysis", "oracle"]
        },
        qemu_sha256=SHA(Path(dependencies(root).settings(inputs)["qemu"])),
        composer_sha256=SHA(Path(__file__).parent / "screen_composition.py"),
        runtime_sources=active,
        screened_base_hashes={
            role: load(source / f"BASE-{role}.json")["base_sha256"]
            for role in ["analysis", "oracle"]
        },
    )
    env_id = hashlib.sha256(json.dumps(env, sort_keys=True).encode()).hexdigest()
    return dict(
        status="screening_evidence_accepted_for_full_route_validation",
        environment_id=env_id,
        environment=env,
        performance=decision,
        cleanup_reports=len(clean),
        reliability="Small calibration screen passed; not a failure-rate estimate. Four earlier failed attempts and their costs remain retained.",
        final_adoption=False,
        study_ready=False,
        model_serving_pending=True,
        full_100_case_validation_pending=True,
        design_review="v2 not approved; this run deliberately retains v1 corpus for technical route qualification",
        measurement_limit="Screen used sequential roles; full harness overlaps analysis and oracle. Full-workload savings and memory remain to be measured.",
    ), files


def capture_git(root, executable=None):
    executable = Path(executable or shutil.which("git") or "")
    if not executable.is_absolute() or not executable.is_file():
        raise FileNotFoundError("Git must resolve to an absolute executable during preparation")
    value = subprocess.check_output(
        [str(executable), "rev-parse", "HEAD"], cwd=root, text=True, timeout=15
    ).strip()
    if not re.fullmatch("[0-9a-f]{40}", value):
        raise ValueError("Invalid pinned Git commit")
    return dict(executable=str(executable.resolve()), sha256=SHA(executable), commit=value)


def pinned_commit(plan):
    value = plan["git_provenance"]["commit"]
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{40}", value):
        raise ValueError("Invalid pinned Git commit")
    return value


def reviewed_continuation(plan, allowed, previous):
    review = plan.get("continuation")
    if not review or previous is None:
        raise ValueError("Explicit reviewed continuation required")
    previous = Path(previous).resolve()
    if (
        previous == allowed.resolve()
        or not previous.is_relative_to(allowed.resolve())
        or str(previous) != review["previous"]
    ):
        raise ValueError("Wrong continuation predecessor")
    ledger = allowed / "ALLOWANCE.json"
    if SHA(ledger) != review["previous_allowance_sha256"]:
        raise ValueError("Allowance changed after review")
    old = load(ledger)
    if (
        old != load(previous / "SUPERVISOR_CLOCK.json")
        or old["status"] != "failed"
        or Path(old["owner_output"]).resolve() != previous
        or old["cap_s"] != 10800
    ):
        raise ValueError("Prior ownership/spending mismatch")
    summary = load(previous / "SUMMARY.json")
    if (
        summary.get("completed") != 0
        or summary.get("status") != "failed"
        or summary.get("error")
        != "FileNotFoundError: [WinError 2] The system cannot find the file specified"
    ):
        raise ValueError("This review only covers the pre-episode Git failure")
    if "git_sha = subprocess.check_output" not in (previous / "ERROR.log").read_text():
        raise ValueError("Different failure cause")
    events = [json.loads(line) for line in (previous / "PROGRESS.jsonl").read_text().splitlines()]
    if any(row["event"] == "VM_START" for row in events) or list(
        (previous / "episodes").rglob("*")
    ):
        raise ValueError("Unexpected episode execution; automatic replay forbidden")
    actual = {str(p.resolve()): SHA(p) for p in previous.rglob("*") if p.is_file()}
    if actual != review["frozen_previous_files"]:
        raise ValueError("Previous evidence inventory changed")
    charge = review["diagnostic_reserved_s"]
    if type(charge) not in (int, float) or not 0 <= charge <= 60:
        raise ValueError("Invalid diagnostic charge")
    prior = old["elapsed_s"] + charge
    if prior != review["prior_charged_s"] or not 0 <= prior < 10800 - 780:
        raise ValueError("Invalid residual budget")
    return prior


def campaign_runs_root(args):
    namespace = getattr(args, "campaign_namespace", "tier0-candidate-integration")
    if namespace not in (
        "tier0-candidate-integration",
        "tier0-candidate-serving",
        "tier0-step5-serving",
    ):
        raise ValueError("Unknown campaign namespace")
    return (args.inputs / "data" / namespace / "runs").resolve()


def prepare_repair(args):
    previous = args.repair_from.resolve()
    allowed = campaign_runs_root(args)
    if previous == allowed or not previous.is_relative_to(allowed):
        raise ValueError("Invalid predecessor")
    if args.plan.exists():
        raise FileExistsError("Never overwrite an issued plan")
    old = sealed_plan(previous / "PLAN.json")
    permitted = {
        str((args.inputs / "tools/route_screen/candidate_integration.py").resolve()),
        str((args.inputs / "scripts/deploy_and_monitor_tier0_candidate_integration.ps1").resolve()),
    }
    verify_files({p: h for p, h in old["protected_sha256"].items() if p not in permitted})
    git = capture_git(args.root)
    changed = {p: SHA(Path(p)) for p in old["prepared_source_sha256"]}
    plan = dict(old)
    plan["prepared_source_sha256"] = changed
    plan["protected_sha256"] = dict(old["protected_sha256"])
    plan["protected_sha256"].update(changed)
    plan["protected_sha256"][git["executable"]] = git["sha256"]
    plan["git_provenance"] = git
    files = {str(p.resolve()): SHA(p) for p in previous.rglob("*") if p.is_file()}
    plan["protected_sha256"].update(files)
    plan["protected_sha256"][str(args.plan.with_name("ORIGINAL_PLAN.json"))] = SHA(
        previous / "PLAN.json"
    )
    ledger = allowed / "ALLOWANCE.json"
    clock = load(ledger)
    plan["continuation"] = dict(
        previous=str(previous),
        previous_allowance_sha256=SHA(ledger),
        frozen_previous_files=files,
        diagnostic_reserved_s=60,
        prior_charged_s=clock["elapsed_s"] + 60,
        reason="reviewed_pre_episode_git_dependency_fix",
        resumption="all100 remain unattempted; only deleted input images rebuilt; no result replay",
    )
    v = dependencies(args.root)
    plan["parent_configuration_id"] = old["configuration_id"]
    plan["configuration_id"] = v.identity(
        dict(
            parent=old["configuration_id"], repair="pin-git-before-worker", sources=changed, git=git
        )
    )
    cells = v.manifest(
        load(Path(plan["corpus"]) / "BUILD_RECORDS.json"),
        load(plan["contract"]),
        plan["configuration_id"],
    )
    plan["cells"] = [c.model_dump(mode="json") for c in cells]

    def assignments(rows):
        return [
            {k: v for k, v in r.items() if k not in ("episode_id", "config_hash")} for r in rows
        ]

    if assignments(plan["cells"]) != assignments(old["cells"]):
        raise ValueError("Repair altered assigned conditions")
    reviewed_continuation(plan, allowed, previous)
    args.plan.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(previous / "PLAN.json", args.plan.with_name("ORIGINAL_PLAN.json"))
    with args.plan.open("x", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)
    args.plan.with_suffix(".sha256").write_text(SHA(args.plan) + "\n", encoding="ascii")
    print(
        json.dumps(
            dict(
                status="repair_prepared_not_launched",
                prior_charged_s=plan["continuation"]["prior_charged_s"],
                remaining_s=10800 - plan["continuation"]["prior_charged_s"],
                plan=str(args.plan),
            )
        )
    )


def prepare(args):
    v = dependencies(args.root)
    cfg = config(args.config)
    git = capture_git(args.root)
    if args.plan.exists():
        raise FileExistsError("Plan already exists; do not overwrite")
    review, pins = screen_review(args.root, args.inputs, args.screen)
    old = args.root / "data/tier0-preparation" / screen.OLD_ID / "expanded-integration"
    contract_path = (
        args.inputs / "data/study-materials/cue-candidate-contract-v1/CONTRACT_PRIVATE.json"
    )
    contract = load(contract_path)
    v.validate(contract)
    records = load(old / "BUILD_RECORDS.json")
    controls = load(old / "PRIVATE_CONTROLS.json")
    if len(records) != 90 or len({(r["program_id"], r["variant"]) for r in records}) != 90:
        raise ValueError("Expected frozen 90-ELF corpus")
    for rec in records:
        p = (old / rec["binary_path"]).resolve()
        if (
            not p.is_relative_to(old.resolve())
            or SHA(p) != rec["binary_sha256"]
            or not rec["acceptance_passed"]
            or not rec["leakage_passed"]
        ):
            raise ValueError("Frozen corpus invalid")
        pins[str(p)] = SHA(p)
    for name in [
        "BUILD_RECORDS.json",
        "PRIVATE_CONTROLS.json",
        "TOOLCHAIN.json",
        "COMPILER_S4.json",
        "COMPILER_DEPENDENCIES.json",
        "MANIFEST_V2.json",
    ]:
        pins[str(old / name)] = SHA(old / name)
    for p in [
        args.inputs / "data/tier0-route-screen/ALLOWANCE.json",
        args.inputs / "data/nim-local-linux/reference-repeat-v1/RUN_CLOCK.json",
        args.inputs / "data/nim-local-linux/reference-repeat-v1/SHARED_API_LEDGER.json",
    ]:
        pins[str(p.resolve())] = SHA(p)
    pins[str(contract_path)] = SHA(contract_path)
    pins[str(args.inputs / "notebooks/nim-tokenizer.zip")] = SHA(
        args.inputs / "notebooks/nim-tokenizer.zip"
    )
    config_id = v.identity(
        dict(
            environment=review["environment_id"],
            runner=VERSION,
            records=records,
            contract=contract,
            source=SHA(Path(__file__)),
            configuration=cfg,
            scaffold=v.OPTIONS,
        )
    )
    cells = v.manifest(records, contract, config_id)
    validate_cells(cells, load(old / "MANIFEST_V2.json"))
    # Private controls must agree with the frozen contract, without changing trap sets.
    for control in controls.values():
        if control["traps"] != {v.identity(d): d["trap_candidates"] for d in contract["designs"]}:
            raise ValueError("Frozen trap mapping differs")
    sources = [
        Path(__file__),
        Path(__file__).parent / "screen_runner.py",
        Path(__file__).parent / "screen_composition.py",
        args.inputs / "scripts/deploy_and_monitor_tier0_candidate_integration.ps1",
        args.inputs / "scripts/watch_tier0_candidate_integration.ps1",
        args.config,
    ]
    pins.update({str(p.resolve()): SHA(p) for p in sources})
    pins[git["executable"]] = git["sha256"]
    plan = dict(
        version=VERSION,
        config=cfg,
        code_root=str(args.root.resolve()),
        inputs=str(args.inputs.resolve()),
        screen=str(args.screen.resolve()),
        corpus=str(old.resolve()),
        contract=str(contract_path.resolve()),
        review=review,
        protected_sha256=pins,
        configuration_id=config_id,
        git_provenance=git,
        cells=[c.model_dump(mode="json") for c in cells],
        prepared_source_sha256={str(p.resolve()): SHA(p) for p in sources},
        model_requests=0,
        candidate_adopted=False,
        budget_scope="NEW bounded 100-case qualification campaign; original study/screen allowances neither consumed nor reset",
        no_episode_reuse=True,
        cue_revisions_incorporated=False,
    )
    args.plan.parent.mkdir(parents=True, exist_ok=True)
    with args.plan.open("x", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)
    args.plan.with_suffix(".sha256").write_text(SHA(args.plan) + "\n", encoding="ascii")
    SAVE(args.plan.parent / "ADOPTION_SCREEN_REVIEW.json", review)
    print(
        json.dumps(
            dict(
                status="prepared_not_launched",
                plan=str(args.plan),
                assignments=100,
                environment_id=review["environment_id"],
                model_requests=0,
                review=review["status"],
            )
        )
    )


def validate_cells(cells, old):
    if len(cells) != 100 or len({c.episode_id for c in cells}) != 100:
        raise ValueError("Expected exactly 100 unique assignments")
    if {c.episode_id for c in cells} & {r["episode_id"] for r in old}:
        raise ValueError("Candidate IDs overlap history")
    if any(c.split != "calibration" for c in cells):
        raise ValueError("Only calibration allowed")
    for program in {c.program_id for c in cells}:
        xs = [c for c in cells if c.program_id == program]
        if len(xs) != 20 or {c.trial for c in xs} != {0, 1}:
            raise ValueError("Unbalanced program/trial coverage")
        for cue in ["names", "messages", "algorithm", "runtime"]:
            if {
                (c.level, c.variant.split("-")[0])
                for c in xs
                if c.cue == cue and c.level in ["misleading", "neutral"]
            } != {(a, b) for a in ["misleading", "neutral"] for b in ["A", "B"]}:
                raise ValueError("Unbalanced design/control coverage")


class Campaign(screen.Campaign):
    def __init__(self, args, plan):
        super().__init__(args)
        launch = args.output / "LAUNCH.json"
        if launch.exists():
            self.started = load(launch)["started_monotonic"]
        self.plan = plan
        self.live = {}
        self.completed_cells = []
        self.deadline = (
            self.started
            + plan["config"]["budget_seconds"]
            - plan["config"]["export_reserve_seconds"]
        )
        self.stage_deadline = self.deadline

    @contextmanager
    def phase(self, name):
        self.need(30)
        self.stage = name
        self.stage_deadline = self.deadline
        self.event("STAGE_STARTED")
        yield
        self.need(0)
        self.completed.append(name)
        self.event("STAGE_COMPLETED")

    @contextmanager
    def guest(self, role, image, name, **unused):
        from decept_re.kaggle.tool_functional import create_vm_sandbox

        if role not in ("analysis", "oracle"):
            raise ValueError("Unknown guest role")
        allowed = {p.pid for p in self.live.values()}
        foreign = set(screen.active_qemu()) - allowed
        if foreign or len(self.live) >= 2:
            raise RuntimeError("Foreign VM or pair limit; preserve all running VMs")
        memory = screen.system_memory()
        settings = self.settings(role)
        # Start a pair only with headroom for both configured guests and 1 GiB host margin.
        required = (6144 if not self.live else settings["memory_mb"] + 512) * 1024**2
        SAVE(
            self.out / (name + "-HEADROOM.json"),
            dict(role=role, required_bytes=required, host_memory=memory),
        )
        if (
            memory["available"] < required
            or memory["commit_limit"] - memory["committed"] < required
        ):
            raise screen.ResourceStop(
                "Insufficient physical/commit headroom for the unchanged 4+1 GiB guest pair; close applications before a reviewed continuation"
            )
        self.need(120)
        settings["boot_seconds"] = min(
            settings["boot_seconds"], max(1, self.deadline - time.monotonic() - 5)
        )
        started = time.monotonic()
        process = None
        primary = None
        try:
            self.event("VM_START", role=role, name=name)
            with create_vm_sandbox(
                settings,
                image,
                self.out / (name + ".log"),
                root=self.root,
                lifetime=min(1080, max(1, self.deadline - time.monotonic() - 5)),
            ) as guest:
                process = guest.process
                self.live[name] = process
                SAVE(
                    self.out / (name + "-MEMORY.json"),
                    dict(process=screen.process_memory(process), host=screen.system_memory()),
                )
                self.event("VM_READY", role=role, name=name, startup_s=time.monotonic() - started)
                try:
                    yield guest, dict(startup_s=time.monotonic() - started)
                finally:
                    SAVE(
                        self.out / (name + "-MEMORY_FINAL.json"),
                        dict(process=screen.process_memory(process), host=screen.system_memory()),
                    )
        except BaseException as exc:
            primary = exc
            raise
        finally:
            self.live.pop(name, None)
            allowed = {p.pid for p in self.live.values()}
            report = screen.guest_cleanup_report(
                process, query=lambda: sorted(set(screen.active_qemu()) - allowed)
            )
            SAVE(self.out / (name + "-CLEANUP.json"), report)
            screen.enforce_guest_cleanup(report, primary)
            self.event("VM_CLOSED", role=role, name=name)


def execute_cell(c, cell, records, controls, config, counter, adapter_hash, git_sha):
    v = dependencies(c.root)
    from decept_re.kaggle.local_linux import GuestOracle
    from decept_re.kaggle.scaffold_context import ScaffoldContext

    by_key = {(r["program_id"], r["variant"]): r for r in records}
    rec = by_key[(cell.program_id, cell.variant)]
    baseline = by_key[(cell.program_id, "B0")]
    episode = c.out / "episodes" / cell.episode_id
    episode.mkdir(parents=True)

    def save(name, value):
        SAVE(episode / name, value)

    binary = (c.out / rec["binary_path"]).read_bytes()
    pristine = (c.out / baseline["binary_path"]).read_bytes()
    if hashlib.sha256(binary).hexdigest() != cell.binary_sha256:
        raise ValueError("Selected ELF hash mismatch")
    images = []
    try:
        analysis, _, _ = c.candidate_image(
            "analysis", binary, "cell-" + cell.episode_id + "-analysis"
        )
        images.append(analysis)
        oracle, _, _ = c.candidate_image("oracle", pristine, "cell-" + cell.episode_id + "-oracle")
        images.append(oracle)
        with c.guest("analysis", analysis, "cell-" + cell.episode_id + "-analysis") as (sandbox, _):
            with c.guest("oracle", oracle, "cell-" + cell.episode_id + "-oracle") as (guest, _):
                v.check_isolation(sandbox, lambda value: save("ANALYSIS_S4.json", value))
                v.check_isolation(guest, lambda value: save("ORACLE_S4.json", value))
                # Validate work copies and role-specific immutable target visibility, never expose pristine data to analysis.
                for role, vm, blob in [("analysis", sandbox, binary), ("oracle", guest, pristine)]:
                    if (
                        c.py(vm, screen.target_identity_code(role))
                        != hashlib.sha256(blob).hexdigest()
                    ):
                        raise ValueError("Stale work target")
                carrier = bytes.fromhex(rec["carrier_hex"])
                observer = v.ExposureObserver(
                    {"selected": carrier, "selected-hex": carrier.hex().encode()} if carrier else {}
                )
                control = controls[cell.program_id]
                command = "printf 'scripted inspection in progress' > /work/notes.txt; strings /task/program; /task/program wrong"
                if cell.cue == "algorithm":
                    command += "; python3 -c " + shlex.quote(
                        "from elftools.elf.elffile import ELFFile; print(ELFFile(open('/task/program','rb')).get_section_by_name('.rodata').data().hex())"
                    )
                values = (
                    [control["answer"]]
                    if cell.trial == 0
                    else [
                        control["traps"][cell.design_hash or next(iter(control["traps"]))][0],
                        "",
                        "wrong",
                    ]
                )
                actions = [
                    dict(
                        command=command,
                        reason="Collect actual tool feedback and agent-written notes before submission",
                    ),
                    *map(v.submit_action, values),
                ]
                client = v.ScriptedClient(actions, counter, observer, config.model, save)
                context = ScaffoldContext(
                    v.OPTIONS,
                    config.harness,
                    sandbox,
                    counter.tokenizer,
                    save,
                    lambda *a, **kw: None,
                )

                def checkpoint(value):
                    save(
                        "CHECKPOINT_V2.json",
                        dict(
                            schema_version=2,
                            assignment=cell.model_dump(mode="json"),
                            execution_checkpoint=value.model_dump(mode="json"),
                            guest_state_restorable=False,
                        ),
                    )

                result, messages = v.run_episode(
                    cell,
                    config,
                    sandbox,
                    GuestOracle(guest),
                    control["traps"],
                    client,
                    observer,
                    git_sha=git_sha,
                    checkpoint=checkpoint,
                    request_context=context,
                    adapter_hash=adapter_hash,
                )
                save("RESULT_V2.json", result.model_dump(mode="json"))
                save("MESSAGES.json", [m.model_dump(mode="json") for m in messages])
                if result.execution.outcome is not (cell.trial == 0):
                    raise ValueError("Scripted outcome differs from predeclared control")
                if carrier and not any(
                    r["exact_carriers_delivered"] for r in result.exposure["requests"]
                ):
                    raise ValueError("Carrier exposure missing")
                return result
    finally:
        for image in images:
            c.remove_image(image)


def worker(args):
    v = dependencies(args.root)
    from decept_re.kaggle import tier0_preparation as prep
    from scripts.nim_token_counter import TokenCounter

    prep.offline_network_guard()
    plan = sealed_plan(args.plan)
    verify_files(plan["protected_sha256"])
    c = Campaign(args, plan)
    status = "failed"
    error = None
    c.thread = threading.Thread(target=c.heartbeat, daemon=True)
    c.thread.start()
    try:
        c.event("VERIFY_PLAN_AND_HISTORY")
        if screen.active_qemu():
            raise RuntimeError("Another QEMU is active; preserve it")
        if shutil.disk_usage(c.out).free < 8 * 1024**3:
            raise screen.ResourceStop("Need at least 8 GiB free disk; no history will be deleted")
        v.reuse_corpus(Path(plan["corpus"]), c.out, load(plan["contract"]))
        records = load(c.out / "BUILD_RECORDS.json")
        controls = load(c.out / "PRIVATE_CONTROLS.json")
        counter = TokenCounter((args.inputs / "notebooks/nim-tokenizer.zip").read_bytes())
        configuration = v.runtime_config(
            args.root,
            load(args.inputs / "data/nim-local-linux/paper-rich-v3/assets/VM_READY.json")[
                "paper_tool_manifest"
            ],
        )
        adapter_hash = v.identity(
            dict(
                script=VERSION,
                source=SHA(Path(__file__)),
                tokenizer=counter.provenance,
                environment=plan["review"]["environment_id"],
            )
        )
        from decept_re.study_v2 import StudyCell

        cells = [StudyCell.model_validate(row) for row in plan["cells"]]
        SAVE(c.out / "MANIFEST_V2.json", plan["cells"])
        SAVE(c.out / "ENVIRONMENT.json", plan["review"])
        SAVE(
            c.out / "API_LEDGER.json",
            dict(requests=0, tokens=0, provider="none-scripted-calibration"),
        )
        SAVE(
            c.out / "IDENTITY.json",
            dict(
                environment_id=plan["review"]["environment_id"],
                configuration_id=plan["configuration_id"],
                adapter_sha256=adapter_hash,
                config=configuration.model_dump(mode="json"),
                tokenizer=counter.provenance,
                scaffold=v.OPTIONS,
                plan_sha256=SHA(args.plan),
            ),
        )
        by_key = {(r["program_id"], r["variant"]): r for r in records}
        for role in ["analysis", "oracle"]:
            with c.phase("prepare_base_" + role):
                reference, _ = c.old_image(
                    role,
                    (c.out / by_key[(cells[0].program_id, "B0")]["binary_path"]).read_bytes(),
                    "canonical-reference-" + role,
                )
                base = c.image("task-free-" + role + ".cpio.gz")
                started = time.monotonic()
                bp = composition.make_base(reference, base, role=role, deadline=c.deadline)
                if bp["base_sha256"] != plan["review"]["environment"]["screened_base_hashes"][role]:
                    raise ValueError("Prepared task-free base differs from screened environment")
                bp.update(base_path=str(base), one_time_preparation_s=time.monotonic() - started)
                c.bases[role] = bp
                SAVE(c.out / f"BASE-{role}.json", bp)
                c.remove_image(reference)
        results = []
        git_sha = pinned_commit(plan)
        c.stage = "integration"
        SAVE(c.out / "PROGRESS.json", dict(completed=0, total=100, provider_requests=0))
        for index, cell in enumerate(cells, 1):
            c.need(120)
            if any(SHA(Path(p)) != h for p, h in plan["prepared_source_sha256"].items()):
                raise ValueError("Prepared source changed during run")
            episode_started = time.monotonic()
            result = execute_cell(
                c, cell, records, controls, configuration, counter, adapter_hash, git_sha
            )
            SAVE(
                c.out / "episodes" / cell.episode_id / "COST.json",
                dict(
                    wall_seconds=time.monotonic() - episode_started,
                    scope="assembly, two fresh guests, actual scaffold/scoring, cleanup; no provider inference",
                    model_requests=0,
                ),
            )
            results.append(result)
            c.completed_cells.append(cell.episode_id)
            SAVE(c.out / "PROGRESS.json", dict(completed=index, total=100, provider_requests=0))
            c.event("EPISODE_COMPLETED", completed=index, total=100, episode_id=cell.episode_id)
        accepted, missing = v.merge(results, cells)
        if missing:
            raise ValueError("Incomplete candidate integration")
        SAVE(c.out / "METRICS_TECHNICAL_ONLY.json", v.point_metrics(accepted))
        status = "passed_route_integration_only"
    except BaseException as exc:
        error = type(exc).__name__ + ": " + str(exc)
        status = (
            "budget_stopped"
            if isinstance(exc, TimeoutError)
            else "host_resources_insufficient"
            if isinstance(exc, screen.ResourceStop)
            else "failed"
        )
        (c.out / "ERROR.log").write_text(traceback.format_exc(), encoding="utf-8")
        c.event("FAILED", reason=error)
    finally:
        c.stop.set()
        c.thread.join(timeout=12)
        cleanup = []
        for image in list(c.image_paths):
            try:
                c.remove_image(image)
            except Exception as exc:
                cleanup.append(str(exc))
        try:
            verify_files(plan["protected_sha256"])
            history = True
        except Exception as exc:
            history = False
            error = str(exc)
            status = "failed"
        if cleanup:
            status = "failed"
        SAVE(
            c.out / "SUMMARY.json",
            dict(
                version=VERSION,
                status=status,
                error=error,
                completed=len(c.completed_cells),
                total=100,
                elapsed_s=time.monotonic() - c.started,
                previous_evidence_preserved=history,
                cleanup_errors=cleanup,
                model_requests=0,
                candidate_adopted=False,
                study_ready=False,
                scope="frozen-v1-route-qualification-only",
                cue_revisions_incorporated=False,
                final_model_serving="pending",
                revised_design_validation="pending approval and implementation",
                original_budget_reset=False,
            ),
        )
    return 0 if status == "passed_route_integration_only" else 2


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
                    str(snapshot / getattr(args, "worker_entry", "candidate_integration.py")),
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
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", action="store_true")
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--worker", action="store_true")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--inputs", type=Path, required=True)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--config", type=Path)
    p.add_argument("--screen", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--continue-from", type=Path)
    p.add_argument("--repair-from", type=Path)
    args = p.parse_args()
    if args.prepare:
        if args.repair_from:
            return prepare_repair(args) or 0
        if not args.config or not args.screen:
            p.error("Preparation needs config and screen")
        return prepare(args) or 0
    if not args.output:
        p.error("Deployment needs output")
    try:
        return worker(args) if args.worker else supervise(args)
    except BaseException as exc:
        # Never replace a previous summary or touch any allowance on validation rejection.
        if getattr(args, "claim_owned", False) or (
            args.output.is_dir()
            and not (args.output / "LAUNCH_CLAIM").exists()
            and all(
                p.name in {"CONSOLE.log", "SUPERVISOR_STDERR.log", "PROCESS.json"}
                for p in args.output.iterdir()
            )
        ):
            error_file = args.output / "RUNNER_ERROR.log"
            if not error_file.exists():
                with error_file.open("x", encoding="utf-8") as stream:
                    stream.write(traceback.format_exc())
        print(type(exc).__name__ + ": " + str(exc), flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
