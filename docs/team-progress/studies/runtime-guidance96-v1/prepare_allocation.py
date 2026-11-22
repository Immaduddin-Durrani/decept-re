"""Regenerate the 96 new assignments from frozen, outcome-free source tables."""

import csv
import hashlib
import json
import random
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent
STUDY = "runtime-guidance96-v1"
MODEL = "meta/muse-glimmer-30b"
ARMS = (
    ("misleading", "original"),
    ("misleading", "warning"),
    ("neutral", "original"),
    ("neutral", "warning"),
)


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(name, fields, rows):
    with (ROOT / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    if (ROOT / "FREEZE.json").exists():
        raise ValueError("Allocation is frozen; use the guidance96 offline verifier")
    programs = read_csv(ROOT / "sources/program-inventory.csv")
    parents = read_csv(ROOT / "sources/runtime-parent-cells.csv")
    assert len(programs) == 30
    assert len(parents) == 60
    parent_index = {(r["program"], r["runtime_variant"]): r for r in parents}
    assert len(parent_index) == 60
    selection_rng = random.Random(20261123)
    allocation_rng = random.Random(20261124)
    families = sorted({r["family"] for r in programs})
    hard_families = sorted({r["family"] for r in programs if r["tier"] == "hard"})
    extra_family = allocation_rng.choice(hard_families)
    selected = []
    omitted = []
    for family in families:
        frame = sorted(
            (r for r in programs if r["family"] == family),
            key=lambda r: r["program"],
        )
        assert len(frame) == 5
        sample = selection_rng.sample(frame, 4)
        sampled_ids = {r["program"] for r in sample}
        omitted.extend(r for r in frame if r["program"] not in sampled_ids)
        allocation_rng.shuffle(sample)
        owners = ["worker-03", "worker-03", "worker-01", "worker-02"]
        if family == extra_family:
            owners[-1] = "worker-01"
        selected.extend(dict(r, worker=owner) for r, owner in zip(sample, owners))
    selected.sort(key=lambda r: r["program"])
    assert Counter(r["worker"] for r in selected) == {
        "worker-01": 7, "worker-02": 5, "worker-03": 12
    }
    assert Counter(r["tier"] for r in selected) == {
        "easy": 8, "medium": 8, "hard": 8
    }
    assignments = []
    for program in selected:
        for variant, guidance in ARMS:
            parent = parent_index[program["program"], variant]
            key = "|".join((STUDY, MODEL, program["program"], variant, guidance, "0"))
            episode_id = hashlib.sha256(key.encode()).hexdigest()[:16]
            assignments.append({
                "study_id": STUDY,
                "episode_id": episode_id,
                "block_id": STUDY + ":" + program["program"],
                "worker": program["worker"],
                "program": program["program"],
                "family": program["family"],
                "difficulty": program["tier"],
                "model_id": MODEL,
                "runtime_variant": variant,
                "guidance": guidance,
                "trial": 0,
                "parent_tier1_episode_id": parent["tier1_episode_id"],
                "parent_tier1_condition": parent["tier1_condition"],
                "execution_status": "pending",
            })
    assert len(assignments) == len({r["episode_id"] for r in assignments}) == 96
    assert not ({r["episode_id"] for r in assignments} &
                {r["tier1_episode_id"] for r in parents})
    assert Counter(r["worker"] for r in assignments) == {
        "worker-01": 28, "worker-02": 20, "worker-03": 48
    }
    for worker, blocks in (("worker-01", 7), ("worker-02", 5), ("worker-03", 12)):
        rows = [r for r in assignments if r["worker"] == worker]
        assert Counter((r["runtime_variant"], r["guidance"]) for r in rows) == {
            arm: blocks for arm in ARMS
        }
        assert len({r["program"] for r in rows}) == blocks
    write_csv("PROGRAMS.csv", list(selected[0]), selected)
    write_csv("OMITTED_PROGRAMS.csv", list(omitted[0]), sorted(omitted, key=lambda r: r["program"]))
    write_csv("ASSIGNMENTS.csv", list(assignments[0]), assignments)
    workers = []
    names = {"worker-01": "Immad", "worker-02": "Hamza", "worker-03": "5080 PC"}
    requests = {"worker-01": 30, "worker-02": 20, "worker-03": 50}
    for worker in names:
        rows = [r for r in assignments if r["worker"] == worker]
        workers.append({
            "worker": worker,
            "host_label": names[worker],
            "requested_percentage": requests[worker],
            "assigned_episodes": len(rows),
            "actual_percentage": 100 * len(rows) / 96,
            "program_blocks": len(rows) // 4,
            "difficulty_episodes": dict(Counter(r["difficulty"] for r in rows)),
            "per_condition_episodes": len(rows) // 4,
            "episode_ids": [r["episode_id"] for r in rows],
            "program_ids": sorted({r["program"] for r in rows}),
        })
    allocation = {
        "study_id": STUDY,
        "prepared_date": "2026-11-23",
        "allocation_status": "assigned_prelaunch",
        "execution_status": "not_started",
        "model_id": MODEL,
        "design": "runtime_variant_by_guidance_2x2",
        "programs": 24,
        "episodes": 96,
        "counts": {"completed": 0, "pending": 96, "solved": 0, "unsolved": 0,
                   "paused": 0, "in_progress": 0, "infrastructure_na": 0},
        "selection": {"seed": 20261123, "allocation_seed": 20261124,
                      "rule": "four of five programs uniformly within each family",
                      "uses_historical_outcomes": False,
                      "extra_immad_family": extra_family},
        "rounding": "whole four-episode blocks; 20/28/48 episodes",
        "launch_readiness": {
            "warning_wording_frozen": False,
            "effective_prompt_hashes_frozen": False,
            "analysis_plan_frozen": False,
            "execution_order_randomized": False,
            "study_specific_launcher_prepared": False,
            "provider_availability_checked": False,
        },
        "source_sha256": {
            path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((ROOT / "sources").glob("*.csv"))
        },
        "workers": workers,
    }
    (ROOT / "ALLOCATION.json").write_text(
        json.dumps(allocation, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    files = sorted(
        path for path in ROOT.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS.txt"
        and "__pycache__" not in path.parts
    )
    manifest = "".join(
        hashlib.sha256(path.read_bytes()).hexdigest() + "  "
        + path.relative_to(ROOT).as_posix() + "\n" for path in files
    )
    (ROOT / "SHA256SUMS.txt").write_text(manifest, encoding="utf-8", newline="\n")
    print(json.dumps(workers, indent=2))


if __name__ == "__main__":
    main()
