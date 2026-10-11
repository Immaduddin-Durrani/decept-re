"""Guarded Kaggle restore of checksum-pinned source and offline VM assets."""

import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile


def restore_source(blob, destination):
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        if (
            len(archive.infolist()) > 2000
            or sum(x.file_size for x in archive.infolist()) > 20_000_000
        ):
            raise ValueError("Source payload too large")
        for member in archive.infolist():
            path = destination / member.filename
            if (
                not path.resolve().is_relative_to(destination.resolve())
                or "\\" in member.filename
                or ":" in member.filename
            ):
                raise ValueError("Unsafe source member")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.read(member))


def find_assets(input_root=Path('/kaggle/input')):
    slug = 'decept-re-rich-validation-assets-v1'
    for source in (input_root / 'datasets/zalzalakhan' / slug, input_root / slug):
        if source.is_dir():
            return source
    raise RuntimeError('Attach the private rich-validation assets dataset; no API calls started')


def run(blob, manifest, *, requests_available):
    work = Path("/kaggle/working")
    root = work / "rich-validation-repo"
    restore_source(blob, root)
    sys.path.insert(0, str(root / "src"))
    source = find_assets()
    print(json.dumps({'action': 'VERIFYING_INPUT_ASSETS', 'path': str(source)}), flush=True)
    for name, expected in manifest.items():
        path = source / name
        if path.stat().st_size != expected["bytes"]:
            raise ValueError("Input asset size mismatch")
        h = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(block)
        if h.hexdigest() != expected["sha256"]:
            raise ValueError("Input asset checksum mismatch")
    asset_root = root / "data/kaggle-rich-assets"
    mappings = {
        "rich/kernel": "rich-kernel",
        "rich/base.cpio.gz": "rich-base.bin",
        "rich/VM_READY.json": "rich-VM_READY.json",
        "oracle/kernel": "oracle-kernel",
        "oracle/base.cpio.gz": "oracle-base.bin",
        "oracle/VM_READY.json": "oracle-VM_READY.json",
        "base-elf.zip": "base-elf.bin",
        "ultra-tokenizer.zip": "ultra-tokenizer.bin",
    }
    for target, original in mappings.items():
        path = asset_root / target
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.symlink_to(source / original)
    super_path = root / "notebooks/nim-tokenizer.zip"
    super_path.parent.mkdir(exist_ok=True)
    if not super_path.exists():
        super_path.symlink_to(source / "super-tokenizer.bin")
    deps = [
        "pydantic==2.13.5",
        "python-dotenv==1.2.4",
        "requests==2.34.2",
        "pyelftools==0.33",
        "tokenizers==0.22.2",
        "Jinja2==3.1.6",
        "PyYAML==6.0.3",
    ]
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--quiet", *deps], check=True, timeout=300
    )
    if not shutil.which("qemu-system-x86_64"):
        subprocess.run(["apt-get", "update", "-qq"], check=True, timeout=180)
        subprocess.run(
            ["apt-get", "install", "-y", "-qq", "--no-install-recommends", "qemu-system-x86"], check=True, timeout=300
        )
    settings = json.loads((root / "configs/nim_kaggle_rich_validation.json").read_bytes())
    for key in ("assets", "oracle_assets", "archive"):
        settings[key] = settings[key].replace("ASSET_ROOT", str(asset_root))
    settings["tokenizers"]["ultra"] = str(asset_root / "ultra-tokenizer.zip")
    settings["qemu"] = shutil.which("qemu-system-x86_64")
    settings["accelerator"] = "kvm" if os.access("/dev/kvm", os.R_OK | os.W_OK) else "tcg"
    settings["max_requests"] = min(settings["max_requests"], requests_available)
    config = root / "configs/validated_kaggle_runtime.json"
    config.write_text(json.dumps(settings, indent=2))
    out = root / settings["output"]
    out.mkdir(parents=True, exist_ok=True)
    print(
        json.dumps(
            {
                "action": "KAGGLE_VALIDATION_STARTED",
                "accelerator": settings["accelerator"],
                "episodes": 12,
                "request_cap": settings["max_requests"],
                "output": str(out),
            }
        ),
        flush=True,
    )
    try:
        from decept_re.kaggle.rich_validation import run as validate

        code = validate(config)
        print(json.dumps({"action": "KAGGLE_VALIDATION_FINISHED", "exit_code": code}), flush=True)
    finally:
        # Reports only: never package VM images, source archives or credentials.
        destination = work / "nim-rich-validation-results.zip"
        with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in out.rglob("*"):
                if (
                    path.is_file()
                    and path.suffix in (".json", ".jsonl", ".gz", ".log")
                    and not path.name.endswith(".cpio.gz")
                ):
                    archive.write(path, path.relative_to(out))
        print("Download: " + str(destination), flush=True)
