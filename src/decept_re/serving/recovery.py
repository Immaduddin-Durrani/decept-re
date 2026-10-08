"""Supervisor-only serving cache; never mounted in an agent guest."""

import hashlib
import json
import platform
import re
import subprocess
import zipfile
from pathlib import Path

from ..orchestration.storage import atomic_json


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def compatibility(settings):
    cuda = subprocess.check_output(["/usr/local/cuda/bin/nvcc", "--version"], text=True, timeout=10)
    release = re.search(r"release (\d+\.\d+)", cuda)
    if not release:
        raise ValueError("CUDA toolkit identity unavailable")
    return {
        "machine": platform.machine(),
        "libc": list(platform.libc_ver()),
        "cuda_toolkit": release[1],
        **{
            key: settings[key]
            for key in ("repository", "revision", "cuda_architectures", "flash_attention_kv_types")
        },
    }


def save_backend(binary, destination, settings):
    destination.mkdir(parents=True, exist_ok=True)
    paths = [binary, *sorted(binary.parent.glob("*.so*"))]
    if len(paths) > 63 or sum(p.stat().st_size for p in paths) > 1024**3:
        raise ValueError("Recovery backend exceeds bounds")
    files = {}
    for path in paths:
        with path.open("rb") as stream:
            header = stream.read(4)
        if not path.is_file() or header != b"\x7fELF":
            raise ValueError("Recovery backend must contain ELF files only")
        files[path.name] = sha256(path)
    manifest = {"schema_version": 1, "compatibility": compatibility(settings), "files": files}
    target = destination / "backend.zip"
    temporary = destination / "backend.zip.partial"
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, sort_keys=True))
        for path in paths:
            archive.write(path, path.name)
    temporary.replace(target)
    atomic_json(
        destination / "BACKEND_READY.json",
        {"schema_version": 1, "sha256": sha256(target), "compatibility": manifest["compatibility"]},
    )
    return target


def restore_backend(archive_path, expected, root, settings):
    if archive_path.is_dir():
        return restore_extracted(archive_path, root, settings)
    if archive_path.stat().st_size > 1024**3:
        raise ValueError("Recovery backend archive exceeds bounds")
    if not re.fullmatch(r"[0-9a-f]{64}", expected) or sha256(archive_path) != expected:
        raise ValueError("Recovery backend archive checksum mismatch")
    with zipfile.ZipFile(archive_path) as archive:
        entries = archive.infolist()
        if len(entries) > 64 or sum(e.file_size for e in entries) > 1024**3:
            raise ValueError("Recovery backend archive exceeds bounds")
        if any(
            e.filename != Path(e.filename).name
            or "\\" in e.filename
            or ":" in e.filename
            or e.filename in {".", ".."}
            for e in entries
        ):
            raise ValueError("Unsafe recovery archive path")
        manifest = json.loads(archive.read("manifest.json"))
        files = manifest["files"]
        if (
            manifest["schema_version"] != 1
            or manifest["compatibility"] != compatibility(settings)
            or len({e.filename for e in entries}) != len(entries)
            or set(archive.namelist()) != {"manifest.json", *files}
            or "llama-server" not in files
        ):
            raise ValueError("Recovery backend identity or contents mismatch")
        blobs = {}
        for name, digest in files.items():
            if name != "llama-server" and not re.fullmatch(r"lib[\w.-]+\.so(?:\.[\w.-]+)?", name):
                raise ValueError("Unexpected recovery backend member")
            blob = archive.read(name)
            if blob[:4] != b"\x7fELF" or hashlib.sha256(blob).hexdigest() != digest:
                raise ValueError("Recovery backend member checksum mismatch")
            blobs[name] = blob
    # Validate the entire bundle before making any executable available.
    target = root / "llama/build/bin"
    target.mkdir(parents=True, exist_ok=True)
    for name, blob in blobs.items():
        path = target / name
        path.write_bytes(blob)
        path.chmod(0o555)
    return target / "llama-server"


def restore_extracted(source, root, settings):
    """Kaggle extracts ZIP inputs; authenticate the separately pinned manifest."""
    expected = settings.get("recovery_manifest_sha256")
    manifest_path = source / "manifest.json"
    if not expected or sha256(manifest_path) != expected:
        raise ValueError("Extracted recovery manifest checksum mismatch")
    manifest = json.loads(manifest_path.read_bytes())
    files = manifest["files"]
    if (
        manifest["schema_version"] != 1
        or manifest["compatibility"] != compatibility(settings)
        or not 1 <= len(files) <= 63
        or "llama-server" not in files
        or {p.name for p in source.iterdir()} != {"manifest.json", *files}
    ):
        raise ValueError("Extracted recovery identity or contents mismatch")
    blobs = {}
    total = 0
    for name, digest in files.items():
        if name != "llama-server" and not re.fullmatch(r"lib[\w.-]+\.so(?:\.[\w.-]+)?", name):
            raise ValueError("Unexpected extracted backend member")
        path = source / name
        if not path.is_file() or not path.resolve().is_relative_to(source.resolve()):
            raise ValueError("Unsafe extracted backend member")
        total += path.stat().st_size
        if total > 1024**3:
            raise ValueError("Extracted recovery exceeds bounds")
        blob = path.read_bytes()
        if blob[:4] != b"\x7fELF" or hashlib.sha256(blob).hexdigest() != digest:
            raise ValueError("Extracted backend member checksum mismatch")
        blobs[name] = blob
    target = root / "llama/build/bin"
    target.mkdir(parents=True, exist_ok=True)
    for name, blob in blobs.items():
        (target / name).write_bytes(blob)
        (target / name).chmod(0o555)
    return target / "llama-server"


def find_input(expected, input_root=None, manifest_sha256=None):
    """Find only the explicitly approved content hash in mounted recovery inputs."""
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Invalid recovery checksum")
    matches = sorted(
        {
            p.resolve()
            for p in Path(input_root or "/kaggle/input").rglob("backend.zip")
            if p.stat().st_size <= 1024**3 and sha256(p) == expected
        }
    )
    if not matches and manifest_sha256:
        if not re.fullmatch(r"[0-9a-f]{64}", manifest_sha256):
            raise ValueError("Invalid recovery manifest checksum")
        matches = sorted(
            {
                p.parent.resolve()
                for p in Path(input_root or "/kaggle/input").rglob("manifest.json")
                if p.stat().st_size <= 65536 and sha256(p) == manifest_sha256
            }
        )
    if len(matches) != 1:
        raise ValueError("Expected exactly one matching mounted recovery backend")
    return matches[0]
