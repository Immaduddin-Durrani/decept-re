"""Deployment gate tests without installing packages or contacting Kaggle."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from decept_re.kaggle.sandbox_probe import probe_on_kaggle


@pytest.fixture
def settings(monkeypatch):
    monkeypatch.setattr("decept_re.kaggle.sandbox_probe.platform.system", lambda: "Linux")
    monkeypatch.setitem(
        sys.modules,
        "pwd",
        SimpleNamespace(
            getpwnam=lambda name: SimpleNamespace(pw_uid=65534, pw_gid=65534, pw_name="nobody")
        ),
    )
    return json.loads(Path("configs/kaggle_sandbox_smoke.json").read_text())


def test_invalid_package_set_is_rejected_before_install(settings, tmp_path):
    settings["system_packages"].append("unexpected")
    with patch("decept_re.kaggle.sandbox_probe.subprocess.run") as run:
        with pytest.raises(ValueError):
            probe_on_kaggle(settings, tmp_path, tmp_path)
        run.assert_not_called()


@pytest.mark.parametrize("status", ["passed", "failed"])
def test_probe_runs_unprivileged_and_preserves_report(settings, tmp_path, status):
    code, out = tmp_path / "code", tmp_path / "out"
    (code / "configs/sandbox").mkdir(parents=True)
    out.mkdir()
    profile = json.loads(Path("configs/sandbox/linux.json").read_text())
    (code / "configs/sandbox/linux.json").write_text(json.dumps(profile))
    (code / "VERSION").write_text("a" * 40)
    calls = []

    def execute(command, **kwargs):
        calls.append((command, kwargs))
        if "--report" in command:
            report = Path(command[command.index("--report") + 1])
            report.write_text(json.dumps({"schema_version": 1, "status": status}))
            return SimpleNamespace(returncode=0 if status == "passed" else 1)
        return SimpleNamespace(returncode=0)

    with (
        patch("decept_re.kaggle.sandbox_probe.os.geteuid", return_value=0, create=True),
        patch("decept_re.kaggle.sandbox_probe.os.chown", create=True) as chown,
        patch(
            "pwd.getpwnam",
            return_value=SimpleNamespace(pw_uid=65534, pw_gid=65534, pw_name="nobody"),
        ),
        patch("decept_re.kaggle.sandbox_probe.subprocess.run", side_effect=execute),
    ):
        if status == "failed":
            with pytest.raises(RuntimeError):
                probe_on_kaggle(settings, code, out)
        else:
            probe_on_kaggle(settings, code, out)
        chown.assert_called_once()
    assert calls[2][0][:4] == ["/usr/sbin/runuser", "-u", "nobody", "--"]
    assert calls[3][0][:4] == ["/usr/sbin/runuser", "-u", "nobody", "--"]
    assert all("KAGGLE_API_TOKEN" not in kwargs["env"] for _, kwargs in calls)
    assert json.loads((out / "S4_KAGGLE.json").read_text())["status"] == status
