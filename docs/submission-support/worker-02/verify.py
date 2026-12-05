"""Verify this publication contribution without importing experiment launchers."""
import ast
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    records = read_csv(ROOT / "FILE_MANIFEST.csv")
    for record in records:
        path = (ROOT / record["relative_path"]).resolve()
        if not path.is_relative_to(ROOT.resolve()):
            raise ValueError("Manifest path escapes contribution")
        data = path.read_bytes()
        if len(data) != int(record["bytes"]) or hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ValueError("Manifest mismatch: " + record["relative_path"])
    actual = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()}
    listed = {r["relative_path"] for r in records}
    if actual != listed | {"FILE_MANIFEST.csv"}:
        raise ValueError("Manifest coverage differs from contribution files")
    first = read_csv(ROOT / "outcomes/study1-worker02-selected.csv")
    second = read_csv(ROOT / "outcomes/study2-worker02.csv")
    if len(first) != 176 or len({r["episode_id"] for r in first}) != 176:
        raise ValueError("Study 1 allocation identity/count mismatch")
    if sum(r["recorded_outcome"] == "solved" for r in first) != 117:
        raise ValueError("Study 1 outcome mismatch")
    if len(second) != 16 or len({r["study_episode_id"] for r in second}) != 16:
        raise ValueError("Study 2 identity/count mismatch")
    if sum(r["solved"].lower() in ("true", "1") for r in second) != 13:
        raise ValueError("Study 2 outcome mismatch")
    for row in json.loads((ROOT / "historical-source/SOURCE_BINDINGS.json").read_bytes()):
        path = ROOT / row["path"]
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise ValueError("Historical source copy differs: " + row["path"])
        if path.suffix == ".py":
            ast.parse(data, filename=row["path"])
    analyses = json.loads((ROOT / "results/offline-reproduction.json").read_bytes())
    if analyses["status"] != "passed" or len(analyses["comparisons"]) != 29:
        raise ValueError("Missing offline numerical comparisons")
    print(json.dumps({"status": "passed", "manifest_files": len(records),
                      "study1": [176, 117, 59], "study2": [16, 13, 3],
                      "offline_output_matches": 29}))


if __name__ == "__main__":
    main()
