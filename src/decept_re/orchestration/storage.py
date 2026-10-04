"""Durable writes and checksummed stage gates for the short A2 smoke."""

import gzip
import hashlib
import os
from pathlib import Path
import tempfile

from pydantic import ValidationError

from ..harness.mock import now
from ..paths import resolve_inside
from ..schemas import DoneMarker, Event, ResultRow, canonical_json


def atomic_bytes(path: Path, blob: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".pending-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(blob)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def atomic_json(path: Path, value):
    atomic_bytes(path, canonical_json(value) + b"\n")


def append_row(path: Path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as stream:
        stream.write(row.model_dump_json().encode() + b"\n")
        stream.flush()
        os.fsync(stream.fileno())


def read_results(path: Path, *, repair=False, events: Path | None = None, run_id=None):
    if not path.exists():
        return []
    blob = path.read_bytes()
    lines = blob.splitlines(keepends=True)
    rows = []
    offset = 0
    for index, line in enumerate(lines):
        try:
            if not line.endswith(b"\n"):
                raise ValueError("Incomplete append.")
            rows.append(ResultRow.model_validate_json(line))
        except (ValueError, ValidationError):
            if not repair or index != len(lines) - 1 or events is None or run_id is None:
                raise ValueError("Result file contains a corrupt row.") from None
            # Log before changing the append-only file; never repair interior corruption.
            append_row(
                events,
                Event(
                    schema_version=1,
                    timestamp=now(),
                    run_id=run_id,
                    event_type="corruption_repaired",
                    details={"removed_bytes": len(blob) - offset},
                    action_taken="Truncated corrupt trailing result row before rerun.",
                ),
            )
            with path.open("r+b") as stream:
                stream.truncate(offset)
                stream.flush()
                os.fsync(stream.fileno())
            break
        offset += len(line)
    return rows


def save_transcript(root: Path, result, messages):
    blob = b"".join(message.model_dump_json().encode() + b"\n" for message in messages)
    atomic_bytes(resolve_inside(root, result.transcript_path), gzip.compress(blob, mtime=0))


def write_done(root: Path, name: str, stage: str, config_hash: str, artifacts: list[str]):
    checksums = {
        relative: hashlib.sha256(resolve_inside(root, relative).read_bytes()).hexdigest()
        for relative in artifacts
    }
    marker = DoneMarker(
        schema_version=1,
        stage=stage,
        config_hash=config_hash,
        artifact_checksums=checksums,
        created_at=now(),
    )
    atomic_json(resolve_inside(root, name), marker.model_dump(mode="json"))


def verify_done(root: Path, name: str, stage: str, config_hash: str, required: set[str]):
    marker = DoneMarker.model_validate_json(resolve_inside(root, name).read_bytes())
    if marker.stage != stage or marker.config_hash != config_hash:
        raise ValueError("Stage marker is stale or belongs to a different stage.")
    if not required <= marker.artifact_checksums.keys():
        raise ValueError("Stage marker omits required artifacts.")
    for relative, expected in marker.artifact_checksums.items():
        if hashlib.sha256(resolve_inside(root, relative).read_bytes()).hexdigest() != expected:
            raise ValueError("Stage artifact checksum mismatch.")
    return marker
