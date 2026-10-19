"""Destructive cleanup boundary and exact reconstruction safety tests."""

import gzip
import hashlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from storage_retirement import Guard, gzip_header, patch_header, restore, sha


def test_guard_refuses_pinned_live_root_and_outside_paths(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    active = root / "active"
    active.mkdir()
    pinned = root / "evidence.json"
    pinned.write_text("keep")
    guard = Guard(root, active, [pinned])
    for path in [root, active, active / "new-image", pinned, tmp_path / "outside"]:
        with pytest.raises(ValueError):
            guard.safe(path)
    assert guard.safe(root / "retired.gz") == root / "retired.gz"
    assert pinned.read_text() == "keep"


def test_gzip_original_header_restores_exact_compressed_bytes(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    first = a / "easy.cpio.gz"
    second = b / "easy.cpio.gz"
    for path, stamp in [(first, 100), (second, 200)]:
        with (
            path.open("wb") as raw,
            gzip.GzipFile(
                filename="easy.cpio", fileobj=raw, mode="wb", compresslevel=1, mtime=stamp
            ) as stream,
        ):
            stream.write(b"public archive" * 1000)
    assert sha(first) != sha(second)
    patch_header(second, gzip_header(first))
    assert sha(first) == sha(second)


@pytest.mark.parametrize("kind", ["concat", "copy"])
def test_restores_exact_bytes_and_refuses_overwrite(tmp_path, kind):
    base = tmp_path / "base"
    base.write_bytes(b"canonical-data")
    tail = tmp_path / "payload"
    tail.write_bytes(b"small-appendix")
    expected = base.read_bytes() + (tail.read_bytes() if kind == "concat" else b"")
    recipe = (
        dict(kind="concat", base="base", base_sha256=sha(base), payload="payload")
        if kind == "concat"
        else dict(kind="copy", source="base", source_sha256=sha(base))
    )
    record = tmp_path / "record.json"
    record.write_text(
        json.dumps(
            dict(
                original="old/image.gz", recipe=recipe, sha256=hashlib.sha256(expected).hexdigest()
            )
        )
    )
    restore(record, tmp_path)
    assert (tmp_path / "old/image.gz").read_bytes() == expected
    with pytest.raises(ValueError, match="overwrite"):
        restore(record, tmp_path)


def test_changed_canonical_input_is_rejected_before_reconstruction(tmp_path):
    base = tmp_path / "base"
    base.write_bytes(b"changed")
    record = tmp_path / "record.json"
    record.write_text(
        json.dumps(
            dict(
                original="image.gz",
                sha256="unused",
                recipe=dict(kind="copy", source="base", source_sha256="wrong"),
            )
        )
    )
    with pytest.raises(ValueError):
        restore(record, tmp_path)
    assert not (tmp_path / "image.gz").exists()
