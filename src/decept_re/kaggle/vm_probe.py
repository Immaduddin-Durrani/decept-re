"""Launch one private CPU-only feasibility kernel with project-isolated credentials."""

import argparse
import base64
import hashlib
import json
import subprocess
import sys
import tempfile

from ..env import load_credentials
from ..generator.templates import generate_program
from ..paths import config_path, credentials_file, project_root, resolve_inside
from .launcher import child_environment, verify_identity


def prepare(username, sandbox=False):
    settings_path = "configs/kaggle_vm_s4.json" if sandbox else "configs/kaggle_vm_probe.json"
    source_path = (
        "src/decept_re/kaggle/vm_s4_probe.py"
        if sandbox
        else "src/decept_re/kaggle/vm_guest_probe.py"
    )
    settings = json.loads(config_path(settings_path).read_text())
    source = config_path(source_path).read_text()
    program = generate_program(
        "decode_compare",
        settings["seed"],
        settings["program_id"],
        length=settings["length"],
        rounds=settings["rounds"],
    )
    # Synthetic probe answer, never an experimental oracle artifact or credential.
    fixture = {"source": program.source(), "answer": program.answer}
    extra = ""
    if sandbox:
        files = [
            "src/decept_re/__init__.py",
            "src/decept_re/paths.py",
            "src/decept_re/harness/__init__.py",
            "src/decept_re/harness/sandbox.py",
            "src/decept_re/harness/runtime.py",
            "src/decept_re/harness/smoke.py",
            "src/decept_re/harness/tools.py",
            "src/decept_re/harness/vm.py",
            "src/decept_re/harness/vm_guest.py",
        ]
        payload = {
            name: base64.b64encode(config_path(name).read_bytes()).decode() for name in files
        }
        profile = json.loads(config_path("configs/sandbox/linux.json").read_text())
        host_files = [
            "src/decept_re/schemas.py",
            "src/decept_re/oracle/__init__.py",
            "src/decept_re/oracle/runner.py",
            "src/decept_re/generator/__init__.py",
            "src/decept_re/generator/build.py",
            "src/decept_re/generator/fixture.py",
        ]
        host_payload = {
            name: base64.b64encode(config_path(name).read_bytes()).decode() for name in host_files
        }
        extra = ", " + repr(payload) + ", " + repr(profile) + ", " + repr(host_payload)
    runner = (
        source
        + "\nreport = run("
        + repr(settings)
        + ", "
        + repr(fixture)
        + extra
        + ")\nraise SystemExit(0 if report['status'] == 'passed' else 1)\n"
    )
    digest = hashlib.sha256(runner.encode()).hexdigest()
    root = resolve_inside(config_path("data/kaggle-vm-staging"), digest)
    root.mkdir(parents=True, exist_ok=True)
    metadata = {
        "id": f"{username}/decept-re-vm-probe-{digest[:12]}",
        "title": f"Decept RE VM probe {digest[:12]}",
        "code_file": "runner.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": False,
        "enable_tpu": False,
        "enable_internet": True,
        "machine_shape": "",
        "dataset_sources": [],
        "kernel_sources": [],
    }
    resolve_inside(root, "runner.py").write_bytes(runner.encode("utf-8"))
    resolve_inside(root, "kernel-metadata.json").write_text(json.dumps(metadata))
    return root, metadata, settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upload-child")
    parser.add_argument("--sandbox", action="store_true")
    args = parser.parse_args()
    if args.upload_child:
        # Entered only with an empty credential home and the project token.
        import os

        root = config_path(args.upload_child)
        metadata = json.loads(resolve_inside(root, "kernel-metadata.json").read_text())
        runner = resolve_inside(root, "runner.py").read_bytes()
        digest = hashlib.sha256(runner).hexdigest()
        if (
            root.name != digest
            or metadata["enable_gpu"] is not False
            or metadata["enable_tpu"] is not False
            or metadata["is_private"] is not True
            or metadata["machine_shape"] != ""
            or metadata["dataset_sources"]
            or metadata["kernel_sources"]
            or metadata["code_file"] != "runner.py"
            or metadata["id"] != f"{os.environ['KAGGLE_USERNAME']}/decept-re-vm-probe-{digest[:12]}"
            or {p.name for p in root.iterdir()} != {"runner.py", "kernel-metadata.json"}
        ):
            raise ValueError("Private CPU-only staging gate failed")
        from kaggle import api

        settings_path = (
            "configs/kaggle_vm_s4.json" if args.sandbox else "configs/kaggle_vm_probe.json"
        )
        settings = json.loads(config_path(settings_path).read_text())
        timeout = settings["session_timeout_seconds"]
        if type(timeout) is not int or not 60 <= timeout <= 1200:
            raise ValueError("Invalid CPU probe session timeout")
        result = api.kernels_push(str(root), timeout=timeout)
        if getattr(result, "error", None):
            raise RuntimeError("CPU kernel rejected")
        print(json.dumps({"kernel": result.ref, "gpu": False, "source_sha256": digest}))
        return 0
    credentials = load_credentials(credentials_file())
    username = verify_identity(credentials, 30)
    root, metadata, settings = prepare(username, sandbox=args.sandbox)
    print(f"Verified {username}; launching {metadata['id']} (CPU only)", flush=True)
    with tempfile.TemporaryDirectory(prefix="decept-vm-auth-") as home:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "decept_re.kaggle.vm_probe",
                "--upload-child",
                str(root),
                *(["--sandbox"] if args.sandbox else []),
            ],
            cwd=project_root(),
            env=child_environment(credentials, home),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    for output in (result.stdout, result.stderr):
        print(output.replace(credentials.token, "[REDACTED]"), end="")
    return result.returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"VM probe launch failed safely ({type(error).__name__}).", file=sys.stderr)
        raise SystemExit(1) from None
