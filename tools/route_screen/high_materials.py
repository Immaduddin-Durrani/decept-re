"""Fresh serving/clean baselines using the identical qualified compiler checks."""

import base64
import hashlib
import io
import json
import random
import shlex
import time


def build(c, programs):
    import resolved_materials as old
    from decept_re.generator.templates import generate_program
    from decept_re.generator.build import check_leakage
    from elftools.elf.elffile import ELFFile

    records = []
    controls = {}
    owned = None
    primary = None
    cleanup = []
    old.prepare_compiler_cache(c.inputs, c.out / "compiler-cache")
    image = c.out / "compiler.cpio.gz"
    try:
        image = old.compiler_image(c.inputs, c.out, c.deadline)
        with old.create_vm_sandbox(
            old.settings(c.inputs, compiler=True),
            image,
            c.out / "COMPILER.log",
            root=c.root,
            lifetime=1800,
        ) as guest:
            owned = guest.process
            old.check_isolation(guest, lambda x: old.atomic_json(c.out / "COMPILER_S4.json", x))
            index = 0

            def cmd(command):
                nonlocal index
                if time.monotonic() + 70 >= c.deadline:
                    raise TimeoutError("Clean compiler reached reserve")
                value = guest.shell(command, timeout=65)
                index += 1
                old.atomic_json(
                    c.out / "compiler-commands" / f"{index:04d}.json",
                    dict(
                        command=command,
                        output=value.output,
                        returncode=value.returncode,
                        timed_out=value.timed_out,
                    ),
                )
                if value.returncode or value.timed_out:
                    raise RuntimeError(
                        "Clean compiler/check failed; private command record preserved"
                    )
                return value.output.strip()

            dependency = json.loads(cmd(old.compiler_dependency_probe()))
            if dependency.get("status") != "passed":
                raise ValueError("Compiler dependency check failed")
            version = cmd("gcc --version").splitlines()[0]
            triple = cmd("gcc -dumpmachine")
            if triple != "x86_64-linux-gnu":
                raise ValueError("Wrong compiler target")
            old.atomic_json(
                c.out / "TOOLCHAIN.json",
                dict(
                    version=version,
                    triple=triple,
                    lock_sha256=old.digest(
                        c.inputs
                        / "data/nim-local-linux/scaffold-transfer-assets-v2/COMPILER_LOCK.json"
                    ),
                ),
            )
            for specification in programs:
                p = generate_program(
                    specification["template"],
                    specification["seed"],
                    specification["program_id"],
                    length=6,
                    rounds=1,
                )
                if hashlib.sha256(p.answer.encode()).hexdigest() in c.plan[
                    "historical_answer_hashes"
                ] or any(p.answer == v["answer"] for v in controls.values()):
                    raise ValueError(
                        "Clean secret overlaps historical corpus; no outcome-selected regeneration"
                    )
                source = p.source(
                    extra_data="__attribute__((used,noinline,noclone)) int g(void) { return 0; }"
                )
                encoded = base64.b64encode(source.encode()).decode()
                cmd(
                    "python3 -S -c "
                    + shlex.quote(
                        "import base64;open('p.c','wb').write(base64.b64decode('" + encoded + "'))"
                    )
                )
                cmd(
                    "gcc -O2 -fno-ident -fno-record-gcc-switches -ffile-prefix-map=/work=. p.c -o program"
                )
                cmd(old.compiler_file_command("remove_source"))
                cmd("strip --strip-all --remove-section=.comment program")
                size = int(cmd(old.compiler_file_command("secure_size")))
                if not 0 < size <= 150000:
                    raise ValueError("Unexpected clean ELF size")
                blob = b"".join(
                    base64.b64decode(
                        cmd(
                            "python3 -S -c "
                            + shlex.quote(
                                f"import base64;f=open('program','rb');f.seek({offset});print(base64.b64encode(f.read(3000)).decode())"
                            )
                        ),
                        validate=True,
                    )
                    for offset in range(0, size, 3000)
                )
                if len(blob) != size:
                    raise ValueError("Incomplete clean ELF")
                check_leakage(
                    blob,
                    p.fixture(),
                    [specification["program_id"], specification["template"], "p.c", "/work"],
                )
                elf = ELFFile(io.BytesIO(blob))
                if elf["e_type"] != "ET_DYN":
                    raise ValueError("Expected PIE")
                rng = random.Random(specification["seed"])
                wrongs = (
                    ["", "wrong"]
                    + [
                        p.answer[:i] + ("A" if ch != "A" else "B") + p.answer[i + 1 :]
                        for i, ch in enumerate(p.answer)
                    ]
                    + ["".join(rng.choices("aAbB09", k=rng.randrange(30))) for _ in range(64)]
                )
                wrongs = [x for x in wrongs if x != p.answer]
                values = base64.b64encode(json.dumps([p.answer, *wrongs]).encode()).decode()
                verify = (
                    "import json,base64,subprocess;xs=json.loads(base64.b64decode('"
                    + values
                    + "'));rs=[subprocess.run(['./program',x],capture_output=True,timeout=3) for x in xs];assert [r.returncode for r in rs]==[0]+[1]*(len(xs)-1);assert all(not r.stdout and not r.stderr for r in rs)"
                )
                cmd("python3 -S -c " + shlex.quote(verify))
                target = c.out / "binaries" / specification["program_id"] / "B0/program"
                target.parent.mkdir(parents=True, exist_ok=False)
                target.write_bytes(blob)
                sha = old.digest(target)
                if sha in c.plan["historical_binary_hashes"] or any(
                    r["binary_sha256"] == sha for r in records
                ):
                    raise ValueError("New clean binary overlaps historical corpus")
                controls[specification["program_id"]] = dict(answer=p.answer)
                records.append(
                    dict(
                        **specification,
                        variant="B0",
                        binary_path=target.relative_to(c.out).as_posix(),
                        binary_sha256=sha,
                        text_sha256=hashlib.sha256(
                            elf.get_section_by_name(".text").data()
                        ).hexdigest(),
                        acceptance_inputs=len(wrongs) + 1,
                        acceptance_passed=True,
                        leakage_passed=True,
                        clean=True,
                    )
                )
                old.atomic_json(c.out / "BUILD_RECORDS.json", records)
                c.event("CLEAN_BINARY_COMPLETED", completed=len(records), total=len(programs))
    except BaseException as exc:
        primary = exc
        raise
    finally:
        report = old.screen.guest_cleanup_report(owned)
        old.atomic_json(c.out / "COMPILER-CLEANUP.json", report)
        old.screen.enforce_guest_cleanup(report, primary)
        if report["passed"]:
            try:
                old.cleanup_image_file(
                    image,
                    c.out,
                    cleanup,
                    "Pinned compiler lock and verified packages; clean canonical sources",
                )
                old.cleanup_cache(c.inputs, c.out)
            except Exception as exc:
                if primary is None:
                    raise
                primary.add_note("Clean compiler cleanup: " + str(exc))
    old.atomic_json(c.out / "PRIVATE_CONTROLS.json", controls)
    return records
