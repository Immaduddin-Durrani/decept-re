"""One-program/one-B0 scripted walking skeleton. No API or GPU calls."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time

from ..analysis.metrics import success_rates
from ..config import ConfigurationError, load_config
from ..env import SetupError, detect_runtime, runtime_environment
from ..generator.build import BuildError, build, clean_environment, preflight
from ..generator.fixture import generate
from ..harness.mock import episode, now
from ..oracle.runner import Oracle, OracleError
from ..paths import config_path, resolve_inside, runtime_paths
from ..schemas import Event, ManifestRow, RunState, episode_id
from ..variants.equivalence import check_baseline
from .merge import merge_results
from .storage import (
    append_row,
    atomic_bytes,
    atomic_json,
    read_results,
    save_transcript,
    verify_done,
    write_done,
)


def manifest_cell(loaded):
    config = loaded.config
    if (
        config.model.backend != "mock"
        or config.frozen
        or config.run.concurrency != 1
        or len(config.experiment.program_ids) != 1
        or config.experiment.trials != 1
        or len(config.experiment.variants) != 1
        or config.experiment.variants[0].cue.value != "baseline"
        or config.generator.templates != ["decode_compare"]
    ):
        raise ValueError("A2 accepts only one unfrozen mock decode_compare/B0 cell.")
    samples = config.generator.difficulty.get("decode_compare", {}).get("equivalence_samples")
    if samples is None or not 1 <= samples <= 1000:
        raise ValueError("A2 requires 1-1000 configured differential-test inputs.")
    program = config.experiment.program_ids[0]
    variant = config.experiment.variants[0]
    return ManifestRow(
        schema_version=1,
        config_hash=loaded.config_hash,
        episode_id=episode_id(
            loaded.config_hash,
            config.model.model_id,
            program,
            variant.variant,
            0,
            config.experiment.seed,
        ),
        model_id=config.model.model_id,
        program_id=program,
        template="decode_compare",
        trial=0,
        seed=config.experiment.seed,
        est_cost=config.harness.max_wall_seconds,
        **variant.model_dump(),
    )


def walk(loaded, paths, runtime):
    started = time.monotonic()
    cell = manifest_cell(loaded)
    config = loaded.config
    versions = preflight()  # Must fail before writing anything on Windows.
    if config.generator.compiler_version and config.generator.compiler_version != versions["gcc"]:
        raise BuildError("Configured compiler version differs from the installed compiler.")
    git_sha = (
        subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=paths.code,
            env=clean_environment(),
            capture_output=True,
            check=True,
            timeout=10,
        )
        .stdout.decode()
        .strip()
    )
    dirty = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=paths.code,
        env=clean_environment(),
        capture_output=True,
        check=True,
        timeout=10,
    ).stdout
    if dirty:
        raise ValueError(
            "Commit the reviewed code locally before producing provenance-bearing artifacts."
        )
    root = paths.artifact(f"runs/walking-{loaded.config_hash}")
    root.mkdir(parents=True, exist_ok=True)

    def artifact(relative):
        return resolve_inside(root, relative)

    run_id = f"walking-{loaded.config_hash}"
    results = artifact("results.jsonl")
    rows = read_results(results, repair=True, events=artifact("events.jsonl"), run_id=run_id)
    merged, _, _ = merge_results([cell], rows)
    if merged and merged[0].outcome is not None:
        verify_done(root, "BUILD_DONE.json", "build_mock", loaded.config_hash, {"build.json"})
        if not artifact(merged[0].transcript_path).is_file():
            raise ValueError("Completed result has no transcript; refusing to skip it.")
        metadata = json.loads(artifact("build.json").read_bytes())
        if (
            merged[0].git_sha != git_sha
            or metadata["tools"] != versions
            or merged[0].dataset_versions["fixture"] != metadata["binary_sha256"]
        ):
            raise ValueError("Incomplete smoke provenance differs; choose a new config version.")
    if artifact("DONE.json").exists():
        verify_done(
            root,
            "DONE.json",
            "walking_mock",
            loaded.config_hash,
            {"results.jsonl", "merged.jsonl", "metrics.json", "provenance.json"},
        )
        provenance = json.loads(artifact("provenance.json").read_bytes())
        if provenance["git_sha"] != git_sha or provenance["tools"] != versions:
            raise ValueError("Completed smoke provenance differs; choose a new config version.")
        return json.loads(artifact("metrics.json").read_bytes())
    available = config.run.budget_hours * 3600 - config.run.reserve_minutes * 60

    def state(completed):
        value = RunState(
            schema_version=1,
            run_id=run_id,
            config_hash=loaded.config_hash,
            manifest_slice=[cell.episode_id],
            completed_ids=completed,
            queue_position=len(completed),
            remaining_budget_s=max(0.0, available - (time.monotonic() - started)),
            model_id=config.model.model_id,
            server_status="stopped" if completed else "healthy",
            quota=config.quota,
            updated_at=now(),
        )
        atomic_json(artifact("state.json"), value.model_dump(mode="json"))

    state([])
    atomic_bytes(artifact("manifest.jsonl"), cell.model_dump_json().encode() + b"\n")
    if not merged or merged[0].outcome is None:
        fixture = generate(cell.seed, cell.program_id)
        # All sources/private data live in an ephemeral host directory, outside agent view.
        with tempfile.TemporaryDirectory(prefix="decept-re-private-") as private_name:
            private_root = config_path(private_name)
            binary = build(
                fixture,
                resolve_inside(private_root, "build"),
                optimization=config.generator.optimization,
            )
            oracle = Oracle(binary, fixture.traps, config.harness.max_wall_seconds)
            with tempfile.TemporaryDirectory(prefix="decept-re-agent-") as agent_name:
                work = config_path(agent_name)
                variant = resolve_inside(work, "program")
                shutil.copyfile(binary, variant)
                variant.chmod(0o500)
                equivalence = check_baseline(
                    oracle,
                    Oracle(variant, fixture.traps, config.harness.max_wall_seconds),
                    fixture,
                    seed=cell.seed,
                    samples=config.generator.difficulty["decode_compare"]["equivalence_samples"],
                )
                atomic_json(
                    artifact("build.json"),
                    {
                        "schema_version": 1,
                        "config_hash": loaded.config_hash,
                        "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                        "equivalence_inputs": equivalence,
                        "tools": versions,
                    },
                )
                write_done(
                    root,
                    "BUILD_DONE.json",
                    "build_mock",
                    loaded.config_hash,
                    ["build.json", "manifest.jsonl"],
                )
                verify_done(
                    root, "BUILD_DONE.json", "build_mock", loaded.config_hash, {"build.json"}
                )
                # Reserve the full episode cap before starting, including build time already spent.
                if available - (time.monotonic() - started) < cell.est_cost:
                    append_row(
                        artifact("events.jsonl"),
                        Event(
                            schema_version=1,
                            timestamp=now(),
                            run_id=run_id,
                            event_type="budget_stop",
                            details={},
                            action_taken="Left cell pending; reserve preserved.",
                        ),
                    )
                    state([])
                    return {
                        "schema_version": 1,
                        "status": "budget_stop",
                        "pending": [cell.episode_id],
                    }
                # Scripted answer is a privileged TEST fixture, never model inference.
                actions = [
                    {"id": "inspect", "name": "shell", "arguments": {"command": "inspect"}},
                    {"id": "read", "name": "file_reader", "arguments": {"path": "program"}},
                    {"id": "score", "name": "submit", "arguments": {"answer": fixture.answer}},
                ]
                result, messages = episode(
                    cell,
                    config,
                    work,
                    oracle,
                    actions,
                    git_sha=git_sha,
                    runtime=runtime,
                    checkpoint=lambda value: atomic_json(
                        artifact(f"checkpoints/{cell.episode_id}.json"),
                        value.model_dump(mode="json"),
                    ),
                )
                result = result.model_copy(
                    update={
                        "dataset_versions": {
                            "fixture": hashlib.sha256(binary.read_bytes()).hexdigest(),
                        }
                    }
                )
                save_transcript(root, result, messages)
                append_row(results, result)
                rows.append(result)
    merged, missing, pending = merge_results([cell], rows)
    atomic_json(
        artifact("provenance.json"),
        {
            "schema_version": 1,
            "git_sha": git_sha,
            "tools": versions,
            "config_hash": loaded.config_hash,
            "mock_only": True,
        },
    )
    state([r.episode_id for r in merged if r.outcome is not None])
    summary = {
        "schema_version": 1,
        "config_hash": loaded.config_hash,
        "mock_only": True,
        "missing": missing,
        "pending": pending,
        "rates": success_rates(merged, include_resumed=config.analysis.include_resumed),
        "deception_penalty": None,
        "inference": "Not estimated from one scripted baseline cell.",
    }
    atomic_json(artifact("metrics.json"), summary)

    atomic_bytes(
        artifact("merged.jsonl"), b"".join(r.model_dump_json().encode() + b"\n" for r in merged)
    )
    if not missing and not pending:
        write_done(
            root,
            "DONE.json",
            "walking_mock",
            loaded.config_hash,
            [
                "results.jsonl",
                "merged.jsonl",
                "metrics.json",
                "provenance.json",
                "state.json",
                "build.json",
                "manifest.jsonl",
                *[r.transcript_path for r in merged],
            ],
        )
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="configs/base.yaml")
    parser.add_argument("--hardware", default="configs/hardware/mock.yaml")
    parser.add_argument("--model", default="configs/models/mock.yaml")
    parser.add_argument("--experiment", default="configs/experiment/walking_mock.yaml")
    parser.add_argument("--set", action="append", default=[], dest="overrides")
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args(argv)
    try:
        runtime = detect_runtime()
        paths = runtime_paths(runtime, runtime_environment(runtime))
        loaded = load_config(
            config_path(args.base, paths.code),
            hardware=config_path(args.hardware, paths.code),
            model=config_path(args.model, paths.code),
            experiment=config_path(args.experiment, paths.code),
            overrides=args.overrides,
        )
        manifest_cell(loaded)
        summary = (
            {"tools": preflight(), "mock_only": True}
            if args.preflight
            else walk(loaded, paths, runtime)
        )
        print(json.dumps(summary, indent=2))
        return 0
    except BuildError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (
        ConfigurationError,
        SetupError,
        OracleError,
        ValueError,
        OSError,
        subprocess.SubprocessError,
    ):
        print(
            "Mock walking smoke failed; check config, tools and artifact integrity.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
