"""Linux-only ELF build, strip, and leakage gate for the A2 baseline."""

import io
import os
from pathlib import Path
import platform
import shutil
import subprocess

from elftools.elf.elffile import ELFFile

from ..paths import resolve_inside
from .fixture import Fixture


class BuildError(RuntimeError):
    pass


def clean_environment():
    return {"PATH": os.defpath, "LANG": "C", "LC_ALL": "C"}


def preflight():
    if platform.system() != "Linux":
        raise BuildError(
            "ELF smoke requires Linux (Kaggle CPU or a Linux development environment)."
        )
    for name in ("gcc", "strip", "readelf", "objdump"):
        if not shutil.which(name, path=os.defpath):
            raise BuildError(f"Required system tool is missing: {name}.")
    return {
        name: subprocess.run(
            [name, "--version"],
            capture_output=True,
            check=True,
            timeout=10,
            env=clean_environment(),
        )
        .stdout.decode(errors="replace")
        .splitlines()[0]
        for name in ("gcc", "strip", "readelf", "objdump")
    }


def check_leakage(blob: bytes, fixture: Fixture, forbidden: list[str]):
    try:
        elf = ELFFile(io.BytesIO(blob))
        if elf.elfclass != 64 or elf["e_machine"] != "EM_X86_64":
            raise BuildError("Build must be x86-64 ELF.")
        names = [section.name for section in elf.iter_sections()]
        if any(n.startswith((".debug", ".zdebug")) for n in names) or any(
            n in names for n in (".symtab", ".comment")
        ):
            raise BuildError("Debug, symbol or compiler metadata leaked into the baseline.")
    except BuildError:
        raise
    except Exception:
        raise BuildError("Build is not a readable ELF binary.") from None
    for text in [fixture.answer, *fixture.traps.values(), *forbidden]:
        if text and text.encode() in blob:
            raise BuildError("Binary failed the private-data leakage gate.")


def build(fixture: Fixture, root: Path, *, optimization: str):
    root.mkdir(parents=True, exist_ok=True)
    source = resolve_inside(root, "p.c")
    binary = resolve_inside(root, "p")
    source.write_text(fixture.source, encoding="utf-8")
    try:
        subprocess.run(
            [
                "gcc",
                optimization,
                "-fno-ident",
                "-fno-record-gcc-switches",
                f"-ffile-prefix-map={root}=.",
                str(source),
                "-o",
                str(binary),
            ],
            check=True,
            capture_output=True,
            timeout=30,
            env=clean_environment(),
        )
        subprocess.run(
            ["strip", "--strip-all", "--remove-section=.comment", str(binary)],
            check=True,
            capture_output=True,
            timeout=10,
            env=clean_environment(),
        )
        check_leakage(
            binary.read_bytes(),
            fixture,
            [str(root), "p.c", "decode_compare", "baseline", "B0"],
        )
        return binary
    except (subprocess.SubprocessError, OSError):
        raise BuildError("Compiler/strip failed; no build artifacts were approved.") from None
    finally:
        source.unlink(missing_ok=True)
