"""Standalone checksummed bootstrap; runtime dependencies stay in temporary storage."""

import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


def start(encoded, expected, launch):
    blob = base64.b64decode(encoded)
    if hashlib.sha256(blob).hexdigest() != expected:
        raise ValueError("Snapshot digest mismatch")
    with tempfile.TemporaryDirectory(prefix="decept-pilot-code-") as temporary:
        root = Path(temporary)
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            for name in archive.namelist():
                if (
                    name.startswith("/")
                    or "\\" in name
                    or ":" in name
                    or any(p in {"", ".", ".."} for p in name.split("/"))
                ):
                    raise ValueError("Unsafe snapshot entry")
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(archive.read(name))
        checksums = json.loads((root / "CODE_CHECKSUMS.json").read_bytes())
        for name, digest in checksums.items():
            if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
                raise ValueError("Snapshot member checksum mismatch")
        settings = json.loads((root / "configs/kaggle_pilot.json").read_bytes())
        dependencies = root / "dependencies"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--quiet",
                "--target",
                str(dependencies),
                *settings["bootstrap_requirements"],
            ],
            check=True,
            capture_output=True,
            timeout=settings["bootstrap_timeout_seconds"],
        )
        # A later notebook cell must not reuse modules from an expired snapshot.
        for name in list(sys.modules):
            if name == "decept_re" or name.startswith("decept_re."):
                del sys.modules[name]
        sys.path[:0] = [str(dependencies), str(root / "src")]
        from decept_re.orchestration.pilot import run

        return run(launch)
