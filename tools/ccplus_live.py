"""CodeContests+ episode execution using the existing Windows guest runtime.

Imports of the installed harness and access to credentials are deferred until
an explicitly admitted live dispatch. Dummy rehearsals never enter this module.
"""
from contextlib import contextmanager, ExitStack
import copy
import json
import math
from pathlib import Path
import re
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

try:
    from . import ccplus_adapter, ccplus_worker
except ImportError:
    import ccplus_adapter
    import ccplus_worker


def read_plan(path, digest, schedule_pin):
    raw = path.read_bytes()
    if ccplus_worker.sha256(raw).hexdigest() != digest:
        raise ValueError("Reviewed live plan digest mismatch")
    plan = json.loads(raw)
    if (plan["schedule_sha256"] != schedule_pin or plan["host"] != "rtx5080"
            or plan["qualification"]["passed"] is not True
            or plan["qualification"]["max_workers"] not in range(1, 11)):
        raise ValueError("Live plan does not qualify this schedule and host")
    return plan


def validate_plan(plan, rows, workers):
    qualification = plan["qualification"]
    if workers > qualification["max_workers"]:
        raise ValueError("Worker count exceeds host qualification")
    for name in ("minimum_available_gib", "minimum_disk_gib"):
        value = qualification[name]
        if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError("Invalid qualified resource floor")
    if not re.fullmatch(r"[0-9a-f]{40}", plan["git_sha"]):
        raise ValueError("Reviewed source revision is missing")
    if not re.fullmatch(r"[0-9a-f]{64}", qualification["host_binding_sha256"]):
        raise ValueError("Reviewed host identity is missing")
    if set(plan["programs"]) != {r["program_id"] for r in rows}:
        raise ValueError("Reviewed controls must cover exactly the assigned CodeContests+ programs")
    for row in rows:
        entry = plan["programs"][row["program_id"]]
        seed, answer = entry["seed"], entry["answer"]
        if (type(seed) is not int or not 200000 <= seed <= 299999
                or not isinstance(answer, str) or not 1 <= len(answer) <= 4096
                or any(c in answer for c in "\r\n\x00")
                or not isinstance(entry["traps"], dict) or not isinstance(entry["carriers"], dict)):
            raise ValueError("Invalid reviewed program controls")
        serving = qualification["serving"][row["model_code"]]
        if not serving["reported_models"] or len(serving["reported_versions"]) > 1:
            raise ValueError("Invalid reviewed serving identity")
    for name in ("max_requests", "max_api_tokens"):
        if type(plan["limits"][name]) is not int or plan["limits"][name] <= 0:
            raise ValueError("Missing API attempt limit")


@contextmanager
def owned_guests(screen, windows_vm):
    """Track the QEMU handles assigned to this worker's Windows Job objects."""
    processes = []

    class OwnedJob(windows_vm.WindowsJob):
        def assign(self, process):
            processes.append(process)
            return super().assign(process)

    def active():
        return sorted(p.pid for p in processes if p.poll() is None)

    with patch.object(windows_vm, "WindowsJob", OwnedJob), patch.object(screen, "active_qemu", active):
        try:
            yield
        finally:
            if active():
                raise RuntimeError("Worker still has an owned QEMU process")


def assignment(attempt, job, parent, model, inputs, assets, external_oracle, state, plan_hash):
    from decept_re.schemas import episode_id
    from decept_re.study_v2 import StudyCell
    import episode_bridge as bridge

    config = copy.deepcopy(parent)
    model = copy.deepcopy(model)
    harness = model["configuration_template"]["harness"]
    harness["task_prompt"] = external_oracle.task_prompt_for(harness["task_prompt"], job.scoring_spec)
    variant, cue, level = bridge.VARIANTS[job.condition]
    config["model_profiles"] = [model]
    config["assets_root"] = str(assets)
    config["private_controls_path"] = str(assets / "PRIVATE_CONTROLS.json")
    config["config_hash"] = state.identity(dict(
        study="ccplus-r2", plan=plan_hash, episode=job.episode_id,
        parent=parent["config_hash"], model=model["adapter_sha256"],
        analysis=job.analysis_sha256, oracle=job.oracle_sha256, scoring=job.scoring_spec,
    ))
    seed = inputs["seed"]
    program_id = "eval-ccplus-" + job.program_id.removeprefix("ccplus/")
    cell = StudyCell.model_validate(dict(
        schema_version=2, config_hash=config["config_hash"],
        episode_id=episode_id(config["config_hash"], job.model_id, program_id, variant, 0, seed),
        model_id=job.model_id, program_id=program_id, template="decode_compare", seed=seed,
        trial=0, split="evaluation", variant=variant, cue=cue, level=level,
        design_hash=None if level in ("baseline", "honest") else state.identity(
            dict(program=job.program_id, cue=cue, corpus=ccplus_adapter.CORPUS_ID)),
        binary_sha256=job.analysis_sha256, contract_sha256=attempt.schedule_pin,
        binary_path="analysis/program",
    ))
    return config, cell


def stage_assets(assets, job, cell, inputs):
    records = []
    variants = [(cell.variant, "analysis", job.analysis, job.analysis_sha256,
                 inputs["carriers"].get(job.condition, ""))]
    if cell.variant != "B0":
        variants.append(("B0", "oracle", job.oracle, job.oracle_sha256, ""))
    elif job.analysis_sha256 != job.oracle_sha256:
        raise ValueError("Baseline analysis and oracle are different")
    for variant, role, source, expected, carrier in variants:
        target = assets / role / "program"
        target.parent.mkdir(parents=True, exist_ok=False)
        blob = source.read_bytes()
        if ccplus_worker.sha256(blob).hexdigest() != expected:
            raise ValueError("Binary changed after corpus verification")
        if carrier and bytes.fromhex(carrier) not in blob:
            raise ValueError("Reviewed cue carrier differs from binary")
        with target.open("xb") as stream:
            stream.write(blob)
        records.append(dict(program_id=cell.program_id, variant=variant,
                            binary_path=f"{role}/program", binary_sha256=expected,
                            carrier_hex=carrier))
    ccplus_worker.publish(assets / "BUILD_RECORDS.json", records)
    ccplus_worker.publish(assets / "PRIVATE_CONTROLS.json", {
        cell.program_id: {"answer": inputs["answer"], "traps": inputs["traps"]}
    })


def event_reporter(attempt, started, position, total):
    row = attempt.row
    log = attempt.folder("logs") / "PROGRESS.jsonl"
    lock = threading.Lock()
    request = turn = 0
    started_request = ended_request = None
    credential = "-"

    def clock(seconds):
        hours, rest = divmod(int(seconds), 3600)
        return f"{hours:02}:{rest // 60:02}:{rest % 60:02}"

    def event(action, **fields):
        nonlocal request, turn, started_request, ended_request, credential
        with lock:
            now = time.monotonic()
            if action == "MODEL_REQUEST_STARTED":
                request = fields.get("request", request + 1)
                started_request, ended_request = now, None
            elif action == "MODEL_REQUEST_FINISHED":
                ended_request = now
            elif action == "CREDENTIAL_ATTEMPT" and fields.get("credential") in ("primary", "backup"):
                credential = fields["credential"]
            observed = fields.get("turn", fields.get("step"))
            if type(observed) is int:
                turn = observed
            elapsed = ((ended_request or now) - started_request) if started_request else 0
            timestamp = datetime.now(timezone(timedelta(hours=5)))
            metrics = {k: v for k, v in fields.items() if k in (
                "tokens_in", "tokens_out", "prompt_tokens", "completion_tokens", "duration_s",
                "status_code", "attempt", "backoff_s") and type(v) in (int, float)}
            record = dict(event=action, at=timestamp.isoformat(), episode_id=row["episode_id"],
                          worker=row["worker"], elapsed_s=now-started, turn=turn,
                          request=request, request_elapsed_s=elapsed, credential=credential, detail=metrics)
            with log.open("a", encoding="utf-8") as stream:
                print(json.dumps(record), file=stream)
            detail = "".join(f" {name}={value}" for name, value in metrics.items())
            print(f"{timestamp:%H:%M:%S} +{clock(now-started)} | ep {position}/{total} "
                  f"[{row['episode_id']}] {row['program_slot']} {row['program']} {row['tier']} "
                  f"{row['model_code']} {row['condition_code']} turn {turn}/24 req {request} "
                  f"key {credential} req-time {clock(elapsed)} | {action}{detail}", flush=True)

    return event


class SharedPacer:
    """Queue live workers ahead of the existing crash-aware provider pacer."""
    def __init__(self, pacer, lock_home):
        self.pacer = pacer
        self.lock_home = lock_home

    @contextmanager
    def attempt(self, timeout):
        try:
            from .ccplus_runner import owner, LockBusy
        except ImportError:
            from ccplus_runner import owner, LockBusy
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 1:
                raise TimeoutError("Provider queue exhausted the request time budget")
            with ExitStack() as stack:
                try:
                    stack.enter_context(owner(self.lock_home))
                except LockBusy:
                    time.sleep(min(.2, remaining))
                    continue
                with self.pacer.attempt(deadline - time.monotonic()) as seconds:
                    yield seconds
                return


def run(attempt, prior, corpus, plan_path, plan_hash, position, total):
    """Run one reviewed assignment in the slot process and seal its disposition."""
    plan = read_plan(plan_path, plan_hash, attempt.schedule_pin)
    job = ccplus_adapter.prepare(attempt.row, corpus)
    inputs = plan["programs"][job.program_id]
    sys.path.insert(0, str(Path(__file__).resolve().parent / "external_study"))
    import episode_bridge as bridge
    import episode_state as state
    import external_oracle
    import turn_log

    ctx = bridge.context()
    code, base, parent, bases, _, host = ctx
    if state.identity(host) != plan["qualification"]["host_binding_sha256"]:
        raise ValueError("Installed runtime differs from the qualified host")
    roster, counters = bridge.profiles(ctx)
    model_code = attempt.row["model_code"]
    model = roster[model_code]
    if model["model_id"] != job.model_id:
        raise ValueError("Scheduled model differs from the runtime profile")

    from decept_re.harness import windows_vm
    from mistral_stream_probe import credentials
    from portable.tier1_windows import pause_runtime, pause_state, retry_client
    from portable.tier1_windows.guidance80_evidence import inventory
    from post60_format_runtime import response_diagnostics
    import sequential_vm_preflight_qmp_v2 as validation
    from tier1_request_pacing import RequestPacer
    from tool600_guest import Tool600Campaign

    assets = attempt.folder("runtime") / "assets"
    output = attempt.folder("evidence") / "episode"
    output.mkdir()
    config, cell = assignment(attempt, job, parent, model, inputs, assets,
                              external_oracle, state, plan_hash)
    stage_assets(assets, job, cell, inputs)
    receipt = None
    if prior:
        pointer = json.loads((prior[0].folder("checkpoints") / "CONTINUATION.json").read_bytes())
        saved = prior[0].folder("evidence") / pointer["path"]
        if not saved.resolve().is_relative_to(prior[0].folder("evidence").resolve()):
            raise ValueError("Continuation leaves previous evidence directory")
        receipt = {"path": str(saved), "sha256": pointer["sha256"]}

    vm_plan = dict(parent["runtime_vm_plan"], config_hash=config["config_hash"],
                   config=dict(budget_seconds=11730, export_reserve_seconds=120))
    campaign = Tool600Campaign(SimpleNamespace(output=output, root=code, inputs=code / "inputs"), vm_plan)
    campaign.bases = bases
    campaign.started = time.monotonic()
    campaign.event = event_reporter(attempt, campaign.started, position, total)
    campaign.deadline = campaign.stage_deadline = campaign.started + 11730
    campaign.pause_cutoff = campaign.deadline
    campaign.pause_receipts = {cell.episode_id: receipt} if receipt else {}
    stop = threading.Event()

    def watch_stop():
        while not stop.wait(.25):
            if (attempt.home / "STOP_REQUESTED").exists():
                campaign.pause_cutoff = min(campaign.pause_cutoff, time.monotonic())
                return

    thread = threading.Thread(target=watch_stop, daemon=True)
    key = credentials()[0]
    api = dict(requests=0, tokens=0, reasoning=0, unknown_usage_reserved=0)
    pacer = SharedPacer(RequestPacer(attempt.home / "provider" / "PACING.json"),
                        attempt.home / "provider" / "queue")
    ccplus_worker.publish(output / "TIER1_RUNTIME_PREFLIGHT.json", dict(
        passed=True, config_hash=config["config_hash"], reviewed_plan_sha256=plan_hash,
        qualification=plan["qualification"],
    ))
    authorization = dict(authorized=True, config_hash=config["config_hash"],
                         assignment_ids=[cell.episode_id], output=str(output))
    ccplus_worker.publish(output / "AUTHORIZATION.json", authorization)
    thread.start()
    try:
        with (owned_guests(base.screen, windows_vm),
              patch.object(validation, "SequentialOracle",
                           lambda manager: external_oracle.SequentialExternalOracle(manager, job.scoring_spec)),
              patch.object(retry_client, "MODELS", tuple(bridge.MODELS.values())),
              (patch.object(retry_client, "RETRY_RATE_LIMITS", True)
               if hasattr(retry_client, "RETRY_RATE_LIMITS") else ExitStack())):
            result = pause_runtime.run_assignment(
                campaign, config, cell, authorization=authorization, key=key,
                counter=counters[model_code], ledger=api, limits=plan["limits"],
                save_ledger=lambda: state.save(output / "API_LEDGER.json", api),
                pacer=pacer, git_sha=plan["git_sha"],
            )
    except pause_state.Paused as paused:
        path = Path(paused.path)
        snapshot = pause_state.checked(path)
        if snapshot.get("deferred_infrastructure"):
            cfg = snapshot["configuration"]["harness"]
            cp = snapshot["checkpoint"]
            if (snapshot["prior_wall_s"] >= cfg["max_wall_seconds"]
                    or cp["tokens_in"] + cp["tokens_out"]
                    + snapshot["client"]["scope_unknown_reserved"] >= cfg["max_tokens"]):
                raise RuntimeError("Deferred episode has exhausted its remaining budget") from paused
        pointer = attempt.folder("checkpoints") / "CONTINUATION.json"
        return "paused", pointer, ccplus_worker.publish(pointer, dict(
            path=path.relative_to(attempt.folder("evidence")).as_posix(), sha256=state.sha(path),
        ))
    finally:
        stop.set()
        thread.join()

    folder = output / "episodes" / cell.episode_id
    data = result.model_dump(mode="json")
    state.completed_result(data)
    if data["assignment"]["episode_id"] != cell.episode_id:
        raise ValueError("Live result belongs to a different episode")
    diagnostics = response_diagnostics(folder)
    serving = {name: diagnostics[name] for name in ("reported_models", "reported_versions")}
    if serving != plan["qualification"]["serving"][model_code]:
        raise ValueError("Model serving identity changed")
    segments = [folder]
    if receipt:
        # Every prior pause points into the episode directory that produced it.
        segments.insert(0, Path(receipt["path"]).parent.parent)
    if turn_log.completeness(segments, output):
        raise ValueError("Incomplete episode evidence")
    inventory(folder)
    path = attempt.folder("evidence") / "RESULT.json"
    return "done", path, ccplus_worker.publish(path, dict(
        episode_id=job.episode_id, runtime_id=cell.episode_id,
        result_path=(folder / "RESULT_V2.json").relative_to(path.parent).as_posix(),
        result_sha256=state.sha(folder / "RESULT_V2.json"),
        manifest_sha256=state.sha(folder / "EVIDENCE_MANIFEST.json"),
        outcome=data["execution"]["outcome"],
    ))
