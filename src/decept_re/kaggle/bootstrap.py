"""Standalone CPU bootstrap; thin Kaggle runner calls this saved library module."""

import hashlib
import json
import os
import subprocess
import sys
import zipfile

from decept_bootstrap_paths import bootstrap_locations, resolve_inside


def main():
    dataset, code, environment, out = bootstrap_locations(__file__)
    out.mkdir(parents=True, exist_ok=True)
    status = {"schema_version": 1, "status": "failed", "gpu_enabled": False}
    try:
        checksums = json.loads(resolve_inside(dataset, "CHECKSUMS.json").read_bytes())
        for name, expected in checksums.items():
            if hashlib.sha256(resolve_inside(dataset, name).read_bytes()).hexdigest() != expected:
                raise ValueError("Dataset checksum mismatch.")
        with zipfile.ZipFile(resolve_inside(dataset, "code.bin")) as archive:
            for item in archive.infolist():
                destination = resolve_inside(code, item.filename)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(archive.read(item))
        subprocess.run(
            [sys.executable, "-m", "venv", "--without-pip", "--copies", str(environment)],
            check=True,
            timeout=60,
        )
        python = resolve_inside(environment, "bin/python")
        # Install the identical locked runtime/dev set in an isolated Linux environment.
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "--python",
                str(python),
                "install",
                "-r",
                str(resolve_inside(code, "requirements-dev.txt")),
            ],
            check=True,
            timeout=600,
        )
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "--python",
                str(python),
                "install",
                "--no-build-isolation",
                "--no-deps",
                "-e",
                str(code),
            ],
            check=True,
            timeout=60,
        )
        env = {
            k: v
            for k, v in os.environ.items()
            if not any(s in k.upper() for s in ("TOKEN", "SECRET", "KEY", "PASSWORD"))
        }
        env.update(DECEPT_RE_CODE_ROOT=str(code), DECEPT_RE_OUTPUT_ROOT=str(out))
        subprocess.run(
            [sys.executable, "-m", "pip", "--python", str(python), "check"], check=True, timeout=60
        )
        for command in (
            ["-m", "pytest", "-q"],
            ["-m", "decept_re.orchestration.walking"],
            ["-m", "decept_re.generator.smoke"],
            ["-m", "decept_re.kaggle.sandbox_probe"],
        ):
            subprocess.run([str(python), *command], cwd=code, env=env, check=True, timeout=180)
        status["status"] = "complete"
    except Exception as error:
        # Only type is retained; request bodies/env/answer keys never enter diagnostics.
        status["error_type"] = type(error).__name__
        raise
    finally:
        resolve_inside(out, "CPU_SMOKE_STATUS.json").write_text(json.dumps(status, indent=2))


if __name__ == "__main__":
    main()
