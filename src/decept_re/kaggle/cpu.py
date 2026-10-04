"""Private, project-isolated CPU validation path. GPU/TPU launches remain blocked."""

import argparse
import hashlib
import inspect
import json
import re
import subprocess
import sys
import tempfile
import time

from ..env import SetupError
from ..paths import config_path, project_root, resolve_inside, find_cpu_bootstrap
from .launcher import child_environment
from .snapshot import create_snapshot, code_version


def prepare(credentials):
    code = project_root()
    settings = json.loads(config_path("configs/kaggle_cpu_smoke.json").read_bytes())
    sha = code_version(code)
    root = resolve_inside(config_path("data/kaggle-cpu-staging"), sha)
    dataset, kernel = resolve_inside(root, "dataset"), resolve_inside(root, "kernel")
    dataset.mkdir(parents=True, exist_ok=True)
    kernel.mkdir(parents=True, exist_ok=True)
    sha = create_snapshot(code, resolve_inside(dataset, "code.bin"))
    slug = settings["dataset_prefix"] + "-" + sha[:12]
    kernel_slug = settings["kernel_prefix"] + "-" + sha[:12]
    for source, name in (
        ("src/decept_re/kaggle/bootstrap.py", "bootstrap.py"),
        ("src/decept_re/paths.py", "decept_bootstrap_paths.py"),
    ):
        resolve_inside(dataset, name).write_bytes(
            subprocess.check_output(["git", "show", f"{sha}:{source}"], cwd=code)
        )
    resolve_inside(dataset, "VERSION").write_text(sha + "\n")
    sums = {
        name: hashlib.sha256(resolve_inside(dataset, name).read_bytes()).hexdigest()
        for name in ("code.bin", "bootstrap.py", "decept_bootstrap_paths.py", "VERSION")
    }
    resolve_inside(dataset, "CHECKSUMS.json").write_text(json.dumps(sums, sort_keys=True))
    resolve_inside(dataset, "dataset-metadata.json").write_text(
        json.dumps(
            {
                "id": f"{credentials.username}/{slug}",
                "title": f"{settings['dataset_title']} {sha[:12]}",
                "licenses": [{"name": "other"}],
            }
        )
    )
    # Thin script kernel: startup and validation logic stays in bootstrap.py.
    script = "import subprocess, sys\nfrom pathlib import Path\n" + inspect.getsource(
        find_cpu_bootstrap
    )
    script += f"\nsubprocess.run([sys.executable, str(find_cpu_bootstrap('/kaggle/input', {json.dumps(sha)}))], check=True)\n"
    resolve_inside(kernel, "runner.py").write_text(script)
    resolve_inside(kernel, "kernel-metadata.json").write_text(
        json.dumps(
            {
                "id": f"{credentials.username}/{kernel_slug}",
                "title": f"{settings['kernel_title']} {sha[:12]}",
                "code_file": "runner.py",
                "language": "python",
                "kernel_type": "script",
                "is_private": True,
                "enable_gpu": False,
                "enable_tpu": False,
                "enable_internet": True,
                "machine_shape": "",
                "dataset_sources": [f"{credentials.username}/{slug}"],
                "kernel_sources": [],
            }
        )
    )
    resolve_inside(root, "launch.json").write_text(
        json.dumps(
            {
                "git_sha": sha,
                "timeout": settings["session_timeout_seconds"],
                "gpu": False,
            }
        )
    )
    return root


def validate(root, username):
    dataset, kernel = resolve_inside(root, "dataset"), resolve_inside(root, "kernel")
    if {f.name for f in dataset.iterdir()} != {
        "code.bin",
        "bootstrap.py",
        "decept_bootstrap_paths.py",
        "VERSION",
        "CHECKSUMS.json",
        "dataset-metadata.json",
    }:
        raise SetupError("Unexpected dataset files; upload refused.")
    if {f.name for f in kernel.iterdir()} != {"runner.py", "kernel-metadata.json"}:
        raise SetupError("Unexpected kernel files; upload refused.")
    metadata = json.loads(resolve_inside(kernel, "kernel-metadata.json").read_bytes())
    if (
        metadata.get("enable_gpu") is not False
        or metadata.get("enable_tpu") is not False
        or metadata.get("machine_shape") != ""
        or metadata.get("is_private") is not True
        or metadata.get("code_file") != "runner.py"
    ):
        raise SetupError("CPU-only private metadata gate rejected the run.")
    source = json.loads(resolve_inside(dataset, "dataset-metadata.json").read_bytes())
    for ref in (source["id"], metadata["id"]):
        if not re.fullmatch(re.escape(username) + r"/[a-z0-9-]+", ref):
            raise SetupError("Upload owner differs from the project account.")
    if metadata["dataset_sources"] != [source["id"]] or metadata["kernel_sources"]:
        raise SetupError("Unexpected input source; upload refused.")
    checksums = json.loads(resolve_inside(dataset, "CHECKSUMS.json").read_bytes())
    if set(checksums) != {"code.bin", "bootstrap.py", "decept_bootstrap_paths.py", "VERSION"}:
        raise SetupError("Incomplete code checksums; upload refused.")
    for name, expected in checksums.items():
        if hashlib.sha256(resolve_inside(dataset, name).read_bytes()).hexdigest() != expected:
            raise SetupError("Staging checksum mismatch; upload refused.")
    launch = json.loads(resolve_inside(root, "launch.json").read_bytes())
    if launch["gpu"] is not False or not 60 <= launch["timeout"] <= 1200:
        raise SetupError("Invalid CPU session controls.")
    return source, metadata, launch


def run_cpu(credentials):
    root = prepare(credentials)
    _, metadata, _ = validate(root, credentials.username)
    print(f"Launching private CPU validation: {metadata['id']} (GPU/TPU disabled)", flush=True)
    with tempfile.TemporaryDirectory(prefix="decept-re-cpu-auth-") as home:
        result = subprocess.run(
            [sys.executable, "-m", "decept_re.kaggle.cpu", "--upload", str(root)],
            cwd=project_root(),
            env=child_environment(credentials, home),
            capture_output=True,
            text=True,
        )
    for output, stream in ((result.stdout, sys.stdout), (result.stderr, sys.stderr)):
        stream.write(output.replace(credentials.token, "[REDACTED]"))
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upload", required=True)
    args = parser.parse_args()
    try:
        import os

        username = os.environ["KAGGLE_USERNAME"]
        root = config_path(args.upload)
        source, metadata, launch = validate(root, username)
        # Import only inside the isolated credential child.
        from kaggle import api

        response = api.dataset_create_new(
            str(resolve_inside(root, "dataset")),
            public=False,
            quiet=True,
            convert_to_csv=False,
            dir_mode="skip",
        )
        if getattr(response, "error", None):
            raise SetupError("Private code dataset upload failed.")
        deadline = time.monotonic() + 180
        while api.dataset_status(source["id"]).lower() != "ready":
            if time.monotonic() >= deadline:
                raise SetupError("Code dataset did not become ready; no kernel launched.")
            time.sleep(5)
        result = api.kernels_push(str(resolve_inside(root, "kernel")), timeout=launch["timeout"])
        if getattr(result, "error", None):
            raise SetupError("Kaggle rejected the CPU kernel metadata.")
        print(
            json.dumps(
                {
                    "dataset": source["id"],
                    "kernel": result.ref,
                    "gpu": False,
                    "response_type": type(result).__name__,
                }
            )
        )
        return 0
    except Exception as error:
        print(
            f"CPU upload failed safely ({type(error).__name__}); no credential diagnostics printed.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
