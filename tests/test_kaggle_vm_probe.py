"""Ensure the standalone feasibility path cannot request accelerators."""

import hashlib
import json
import sys

import pytest

from decept_re.kaggle import vm_probe


def test_sandbox_runner_keeps_oracle_payload_host_only(monkeypatch, tmp_path):
    from decept_re.paths import config_path

    monkeypatch.setattr(
        vm_probe,
        "config_path",
        lambda value: tmp_path if value == "data/kaggle-vm-staging" else config_path(value),
    )
    root, metadata, _ = vm_probe.prepare("probe", sandbox=True)
    source = (root / "runner.py").read_text()
    compile(source, "runner.py", "exec")
    assert "raise SystemExit(0 if report['status'] == 'passed' else 1)" in source
    assert metadata["enable_gpu"] is False
    assert metadata["enable_tpu"] is False
    # The guest archive is sealed before trusted oracle code is decoded.
    assert source.index("archive.write_bytes") < source.index(
        "for relative, content in host_payload.items()"
    )


@pytest.mark.parametrize("unsafe", ["gpu", "tpu", "public", "extra_file"])
def test_unsafe_staging_refused_before_api_import(monkeypatch, tmp_path, unsafe):
    monkeypatch.setattr(vm_probe, "config_path", lambda value: tmp_path / value)
    monkeypatch.setenv("KAGGLE_USERNAME", "probe")
    # Keep real source and config available, redirect only generated staging.
    real_config_path = vm_probe.config_path
    from decept_re.paths import config_path

    monkeypatch.setattr(
        vm_probe,
        "config_path",
        lambda value: (
            real_config_path("staging") if value == "data/kaggle-vm-staging" else config_path(value)
        ),
    )
    root, metadata, _ = vm_probe.prepare("probe")
    assert hashlib.sha256((root / "runner.py").read_bytes()).hexdigest() == root.name
    if unsafe == "extra_file":
        (root / "unexpected").write_text("refuse")
    else:
        metadata[{"gpu": "enable_gpu", "tpu": "enable_tpu", "public": "is_private"}[unsafe]] = (
            unsafe != "public"
        )
        (root / "kernel-metadata.json").write_text(json.dumps(metadata))
    monkeypatch.setattr(sys, "argv", ["vm_probe", "--upload-child", str(root)])
    # Any attempt to import/contact the SDK would fail differently.
    monkeypatch.setitem(sys.modules, "kaggle", None)
    with pytest.raises(ValueError, match="staging gate failed"):
        vm_probe.main()
