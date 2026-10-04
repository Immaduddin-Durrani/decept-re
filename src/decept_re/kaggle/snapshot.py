"""Allowlisted immutable code snapshots; no credentials, PDFs or generated data."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

from ..paths import resolve_inside
from ..schemas import canonical_json

ALLOWED_FILES = {"requirements.txt", "requirements-dev.txt", "pyproject.toml", "Makefile"}
ALLOWED_ROOTS = {"src", "configs", "tests", "notebooks"}


def allowed(name):
    return name in ALLOWED_FILES or name.split("/", 1)[0] in ALLOWED_ROOTS


def code_version(root: Path):
    version_file = resolve_inside(root, "VERSION")
    if version_file.exists():
        version = version_file.read_text().strip()
        checksums = json.loads(resolve_inside(root, "CODE_CHECKSUMS.json").read_bytes())
        for relative, expected in checksums.items():
            if (
                not allowed(relative)
                or hashlib.sha256(resolve_inside(root, relative).read_bytes()).hexdigest()
                != expected
            ):
                raise ValueError("Code snapshot checksum mismatch.")
    else:
        if subprocess.check_output(["git", "status", "--porcelain"], cwd=root):
            raise ValueError("Commit code locally before producing versioned artifacts.")
        version = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root).decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", version):
        raise ValueError("Invalid source version.")
    return version


def create_snapshot(code: Path, destination: Path):
    sha = code_version(code)
    names = (
        subprocess.check_output(["git", "ls-tree", "-r", "--name-only", sha], cwd=code)
        .decode()
        .splitlines()
    )
    blobs = {}
    for name in names:
        if allowed(name):
            blob = subprocess.check_output(["git", "show", f"{sha}:{name}"], cwd=code)
            if re.search(rb"(?:KGAT_|nvapi-|sk-)[A-Za-z0-9_-]{12,}", blob):
                raise ValueError("Credential-like value in snapshot source.")
            blobs[name] = blob
    checksums = {name: hashlib.sha256(blob).hexdigest() for name, blob in blobs.items()}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, blob in sorted(blobs.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, blob)
        for name, blob in (
            ("VERSION", (sha + "\n").encode()),
            ("CODE_CHECKSUMS.json", canonical_json(checksums)),
        ):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, blob)
    return sha
