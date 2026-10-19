"""Append-only live progress and bounded Windows sharing-violation recovery."""

import json
import os
from pathlib import Path
import time
import uuid


def save_json(path, value, *, retry_seconds=6):
    path = Path(path)
    temp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    try:
        with temp.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, ensure_ascii=True, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        end = time.monotonic() + retry_seconds
        delay = .02
        while True:
            try:
                temp.replace(path)
                return
            except PermissionError as error:
                if getattr(error, "winerror", None) not in (None, 5, 32, 33) or time.monotonic() >= end:
                    raise
                time.sleep(min(delay, max(0, end-time.monotonic())))
                delay = min(.5, delay*2)
    finally:
        if temp.exists():
            temp.unlink()


def append_event(path, value):
    with Path(path).open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value, ensure_ascii=True, allow_nan=False) + "\n")


def latest_event(path):
    """Ignore a partially appended last line; no rename-sensitive live snapshot."""
    path = Path(path)
    if not path.is_file():
        return None
    try:
        with path.open("rb") as stream:
            stream.seek(0, 2)
            size = stream.tell()
            stream.seek(max(0, size-65536))
            lines = stream.read().split(b"\n")[:-1]
        for line in reversed(lines):
            try:
                value = json.loads(line)
            except (ValueError, UnicodeDecodeError):
                continue
            if isinstance(value, dict):
                return value
    except (PermissionError, FileNotFoundError):
        # A display read must never abort the calculations.
        return None
    return None
