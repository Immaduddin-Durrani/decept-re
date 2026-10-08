"""Explicitly budget-approved, private, T4x2-only pilot launch."""

import argparse
import base64
from datetime import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

from ..env import load_credentials
from ..paths import config_path, credentials_file, project_root, resolve_inside
from .launcher import child_environment, verify_identity
from .snapshot import create_snapshot


def prepare(username, launch):
    with tempfile.TemporaryDirectory(prefix="decept-pilot-snapshot-") as temporary:
        archive = resolve_inside(__import__("pathlib").Path(temporary), "code.bin")
        source_sha = create_snapshot(project_root(), archive)
        blob = archive.read_bytes()
    launch = {**launch, "git_sha": source_sha}
    source = config_path("src/decept_re/kaggle/pilot_bootstrap.py").read_text()
    runner = (
        source
        + "\nraise SystemExit(start("
        + repr(base64.b64encode(blob).decode())
        + ", "
        + repr(hashlib.sha256(blob).hexdigest())
        + ", "
        + repr(launch)
        + "))\n"
    )
    digest = hashlib.sha256(runner.encode()).hexdigest()
    root = resolve_inside(config_path("data/kaggle-pilot-staging"), digest)
    root.mkdir(parents=True, exist_ok=True)
    settings = json.loads(config_path("configs/kaggle_pilot.json").read_bytes())
    metadata = {
        "id": f"{username}/decept-re-pilot-{digest[:12]}",
        "title": f"Decept RE Tier 0 pilot {digest[:12]}",
        "code_file": "runner.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": True,
        "enable_tpu": False,
        "enable_internet": True,
        "machine_shape": settings["machine_shape"],
        "dataset_sources": [],
        "kernel_sources": [launch["reuse_kernel"]] if launch.get("reuse_kernel") else [],
    }
    resolve_inside(root, "runner.py").write_bytes(runner.encode())
    resolve_inside(root, "kernel-metadata.json").write_text(json.dumps(metadata))
    return root, digest


def validate_staging(root, username, reuse_kernel=None):
    source = resolve_inside(root, "runner.py").read_bytes()
    digest = hashlib.sha256(source).hexdigest()
    metadata = json.loads(resolve_inside(root, "kernel-metadata.json").read_bytes())
    if (
        root.name != digest
        or metadata["id"] != f"{username}/decept-re-pilot-{digest[:12]}"
        or metadata["is_private"] is not True
        or metadata["enable_gpu"] is not True
        or metadata["enable_tpu"] is not False
        or metadata["machine_shape"] != "NvidiaTeslaT4"
        or metadata["code_file"] != "runner.py"
        or metadata["dataset_sources"]
        or metadata["kernel_sources"] != ([reuse_kernel] if reuse_kernel else [])
        or {p.name for p in root.iterdir()} != {"runner.py", "kernel-metadata.json"}
    ):
        raise ValueError("Private T4x2 staging gate failed")
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--remaining-hours", type=float)
    parser.add_argument("--asked-at")
    parser.add_argument("--approve-budget", action="store_true")
    parser.add_argument("--upload-child")
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--reuse-kernel")
    parser.add_argument("--reuse-sha256")
    args = parser.parse_args()
    if bool(args.reuse_kernel) != bool(args.reuse_sha256) or (
        args.reuse_kernel
        and (
            not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_-]+", args.reuse_kernel)
            or not re.fullmatch(r"[0-9a-f]{64}", args.reuse_sha256)
        )
    ):
        raise ValueError("Recovery requires an explicit kernel source and backend SHA-256")
    from ..config import load_config
    from ..orchestration.pilot import gate, identity, read_settings

    settings = read_settings()
    vm = json.loads(config_path("configs/kaggle_vm_s4.json").read_bytes())
    profile = json.loads(config_path("configs/sandbox/linux.json").read_bytes())
    loaded = load_config(
        config_path("configs/base.yaml"),
        hardware=config_path("configs/hardware/t4x2_pilot.yaml"),
        model=config_path("configs/models/qwen25_coder7b_pilot.yaml"),
        experiment=config_path("configs/experiment/tier0_pilot.yaml"),
    )
    config = loaded.config.model_copy(update={"sandbox_identity": identity(settings, vm, profile)})
    count = (
        len(config.experiment.program_ids)
        * len(config.experiment.variants)
        * config.experiment.trials
    )
    if args.plan:
        print(
            json.dumps(
                {
                    "episodes": count,
                    "budget_hours": config.run.budget_hours,
                    "reserve_minutes": config.run.reserve_minutes,
                    "workers": config.run.concurrency,
                    "model_id": config.model.model_id,
                    "frozen": False,
                }
            )
        )
        return 0
    asked = datetime.fromisoformat(args.asked_at) if args.asked_at else None
    gate(
        config,
        approved=args.approve_budget,
        asked_at=asked,
        remaining_hours=args.remaining_hours,
        settings=settings,
    )
    if args.upload_child:
        root = config_path(args.upload_child)
        digest = validate_staging(root, os.environ["KAGGLE_USERNAME"], args.reuse_kernel)
        from kaggle import api

        result = api.kernels_push(str(root), timeout=settings["session_timeout_seconds"])
        if getattr(result, "error", None):
            raise RuntimeError("Pilot submission rejected")
        print(json.dumps({"kernel": result.ref, "source_sha256": digest, "gpu": True}))
        return 0
    credentials = load_credentials(credentials_file())
    username = verify_identity(credentials, 30)
    launch = {
        "remaining_hours": args.remaining_hours,
        "asked_at": args.asked_at,
        "approved": True,
        "budget_hours": config.run.budget_hours,
        "question_override": "User explicitly waived reset/team questions; bounded pilot only.",
    }
    if args.reuse_kernel:
        launch.update(reuse_kernel=args.reuse_kernel, reuse_sha256=args.reuse_sha256)
    root, _ = prepare(username, launch)
    validate_staging(root, username, args.reuse_kernel)
    with tempfile.TemporaryDirectory(prefix="decept-pilot-auth-") as home:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "decept_re.kaggle.pilot_launch",
                "--upload-child",
                str(root),
                "--remaining-hours",
                str(args.remaining_hours),
                "--asked-at",
                args.asked_at,
                "--approve-budget",
                *(
                    ["--reuse-kernel", args.reuse_kernel, "--reuse-sha256", args.reuse_sha256]
                    if args.reuse_kernel
                    else []
                ),
            ],
            cwd=project_root(),
            env=child_environment(credentials, home),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    for output in (result.stdout, result.stderr):
        print(output.replace(credentials.token, "[REDACTED]"), end="")
    return result.returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"Pilot launch refused safely ({type(error).__name__}).", file=sys.stderr)
        raise SystemExit(1) from None
