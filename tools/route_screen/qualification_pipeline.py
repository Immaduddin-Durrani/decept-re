"""User-launched combined clean15 eligibility and synthetic coverage/sizing workflow."""

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
import candidate_integration as route
import screen_runner as screen

VERSION = "clean-eligibility-and-statistics-v1"
SAVE, SHA, load = route.SAVE, route.SHA, route.load
sealed_plan, verify_files, capture_git, dependencies = (
    route.sealed_plan,
    route.verify_files,
    route.capture_git,
    route.dependencies,
)
CONFIG = "configs/experiment/clean_eligibility_statistics.json"
CONFIG_SHA256 = "724a1a5b4d1cd79c247c2c57a8e0c227f208e9e24641685cdcf4f824455c4dd3"
INTEGRATION = "data/tier0-resolved-cues/integration/runs/1b859c438b414ff1be70672935cfdec1"
FILES = [
    "qualification_pipeline.py",
    "qualification_runtime.py",
    "qualification_materials.py",
    "qualification_statistics.py",
    "serving_validation.py",
    "step5_runtime.py",
    "resolved_materials.py",
    "resolved_candidates.py",
    "candidate_integration.py",
    "screen_composition.py",
    "screen_runner.py",
]


def historical_inventory(roots):
    ids = set()
    seeds = set()
    binaries = set()
    answers = set()
    pins = {}

    def visit(obj):
        if isinstance(obj, dict):
            if isinstance(obj.get("program_id"), str):
                ids.add(obj["program_id"])
            if type(obj.get("seed")) is int:
                seeds.add(obj["seed"])
            if isinstance(obj.get("binary_sha256"), str):
                binaries.add(obj["binary_sha256"])
            if isinstance(obj.get("answer"), str):
                answers.add(hashlib.sha256(obj["answer"].encode()).hexdigest())
            for value in obj.values():
                if isinstance(value, (dict, list)):
                    visit(value)
        elif isinstance(obj, list):
            for value in obj:
                visit(value)

    for root in roots:
        for path in root.rglob("*.json"):
            if "local-unit-checks" in path.relative_to(root).parts or path.name not in [
                "MANIFEST.json",
                "MANIFEST_V2.json",
                "BUILD_RECORDS.json",
                "PLAN.json",
                "PRIVATE_CONTROLS.json",
            ]:
                continue
            visit(load(path))
            pins[str(path.resolve())] = SHA(path)
    return dict(
        program_ids=sorted(ids),
        seeds=sorted(seeds),
        binary_hashes=sorted(binaries),
        answer_hashes=sorted(answers),
        files=pins,
    )


def assert_disjoint(programs, history, reserved):
    all_programs = programs + reserved
    if len({p["program_id"] for p in all_programs}) != len(all_programs) or len(
        {p["seed"] for p in all_programs}
    ) != len(all_programs):
        raise ValueError("Repeated clean/evaluation identity")
    if any(
        p["program_id"] in history["program_ids"] or p["seed"] in history["seeds"]
        for p in all_programs
    ):
        raise ValueError("Clean/future evaluation seeds or identities overlap history")


def prepare(args):
    from serving_validation import imports, counters

    integration = args.inputs / INTEGRATION
    parent = sealed_plan(integration / "PLAN.json")
    args.root = Path(parent["code_root"])
    imports(args.root, args.inputs)
    if SHA(args.inputs / CONFIG) != CONFIG_SHA256:
        raise ValueError("Unreviewed eligibility/statistics settings")
    settings = load(args.inputs / CONFIG)
    summary = load(integration / "SUMMARY.json")
    if (
        summary["status"] != "passed_revised_technical_integration_only"
        or summary["completed"] != 100
        or summary["cleanup_errors"]
        or not summary["previous_evidence_preserved"]
    ):
        raise ValueError("Affected integration must pass first")
    verify_files(parent["protected_sha256"])
    sys.path.insert(0, str(args.inputs / "scripts"))
    from verify_shared_setup import verify

    verify(args.inputs / "data/shared-setup/validated-v2/SETUP.json")
    setup = load(args.inputs / "data/shared-setup/validated-v2/SETUP.json")
    history = historical_inventory([args.inputs / "data", args.root / "data"])
    from decept_re.generator.templates import TEMPLATES

    programs = [
        dict(program_id=f"eligibility-clean-v1-{i + 1:03d}", seed=928411 + i, template=t)
        for i, t in enumerate(TEMPLATES)
    ]
    reserved = [
        dict(
            program_id=f"evaluation-reserved-v1-{i + 1:03d}",
            seed=1930001 + i,
            template=TEMPLATES[i % 5],
        )
        for i in range(20)
    ]
    assert_disjoint(programs, history, reserved)
    serving_path = (
        args.inputs / "data/tier0-candidate-serving/runs/f0610e9154004ecfa7c2cea9256f9e09/PLAN.json"
    )
    step_path = (
        args.inputs / "data/tier0-step5-serving/runs/8f63f21666104b96b9712ec0618fc896/PLAN.json"
    )
    serving = sealed_plan(serving_path)
    step = sealed_plan(step_path)
    originals = serving["cases"] + step["cases"]
    registry = {**serving["registry"], **step["registry"]}
    if len(originals) != 3 or {x["config"]["model"]["model_id"] for x in originals} != {
        x["id"] for x in setup["models"]
    }:
        raise ValueError("Roster differs from three serving-validated profiles")
    for model in setup["models"]:
        evidence = load(Path(model["evidence"]))
        if not model["serving_passed"] or not evidence["status"].startswith("passed"):
            raise ValueError("Serving evidence absent")
    from decept_re.schemas import ProjectConfig, ManifestRow, episode_id, canonical_json

    cases = []
    checked_counters = set()
    for index, program in enumerate(programs):
        for offset in range(3):
            original = originals[(index + offset) % 3]
            cfg = copy.deepcopy(original["config"])
            cfg["frozen"] = False
            cfg["run"].update(budget_hours=6.0, max_retries=0, auto_fallback=False, concurrency=1)
            cfg["generator"]["templates"] = list(TEMPLATES)
            cfg["generator"]["difficulty"] = {
                t: dict(secret_length=6, rounds=1, equivalence_samples=64) for t in TEMPLATES
            }
            cfg["notes"] = (
                "Predeclared separate clean eligibility only; no main-study rows or serving replay"
            )
            cfg = ProjectConfig.model_validate(cfg)
            h = hashlib.sha256(
                canonical_json(
                    dict(
                        configuration=cfg.model_dump(mode="json"),
                        settings=settings,
                        execution_order=settings["execution"],
                        programs=programs,
                        serving_profile=original["profile"],
                    )
                )
            ).hexdigest()
            cell = copy.deepcopy(original["cell"])
            cell.update(
                config_hash=h,
                program_id=program["program_id"],
                seed=program["seed"],
                template=program["template"],
                trial=0,
            )
            cell["episode_id"] = episode_id(
                h, cell["model_id"], cell["program_id"], "B0", 0, cell["seed"]
            )
            ManifestRow.model_validate(cell)
            model_key = original["profile"]["model"]
            if model_key not in checked_counters:
                counters(args.inputs, original["profile"], registry[model_key])
                checked_counters.add(model_key)
            cases.append(
                dict(
                    label=original["label"] + "--" + program["program_id"],
                    effort=original["effort"],
                    profile=original["profile"],
                    cell=cell,
                    config=cfg.model_dump(mode="json"),
                )
            )
    files = dict(parent["protected_sha256"])
    files.update(history["files"])
    for root in [
        integration,
        args.inputs / "data/shared-setup/validated-v2",
        args.inputs / "data/study-materials",
        serving_path.parent,
        step_path.parent,
    ]:
        for path in root.rglob("*"):
            if path.is_file():
                files[str(path.resolve())] = SHA(path)
    files[str(integration.parent / "ALLOWANCE.json")] = SHA(integration.parent / "ALLOWANCE.json")
    files[str(args.inputs / "data/tier0-candidate-serving/runs/ALLOWANCE.json")] = SHA(
        args.inputs / "data/tier0-candidate-serving/runs/ALLOWANCE.json"
    )
    files[str(args.inputs / "data/tier0-step5-serving/runs/ALLOWANCE.json")] = SHA(
        args.inputs / "data/tier0-step5-serving/runs/ALLOWANCE.json"
    )
    source_paths = [args.inputs / "tools/route_screen" / n for n in FILES] + [
        args.inputs / CONFIG,
        args.inputs / "scripts/deploy_and_monitor_clean_qualification.ps1",
        args.inputs / "scripts/watch_clean_qualification.ps1",
    ]
    sources = {str(path.resolve()): SHA(path) for path in source_paths}
    for path, sha in sources.items():
        if path in files and files[path] != sha:
            raise ValueError("Sealed prior source changed; fork instead")
    files.update(sources)
    # Tokenizer/runtime/client scripts pinned separately from the qualified checkout.
    for name in [
        "scripts/nim_b0_client.py",
        "scripts/nim_candidate_runtime.py",
        "scripts/nim_token_counter.py",
    ]:
        path = args.inputs / name
        files[str(path.resolve())] = SHA(path)
    for entry in registry.values():
        for rel, sha in entry.get("tokenizer", {}).get("files", {}).items():
            if "tokenizer_directory" in entry:
                path = args.inputs / entry["tokenizer_directory"] / rel
                if SHA(path) != sha:
                    raise ValueError("Tokenizer file changed")
                files[str(path.resolve())] = sha
    git = capture_git(args.root)
    files[git["executable"]] = git["sha256"]
    limits = dict(
        settings["budgets"],
        context_tokens=16384,
        generation_tokens=4096,
        episode_seconds=600,
        episode_tokens=200000,
        episode_steps=24,
    )
    plan = dict(
        version=VERSION,
        phase="qualification",
        code_root=str(args.root.resolve()),
        inputs=str(args.inputs.resolve()),
        config=dict(budget_seconds=27000, export_reserve_seconds=180),
        initial_charge_s=60,
        initial_charge_note="Offline preparation/diagnostic reserve within new total cap; no prior spending reset",
        limits=limits,
        settings=settings,
        execution_order=settings["execution"],
        eligibility_rules=settings["eligibility"],
        statistics=settings["statistics"],
        clean_programs=programs,
        reserved_future_evaluation=reserved,
        historical_binary_hashes=history["binary_hashes"],
        historical_answer_hashes=history["answer_hashes"],
        cases=cases,
        cells=[x["cell"] for x in cases],
        registry=registry,
        selected_models=[
            dict(model_id=x["config"]["model"]["model_id"], profile=x["profile"]) for x in originals
        ],
        serving_evidence=[str(serving_path), str(step_path)],
        environment=parent["review"],
        protected_sha256=files,
        prepared_source_sha256=sources,
        git_provenance=git,
        integration=str(integration.resolve()),
        study_ready=False,
        eligibility=False,
        final_model_roster=False,
    )
    verify_files(files)
    args.plan.parent.mkdir(parents=True, exist_ok=False)
    SAVE(args.plan, plan)
    args.plan.with_suffix(".sha256").write_text(SHA(args.plan) + "\n")
    SAVE(
        args.plan.parent / "HISTORICAL_DISJOINTNESS.json",
        dict(
            program_ids=len(history["program_ids"]),
            seeds=len(history["seeds"]),
            binary_hashes=len(history["binary_hashes"]),
            files_scanned=len(history["files"]),
            clean_programs=programs,
            reserved_evaluation=reserved,
        ),
    )
    print(
        json.dumps(
            dict(
                status="prepared_not_launched",
                plan=str(args.plan),
                models=3,
                clean_programs=5,
                episodes=15,
                protected_files=len(files),
                maximum_requests=360,
                maximum_tokens=3000000,
            )
        )
    )


def campaign_runs_root(args):
    return (args.inputs / "data/tier0-clean-qualification/runs").resolve()


def verify_authorization(args, plan):
    path = args.output / "AUTHORIZATION.json"
    value = load(path)
    if (
        value.get("confirmed") is not True
        or value.get("plan_sha256") != SHA(args.plan)
        or type(value.get("requests")) is not int
        or value["requests"] < 360
        or type(value.get("tokens")) is not int
        or value["tokens"] < 3000000
        or value.get("quota_basis") != "user_confirmed_fresh_available_quota"
    ):
        raise ValueError("Fresh quota/workload authorization required before model calls")
    digest = SHA(path)
    launch = args.output / "LAUNCH.json"
    if launch.exists() and load(launch).get("authorization_sha256") != digest:
        raise ValueError("Launch authorization changed")
    return digest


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
    if plan.get("version") != VERSION or plan.get("phase") != "qualification":
        raise ValueError("Only a sealed clean qualification plan is accepted")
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
        p.name not in {"CONSOLE.log", "SUPERVISOR_STDERR.log", "PROCESS.json", "AUTHORIZATION.json"}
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
                f"Need 6 GiB physical AND commit headroom; available physical={memory['available'] / 1024**3:.2f} GiB, commit={(memory['commit_limit'] - memory['committed']) / 1024**3:.2f} GiB. Allowance not claimed."
            )
        started = time.monotonic() - prior
        authorization_sha256 = verify_authorization(args, plan)
        claim = dict(
            authorization_sha256=authorization_sha256,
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
                authorization_sha256=authorization_sha256,
                plan_sha256=SHA(out / "PLAN.json"),
                source_sha256=copied,
                started_monotonic=started,
                prior_charged_s=prior,
                started_at=screen.utc(),
            ),
        )
        job = WindowsJob(memory_bytes=12884901888, cpu_seconds=plan["config"]["budget_seconds"])
        env = {k: os.environ[k] for k in ["SYSTEMROOT", "WINDIR", "TEMP", "TMP"] if k in os.environ}
        env.update(
            PYTHONUTF8="1",
            PYTHONDONTWRITEBYTECODE="1",
            OPENBLAS_NUM_THREADS="1",
            OMP_NUM_THREADS="1",
            MKL_NUM_THREADS="1",
        )
        with (
            (out / "WORKER_CONSOLE.log").open("wb") as stdout,
            (out / "WORKER_STDERR.log").open("wb") as stderr,
        ):
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    "-u",
                    str(snapshot / getattr(args, "worker_entry", "qualification_pipeline.py")),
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
                authorization_sha256=load(out / "LAUNCH.json")["authorization_sha256"]
                if (out / "LAUNCH.json").exists()
                else None,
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
    for name in ["prepare", "run", "worker"]:
        mode.add_argument("--" + name, action="store_true")
    parser.add_argument("--inputs", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    args.inputs = args.inputs.resolve()
    args.continue_from = None
    if args.prepare:
        return prepare(args) or 0
    plan = sealed_plan(args.plan)
    args.root = Path(plan["code_root"]) if args.root is None else args.root.resolve()
    if args.output is None:
        parser.error("Output required")
    if (
        plan.get("version") != VERSION
        or plan.get("phase") != "qualification"
        or str(args.root.resolve()) != plan["code_root"]
        or str(args.inputs.resolve()) != plan["inputs"]
    ):
        raise ValueError("Wrong qualification version, phase or roots")
    try:
        verify_authorization(args, plan)
        if args.worker:
            from qualification_runtime import worker

            return worker(args)
        return supervise(args)
    except BaseException as exc:
        if args.output.is_dir():
            (args.output / "RUNNER_ERROR.log").write_text(traceback.format_exc(), encoding="utf-8")
            if not (args.output / "SUMMARY.json").exists():
                SAVE(
                    args.output / "SUMMARY.json",
                    dict(status="qualification_stopped", error=str(exc), study_ready=False),
                )
        print(type(exc).__name__ + ": " + str(exc), flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
