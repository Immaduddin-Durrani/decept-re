"""CodeContests+ R2 job boundary and local corpus preflight.

This module prepares immutable inputs for one episode. It has no provider or
guest side effects. An episode backend must consume the returned job identity
and return its own retained result and evidence receipt.
"""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json

CORPUS_ID = "external120-offline-r2"


@dataclass(frozen=True)
class Job:
    episode_id: str
    worker: str
    milestone: str
    program_id: str
    model_id: str
    condition: str
    analysis: Path
    oracle: Path
    analysis_sha256: str
    oracle_sha256: str
    scoring_spec: dict


def _file(root: Path, relative: str, expected: str) -> Path:
    if len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected):
        raise ValueError("Invalid corpus digest")
    path = root / relative
    if (Path(relative).is_absolute() or not path.resolve().is_relative_to(root.resolve())
            or path.is_symlink() or not path.is_file()):
        raise ValueError("Corpus file is missing or leaves its root")
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Corpus file digest differs from schedule")
    return path


def prepare(row: dict, corpus: Path) -> Job:
    if row["corpus_id"] != CORPUS_ID or row["group"] != "ccplus":
        raise ValueError("Wrong corpus for CodeContests+ R2")
    interfaces = json.loads((corpus / "interfaces.json").read_text(encoding="utf-8"))
    if row["program_id"] not in interfaces["programs"]:
        raise ValueError("Assigned program lacks an explicit scoring rule")
    spec = dict(interfaces["default"])
    spec.update(interfaces["programs"][row["program_id"]])
    if (spec.get("input") != "stdin" or spec.get("correct") != {"exit": [0]}
            or spec.get("wrong") != {"exit": [3]} or spec.get("program_timeout") != 5
            or spec.get("on_timeout", "error") != "error"
            or spec.get("task_line") !=
            "Provide one input line accepted by the program. Exit 0 means accepted."):
        raise ValueError("Assigned program has an unexpected scoring rule")
    return Job(
        episode_id=row["episode_id"], worker=row["worker"],
        milestone=row["milestone"], program_id=row["program_id"],
        model_id=row["model_id"], condition=row["condition_code"],
        analysis=_file(corpus, row["analysis_path"], row["analysis_sha256"]),
        oracle=_file(corpus, row["oracle_path"], row["oracle_sha256"]),
        analysis_sha256=row["analysis_sha256"],
        oracle_sha256=row["oracle_sha256"],
        scoring_spec=spec,
    )


def identity(row: dict) -> tuple[str, str, str, str, str]:
    """The same identity is carried through dummy dispatch and future receipts."""
    return (row["episode_id"], row["worker"], row["milestone"],
            row["analysis_sha256"], row["oracle_sha256"])
