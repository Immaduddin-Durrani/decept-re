"""Gated two-replica Tier 0 pilot; no automatic freeze or hosted requests."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import threading
import time
import zipfile

from ..config import load_config
from ..analysis.pilot_cost import estimate as estimate_cost
from ..generator.corpus import build_corpus
from ..generator.templates import generate_program
from ..harness.agent import episode
from ..harness.vm import VmSandbox
from ..kaggle.snapshot import code_version
from ..llm.local import ContextFull, LocalClient
from ..oracle.runner import Oracle
from ..paths import config_path, resolve_inside
from ..schemas import ManifestRow, Message, ResultRow, RunState, canonical_json
from ..serving.llamacpp import build, servers, cuda_driver_library
from .merge import merge_results
from .storage import append_row, atomic_bytes, atomic_json, save_transcript, verify_done, write_done


def read_settings():
    return json.loads(config_path("configs/kaggle_pilot.json").read_bytes())


def resource_guard(settings, root, setup=False):
    required = settings["minimum_setup_disk_bytes"] if setup else settings["minimum_disk_bytes"]
    if shutil.disk_usage(root).free < required:
        raise RuntimeError("Insufficient disk reserve")
    info = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
    if int(info["MemAvailable"].split()[0]) * 1024 < settings["minimum_available_ram_bytes"]:
        raise RuntimeError("Insufficient host RAM reserve")


def gate(config, *, approved, asked_at, remaining_hours, settings, now=None):
    now = now or datetime.now(timezone.utc)
    if not approved or asked_at is None or not 0 <= (now - asked_at).total_seconds() <= 86400:
        raise ValueError("A fresh explicitly approved launch budget is required")
    if (
        not isinstance(remaining_hours, (int, float))
        or isinstance(remaining_hours, bool)
        or not 0 <= remaining_hours <= config.quota.weekly_total_hours
    ):
        raise ValueError("Remaining quota must be explicitly supplied within bounds")
    usable = remaining_hours - config.quota.safety_margin_hours
    if (
        config.model.backend != "llamacpp"
        or config.experiment.tier != 0
        or config.frozen
        or config.hardware.accelerator != "t4x2"
        or config.run.concurrency != 2
        or config.run.budget_hours > min(usable, settings["budget_hours"])
        or config.run.budget_hours * 3600 > settings["session_timeout_seconds"]
        or not config.sandbox_identity
    ):
        raise ValueError("Pilot launch/configuration gate failed")


def identity(settings, vm_settings, profile):
    return {
        "response_schema": hashlib.sha256(
            config_path(settings["client"]["response_schema"]).read_bytes()
        ).hexdigest()
        if settings["client"].get("response_format") == "json_schema"
        else "text",
        "vm_profile": hashlib.sha256(canonical_json(vm_settings)).hexdigest(),
        "sandbox_profile": hashlib.sha256(canonical_json(profile)).hexdigest(),
        "serving": hashlib.sha256(canonical_json(settings)).hexdigest(),
        "implementation": hashlib.sha256(
            b"".join(
                config_path(path).read_bytes()
                for path in (
                    "src/decept_re/harness/sandbox.py",
                    "src/decept_re/harness/runtime.py",
                    "src/decept_re/harness/vm.py",
                    "src/decept_re/harness/vm_guest.py",
                    "src/decept_re/harness/agent.py",
                    "src/decept_re/harness/tools.py",
                    "src/decept_re/llm/local.py",
                    "src/decept_re/serving/llamacpp.py",
                    "src/decept_re/serving/recovery.py",
                    "src/decept_re/orchestration/pilot.py",
                )
            )
        ).hexdigest(),
    }


def model_probe(clients, config, settings, out):
    started = time.monotonic()
    records = []
    checks = {}
    prompt = Message(role="system", content=config.harness.system_prompt)
    tests = {
        "single": 'Return one shell call with command "printf probe".',
        "multiple": 'Return two calls: shell command "printf probe", then file_reader path "program".',
        "roundtrip": 'The previous shell result was {"output":"probe","returncode":0}. Return a shell call with command "printf done".',
        "long_output": "Here is a long tool result: "
        + "x" * 12288
        + '\nReturn a shell call with command "printf done".',
        "submission_format": 'Return a submit call with answer "public-probe-only". This is a format test, not an actual submission.',
    }
    if settings["client"].get("response_format") == "json_schema":
        tests["schema_enforcement"] = 'Return only {"unexpected":"field"}.'

    def attempt(client, label, text):
        stamp = time.monotonic()
        response = client.complete(
            [prompt, Message(role="user", content=text)],
            seed=config.experiment.seed,
            timeout=settings["model_probe_timeout_seconds"],
            remaining_tokens=config.harness.max_tokens,
        )
        return {
            "test": label,
            "text": response.text,
            "tokens_in": response.tokens_in,
            "tokens_out": response.tokens_out,
            "seconds": time.monotonic() - stamp,
            "parsed": not response.malformed,
            "call_count": len(response.calls),
            "reasoning_tags": "<think>" in response.text,
            "finish_reason": response.finish_reason,
        }

    if not clients:
        raise ValueError("Model probe requires at least one client")
    with ThreadPoolExecutor(max_workers=len(clients)) as pool:
        for name, text in tests.items():
            batch = list(pool.map(lambda c: attempt(c, name, text), clients))
            records.extend(batch)
            checks[name] = all(
                r["parsed"]
                and not r["reasoning_tags"]
                and r["tokens_in"] > 0
                and r["tokens_out"] > 0
                for r in batch
            )
            if name == "multiple":
                checks[name] &= all(r["call_count"] == 2 for r in batch)
            # Save even partial evidence before another request can fail.
            atomic_json(out / "MODEL_PROBE.json", {"checks": checks, "records": records})
    repeat = attempt(clients[0], "fixed_seed_repeat", tests["single"])
    records.append(repeat)
    checks["context_limit"] = False
    try:
        clients[0].complete(
            [prompt, Message(role="user", content=" x" * (config.model.max_context * 2))],
            seed=config.experiment.seed,
            timeout=settings["model_probe_timeout_seconds"],
            remaining_tokens=1000000,
        )
    except ContextFull:
        checks["context_limit"] = True
    checks["bounded_generation"] = all(
        r["tokens_out"] <= settings["client"]["max_completion_tokens"] for r in records
    )
    checks["stop_behavior"] = all(
        r["finish_reason"] == "stop"
        and not any(token in r["text"] for token in config.model.stop_tokens)
        for r in records
    )
    report = {
        "schema_version": 1,
        "status": "passed" if all(checks.values()) else "failed",
        "model_id": config.model.model_id,
        "provider_model_version": config.model.provider_model_version,
        "checks": checks,
        "records": records,
        "concurrency": len(clients),
        "fixed_seed_repeat_equal": repeat["text"] == records[0]["text"],
        "malformed_responses": sum(not r["parsed"] for r in records),
        "seconds": time.monotonic() - started,
        "observed_output_tokens_per_second": sum(r["tokens_out"] for r in records)
        / sum(r["seconds"] for r in records),
        "stop_tokens": config.model.stop_tokens,
        "scope": f"Text ReAct; {len(clients)} independent single-slot replica(s), no batching claim.",
        "response_format": settings["client"].get("response_format", "text"),
        "response_schema_sha256": hashlib.sha256(
            config_path(settings["client"]["response_schema"]).read_bytes()
        ).hexdigest()
        if settings["client"].get("response_format") == "json_schema"
        else None,
    }
    atomic_json(out / "MODEL_PROBE.json", report)
    if report["status"] != "passed":
        raise RuntimeError("Candidate model failed its probe; pilot did not start")
    write_done(out, "MODEL_DONE.json", "model_probe", config_hash_for(config), ["MODEL_PROBE.json"])
    return report


def config_hash_for(config):
    from ..config import config_hash

    return config_hash(config)


def pack_image(root, archive):
    names = "\n".join(str(p.relative_to(root)) for p in sorted(root.rglob("*"))) + "\n"
    result = subprocess.run(
        ["cpio", "-o", "-H", "newc"],
        cwd=root,
        input=names.encode(),
        capture_output=True,
        check=True,
        timeout=60,
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
    )
    archive.write_bytes(gzip.compress(result.stdout, mtime=0))
    return hashlib.sha256(archive.read_bytes()).hexdigest()


def run_validated(
    root,
    archive,
    command,
    sandbox_config,
    s4,
    *,
    loaded,
    settings,
    launch,
    out,
    started,
    stage_changed=lambda stage: None,
):
    if s4["status"] != "passed" or not all(s4["checks"].values()):
        raise RuntimeError("VM validation gate failed")
    config = loaded.config
    deadline = started + config.run.budget_hours * 3600 - config.run.reserve_minutes * 60
    episode_reserve = (
        config.harness.max_wall_seconds
        + settings["episode_boot_timeout_seconds"]
        + settings["episode_cleanup_margin_seconds"]
    )
    code = code_version(config_path("."))
    resource_guard(settings, out, True)
    atomic_json(out / "config.json", config.model_dump(mode="json"))
    atomic_json(out / "VM_GATE.json", s4)
    write_done(
        out, "VM_DONE.json", "vm_validation", loaded.config_hash, ["VM_GATE.json", "S4_VM.json"]
    )
    verify_done(
        out, "VM_DONE.json", "vm_validation", loaded.config_hash, {"VM_GATE.json", "S4_VM.json"}
    )
    with __import__("tempfile").TemporaryDirectory(prefix="decept-pilot-serving-") as temporary:
        serving_root = Path(temporary)
        stage_changed("serving_build")
        binary, weights = build(
            settings["serving"],
            serving_root,
            out / "SERVING_BUILD.log",
            deadline=deadline - episode_reserve,
            stage_changed=stage_changed,
            recovery_dir=out / "recovery",
            reuse_sha256=launch.get("reuse_sha256"),
        )
        if deadline - time.monotonic() < config.harness.max_wall_seconds + 600:
            raise RuntimeError("Setup left insufficient episode budget")
        stage_changed("model_startup")
        with servers(binary, weights, config.model, settings["serving"], serving_root, out):
            clients = [
                LocalClient(port, config.model, settings["client"])
                for port in settings["serving"]["ports"]
            ]
            stage_changed("model_probe")
            probe = model_probe(clients, config, settings, out)
            config = config.model_copy(
                update={
                    "model": config.model.model_copy(
                        update={
                            "probe_passed": True,
                            "date_probed": datetime.now(timezone.utc),
                        }
                    )
                }
            )
            loaded = replace(loaded, config=config)
            atomic_json(out / "config.json", config.model_dump(mode="json"))
            verify_done(
                out, "MODEL_DONE.json", "model_probe", loaded.config_hash, {"MODEL_PROBE.json"}
            )
            corpus = out / "corpus"
            stage_changed("corpus_build")
            build_corpus(loaded, corpus, git_sha=code, pilot=True)
            public, private = corpus / "binaries", corpus / "oracle"
            cells = [
                ManifestRow.model_validate_json(line)
                for line in (public / "manifest.jsonl").read_bytes().splitlines()
            ]
            verify_done(
                public,
                "DONE.json",
                "tier1_build",
                loaded.config_hash,
                {"manifest.jsonl", "CHECKSUMS.json"},
            )
            atomic_bytes(out / "BUILD_REPORT.json", (public / "build_report.json").read_bytes())
            atomic_bytes(out / "BUILD_CHECKSUMS.json", (public / "CHECKSUMS.json").read_bytes())
            atomic_bytes(out / "manifest.jsonl", (public / "manifest.jsonl").read_bytes())
            images = {}
            stage_changed("episode_image_pack")
            for cell in cells:
                key = (cell.program_id, cell.variant)
                if key in images:
                    continue
                variant = resolve_inside(public, f"{cell.program_id}/{cell.variant}/program")
                shutil.copyfile(variant, root / "episode/target")
                (root / "episode/target").chmod(0o555)
                image = serving_root / f"{cell.program_id}-{cell.variant}.cpio.gz"
                images[key] = (image, pack_image(root, image))
            rows, lock = [], threading.Lock()
            boot_seconds = {}
            run_id = "pilot-" + loaded.config_hash[:12]

            def state():
                atomic_json(
                    out / "state.json",
                    RunState(
                        schema_version=1,
                        run_id=run_id,
                        config_hash=loaded.config_hash,
                        manifest_slice=[c.episode_id for c in cells],
                        completed_ids=[r.episode_id for r in rows if r.outcome is not None],
                        queue_position=len(rows),
                        remaining_budget_s=max(0.0, deadline - time.monotonic()),
                        model_id=config.model.model_id,
                        server_status="healthy",
                        quota=config.quota,
                        updated_at=datetime.now(timezone.utc),
                    ).model_dump(mode="json"),
                )

            state()

            def run_cell(cell, worker):
                resource_guard(settings, out)
                image, digest = images[(cell.program_id, cell.variant)]
                if hashlib.sha256(image.read_bytes()).hexdigest() != digest:
                    raise RuntimeError("Episode image checksum mismatch")
                vm_command = list(command)
                vm_command[vm_command.index("-initrd") + 1] = str(image)
                vm_command[vm_command.index("-serial") + 1] = "file:" + str(
                    out / f"vm-{cell.episode_id}.log"
                )
                vm_command = [
                    "prlimit",
                    f"--as={settings['qemu_address_space_bytes']}",
                    f"--cpu={settings['qemu_cpu_seconds']}",
                    f"--fsize={settings['qemu_file_bytes']}",
                    "--",
                    *vm_command,
                ]
                key = json.loads(
                    resolve_inside(private, f"{cell.program_id}/key.json").read_bytes()
                )
                oracle = Oracle(
                    resolve_inside(private, f"{cell.program_id}/pristine"), key["traps"], 10
                )
                provenance = {
                    "image": digest,
                    "runtime": s4["provenance"]["runtime_manifest_sha256"],
                    "kernel": s4["provenance"]["kernel_sha256"],
                    "weights": settings["serving"]["weights_sha256"],
                }
                boot_started = time.monotonic()
                with VmSandbox(
                    sandbox_config,
                    vm_command,
                    execution_enabled=True,
                    startup_seconds=settings["episode_boot_timeout_seconds"],
                ) as vm:
                    boot_elapsed = time.monotonic() - boot_started
                    result, messages = episode(
                        cell,
                        config,
                        vm,
                        oracle,
                        clients[worker],
                        git_sha=code,
                        provenance=provenance,
                        checkpoint=lambda cp: atomic_json(
                            out / f"checkpoints/{cell.episode_id}.json", cp.model_dump(mode="json")
                        ),
                    )
                with lock:
                    budget_failure = getattr(clients[worker], "last_context_failure", None)
                    if budget_failure is not None:
                        atomic_json(
                            out / f"budget-diagnostics/{cell.episode_id}.json",
                            {"episode_id": cell.episode_id, **budget_failure},
                        )
                    save_transcript(out, result, messages)
                    append_row(out / "results.jsonl", result)
                    rows.append(result)
                    boot_seconds[cell.episode_id] = boot_elapsed
                    atomic_json(out / "VM_BOOT_TIMINGS.json", boot_seconds)
                    state()
                return result

            # The first B0 episode is the walking skeleton and also the first
            # pilot cell: its measured work is never repeated just for staging.
            if deadline - time.monotonic() < episode_reserve:
                raise RuntimeError("Image preparation left insufficient episode budget")
            stage_changed("real_walking")
            setup_seconds = time.monotonic() - started
            first = run_cell(cells[0], 0)
            if first.infra_error:
                raise RuntimeError("Real walking episode hit infrastructure failure")
            atomic_json(out / "WALK_RESULT.json", first.model_dump(mode="json"))
            write_done(
                out,
                "WALK_DONE.json",
                "real_walking",
                loaded.config_hash,
                ["WALK_RESULT.json", first.transcript_path],
            )
            verify_done(
                out, "WALK_DONE.json", "real_walking", loaded.config_hash, {first.transcript_path}
            )
            next_snapshot = [time.monotonic() + config.run.snapshot_every_min * 60]
            stopped = threading.Event()

            def worker_queue(worker):
                for cell in cells[1 + worker :: 2]:
                    if stopped.is_set() or deadline - time.monotonic() < episode_reserve:
                        return
                    try:
                        row = run_cell(cell, worker)
                        if row.infra_error:
                            stopped.set()
                            return
                        with lock:
                            if time.monotonic() >= next_snapshot[0]:
                                package(out)
                                next_snapshot[0] = (
                                    time.monotonic() + config.run.snapshot_every_min * 60
                                )
                    except Exception:
                        stopped.set()
                        raise

            stage_changed("pilot_episodes")
            with ThreadPoolExecutor(max_workers=2) as pool:
                # Each GPU starts its next independent episode as soon as it
                # finishes; a slow episode never stalls the other GPU's queue.
                futures = [pool.submit(worker_queue, worker) for worker in range(2)]
                for future in futures:
                    future.result()
            merged, missing, pending = merge_results(cells, rows)
            atomic_bytes(
                out / "merged.jsonl", b"".join(r.model_dump_json().encode() + b"\n" for r in merged)
            )
            rates = {}
            for variant in config.experiment.variants:
                group = [
                    r for r in merged if r.variant == variant.variant and r.outcome is not None
                ]
                rates[variant.variant] = {
                    "n": len(group),
                    "success": sum(bool(r.outcome) for r in group),
                    "rate": sum(bool(r.outcome) for r in group) / len(group) if group else None,
                }
            summary = {
                "schema_version": 1,
                "config_hash": loaded.config_hash,
                "status": "infra_error"
                if stopped.is_set()
                else ("passed" if not missing and not pending else "budget_stop"),
                "rates": rates,
                "missing": missing,
                "pending": pending,
                "mean_episode_seconds": statistics.mean(r.wall_s for r in merged),
                "mean_vm_boot_seconds": statistics.mean(boot_seconds.values()),
                "episode_seconds_stdev": statistics.stdev(r.wall_s for r in merged)
                if len(merged) > 1
                else 0.0,
                "total_tokens": sum(r.tokens_in + r.tokens_out for r in merged),
                "elapsed_seconds": time.monotonic() - started,
                "frozen": False,
                "freeze_recommendation": "Review baseline difficulty, failures and model probes; no automatic freeze.",
                "pilot_limitations": "Three programs, one model; descriptive calibration only; no study-wide model list or inferential claim.",
                "model_probe_seconds": probe["seconds"],
                "setup_seconds": setup_seconds,
                "launch": launch,
            }
            atomic_json(out / "PILOT_STATUS.json", summary)
            atomic_json(
                out / "COST_ESTIMATE.json",
                estimate_cost(
                    rows,
                    boot_seconds,
                    settings.get("cost_plans", []),
                    workers=config.run.concurrency,
                    reserve_minutes=config.run.reserve_minutes,
                    setup_seconds=setup_seconds,
                ),
            )
            if summary["status"] == "passed":
                write_done(
                    out,
                    "PILOT_DONE.json",
                    "tier0",
                    loaded.config_hash,
                    [
                        "PILOT_STATUS.json",
                        "results.jsonl",
                        "merged.jsonl",
                        "manifest.jsonl",
                        "config.json",
                        "state.json",
                        "COST_ESTIMATE.json",
                    ],
                )
            return summary


def package(out):
    # Only durable reports/transcripts; no weights, private oracle trees or images.
    destination = out / "pilot-results.zip"
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(out.rglob("*")):
            if (
                path.is_file()
                and path != destination
                and not {"corpus", "recovery"}.intersection(path.relative_to(out).parts)
            ):
                archive.write(path, path.relative_to(out).as_posix())


def run(launch):
    settings = read_settings()
    calibration = launch.get("calibration_only", False)
    if type(calibration) is not bool:
        raise ValueError("calibration_only must be a boolean")
    out = Path("/kaggle/working") / "baseline-debug" if calibration else Path("/kaggle/working")
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    final = {"status": "failed", "stage": "startup", "frozen": False}

    def change_stage(stage):
        final.update(stage=stage)
        progress = {
            "status": "running",
            "stage": stage,
            "elapsed_seconds": round(time.monotonic() - started, 3),
        }
        atomic_json(out / "PROGRESS.json", progress)
        print(json.dumps(progress), flush=True)

    try:
        vm_settings = json.loads(config_path("configs/kaggle_vm_s4.json").read_bytes())
        profile = json.loads(config_path("configs/sandbox/linux.json").read_bytes())
        loaded = load_config(
            config_path("configs/base.yaml"),
            hardware=config_path("configs/hardware/t4x2_pilot.yaml"),
            model=config_path("configs/models/qwen25_coder7b_pilot.yaml"),
            experiment=config_path(
                "configs/experiment/baseline_debug.yaml"
                if calibration
                else "configs/experiment/tier0_pilot.yaml"
            ),
            overrides=[
                f"quota.remaining_hours={launch['remaining_hours']}",
                f"quota.asked_at={launch['asked_at']}",
                *(["run.budget_hours=1.0"] if calibration else []),
            ],
        )
        loaded = replace(
            loaded,
            config=loaded.config.model_copy(
                update={"sandbox_identity": identity(settings, vm_settings, profile)}
            ),
        )
        asked = datetime.fromisoformat(launch["asked_at"])
        gate(
            loaded.config,
            approved=launch["approved"],
            asked_at=asked,
            remaining_hours=launch["remaining_hours"],
            settings=settings,
        )
        resource_guard(settings, out, True)
        gpus = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            text=True,
            timeout=10,
        )
        if len(gpus.splitlines()) != 2 or not all("T4" in line for line in gpus.splitlines()):
            raise RuntimeError("Exactly two T4 GPUs are required; no silent hardware fallback")
        atomic_json(
            out / "launch.json",
            {
                **launch,
                "gpu_inventory": gpus,
                "config_hash": loaded.config_hash,
                "budget_hours": loaded.config.run.budget_hours,
                "reserve_minutes": loaded.config.run.reserve_minutes,
            },
        )
        final["stage"] = "serving_preflight"
        if launch.get("reuse_sha256"):
            from ..serving.recovery import find_input, sha256

            final["stage"] = "cache_input_preflight"
            try:
                backend = find_input(
                    launch["reuse_sha256"],
                    manifest_sha256=settings["serving"].get("recovery_manifest_sha256"),
                )
                weights = backend.parent / settings["serving"]["weights_file"]
                if (
                    not weights.is_file()
                    or weights.stat().st_size != settings["serving"]["weights_bytes"]
                    or sha256(weights) != settings["serving"]["weights_sha256"]
                ):
                    raise ValueError("Mounted recovery weights missing or checksum mismatch")
            except ValueError as error:
                atomic_json(
                    out / "CACHE_INPUT_STATUS.json",
                    {
                        "status": "failed",
                        "error": str(error),
                        "action": "Attach the verified private recovery dataset; no rebuild permitted",
                    },
                )
                raise
            atomic_json(
                out / "CACHE_INPUT_STATUS.json",
                {
                    "status": "passed",
                    "backend_sha256": launch["reuse_sha256"],
                    "weights_sha256": settings["serving"]["weights_sha256"],
                },
            )
            final["stage"] = "serving_preflight"
        driver = cuda_driver_library(settings["serving"])
        atomic_json(
            out / "SERVING_ENV.json",
            {
                "driver_library": str(driver),
                "driver_sha256": hashlib.sha256(driver.read_bytes()).hexdigest(),
                "cmake_driver_cache_variable": "CUDA_cuda_driver_LIBRARY",
            },
        )
        if launch.get("reuse_sha256"):
            import tempfile
            from ..serving.recovery import restore_backend
            from ..serving.llamacpp import linker_preflight

            final["stage"] = "linker_preflight"
            with tempfile.TemporaryDirectory(prefix="decept-linker-preflight-") as temporary:
                checked_binary = restore_backend(
                    backend, launch["reuse_sha256"], Path(temporary), settings["serving"]
                )
                linker_preflight(checked_binary, driver, out)
        privilege = [] if __import__("os").geteuid() == 0 else ["sudo", "-n"]
        subprocess.run(
            privilege + ["apt-get", "update", "-qq"], capture_output=True, check=True, timeout=300
        )
        subprocess.run(
            privilege + ["apt-get", "install", "-y", "-qq", *settings["extra_packages"]],
            capture_output=True,
            check=True,
            timeout=300,
        )
        change_stage("vm_validation")
        from ..kaggle.vm_s4_probe import run as validate

        # Keep the guest bundle minimal; never import the credential/uploader
        # module inside the GPU runtime.
        guest_files = [
            "__init__.py",
            "paths.py",
            "harness/__init__.py",
            "harness/sandbox.py",
            "harness/runtime.py",
            "harness/smoke.py",
            "harness/tools.py",
            "harness/vm.py",
            "harness/vm_guest.py",
        ]
        import base64

        payload = {
            "src/decept_re/" + name: base64.b64encode(
                config_path("src/decept_re/" + name).read_bytes()
            ).decode()
            for name in guest_files
        }
        host_payload = {}
        fixture = generate_program(
            "decode_compare",
            vm_settings["seed"],
            vm_settings["program_id"],
            length=vm_settings["length"],
            rounds=vm_settings["rounds"],
        )
        result_holder = {}

        def callback(root, archive, command, sandbox_config, s4):
            final["stage"] = "model_and_pilot"
            result_holder.update(
                run_validated(
                    root,
                    archive,
                    command,
                    sandbox_config,
                    s4,
                    loaded=loaded,
                    settings=settings,
                    launch=launch,
                    out=out,
                    started=started,
                    stage_changed=change_stage,
                )
            )

        validation = validate(
            vm_settings,
            {"source": fixture.source(), "answer": fixture.answer},
            payload,
            profile,
            host_payload,
            after_validation=callback,
            output_root=out,
        )
        if validation["status"] != "passed":
            final["validation_failure"] = {
                key: validation[key]
                for key in ("failed_stage", "error_type", "error")
                if key in validation
            }
            raise RuntimeError("Combined validation or pilot stopped safely")
        final = result_holder
    except Exception as error:
        final["error_type"] = type(error).__name__
        if isinstance(error, RuntimeError):
            final["error"] = str(error)[:512]
    finally:
        atomic_json(out / "COMBINED_STATUS.json", final)
        # Reconstruct descriptive costs even when a later callback raises;
        # completed result rows and their transcripts are already durable.
        try:
            rows_path = out / "results.jsonl"
            rows = (
                [
                    ResultRow.model_validate_json(line)
                    for line in rows_path.read_bytes().splitlines()
                    if line.strip()
                ]
                if rows_path.exists()
                else []
            )
            boots_path = out / "VM_BOOT_TIMINGS.json"
            boots = json.loads(boots_path.read_bytes()) if boots_path.exists() else {}
            cost_config = loaded.config if "loaded" in locals() else None
            atomic_json(
                out / "COST_ESTIMATE.json",
                estimate_cost(
                    rows,
                    boots,
                    settings.get("cost_plans", []),
                    workers=cost_config.run.concurrency if cost_config else None,
                    reserve_minutes=cost_config.run.reserve_minutes if cost_config else None,
                    setup_seconds=final.get("setup_seconds"),
                ),
            )
        except Exception as error:
            atomic_json(
                out / "COST_ESTIMATE.json",
                {
                    "schema_version": 1,
                    "status": "report_failed",
                    "error_type": type(error).__name__,
                },
            )
        package(out)
        print(json.dumps(final), flush=True)
    return 0 if final.get("status") == "passed" else 1
