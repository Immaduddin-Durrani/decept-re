"""Recover base metadata from immutable archives without weakening verification."""

import copy
import json
import re
from pathlib import Path
import screen_composition as composition
import candidate_integration as base


def redact_tokens(text):
    # A token prefix inside a filename such as backgroundtask-l1 is not a secret.
    return re.sub(r"(?<![A-Za-z0-9_])(?:nvapi-|KGAT_|sk-)[A-Za-z0-9_-]+", "[REDACTED]", text)


def recover(original, role, destination, deadline):
    saved = base.load(original / f"BASE-{role}.json")
    path = Path(saved["base_path"])
    if base.SHA(path) != saved["base_sha256"]:
        raise ValueError("Saved compressed base changed")
    info = composition.scan(path, captures=(composition.MANIFEST,), deadline=deadline)
    manifest = json.loads(info["captured"][composition.MANIFEST])
    actual = {
        n.removeprefix("runtime/"): r["sha256"]
        for n, r in info["inventory"].items()
        if n.startswith("runtime/")
        and r["mode"] & 0o170000 == 0o100000
        and n != composition.MANIFEST
    }
    if manifest != dict(schema_version=1, files=actual):
        raise ValueError("Actual task-free runtime manifest is inconsistent")
    records = base.load(original / "BUILD_RECORDS.json")
    record = next(r for r in records if r["program_id"] == "high-serving-v1-001")
    binary = (original / record["binary_path"]).read_bytes()
    label = "super-high-v1--high-serving-v1-001-" + role
    image = original / "images" / (label + ".cpio.gz")
    with image.open("rb") as stream:
        stream.seek(saved["base_bytes"])
        payload = stream.read(5 * 1024**2 + 1)
    recovered = copy.deepcopy(saved)
    recovered["manifest"] = copy.deepcopy(manifest)
    if role == "analysis":
        recovered["manifest"]["files"]["task/program"] = record["binary_sha256"]
    recovered["inventory"] = info["inventory"]
    payload_rows = composition.validate_payload(payload, recovered, binary)
    recovered["reference_inventory"] = dict(info["inventory"], **payload_rows)
    recovered["base_unpacked"] = info["total"]
    # Require an exact explanation of all differences by the old redactor.
    old_redacted = re.sub(
        r"(?:nvapi-|KGAT_|sk-)[A-Za-z0-9_-]+", "[REDACTED]", json.dumps(recovered)
    )
    if json.loads(old_redacted) != saved:
        raise ValueError("Metadata differs beyond the reviewed redaction damage")
    if destination is not None:
        base.SAVE(destination, recovered)
    return recovered
