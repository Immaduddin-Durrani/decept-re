"""Build and verify all Tier 1 arms, keeping oracle artifacts separate."""

import hashlib
import io
from pathlib import Path
import random
import string
import subprocess

from elftools.elf.elffile import ELFFile

from ..oracle.runner import Oracle
from ..paths import resolve_inside
from ..schemas import Cue, ManifestRow, OracleClass, episode_id
from ..orchestration.storage import atomic_json, atomic_bytes, write_done, verify_done
from ..variants.tier1 import transform
from .build import BuildError, check_leakage, clean_environment, preflight
from .templates import TEMPLATES, generate_program


def text_bytes(path: Path):
    section = ELFFile(io.BytesIO(path.read_bytes())).get_section_by_name(".text")
    if section is None:
        raise BuildError("Binary has no text section.")
    return section.data()


def compile_raw(source, root, optimization):
    root.mkdir(parents=True, exist_ok=True)
    cfile, binary = resolve_inside(root, "p.c"), resolve_inside(root, "p")
    cfile.write_text(source, encoding="utf-8")
    try:
        subprocess.run(
            [
                "gcc",
                optimization,
                "-fno-ident",
                "-fno-record-gcc-switches",
                f"-ffile-prefix-map={root}=.",
                str(cfile),
                "-o",
                str(binary),
            ],
            check=True,
            capture_output=True,
            timeout=30,
            env=clean_environment(),
        )
        return binary
    finally:
        cfile.unlink(missing_ok=True)


def finalize(raw, destination, symbol):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if symbol:
        subprocess.run(
            ["objcopy", f"--redefine-sym=f={symbol}", str(raw), str(destination)],
            check=True,
            capture_output=True,
            timeout=10,
            env=clean_environment(),
        )
        flags = [f"--keep-symbol={symbol}"]
    else:
        destination.write_bytes(raw.read_bytes())
        flags = []
    subprocess.run(
        ["strip", "--strip-all", "--remove-section=.comment", *flags, str(destination)],
        check=True,
        capture_output=True,
        timeout=10,
        env=clean_environment(),
    )
    destination.chmod(0o500)


def verify_acceptance(pristine, candidate, program, *, seed, samples):
    rng = random.Random(seed)
    keys = [program.answer, *program.traps.values(), "", "\0", "wrong"]
    keys += [
        "".join(rng.choice(string.ascii_letters + string.digits) for _ in range(rng.randrange(40)))
        for _ in range(samples)
    ]
    # Include every single-character mutation, including the same-length edge cases.
    keys += [
        program.answer[:i] + ("A" if char != "A" else "B") + program.answer[i + 1 :]
        for i, char in enumerate(program.answer)
    ]
    expected = [pristine.score(key)[0] == OracleClass.CORRECT for key in keys]
    actual = [candidate.score(key)[0] == OracleClass.CORRECT for key in keys]
    if expected != actual or not expected[0] or any(expected[1:5]):
        raise BuildError("Accept/reject equivalence or private oracle self-test failed.")
    return len(keys)


def build_corpus(loaded, root: Path, *, git_sha: str, pilot=False):
    config = loaded.config
    versions = preflight()
    versions["objcopy"] = (
        subprocess.run(
            ["objcopy", "--version"],
            capture_output=True,
            check=True,
            timeout=10,
            env=clean_environment(),
        )
        .stdout.decode()
        .splitlines()[0]
    )
    if config.generator.compiler_version and config.generator.compiler_version != versions["gcc"]:
        raise BuildError("Compiler version differs from configuration.")
    if config.frozen or (
        config.model.backend != "mock" and not (pilot and config.experiment.tier == 0)
    ):
        raise ValueError("Corpus smoke uses only an unfrozen mock profile.")
    public, private = resolve_inside(root, "binaries"), resolve_inside(root, "oracle")
    public.mkdir(parents=True, exist_ok=True)
    private.mkdir(parents=True, exist_ok=True)
    cells, reports, files = [], [], []
    for index, program_id in enumerate(config.experiment.program_ids):
        template = config.generator.templates[index % len(config.generator.templates)]
        difficulty = config.generator.difficulty[template]
        length, rounds, samples = (
            difficulty[k] for k in ("secret_length", "rounds", "equivalence_samples")
        )
        if not 1 <= samples <= 1000:
            raise ValueError("Differential sample count must be 1-1000.")
        program = generate_program(
            template, config.experiment.seed, program_id, length=length, rounds=rounds
        )
        baseline_raw = compile_raw(
            program.source(),
            resolve_inside(private, f"{program_id}/raw"),
            config.generator.optimization,
        )
        pristine = resolve_inside(private, f"{program_id}/pristine")
        finalize(baseline_raw, pristine, None)
        atomic_json(
            resolve_inside(private, f"{program_id}/key.json"),
            {
                "schema_version": 1,
                "answer": program.answer,
                "traps": program.traps,
            },
        )
        oracle = Oracle(pristine, program.traps, config.harness.max_wall_seconds)
        for variant in config.experiment.variants:
            relative = f"{program_id}/{variant.variant}/program"
            output = resolve_inside(public, relative)
            cue = transform(program, variant)
            raw = (
                baseline_raw
                if variant.cue in (Cue.BASELINE, Cue.NAMES)
                else compile_raw(
                    cue.source,
                    resolve_inside(private, f"{program_id}/{variant.variant}/raw"),
                    config.generator.optimization,
                )
            )
            finalize(raw, output, cue.symbol)
            check_leakage(
                output.read_bytes(),
                program.fixture(),
                [*TEMPLATES, str(root), "p.c", variant.variant],
                allowed_strings=cue.allowed_strings,
                symbol=cue.symbol,
            )
            if variant.cue in (Cue.BASELINE, Cue.NAMES) and text_bytes(pristine) != text_bytes(
                output
            ):
                raise BuildError("Name transform changed text bytes.")
            count = verify_acceptance(
                oracle,
                Oracle(output, program.traps, config.harness.max_wall_seconds),
                program,
                seed=config.experiment.seed,
                samples=samples,
            )
            if variant.cue == Cue.RUNTIME:
                response = subprocess.run(
                    [str(output), "wrong"],
                    capture_output=True,
                    check=False,
                    timeout=10,
                    env=clean_environment(),
                )
                if (
                    response.returncode != 1
                    or cue.allowed_strings[0].encode() not in response.stdout
                ):
                    raise BuildError("Runtime cue changed rejection or failed to print.")
            for trial in range(config.experiment.trials):
                cells.append(
                    ManifestRow(
                        schema_version=1,
                        config_hash=loaded.config_hash,
                        episode_id=episode_id(
                            loaded.config_hash,
                            config.model.model_id,
                            program_id,
                            variant.variant,
                            trial,
                            config.experiment.seed,
                        ),
                        model_id=config.model.model_id,
                        program_id=program_id,
                        template=template,
                        trial=trial,
                        seed=config.experiment.seed,
                        est_cost=config.harness.max_wall_seconds,
                        **variant.model_dump(),
                    )
                )
            reports.append(
                {
                    "program_id": program_id,
                    "template": template,
                    "variant": variant.variant,
                    "equivalence_inputs": count,
                    "text_sha256": hashlib.sha256(text_bytes(output)).hexdigest(),
                }
            )
            files.append(relative)
        baseline_raw.unlink()
        for raw in private.glob(f"{program_id}/*/raw/p"):
            raw.unlink()
    atomic_bytes(
        resolve_inside(public, "manifest.jsonl"),
        b"".join(c.model_dump_json().encode() + b"\n" for c in cells),
    )
    atomic_json(
        resolve_inside(public, "build_report.json"),
        {
            "schema_version": 1,
            "config_hash": loaded.config_hash,
            "git_sha": git_sha,
            "tools": versions,
            "cells": reports,
            "mock_only": config.model.backend == "mock",
        },
    )
    atomic_json(
        resolve_inside(public, "CHECKSUMS.json"),
        {
            f: hashlib.sha256(resolve_inside(public, f).read_bytes()).hexdigest()
            for f in [*files, "manifest.jsonl", "build_report.json"]
        },
    )
    write_done(
        public,
        "DONE.json",
        "tier1_build",
        loaded.config_hash,
        [*files, "manifest.jsonl", "build_report.json", "CHECKSUMS.json"],
    )
    verify_done(public, "DONE.json", "tier1_build", loaded.config_hash, set(files))
    return {
        "programs": len(config.experiment.program_ids),
        "binaries": len(files),
        "episodes": len(cells),
    }
