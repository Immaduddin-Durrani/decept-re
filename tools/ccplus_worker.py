"""One CodeContests+ attempt and its durable handoff to the supervisor."""
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
import time


@dataclass(frozen=True)
class Attempt:
    home: Path
    row: dict
    number: int
    schedule_pin: str
    mode: str = "dummy"

    def __post_init__(self):
        if (not re.fullmatch(r"W(?:0[1-9]|10)", self.row["worker"])
                or not re.fullmatch(r"[A-Z0-9-]+", self.row["episode_id"])
                or self.number < 1):
            raise ValueError("Invalid worker attempt")

    @property
    def worker_home(self):
        root = self.home.parent if self.mode == "live" else self.home
        return root / "workers" / self.row["worker"]

    def folder(self, kind):
        return self.worker_home / kind / self.row["episode_id"] / str(self.number)

    @property
    def receipt(self):
        return self.folder("evidence") / "RECEIPT.json"

    @property
    def binding(self):
        payload = dict(mode=self.mode, schedule=self.schedule_pin,
                       row=self.row, attempt=self.number)
        return sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def publish(path, value):
    """Publish only complete JSON. Each attempt owns a fresh destination."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(path.name)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False) as stream:
        stream.write(json.dumps(value, sort_keys=True).encode() + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, path)
    return sha256(path.read_bytes()).hexdigest()


def checked_receipt(attempt, expected_hash=None):
    raw = attempt.receipt.read_bytes()
    digest = sha256(raw).hexdigest()
    value = json.loads(raw)
    if (expected_hash is not None and digest != expected_hash
            or value["binding"] != attempt.binding
            or value["status"] not in {"done", "paused"}
            or value["ended_ns"] < value["started_ns"]):
        raise ValueError("Invalid attempt receipt")
    folders = {"done": "evidence", "paused": "checkpoints"}
    record = attempt.folder(folders[value["status"]]) / value["artifact"]
    if record.resolve().parent != attempt.folder(folders[value["status"]]).resolve():
        raise ValueError("Attempt artifact leaves its owned directory")
    artifact = record.read_bytes()
    if sha256(artifact).hexdigest() != value["artifact_sha256"]:
        raise ValueError("Attempt artifact changed")
    if attempt.mode == "live":
        pointer = json.loads(artifact)
        evidence = attempt.folder("evidence").resolve()
        target = (evidence / pointer["result_path" if value["status"] == "done" else "path"]).resolve()
        expected = pointer["result_sha256" if value["status"] == "done" else "sha256"]
        if not target.is_relative_to(evidence) or sha256(target.read_bytes()).hexdigest() != expected:
            raise ValueError("Live evidence changed")
        if value["status"] == "done":
            manifest = target.with_name("EVIDENCE_MANIFEST.json")
            if sha256(manifest.read_bytes()).hexdigest() != pointer["manifest_sha256"]:
                raise ValueError("Live evidence manifest changed")
    return value, digest


def execute(attempt, prior, backend, *args):
    """Run one backend within an already-owned slot and seal its handoff."""
    if prior:
        previous, digest = prior
        receipt, _ = checked_receipt(previous, digest)
        if (previous.row != attempt.row or receipt["status"] != "paused"
                or previous.mode != attempt.mode or previous.number >= attempt.number):
            raise ValueError("Incompatible continuation")
    for kind in ("runtime", "logs", "checkpoints", "evidence"):
        attempt.folder(kind).mkdir(parents=True, exist_ok=False)
    started = time.perf_counter_ns()
    status, artifact, digest = backend(attempt, prior, *args)
    publish(attempt.receipt, dict(
        binding=attempt.binding, status=status, artifact=artifact.name,
        artifact_sha256=digest, pid=os.getpid(), started_ns=started,
        ended_ns=time.perf_counter_ns(),
        prior_attempt=prior[0].number if prior else None,
        prior_receipt_sha256=prior[1] if prior else None,
    ))


def dummy(attempt, prior, seconds, fault, stop_file):
    """Sleep in steps so the exact dummy checkpoint can be resumed."""
    steps = 0
    if prior:
        path = prior[0].folder("checkpoints") / "DUMMY.json"
        steps = json.loads(path.read_bytes())["steps"]
        if type(steps) is not int or not 0 <= steps < 4:
            raise ValueError("Invalid dummy checkpoint")
    log = attempt.folder("logs") / "STEPS.jsonl"
    with log.open("x", encoding="utf-8") as stream:
        while steps < 4 and not stop_file.exists():
            time.sleep(seconds / 4)
            steps += 1
            print(json.dumps({"step": steps, "dummy": True}), file=stream, flush=True)
            if fault == "raise":
                raise RuntimeError("simulated failure")
            if fault == "exit":
                os._exit(7)
    status = "done" if steps == 4 else "paused"
    artifact = attempt.folder("evidence" if status == "done" else "checkpoints") / "DUMMY.json"
    return status, artifact, publish(artifact, {"steps": steps, "dummy": True})
