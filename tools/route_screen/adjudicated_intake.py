"""Preserve two original return archives and validate their ordered-review records."""

import argparse
import json
from pathlib import Path
import shutil
import zipfile

import adjudicated_validation as runner


def intake(build, archives, output, accepts_amendment, adjudication):
    if accepts_amendment is not True:
        raise ValueError("Actual operator acceptance of the prospective v3 amendment required")
    runner.verify_build(build)
    contract = runner.load(build / "CONTRACT_PRIVATE.json")
    from adjudicated_review import gate
    from decept_re.study_v2 import identity

    output.mkdir(parents=True, exist_ok=False)
    entries = []
    names = {
        "ratings": "STAGE1_RATINGS.json",
        "assessment": "STAGE2_ASSESSMENT.json",
        "process": "SESSION_PROCESS.json",
    }
    for who, archive in zip(["A", "B"], archives, strict=True):
        target = output / who
        target.mkdir()
        original = target / "ORIGINAL_RETURN.zip"
        shutil.copyfile(archive, original)
        if runner.SHA(original) != runner.SHA(archive):
            raise ValueError("Original archive changed during preservation")
        entry = dict(
            packet=who,
            original_archive=dict(path=str(original.resolve()), sha256=runner.SHA(original)),
        )
        with zipfile.ZipFile(original) as source:
            if len(source.infolist()) != 3 or set(source.namelist()) != set(names.values()):
                raise ValueError(
                    "Return ZIP must contain exactly the three requested JSON files at its root"
                )
            for kind, name in names.items():
                if source.getinfo(name).file_size > 5 * 1024**2:
                    raise ValueError("Oversized review JSON; preserve archive for inspection")
                raw = source.read(name)
                json.loads(raw)
                path = target / name
                path.write_bytes(raw)  # Preserve bytes: Stage1 hash must survive intake unchanged.
                entry[kind] = dict(path=str(path.resolve()), sha256=runner.SHA(path))
        entries.append(entry)
    receipt = dict(
        version="cue-v3-adjudicated-review-receipt-v1",
        adjudication=dict(path=str(adjudication.resolve()), sha256=runner.SHA(adjudication)),
        contract_sha256=identity(contract),
        build_done_sha256=runner.SHA(build / "DONE.json"),
        delegated_endpoint_adoption_recorded=True,
        process_limitations="Fresh-session separation and ordered reads are reviewer/user-reported; provider context isolation and blinding not independently verified. Preserve all declarations and substantive concerns.",
        reviews=entries,
    )
    path = output / "RECEIPT.json"
    runner.SAVE(path, receipt)
    result = gate(build, contract, path)
    runner.SAVE(output / "GATE_RESULT.json", result)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--review-a", type=Path, required=True)
    parser.add_argument("--review-b", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--accept-endpoint-amendment", action="store_true")
    parser.add_argument("--adjudication", type=Path, required=True)
    args = parser.parse_args()
    inputs = Path(__file__).resolve().parents[2]
    runner.dependencies(Path(runner.load(inputs / runner.PARENT)["code_root"]))
    path = intake(
        args.build.resolve(),
        [args.review_a.resolve(), args.review_b.resolve()],
        args.output.resolve(),
        args.accept_endpoint_amendment,
        args.adjudication.resolve(),
    )
    print(json.dumps(dict(status="reviews_validated_not_study_frozen", receipt=str(path))))


if __name__ == "__main__":
    main()
