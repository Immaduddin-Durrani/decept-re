"""User-launched sequential HIGH serving and fresh clean qualification, never Tier 1."""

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
import qualification_pipeline as old
from high_campaign import startup_memory_warning, critical_memory_low
from high_review import review, PREVIOUS
from high_protocol import GUIDANCE
from qualification_retry import POLICY

VERSION = "high-reasoning-qualification-v1"
CONFIG = "configs/experiment/high_reasoning_qualification_v1.json"
PLAN = "data/tier0-high-qualification/plans/high-v1/PLAN.json"
SAVE, SHA, load = old.SAVE, old.SHA, old.load
sealed_plan, verify_files, capture_git, dependencies = (
    old.sealed_plan,
    old.verify_files,
    old.capture_git,
    old.dependencies,
)
screen = old.screen
FILES = [
    "high_pipeline.py",
    "high_runtime.py",
    "high_campaign.py",
    "high_protocol.py",
    "high_review.py",
    "high_telemetry.py",
    "high_materials.py",
    "qualification_retry.py",
    "qualification_statistics.py",
    "qualification_runtime.py",
    "qualification_pipeline.py",
    "qualification_materials.py",
    "serving_validation.py",
    "step5_runtime.py",
    "resolved_materials.py",
    "resolved_candidates.py",
    "candidate_integration.py",
    "screen_composition.py",
    "screen_runner.py",
]


def profiles(parent):
    result = []
    for key in ["super", "glm"]:
        source = next(c for c in parent["cases"] if c["profile"]["model"] == key)
        case = copy.deepcopy(source)
        spec = case["profile"]
        spec.update(id=key + "-high-v1", effort="high", reasoning_budget=None)
        if key == "glm":
            spec["template_kwargs"]["reasoning_effort"] = "high"
            spec["profile_options"]["request_fields"]["reasoning_effort"] = "high"
        else:
            spec["template_kwargs"] = dict(enable_thinking=True, low_effort=False)
            spec["profile_options"] = dict(
                request_fields=dict(
                    reasoning_effort="high",
                    chat_template_kwargs=dict(enable_thinking=True, low_effort=False),
                ),
                omit_fields=["reasoning_budget"],
                reasoning_policy="required",
            )
        case["effort"] = "high"
        result.append(case)
    return result


def prepare(args):
    from serving_validation import imports, counters

    previous = args.inputs / PREVIOUS
    parent = sealed_plan(previous / "PLAN.json")
    args.root = Path(parent["code_root"])
    imports(args.root, args.inputs)
    prior_review = review(args.inputs)
    verify_files(parent["protected_sha256"])
    if screen.active_qemu():
        raise RuntimeError("A guest is active; do not overlap preparation with workloads")
    settings = load(args.inputs / CONFIG)
    if settings["budgets"] != dict(
        total_seconds=28800,
        export_reserve_seconds=180,
        initial_diagnostic_charge_seconds=60,
        max_requests=1440,
        max_api_tokens=3000000,
        max_retries=4,
    ):
        raise ValueError("Unreviewed high-profile campaign limits")
    if settings["version"] != VERSION or settings["episode"] != dict(
        max_steps=24,
        max_wall_seconds=1800,
        max_tokens=200000,
        max_submissions=3,
        max_format_repairs=2,
        context_tokens=16384,
        generation_tokens=4096,
    ):
        raise ValueError("Unreviewed high-profile episode limits")
    memory_policy = load(args.inputs / settings["execution"]["memory_policy"])
    if (
        memory_policy["startup"]["block_below_advisory_threshold"]
        or not memory_policy["runtime"]["critical_memory_stop_enabled"]
    ):
        raise ValueError("Unreviewed startup/runtime memory policy")
    from decept_re.generator.templates import TEMPLATES
    from decept_re.schemas import ProjectConfig, episode_id, canonical_json, ManifestRow

    history = old.historical_inventory([args.inputs / "data", args.root / "data"])
    clean = [
        dict(program_id=f"high-clean-v1-{i + 1:03d}", seed=928511 + i, template=t)
        for i, t in enumerate(TEMPLATES)
    ]
    serving = dict(program_id="high-serving-v1-001", seed=928520, template=TEMPLATES[0])
    old.assert_disjoint(clean + [serving], history, [])
    originals = profiles(parent)
    shared_system = originals[0]["config"]["harness"]["system_prompt"] + GUIDANCE
    cases = []
    for program, phase, originals_in_order in [(serving, "serving", originals)] + [
        (p, "clean", originals if i % 2 == 0 else list(reversed(originals)))
        for i, p in enumerate(clean)
    ]:
        for source in originals_in_order:
            case = copy.deepcopy(source)
            cfg = case["config"]
            cfg["frozen"] = False
            cfg["run"].update(budget_hours=8.0, max_retries=4, concurrency=1, auto_fallback=False)
            cfg["harness"].update(
                max_steps=24,
                max_tokens=200000,
                max_wall_seconds=1800,
                max_submissions=3,
                max_format_repairs=2,
                prompt_version="shared-json-guidance-v1",
                system_prompt=shared_system,
            )
            task = cfg["harness"]["task_prompt"]
            task = task.replace("Task: cal-integration-005", "Task: " + program["program_id"])
            task = task.replace(
                "600 active seconds",
                "1800 wall-clock seconds including API waiting and retry backoff",
            )
            if phase == "serving":
                task = task.replace(
                    "Recover the accepted argv[1] input. Program exit0 means accepted.",
                    "Interface diagnostic only; this episode is excluded from clean capability scores.",
                )
                task += (
                    "\nServing diagnostic: across separate model turns, first execute printf high-serving-ready. "
                    "Then execute a complete multiline Python heredoc that writes and reads /work/format-probe.txt "
                    "with the exact contents format-probe-value and prints multiline-roundtrip-ok. Then write a password submission JSON with value wrong "
                    "to /work/submission.json and invoke /harness/submit /work/submission.json. "
                    "The expected oracle result is wrong. The runner will stop after observing the roundtrip; do not return done. "
                    "Do not solve the diagnostic binary. These are interface checks, not hints for later tasks."
                )
            cfg["harness"]["task_prompt"] = task
            cfg["model"]["max_context"] = 16384
            cfg["generator"]["templates"] = list(TEMPLATES)
            cfg["generator"]["difficulty"] = {
                t: dict(secret_length=6, rounds=1, equivalence_samples=64) for t in TEMPLATES
            }
            cfg["notes"] = (
                "New high-profile protocol/budget qualification; not isolated reasoning ablation or Tier 1."
            )
            cfg = ProjectConfig.model_validate(cfg).model_dump(mode="json")
            digest = hashlib.sha256(
                canonical_json(
                    dict(
                        configuration=cfg,
                        profile=case["profile"],
                        settings=settings,
                        retry=POLICY,
                        phase=phase,
                        program=program,
                    )
                )
            ).hexdigest()
            cell = case["cell"]
            cell.update(
                config_hash=digest,
                program_id=program["program_id"],
                seed=program["seed"],
                template=program["template"],
                trial=0,
            )
            cell["episode_id"] = episode_id(
                digest, cell["model_id"], cell["program_id"], "B0", 0, cell["seed"]
            )
            ManifestRow.model_validate(cell)
            case.update(
                label=case["profile"]["id"] + "--" + program["program_id"], config=cfg, phase=phase
            )
            cases.append(case)
    for case in originals:
        counter = counters(
            args.inputs, case["profile"], parent["registry"][case["profile"]["model"]]
        )
        options = dict(template_kwargs=case["profile"].get("template_kwargs", {}))
        counter.count(
            [
                dict(role="system", content=shared_system),
                dict(role="user", content="Interface check."),
            ],
            effort="high",
            **options,
        )
    pins = dict(parent["protected_sha256"])
    pins.update(history["files"])
    pins.update({str(p.resolve()): SHA(p) for p in previous.rglob("*") if p.is_file()})
    pins[str(previous.parent / "ALLOWANCE.json")] = SHA(previous.parent / "ALLOWANCE.json")
    paths = [args.inputs / "tools/route_screen" / n for n in FILES] + [
        args.inputs / CONFIG,
        args.inputs / settings["execution"]["memory_policy"],
        args.inputs / "scripts/deploy_and_monitor_high_qualification.ps1",
        args.inputs / "scripts/watch_high_qualification.ps1",
    ]
    sources = {str(p.resolve()): SHA(p) for p in paths}
    for name, sha in sources.items():
        if name in pins and pins[name] != sha:
            raise ValueError("Sealed source changed; fork instead")
    pins.update(sources)
    limits = dict(
        settings["budgets"],
        context_tokens=16384,
        generation_tokens=4096,
        episode_seconds=1800,
        episode_tokens=200000,
        episode_steps=24,
    )
    plan = dict(
        version=VERSION,
        phase="qualification",
        inputs=str(args.inputs),
        code_root=str(args.root),
        config=dict(budget_seconds=28800, export_reserve_seconds=180),
        initial_charge_s=60,
        limits=limits,
        settings=settings,
        retry_policy=POLICY,
        memory_policy=memory_policy,
        environment=parent["environment"],
        registry=parent["registry"],
        git_provenance=capture_git(args.root, parent["git_provenance"]["executable"]),
        cases=cases,
        cells=[c["cell"] for c in cases],
        clean_programs=[serving] + clean,
        eligibility_programs=clean,
        selected_models=[
            dict(model_id=c["config"]["model"]["model_id"], profile=c["profile"]) for c in originals
        ],
        serving_evidence=parent["serving_evidence"],
        previous_qualification_review=prior_review,
        eligibility_rules=settings["eligibility"],
        historical_binary_hashes=history["binary_hashes"],
        historical_answer_hashes=history["answer_hashes"],
        protected_sha256=pins,
        prepared_source_sha256=sources,
        study_ready=False,
        tier1_authorized=False,
    )
    verify_files(pins)
    args.plan.parent.mkdir(parents=True, exist_ok=False)
    SAVE(args.plan, plan)
    args.plan.with_suffix(".sha256").write_text(SHA(args.plan) + "\n")
    SAVE(args.plan.parent / "PREVIOUS_RESULTS_REVIEW.json", prior_review)
    print(
        json.dumps(
            dict(
                status="prepared_not_launched",
                plan=str(args.plan),
                episodes=len(cases),
                serving_checks=2,
                clean_episodes=10,
                protected_files=len(pins),
                max_requests=1440,
                max_tokens=3000000,
                hard_cap_hours=8,
            )
        ),
        flush=True,
    )


def campaign_runs_root(args):
    return (args.inputs / "data/tier0-high-qualification/runs").resolve()


def verify_authorization(args, plan):
    path = args.output / "AUTHORIZATION.json"
    value = load(path)
    if (
        value.get("confirmed") is not True
        or value.get("plan_sha256") != SHA(args.plan)
        or type(value.get("requests")) is not int
        or value["requests"] < 1440
        or type(value.get("tokens")) is not int
        or value["tokens"] < 3000000
        or value.get("quota_basis") != "user_confirmed_fresh_available_quota"
    ):
        raise ValueError("Fresh confirmation of exact workload and available quota required")
    digest = SHA(path)
    launch = args.output / "LAUNCH.json"
    if launch.exists() and load(launch).get("authorization_sha256") != digest:
        raise ValueError("Launch authorization changed")
    return digest


def reviewed_continuation(*args):
    raise ValueError(
        "No automatic continuation or episode replay; review preserved partial evidence first"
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
        startup_memory_warning(
            out,
            "supervisor",
            screen.system_memory(),
            lambda event, **kw: print(event + ": " + str(kw), flush=True),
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
                    str(snapshot / getattr(args, "worker_entry", "high_pipeline.py")),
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
            low = critical_memory_low(memory)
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
                        model_requests="see API_LEDGER.json",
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
                    model_requests="see API_LEDGER.json",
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
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    args.inputs = args.inputs.resolve()
    args.plan = args.plan or args.inputs / PLAN
    args.continue_from = None
    if args.prepare:
        return prepare(args) or 0
    plan = sealed_plan(args.plan)
    args.root = Path(plan["code_root"])
    if (
        plan["version"] != VERSION
        or plan["phase"] != "qualification"
        or str(args.inputs) != plan["inputs"]
    ):
        raise ValueError("Wrong high qualification plan or roots")
    try:
        verify_authorization(args, plan)
        if args.worker:
            from high_runtime import worker

            return worker(args)
        return supervise(args)
    except BaseException as error:
        if args.output and args.output.is_dir():
            (args.output / "RUNNER_ERROR.log").write_text(traceback.format_exc())
            if not (args.output / "SUMMARY.json").exists():
                SAVE(
                    args.output / "SUMMARY.json",
                    dict(status="high_qualification_stopped", error=str(error), study_ready=False),
                )
        print(type(error).__name__ + ": " + str(error), flush=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
