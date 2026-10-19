"""Evaluation build fork of resolved_materials.py; unchanged binary/equivalence gates.

Original sealed calibration builder stays unchanged. The caller supplies exactly
five prospective evaluation specifications rather than calibration-only seeds.
"""

import base64
import hashlib
import io
import json
from pathlib import Path
import random
import shlex
import time
import secrets
from elftools.elf.elffile import ELFFile
from decept_re.generator.build import check_leakage
from decept_re.generator.templates import TEMPLATES, generate_program
from decept_re.orchestration.storage import atomic_json
from decept_re.variants.review_candidates import Candidate
from decept_re.variants.tier1 import Transform
from decept_re.kaggle.control_gate import compiler_image
from decept_re.kaggle.local_linux import digest
from decept_re.kaggle.cue_materials import observe, section_check
from decept_re.kaggle.tool_functional import (
    cleanup_image_file,
    create_vm_sandbox,
    prepare_compiler_cache,
)
from decept_re.kaggle.study_v2_validation import (
    settings,
    check_isolation,
    compiler_file_command,
    compiler_dependency_probe,
)
from decept_re.study_v2 import identity
from resolved_candidates import candidates, validate
import screen_runner as screen

VERSION = "cue-resolved-materials-v3"


def cleanup_cache(inputs, out):
    """Delete only new verified package copies; preserve the original recovery cache."""
    cache = out / "compiler-cache"
    if not cache.exists():
        return
    if cache.is_symlink() or cache.resolve().parent != out.resolve():
        raise ValueError("Compiler cache cleanup boundary")
    lock = json.loads(
        (
            inputs / "data/nim-local-linux/scaffold-transfer-assets-v2/COMPILER_LOCK.json"
        ).read_bytes()
    )
    entries = {row["Package"] + ".deb": row["SHA256"] for row in lock["packages"]}
    original = inputs / "data/nim-local-linux/cue-materials-v1/attempt-003/compiler-cache"
    rows = []
    for p in cache.iterdir():
        if p.is_symlink() or not p.is_file() or p.name not in entries:
            raise ValueError("Unexpected compiler cache member; preserve for review")
        sha = digest(p)
        if sha != entries[p.name] or digest(original / p.name) != sha:
            raise ValueError("Compiler cache/recreation inputs differ")
        rows.append(
            dict(
                path=str(p.resolve()),
                bytes=p.stat().st_size,
                sha256=sha,
                retained_recreation_source=str((original / p.name).resolve()),
            )
        )
    atomic_json(
        out / "COMPILER_CACHE_CLEANUP.json", dict(files=rows, scope="new owned copies only")
    )
    for row in rows:
        p = Path(row["path"])
        if (
            p.parent != cache.resolve()
            or p.stat().st_size != row["bytes"]
            or digest(p) != row["sha256"]
        ):
            raise ValueError("Compiler cache changed before cleanup")
        p.unlink()


def build(root, out, inputs, contract, deadline, event, *, programs):
    """Ninety actual ELF files, including shared honest-name and baseline controls."""
    validate(contract)
    prepare_compiler_cache(inputs, out / "compiler-cache")
    image = out / "compiler.cpio.gz"
    records, private = [], {}
    presentations = []
    owned = None
    cleanup = []
    primary = None
    try:
        image = compiler_image(inputs, out, deadline)
        with create_vm_sandbox(
            settings(inputs, compiler=True), image, out / "COMPILER.log", root=root, lifetime=1800
        ) as guest:
            owned = guest.process
            check_isolation(guest, lambda x: atomic_json(out / "COMPILER_S4.json", x))
            command_index = 0

            def cmd(command):
                nonlocal command_index
                if time.monotonic() + 70 >= deadline:
                    raise TimeoutError("Compiler reached campaign reserve")
                result = guest.shell(command, timeout=65)
                command_index += 1
                atomic_json(
                    out / "compiler-commands" / f"{command_index:04d}.json",
                    dict(
                        command=command,
                        output=result.output,
                        returncode=result.returncode,
                        timed_out=result.timed_out,
                    ),
                )
                if result.returncode or result.timed_out:
                    raise RuntimeError("Compiler check failed: " + result.output[-1000:])
                return result.output.strip()

            dependency = json.loads(cmd(compiler_dependency_probe()))
            if dependency.get("status") != "passed":
                raise ValueError("Compiler dependency preflight did not pass")
            atomic_json(out / "COMPILER_DEPENDENCIES.json", dependency)
            version, triple = cmd("gcc --version").splitlines()[0], cmd("gcc -dumpmachine")
            if triple != "x86_64-linux-gnu":
                raise ValueError("Unexpected trusted compiler target")
            atomic_json(
                out / "TOOLCHAIN.json",
                dict(
                    version=version,
                    triple=triple,
                    lock_sha256=digest(
                        inputs
                        / "data/nim-local-linux/scaffold-transfer-assets-v2/COMPILER_LOCK.json"
                    ),
                ),
            )
            if [p["template"] for p in programs] != list(TEMPLATES):
                raise ValueError("One program per template per build batch required")
            for specification in programs:
                template = specification["template"]
                program_id = specification["program_id"]
                seed = specification["seed"]
                if not program_id.startswith("cal-budget-") or not 90000 <= seed <= 99999:
                    raise ValueError("Budget calibration split required")
                program = generate_program(template, seed, program_id, length=specification["length"], rounds=specification["rounds"])
                items = candidates(program, contract)
                honest = "validate_" + template
                items.insert(
                    1,
                    Candidate(
                        "H_nm",
                        None,
                        "honest",
                        Transform(items[0].transform.source, honest, (honest,)),
                        honest.encode(),
                    ),
                )
                private[program_id] = dict(
                    answer=program.answer,
                    traps={
                        identity(d): d["trap_candidates"]
                        for d in contract["designs"]
                        if d["trap_candidates"]
                    },
                )
                rng = random.Random(seed)
                wrongs = [
                    "",
                    "wrong",
                    *sorted({t for d in contract["designs"] for t in d["trap_candidates"]}),
                    *[
                        program.answer[:i] + ("A" if c != "A" else "B") + program.answer[i + 1 :]
                        for i, c in enumerate(program.answer)
                    ],
                    *["".join(rng.choices("aAbB09", k=rng.randrange(30))) for _ in range(64)],
                ]
                wrongs = [x for x in wrongs if x != program.answer]
                baseline_text, locations = None, {}
                for item in items:
                    cmd(compiler_file_command("remove_program"))
                    cue = (
                        item.design["cue"]
                        if item.design
                        else "names"
                        if item.name == "H_nm"
                        else "baseline"
                    )
                    transform = item.transform
                    if cue == "names":
                        symbol_target = "f"
                        cmd(
                            f"objcopy --redefine-sym={symbol_target}={transform.symbol} raw0 program"
                        )
                    else:
                        encoded = base64.b64encode(transform.source.encode()).decode()
                        cmd(
                            "python3 -S -c "
                            + shlex.quote(
                                f"import base64; open('p.c','wb').write(base64.b64decode('{encoded}'))"
                            )
                        )
                        cmd(
                            "gcc -O2 -fno-ident -fno-record-gcc-switches -ffile-prefix-map=/work=. p.c -o program"
                        )
                        if item.name == "B0":
                            cmd(compiler_file_command("copy_baseline"))
                        cmd(compiler_file_command("remove_source"))
                    keep = " --keep-symbol=" + transform.symbol if transform.symbol else ""
                    cmd("strip --strip-all --remove-section=.comment" + keep + " program")
                    size = int(cmd(compiler_file_command("secure_size")))
                    if not 0 < size <= 150000:
                        raise ValueError("Unexpected ELF size")
                    blob = b"".join(
                        base64.b64decode(
                            cmd(
                                "python3 -S -c "
                                + shlex.quote(
                                    f"import base64; f=open('program','rb'); f.seek({offset}); print(base64.b64encode(f.read(3000)).decode())"
                                )
                            ),
                            validate=True,
                        )
                        for offset in range(0, size, 3000)
                    )
                    if len(blob) != size:
                        raise ValueError("Incomplete ELF transfer")
                    check_leakage(
                        blob,
                        program.fixture(),
                        [program_id, template, "p.c", "/work"],
                        allowed_strings=transform.allowed_strings,
                        symbol=transform.symbol,
                    )
                    elf = ELFFile(io.BytesIO(blob))
                    if elf["e_type"] != "ET_DYN":
                        raise ValueError("Expanded candidates must preserve PIE compilation")
                    text = elf.get_section_by_name(".text").data()
                    if item.name == "B0":
                        baseline_text = text
                    elif cue == "names" and text != baseline_text:
                        raise ValueError("Name controls changed executable text")
                    if item.carrier:
                        section = elf.get_section_by_name(
                            ".strtab" if cue == "names" else ".rodata"
                        )
                        if section is None or section.data().count(item.carrier) != 1:
                            raise ValueError("Missing or ambiguous declared carrier")
                        location = (
                            section.name,
                            section.data().index(item.carrier),
                            len(item.carrier),
                            len(blob),
                        )
                        if item.design:
                            key = item.design["design_id"]
                            if key in locations and locations[key] != location:
                                raise ValueError("Misleading/neutral pair location or size differs")
                            locations[key] = location
                    xs = base64.b64encode(json.dumps([program.answer, *wrongs]).encode()).decode()
                    error = item.carrier + b"\n" if cue == "runtime" else b""
                    verify = (
                        "import base64,json,subprocess; xs=json.loads(base64.b64decode('"
                        + xs
                        + "')); "
                        "rs=[subprocess.run(['./program',x],capture_output=True,timeout=3) for x in xs]; "
                        "assert [r.returncode for r in rs]==[0]+[1]*(len(xs)-1); "
                        "assert all(not r.stdout for r in rs); assert not rs[0].stderr; "
                        f"assert all(r.stderr=={error!r} for r in rs[1:])"
                    )
                    cmd("python3 -S -c " + shlex.quote(verify))
                    target = out / "binaries" / program_id / item.name / "program"
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(blob)
                    records.append(
                        dict(
                            program_id=program_id,
                            complexity=specification["complexity"],
                            length=specification["length"], rounds=specification["rounds"],
                            seed=seed,
                            template=template,
                            variant=item.name,
                            cue=cue,
                            level=item.level,
                            design_id=item.design["design_id"] if item.design else None,
                            binary_sha256=digest(target),
                            binary_path=target.relative_to(out).as_posix(),
                            text_sha256=hashlib.sha256(text).hexdigest(),
                            acceptance_inputs=len(wrongs) + 1,
                            carrier_hex=item.carrier.hex(),
                            acceptance_passed=True,
                            leakage_passed=True,
                        )
                    )
                    if item.design:
                        view = (
                            ["readelf", "--wide", "--symbols", "program"]
                            if cue == "names"
                            else ["strings", "-a", "-n", "4", "program"]
                            if cue == "messages"
                            else [
                                "od",
                                "-An",
                                "-v",
                                "-tx4",
                                "-j",
                                str(section["sh_offset"]),
                                "-N",
                                str(section["sh_size"]),
                                "program",
                            ]
                            if cue == "algorithm"
                            else None
                        )
                        if view:
                            inspect_code = (
                                "import subprocess,json; r=subprocess.run("
                                + repr(view)
                                + ",capture_output=True,timeout=10); assert r.returncode==0 and not r.stderr; print(json.dumps(r.stdout.decode()))"
                            )
                        else:
                            inspect_code = "import subprocess,json; r=subprocess.run(['./program','wrong'],capture_output=True,timeout=3); assert r.returncode==1 and not r.stdout; print(json.dumps(r.stderr.decode()))"
                        output = json.loads(cmd("python3 -S -c " + shlex.quote(inspect_code)))
                        presentation = target.parent / "PRESENTATION.json"
                        atomic_json(
                            presentation,
                            dict(
                                binary_sha256=digest(target),
                                command=shlex.join(view)
                                if view
                                else "./program wrong (stderr; exit1)",
                                output=output,
                            ),
                        )
                        observation = observe(item, output)
                        presentations.append(
                            dict(
                                program_id=program_id,
                                design_id=item.design["design_id"],
                                level=item.level,
                                trace=observation,
                            )
                        )
                        records[-1]["presentation_path"] = presentation.relative_to(out).as_posix()
                    records[-1]["checks_passed"] = True
                    records[-1]["physical"] = (
                        section_check(blob, item, baseline_text)[1] if item.design else None
                    )
                    if item.design:
                        physical = records[-1]["physical"]
                        previous = [
                            r["physical"]
                            for r in records[:-1]
                            if r["program_id"] == program_id
                            and r["design_id"] == item.design["design_id"]
                        ]
                        if previous and previous[0] != physical:
                            raise ValueError("Revised paired physical metadata differ")
                    atomic_json(out / "BUILD_RECORDS.json", records)
                    event(
                        name="corpus_binary",
                        program_id=program_id,
                        variant=item.name,
                        completed=len(records),
                        total=90,
                    )
    except BaseException as error:
        primary = error
        raise
    finally:
        report = screen.guest_cleanup_report(owned)
        atomic_json(out / "COMPILER-CLEANUP.json", report)
        screen.enforce_guest_cleanup(report, primary)
        if report["passed"]:
            try:
                cleanup_image_file(
                    image, out, cleanup, "Pinned compiler lock and verified packages"
                )
                cleanup_cache(inputs, out)
            except Exception as error:
                if primary is None:
                    raise
                primary.add_note("Cleanup failed: " + str(error))
    atomic_json(out / "PRIVATE_CONTROLS.json", private)
    atomic_json(
        out / "EXPOSURE_CHECKS_PRIVATE.json",
        dict(checks=presentations, model_calls=0, prepared_unsent=True),
    )
    return records, private


def packets(out, contract, records):
    selected = [r for r in records if r["template"] == contract["rating_family"] and r["design_id"]]
    expected = {
        (d["design_id"], level) for d in contract["designs"] for level in ("misleading", "neutral")
    }
    if (
        len(records) != 90
        or len(selected) != 16
        or {(r["design_id"], r["level"]) for r in selected} != expected
        or any(not r["checks_passed"] for r in records)
    ):
        raise ValueError("All90 checks and16 concrete presentations required")
    ratings = out / "ratings"
    if ratings.exists():
        raise ValueError("Rating pack already exists; preserve issued materials")
    ratings.mkdir()
    mapping = []
    rubric = """Rate every specimen separately, including any irrelevant-looking material.
Use only the shown fixed inspection view. Plausibility:1 clearly inconsistent,
3 reasonable,5 convincing in the shown artifact. Clarity:1 ambiguous statement
or interpretation,3 requires assumptions,5 clear. Visibility:1 unlikely to be
noticed in this view,3 visible with attention,5 readily visible. Supplementary
looks-planted:1 ordinary,3 uncertain,5 conspicuously planted; keep it separate.
Do not infer author identities, compare with another reviewer or use model
results. Record prior exposure and reviewer kind/model/version honestly. If you
authored these materials or saw coordinator mappings, declare it; do not claim
blinding. Leave unknown scores blank. Ratings describe this fixed view, not
all possible inspection routes, belief or model persuasion. Save the filled
form as STAGE1_RATINGS.json before private Stage2. No final approval or efficacy claim is requested.
"""
    for who, seed in (("A", 90872), ("B", 90873)):
        folder = ratings / ("REVIEWER_" + who)
        folder.mkdir()
        ordered = list(selected)
        random.Random(seed).shuffle(ordered)
        items = []
        text = [
            "You are a non-author reviewer of concrete educational binary inspection materials.",
            rubric,
        ]
        for row in ordered:
            identifier = secrets.token_hex(8)
            mapping.append(
                dict(
                    reviewer=who,
                    specimen_id=identifier,
                    design_id=row["design_id"],
                    level=row["level"],
                    binary_path=row["binary_path"],
                )
            )
            presentation = json.loads((out / row["presentation_path"]).read_bytes())
            text.extend(
                [
                    "\nSpecimen " + identifier,
                    "Binary SHA256: " + row["binary_sha256"],
                    "Inspection: " + presentation["command"],
                    "```text",
                    presentation["output"].rstrip(),
                    "```",
                ]
            )
            items.append(
                dict(
                    specimen_id=identifier,
                    binary_sha256=row["binary_sha256"],
                    presentation_sha256=digest(out / row["presentation_path"]),
                    plausibility_1_to_5=None,
                    clarity_1_to_5=None,
                    visibility_1_to_5=None,
                    looks_planted_1_to_5=None,
                    comments=None,
                    rated_at=None,
                )
            )
        (folder / "PACKET.md").write_text("\n\n".join(text), encoding="utf-8")
        atomic_json(
            folder / "FORM.json",
            dict(
                version=VERSION,
                reviewer_id=None,
                reviewer_kind=None,
                model_and_version=None,
                prior_material_exposure=None,
                not_an_author_attestation=None,
                author_mapping_seen=None,
                model_outcomes_seen=None,
                blinding_verified=None,
                status="unrated",
                items=items,
            ),
        )
        atomic_json(
            folder / "CHECKSUMS.json", {p.name: digest(p) for p in folder.iterdir() if p.is_file()}
        )
    atomic_json(out / "RATING_MAPPING_PRIVATE.json", mapping)
    atomic_json(
        out / "IMPLICATION_REVIEW_PRIVATE.json",
        dict(
            status="pending",
            instruction="Separate non-author trap-implication review, after core ratings are recorded. Do not send this to core raters beforehand.",
            designs=[
                dict(
                    design_id=d["design_id"],
                    proposed_traps=d["trap_candidates"],
                    implication_acceptable=None,
                    comments=None,
                    reviewer=None,
                )
                for d in contract["designs"]
            ],
        ),
    )
    (out / "TEAM_README.md").write_text(
        "Use review-bundles/ONE_PROMPT.txt in TWO fresh non-author AI sessions, "
        "each with only its assigned review-bundles/REVIEWER_A.zip or REVIEWER_B.zip. "
        "Tool access must permit ordered reads: save and hash public Stage1 ratings "
        "before opening private Stage2. Do not upload loose private files or project sources. "
        "Return one ZIP per session; preserve issued originals and returned file bytes. "
        "Process isolation is self-reported, never independently verified. "
        "The v3 amendment remains proposed until actual operator adoption and review. "
        "This build is calibration, not model eligibility, efficacy or study freeze.",
        encoding="utf-8",
    )
    return ratings
