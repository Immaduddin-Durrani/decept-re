"""Bounded CPU-only statistical validation; no models, VMs or source-result edits."""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import importlib.metadata
import json
import multiprocessing
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import traceback
import candidate_integration as base

ROOT = Path(__file__).resolve().parents[2]
CONFIG = "configs/experiment/statistical_repair_v1.json"
PLAN = "data/tier0-statistical-repair/plans/repair-v1/PLAN.json"
VERSION = "statistical-repair-v1"
SAVE, SHA, load = base.SAVE, base.SHA, base.load


def validate_settings(s):
    if (s["version"] != VERSION or s["budget_seconds"] != 10800
        or s["export_reserve_seconds"] != 180 or s["per_input_seconds"] != 4500
        or s["workers"] != 3 or s["worker_memory_bytes"] != 1610612736
        or s["batch_size"] != 8 or s["simulations"] != 1000
        or s["methods"] != ["bounded_kl_bonferroni", "bounded_hoeffding_bonferroni"]
        or s["alpha"] != 0.05 or s["target_power"] != 0.8
        or s["minimum_effect"] != 0.25 or s["direct_difference"] != 0.15
        or s["maximum_candidate_episodes"] != 1800
        or s["execution_order"] != ["previous_low", "current_high", "planned_roster_sensitivity"]
        or s["model_api_calls"] != 0 or s["vm_launches"] != 0):
        raise ValueError("Unreviewed statistics limits or selection policy")


def numeric_pins():
    import numpy as np
    paths = [Path(sys.executable)]
    paths += [p for p in Path(np.__file__).parent.rglob("*") if p.is_file() and p.suffix in (".py", ".pyd", ".dll")]
    libraries = Path(np.__file__).parent.parent / "numpy.libs"
    if libraries.is_dir():
        paths += [p for p in libraries.rglob("*") if p.is_file()]
    paths += list(Path(sys.base_prefix).glob("python3*.dll"))
    return {str(p.resolve()): SHA(p) for p in paths}


def prepare(args):
    from statistical_repair_intake import intake, roster_source

    if args.plan.exists():
        raise FileExistsError("Do not overwrite a sealed statistical plan")
    settings = load(args.inputs / CONFIG)
    validate_settings(settings)
    if base.screen.active_qemu():
        raise RuntimeError("Finish the model workload before preparing statistics")
    identities, sources, evidence = {}, {}, {}
    for label, relative in settings["inputs"].items():
        path = args.inputs / relative
        print("Checking immutable evidence:", label, flush=True)
        source, pins = intake(path, label)
        identities[label] = dict(path=str(path), plan_sha256=SHA(path / "PLAN.json"))
        sources[label] = source
        evidence.update(pins)
    disposition = args.inputs / settings["roster_disposition"]
    decision = load(disposition)
    base.verify_files(decision["evidence_sha256"])
    evidence[str(disposition)] = SHA(disposition)
    sources["planned_roster_sensitivity"] = roster_source(sources["previous_low"], sources["current_high"], decision)
    files = [args.inputs / "tools/route_screen" / name for name in [
        "statistical_repair.py", "statistical_repair_math.py", "statistical_repair_sim.py",
        "statistical_repair_intake.py", "statistical_repair_limits.py", "candidate_integration.py",
        "screen_runner.py", "screen_composition.py"]]
    files += [args.inputs / CONFIG, args.inputs / "scripts/deploy_and_monitor_statistical_repair.ps1",
              args.inputs / "scripts/watch_statistical_repair.ps1", args.inputs / "docs/statistical_repair_protocol.md"]
    source_pins = {str(p.resolve()): SHA(p) for p in files}
    base.verify_files(evidence)
    plan = dict(version=VERSION, inputs=str(args.inputs), settings=settings, identities=identities,
        source_sha256=source_pins, evidence_sha256=evidence, sources=sources,
        numeric_runtime_sha256=numeric_pins(), numpy_version=importlib.metadata.version("numpy"),
        source_config_sha256=SHA(args.inputs / CONFIG),
        method_status="prospective validation candidate; adoption requires separate readiness/freeze review",
        study_ready=False, tier1_authorized=False)
    args.plan.parent.mkdir(parents=True, exist_ok=False)
    SAVE(args.plan, plan)
    args.plan.with_suffix(".sha256").write_text(SHA(args.plan) + "\n")
    print("Prepared, not launched:", args.plan, flush=True)


def input_task(settings, source, folder, deadline):
    # Spawned processes inherit the one-thread environment and the shared Windows job.
    from statistical_repair_sim import evaluate

    folder = Path(folder)
    folder.mkdir()
    def event(action, **kw):
        row = dict(event=action, **kw)
        with (folder / "PROGRESS.jsonl").open("a") as stream:
            stream.write(json.dumps(row) + "\n")
        SAVE(folder / "PROGRESS.json", row)
    try:
        report = evaluate(settings, source, lambda name, value: SAVE(folder / name, value),
                          event, min(deadline, time.monotonic() + settings["per_input_seconds"]))
        return dict(input=source["label"], status=report["status"],
            recommended_candidate=report["recommended_candidate"],
            smallest_diagnostic_target_passing_candidate=report["smallest_diagnostic_target_passing_candidate"])
    except TimeoutError as exc:
        return dict(input=source["label"], status="incomplete_time_limit", reason=str(exc))
    except BaseException as exc:
        (folder / "ERROR.log").write_text(traceback.format_exc())
        return dict(input=source["label"], status="failed_input", reason=type(exc).__name__ + ": " + str(exc))


def worker(args):
    plan = base.sealed_plan(args.plan)
    settings = plan["settings"]
    validate_settings(settings)
    launch = load(args.output / "LAUNCH.json")
    if launch["plan_sha256"] != SHA(args.plan):
        raise ValueError("Launch identity changed")
    # Calculation children may only start after the supervisor has assigned the whole tree.
    gate_deadline = time.monotonic() + 30
    while not (args.output / "OWNED_JOB.json").is_file():
        if time.monotonic() >= gate_deadline:
            raise TimeoutError("Shared memory/CPU job was not established")
        time.sleep(0.05)
    base.verify_files(plan["source_sha256"])
    base.verify_files(plan["numeric_runtime_sha256"])
    base.verify_files(plan["evidence_sha256"])
    if importlib.metadata.version("numpy") != plan["numpy_version"]:
        raise ValueError("Numerical runtime version changed")
    started = launch["started_monotonic"]
    deadline = started + settings["budget_seconds"] - settings["export_reserve_seconds"]
    lock, stop = threading.Lock(), threading.Event()
    reports, seen = [], {}
    def event(action, stage="cpu_workers", **kw):
        with lock:
            with (args.output / "PROGRESS.jsonl").open("a") as stream:
                stream.write(json.dumps(dict(event=action, stage=stage, elapsed_s=time.monotonic()-started, **kw)) + "\n")
    def heartbeat():
        while not stop.wait(10):
            event("HEARTBEAT")
            for label in settings["execution_order"]:
                path = args.output / label / "PROGRESS.json"
                if path.is_file():
                    row = load(path)
                    if row != seen.get(label):
                        seen[label] = row
                        event("INPUT_PROGRESS", stage=label, **{k:v for k,v in row.items() if k not in ("event", "input", "stage")})
    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    error = None
    try:
        with ProcessPoolExecutor(max_workers=settings["workers"], mp_context=multiprocessing.get_context("spawn")) as pool:
            futures = {}
            for label in settings["execution_order"]:
                event("INPUT_SUBMITTED", stage=label)
                future = pool.submit(input_task, settings, plan["sources"][label], str(args.output / label), deadline)
                futures[future] = label
            for future in as_completed(futures):
                report = future.result()
                reports.append(report)
                event("INPUT_FINISHED", stage=futures[future], status=report["status"], completed=len(reports), total=3)
        base.verify_files(plan["evidence_sha256"])
        base.verify_files(plan["source_sha256"])
        base.verify_files(plan["numeric_runtime_sha256"])
    except BaseException as exc:
        error = type(exc).__name__ + ": " + str(exc)
        (args.output / "ERROR.log").write_text(traceback.format_exc())
    finally:
        stop.set()
        thread.join(timeout=12)
    status = "failed" if error else "completed_with_input_or_time_blockers" if any(r["status"].startswith(("failed", "incomplete")) for r in reports) else "completed_synthetic_repair_validation"
    SAVE(args.output / "SUMMARY.json", dict(status=status, error=error, inputs=sorted(reports,key=lambda r: settings["execution_order"].index(r["input"])),
        elapsed_s=time.monotonic()-started, model_api_calls=0, vm_launches=0,
        calculation_workers=3, numerical_threads_per_worker=1, shared_worker_memory_limit_bytes=settings["worker_memory_bytes"],
        observed_inputs_pooled=False, Step5_current_results_invented=False,
        estimator_adopted=False, study_ready=False,
        note="Inspect per-input RESULT.json. A completed grid is not a coverage/power pass; only the explicit assumed three-model roster grid sizes the proposed roster."))
    return 2 if error or status=="completed_with_input_or_time_blockers" else 0


def run(args):
    started = time.monotonic() - 60
    plan = base.sealed_plan(args.plan)
    if plan["version"] != VERSION or plan["inputs"] != str(args.inputs):
        raise ValueError("Wrong statistical plan identity")
    validate_settings(plan["settings"])
    base.verify_files(plan["source_sha256"])
    base.verify_files(plan["numeric_runtime_sha256"])
    base.verify_files(plan["evidence_sha256"])
    if base.screen.active_qemu():
        raise RuntimeError("A guest is active; do not overlap workloads")
    allowed = (args.inputs / "data/tier0-statistical-repair/runs").resolve()
    out = args.output.resolve()
    if out == allowed or not out.is_relative_to(allowed):
        raise ValueError("Output escapes statistical-run namespace")
    out.mkdir(parents=True, exist_ok=True)
    if any(p.name not in ("CONSOLE.log", "STDERR.log", "PROCESS.json") for p in out.iterdir()):
        raise ValueError("Output already used")
    allowed.mkdir(parents=True, exist_ok=True)
    import msvcrt
    from statistical_repair_limits import CalculationJob

    active = open(allowed / "ACTIVE.lock", "a+b")
    if active.seek(0, 2)==0:
        active.write(b"0")
        active.flush()
    active.seek(0)
    msvcrt.locking(active.fileno(), msvcrt.LK_NBLCK, 1)
    allowance = allowed / "ALLOWANCE.json"
    claimed, job, process = False, None, None
    try:
        with allowance.open("x") as stream:
            json.dump(dict(version=VERSION,status="claimed",plan_sha256=SHA(args.plan),owner_output=str(out),cap_s=10800),stream)
        claimed = True
        SAVE(out / "INTAKE.json", dict(sources=plan["sources"],sha256=plan["evidence_sha256"]))
        SAVE(out / "LAUNCH.json",dict(plan_sha256=SHA(args.plan),cap_s=10800,started_monotonic=started))
        snapshot=out / "source"
        snapshot.mkdir()
        for source,digest in plan["source_sha256"].items():
            dest=snapshot / Path(source).name
            shutil.copyfile(source,dest)
            if SHA(dest)!=digest:
                raise ValueError("Source changed during snapshot")
        shutil.copyfile(args.plan,out / "PLAN.json")
        shutil.copyfile(args.plan.with_suffix(".sha256"),out / "PLAN.sha256")
        job=CalculationJob(plan["settings"]["worker_memory_bytes"],10800,3)
        env={k:os.environ[k] for k in ("SYSTEMROOT","WINDIR","TEMP","TMP") if k in os.environ}
        env.update(OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1")
        with (out / "WORKER_CONSOLE.log").open("wb") as stdout,(out / "WORKER_STDERR.log").open("wb") as stderr:
            process=subprocess.Popen([sys.executable,"-B","-u",str(snapshot / "statistical_repair.py"),"--worker","--inputs",str(args.inputs),"--plan",str(out / "PLAN.json"),"--output",str(out)],env=env,stdout=stdout,stderr=stderr,creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        try:
            job.assign(process)
        except BaseException:
            subprocess.run(["taskkill.exe","/PID",str(process.pid),"/T","/F"],capture_output=True,timeout=20)
            raise
        SAVE(out / "OWNED_JOB.json",dict(pid=process.pid,shared_memory_bytes=1610612736,calculation_workers=3))
        pressure=None
        while process.poll() is None:
            memory=base.screen.system_memory()
            low=min(memory["available"],memory["commit_limit"]-memory["committed"])<256*1024**2
            pressure=(pressure or time.monotonic()) if low else None
            elapsed=time.monotonic()-started
            if elapsed>=10800 or (pressure and time.monotonic()-pressure>=5):
                reason="hard_cap_reached" if elapsed>=10800 else "host_memory_pressure_stop"
                job.close()
                process.wait(timeout=20)
                SAVE(out / "SUMMARY.json",dict(status=reason,elapsed_s=elapsed,partial_evidence_preserved=True,model_api_calls=0,vm_launches=0,study_ready=False))
                return 2
            time.sleep(1)
        if not (out / "SUMMARY.json").exists():
            SAVE(out / "SUMMARY.json",dict(status="worker_exited_early",returncode=process.returncode,partial_evidence_preserved=True,study_ready=False))
        return process.returncode
    except BaseException as exc:
        if claimed and not (out / "SUMMARY.json").exists():
            SAVE(out / "SUMMARY.json",dict(status="initialization_failed",error=type(exc).__name__+": "+str(exc),study_ready=False))
        raise
    finally:
        peak = None
        if job:
            try:
                if job.handle:
                    peak = job.peak_committed_bytes()
            finally:
                job.close()
        if process is not None and process.poll() is None:
            process.wait(timeout=20)
        if claimed:
            clock=dict(status=load(out / "SUMMARY.json")["status"] if (out / "SUMMARY.json").exists() else "initialization_failed",cap_s=10800,elapsed_s=time.monotonic()-started,owner_output=str(out),original_budget_reset=False,shared_peak_committed_bytes=peak)
            SAVE(allowance,clock)
            SAVE(out / "SUPERVISOR_CLOCK.json",clock)
        active.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group(required=True)
    for name in ("prepare","run","worker"):
        modes.add_argument("--"+name,action="store_true")
    parser.add_argument("--inputs",type=Path,default=ROOT)
    parser.add_argument("--plan",type=Path)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    args.inputs=args.inputs.resolve()
    args.plan=args.plan or args.inputs / PLAN
    if not args.prepare and args.output is None:
        parser.error("--output required for run/worker")
    try:
        if args.prepare:
            return prepare(args) or 0
        if args.worker:
            return worker(args)
        return run(args)
    except BaseException as exc:
        if args.output and args.output.exists():
            (args.output / "RUNNER_ERROR.log").write_text(traceback.format_exc())
            if not (args.output / "SUMMARY.json").exists():
                SAVE(args.output / "SUMMARY.json",dict(status="statistics_stopped",error=type(exc).__name__+": "+str(exc),study_ready=False))
        print(type(exc).__name__+": "+str(exc),flush=True)
        return 2


if __name__=="__main__":
    sys.exit(main())
