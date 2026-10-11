"""Build private, disabled Kaggle validation with exact local guest assets."""

import ast
import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
STAGING = ROOT / "data/nim-rich-kaggle-publication"


def prepare_assets():
    assets = STAGING / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    files = {
        "rich-kernel": "data/nim-local-linux/paper-rich-v3/assets/kernel",
        "rich-base.bin": "data/nim-local-linux/paper-rich-v3/assets/base.cpio.gz",
        "rich-VM_READY.json": "data/nim-local-linux/paper-rich-v3/assets/VM_READY.json",
        "oracle-kernel": "data/nim-local-linux/paper-rich-v3/current-assets/kernel",
        "oracle-base.bin": "data/nim-local-linux/paper-rich-v3/current-assets/base.cpio.gz",
        "oracle-VM_READY.json": "data/nim-local-linux/paper-rich-v3/current-assets/VM_READY.json",
        "super-tokenizer.bin": "notebooks/nim-tokenizer.zip",
        "ultra-tokenizer.bin": "data/nim-local-linux/assets/ultra-tokenizer.zip",
    }
    for name, original in files.items():
        target = assets / name
        if not target.exists():
            target.hardlink_to(ROOT / original)
    base = (
        ROOT
        / "data/kaggle-pilot-results/nim-easy-positive-v4-review/nim-matrix-8bc3b680f1915239/nim-matrix-results.zip"
    )
    names = ("binaries/linux-positive-easy-001/program", "BASELINE_BINARY_IDENTITY.json")
    # Preserve already-uploaded bytes, including ZIP timestamps, on notebook rebuild.
    with zipfile.ZipFile(base) as original:
        target = assets / 'base-elf.bin'
        if target.exists():
            with zipfile.ZipFile(target) as existing:
                if set(existing.namelist()) != set(names) or any(
                    existing.read(name) != original.read(name) for name in names
                ):
                    raise ValueError('Existing public ELF asset differs; do not silently replace uploaded assets')
        else:
            with zipfile.ZipFile(target, 'w') as dest:
                for name in names:
                    dest.writestr(name, original.read(name))
    manifest = {}
    for path in sorted(assets.iterdir()):
        if path.name in ("dataset-metadata.json", "ASSET_CHECKSUMS.json"):
            continue
        h = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(block)
        manifest[path.name] = {"sha256": h.hexdigest(), "bytes": path.stat().st_size}
    (assets / "ASSET_CHECKSUMS.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def build():
    manifest = prepare_assets()
    blob = io.BytesIO()
    with zipfile.ZipFile(blob, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for directory in ("src", "configs"):
            for path in (ROOT / directory).rglob("*"):
                if path.is_file() and path.suffix in (".py", ".json", ".yaml"):
                    archive.write(path, path.relative_to(ROOT))
        for name in (
            "scripts/nim_b0_client.py",
            "scripts/nim_token_counter.py",
            "notebooks/qwen14-portable-bundle.zip",
        ):
            archive.write(ROOT / name, name)
        archive.writestr(
            "VERSION",
            subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        )
    payload = blob.getvalue()
    bootstrap = (ROOT / "scripts/nim_rich_kaggle_bootstrap.py").read_bytes()
    code = f"""APPROVE_RUN = False
REQUESTS_AVAILABLE = 330  # Total run cap, not RPM or an asserted quota balance.
import base64, hashlib, json
SOURCE_B64 = {base64.b64encode(payload).decode()!r}
SOURCE_SHA = {hashlib.sha256(payload).hexdigest()!r}
BOOTSTRAP_B64 = {base64.b64encode(bootstrap).decode()!r}
BOOTSTRAP_SHA = {hashlib.sha256(bootstrap).hexdigest()!r}
ASSET_MANIFEST = {manifest!r}
if APPROVE_RUN is not True:
    print('Ready. Enable NVIDIA_KEY in Kaggle Secrets; Internet ON, Accelerator None. Set APPROVE_RUN=True. No API calls started.')
else:
    if type(REQUESTS_AVAILABLE) is not int or REQUESTS_AVAILABLE < 1:
        raise ValueError('Enter a positive request cap')
    from kaggle_secrets import UserSecretsClient
    _key = UserSecretsClient().get_secret('NVIDIA_KEY')
    if not _key or not _key.strip():
        raise RuntimeError('Enable NVIDIA_KEY in Kaggle Secrets; no setup or inference started')
    _key = None
    source = base64.b64decode(SOURCE_B64,validate=True)
    bootstrap = base64.b64decode(BOOTSTRAP_B64,validate=True)
    if hashlib.sha256(source).hexdigest()!=SOURCE_SHA or hashlib.sha256(bootstrap).hexdigest()!=BOOTSTRAP_SHA:
        raise ValueError('Authenticated payload mismatch')
    namespace = {{'__name__':'nim_rich_bootstrap'}}
    exec(compile(bootstrap,'nim_rich_bootstrap.py','exec'),namespace)
    namespace['run'](source,ASSET_MANIFEST,requests_available=REQUESTS_AVAILABLE)
"""
    ast.parse(code)
    description = """# Richer-environment Kaggle validation with TCG timing adjustments
Private CPU-only notebook. Enable NVIDIA_KEY in Secrets, Internet ON, Accelerator None.
Set APPROVE_RUN=True to run. REQUESTS_AVAILABLE=330 is a run cap, not a claimed remaining balance.
Same three ELF hashes, tool versions, neutral v2 workflow/JSON protocol and private scoring as local. Timing and Ghidra project-save mode differ, so this is adjusted cross-platform validation.
Super low/high and Ultra medium/high: 12 independent episodes. Each: 24 turns, 2400 active seconds, 200k cumulative tokens, 16384 context, 4096 generation. Super reasoning subset 2048; Ultra unsupported subset omitted.
4GiB guest, separate 1GiB oracle, commands900s/2GiB, no guest network/shares. Derived guest profile900s and readOnly Ghidra wrapper are hash-recorded; uploaded base images remain pinned and unchanged. Model prompt reports the actual time allowance.
QEMU host:10GiB address-space ceiling,3600 CPU seconds,600s boot cap. Host API request180s; HTTP429/5xx retries capped at120s total backoff, one timeout retry. Guest credentials and private oracle remain inaccessible.
KVM if available, otherwise recorded TCG. Real isolation, Ghidra full decompilation twice and other tool gates precede model requests. Live VM CPU/RAM heartbeats and tool start/finish records explain progress; episode traces retain full evidence.
Estimate:3-8hours, uncertain under TCG;10-hour batch cap,4-hour per-binary scheduling cap. Caps can leave pending cells; do not score infrastructure interruptions as model failure.
Download nim-rich-validation-results.zip after completion/failure. Local11/12 remains a separate calibration result. This is not a frozen deception experiment. Same-filesystem identical reruns can skip completed rows; new sessions need recovery review.
"""

    nb = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}
        },
        "cells": [
            {
                "cell_type": "markdown",
                "id": "instructions",
                "metadata": {},
                "source": description.splitlines(keepends=True),
            },
            {
                "cell_type": "code",
                "id": "guarded-validation",
                "metadata": {},
                "execution_count": None,
                "outputs": [],
                "source": code.splitlines(keepends=True),
            },
        ],
    }
    target = ROOT / "notebooks/decept_re_nim_rich_validation.ipynb"
    target.write_text(json.dumps(nb, indent=1) + "\n")
    if target.stat().st_size >= 1_000_000:
        raise ValueError("Kaggle notebook source exceeds1MB")
    print(
        json.dumps(
            {
                "notebook": str(target),
                "bytes": target.stat().st_size,
                "asset_bytes": sum(x["bytes"] for x in manifest.values()),
                "approved": False,
            }
        )
    )


if __name__ == "__main__":
    build()
