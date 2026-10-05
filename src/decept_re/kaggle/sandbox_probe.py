"""CPU-only Kaggle S4 preparation. No model/API/GPU access or weaker fallback."""

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ..paths import config_path, resolve_inside, runtime_paths


def probe_on_kaggle(settings, code, out):
    if platform.system() != "Linux":
        raise RuntimeError("Kaggle S4 preparation requires Linux.")
    required = {
        "config_version",
        "sandbox_profile",
        "system_packages",
        "package_timeout_seconds",
        "probe_timeout_seconds",
        "unprivileged_user",
    }
    if set(settings) != required or settings["config_version"] != "kaggle-s4-v1":
        raise ValueError("Unsupported Kaggle S4 settings.")
    if settings["system_packages"] != ["bubblewrap", "util-linux", "binutils", "gcc"]:
        raise ValueError("Unexpected system package set.")
    for field in ("package_timeout_seconds", "probe_timeout_seconds"):
        if type(settings[field]) is not int or not 1 <= settings[field] <= 600:
            raise ValueError("Invalid S4 setup timeout.")
    environment = {
        "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
        "LC_ALL": "C",
        "PYTHONIOENCODING": "utf-8",
    }
    install = [] if os.geteuid() == 0 else ["/usr/bin/sudo", "-n"]
    for arguments in (
        ["/usr/bin/apt-get", "update", "-qq"],
        ["/usr/bin/apt-get", "install", "-y", "-qq", *settings["system_packages"]],
    ):
        subprocess.run(
            [*install, *arguments],
            env=environment,
            check=True,
            timeout=settings["package_timeout_seconds"],
        )
    with tempfile.TemporaryDirectory(prefix="decept-kaggle-s4-") as temp:
        private = Path(temp)
        # Run actual S4 as an unprivileged UID even if Kaggle's notebook is root.
        prefix = []
        if os.geteuid() == 0:
            import pwd

            user = pwd.getpwnam(settings["unprivileged_user"])
            if user.pw_uid == 0:
                raise ValueError("S4 probe user must be unprivileged.")
            os.chown(private, user.pw_uid, user.pw_gid)
            prefix = ["/usr/sbin/runuser", "-u", user.pw_name, "--"]
        profile = json.loads(resolve_inside(code, settings["sandbox_profile"]).read_text())
        profile["runtime_root"] = str(resolve_inside(private, "runtime"))
        profile_path = resolve_inside(private, "sandbox.json")
        profile_path.write_text(json.dumps(profile))
        report = resolve_inside(private, "S4.json")
        for module, arguments in (
            ("decept_re.harness.runtime", ["--config", str(profile_path)]),
            ("decept_re.harness.smoke", ["--config", str(profile_path), "--report", str(report)]),
        ):
            result = subprocess.run(
                [*prefix, sys.executable, "-m", module, *arguments],
                cwd=code,
                env=environment,
                timeout=settings["probe_timeout_seconds"],
            )
            if report.is_file():
                shutil.copyfile(report, resolve_inside(out, "S4_KAGGLE.json"))
            if result.returncode:
                raise RuntimeError("Kaggle S4 setup or isolation probe failed.")
        measured = json.loads(report.read_text())
        if measured.get("status") != "passed":
            raise RuntimeError("Kaggle S4 did not pass.")
        measured["runtime"] = "kaggle"
        measured["source_version"] = resolve_inside(code, "VERSION").read_text().strip()
        resolve_inside(out, "S4_KAGGLE.json").write_text(json.dumps(measured, indent=2) + "\n")


def main():
    out = runtime_paths("kaggle", os.environ).outputs
    out.mkdir(parents=True, exist_ok=True)
    target = resolve_inside(out, "S4_KAGGLE.json")
    try:
        code = runtime_paths("kaggle", os.environ).code
        settings = json.loads(config_path("configs/kaggle_sandbox_smoke.json", code).read_text())
        probe_on_kaggle(settings, code, out)
        print("Kaggle S4 passed; CPU only.")
        return 0
    except Exception as error:
        if not target.is_file():
            target.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "status": "failed",
                        "runtime": "kaggle",
                        "error_type": type(error).__name__,
                    },
                    indent=2,
                )
                + "\n"
            )
        print("Kaggle S4 failed closed; no model or GPU launch.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
