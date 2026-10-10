"""Build a minimal Linux runtime from operator-selected, trusted system tools.

Never run ldd on an agent binary. This builder runs before any agent exists.
"""

import argparse
import copy
import os
import stat
import hashlib
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess

from ..paths import resolve_inside
from .sandbox import SandboxConfig, SandboxUnavailable


_IMMUTABLE_GUEST_RUNTIME = {}


def verify_runtime(root, *, seal_immutable_guest=False):
    marker = root / "SANDBOX_RUNTIME.json"
    cache_key = str(root.resolve())
    if cache_key in _IMMUTABLE_GUEST_RUNTIME:
        uid, marker_signature, manifest = _IMMUTABLE_GUEST_RUNTIME[cache_key]
        current = marker.stat()
        if (
            os.getuid() == uid
            and (current.st_ino, current.st_size, current.st_mtime_ns) == marker_signature
        ):
            return copy.deepcopy(manifest)
        _IMMUTABLE_GUEST_RUNTIME.pop(cache_key, None)
    try:
        manifest = json.loads(marker.read_text())
        if set(manifest) != {"schema_version", "files"} or manifest["schema_version"] != 1:
            raise ValueError("Invalid runtime manifest")
        actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
        if actual != set(manifest["files"]) | {"SANDBOX_RUNTIME.json"}:
            raise ValueError("Runtime contains undeclared files")
        if any(p.is_symlink() for p in root.rglob("*")):
            raise ValueError("Runtime symlinks are forbidden")
        for relative, expected in manifest["files"].items():
            path = resolve_inside(root, relative)
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError("Runtime checksum mismatch")
        if any((root / name).exists() for name in ("home", "root", "kaggle", "etc")):
            raise ValueError("Host/private trees are forbidden")
    except (OSError, ValueError, TypeError, KeyError):
        raise SandboxUnavailable("Sandbox runtime failed integrity validation.") from None
    if seal_immutable_guest:
        # Only a privilege-dropped supervisor may seal a root-owned tree.
        # No process with that UID can replace entries or change their bytes.
        paths = [root, *root.rglob("*")]
        if (
            not hasattr(os, "getuid")
            or os.getuid() == 0
            or any(
                p.lstat().st_uid != 0
                or p.lstat().st_mode & 0o022
                or stat.S_ISLNK(p.lstat().st_mode)
                for p in paths
            )
        ):
            raise SandboxUnavailable("Runtime is not immutable to the guest UID.")
        value = marker.stat()
        _IMMUTABLE_GUEST_RUNTIME[cache_key] = (
            os.getuid(),
            (value.st_ino, value.st_size, value.st_mtime_ns),
            copy.deepcopy(manifest),
        )
    return manifest


def build_runtime(config, tools):
    if platform.system() != "Linux":
        raise SandboxUnavailable("Runtime construction requires Linux.")
    root = Path(config.runtime_root)
    if root.exists():
        raise ValueError("Runtime destination must not exist; never overwrite a bundle.")
    # Explicit system paths, no PATH lookup or agent-supplied executable.
    sources = (
        {"/bin/sh", "/bin/cat", "/bin/chmod"}
        | {f"/usr/bin/{t}" for t in config.static_tools}
        | set(tools)
    )
    if any(not re.fullmatch(r"/(?:usr/)?bin/[A-Za-z0-9._+-]+", p) for p in sources):
        raise ValueError("Runtime tools must be trusted system executables.")
    environment = {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}
    files = {}
    root.mkdir(mode=0o700, parents=True)
    try:
        for directory in ("proc", "dev", "tmp", "work"):
            (root / directory).mkdir()
        for source in sorted(sources):
            if not Path(source).is_file():
                raise SandboxUnavailable("Required analysis tool is not installed.")
            result = subprocess.run(
                ["/usr/bin/ldd", source],
                env=environment,
                capture_output=True,
                text=True,
                timeout=config.command_seconds,
            )
            if "not found" in result.stdout or result.returncode not in (0, 1):
                raise SandboxUnavailable("Analysis tool dependencies are unavailable.")
            dependencies = re.findall(r"(?:=>\s+|^\s*)(/[^\s()]+)", result.stdout, re.M)
            if result.returncode and not any(
                phrase in result.stdout + result.stderr
                for phrase in ("not a dynamic executable", "statically linked")
            ):
                raise SandboxUnavailable("Analysis tool dependency inspection failed.")
            for path in [source, *dependencies]:
                destination = resolve_inside(root, path.lstrip("/"))
                destination.parent.mkdir(parents=True, exist_ok=True)
                # Dereference trusted system links; bundle has no escaping links.
                digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
                relative = path.lstrip("/")
                if relative in files:
                    if files[relative] != digest:
                        raise ValueError("Conflicting runtime dependency")
                    continue
                shutil.copyfile(path, destination)
                destination.chmod(0o555)
                files[relative] = digest
        (root / "SANDBOX_RUNTIME.json").write_text(
            json.dumps({"schema_version": 1, "files": files}, sort_keys=True, indent=2) + "\n"
        )
        verify_runtime(root)
    except BaseException:
        shutil.rmtree(root)
        raise
    return root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--tool", action="append", default=[])
    args = parser.parse_args()
    config = SandboxConfig.load(args.config)
    build_runtime(config, args.tool)
    print("Curated runtime built; Linux S4 validation is still required.")


if __name__ == "__main__":
    main()
