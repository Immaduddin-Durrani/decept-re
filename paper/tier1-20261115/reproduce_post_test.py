"""Validate and summarize the saved Tier 1 post-test sequence metadata."""

import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median

from reproduce_behavior import ROOT, index, read_csv, write_csv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source = ROOT / "behavior" / "post-test"
    targets = index(read_csv(source / "POST_TEST_TARGETS.csv"), ("episode_id",))
    positives = {row["episode_id"] for row in
                 read_csv(ROOT / "behavior/closeout/final/adjudicated.csv")
                 if row["event"] == "candidate_tested" and row["status"] == "Y"}
    if set(targets) != {(eid,) for eid in positives} or len(targets) != 29:
        raise ValueError("Target list differs from the final confirmed tests")

    merged = []
    for host, size in (("coordinator", 13), ("worker-01", 15), ("worker-02", 1)):
        expected = {key for key, row in targets.items() if row["host"] == host}
        sequence = index(read_csv(source / host / "POST_TEST_SEQUENCES.csv"), ("episode_id",))
        if len(expected) != size or expected != sequence.keys():
            raise ValueError(f"Invalid episode coverage for {host}")
        for key, row in sequence.items():
            target = targets[key]
            for field in ("first_test_turn", "first_oracle_turn", "first_later_oracle_turn"):
                if row[field] and not 1 <= int(row[field]) <= int(target["recorded_turns"]):
                    raise ValueError(f"Invalid turn for {key}: {field}")
            if row["continued_investigating"] not in ("Y", "N", "U"):
                raise ValueError(f"Invalid investigation status for {key}")
            status = row["later_submission_status"]
            if (status == "no_recorded_submission") != (target["recorded_submission_count"] == "0"):
                raise ValueError(f"Submission count mismatch for {key}")
            if status == "matching_candidate":
                raise ValueError(f"Conflicts with the prior review for {key}")
            if row["any_later_accepted"] == "Y" and target["recorded_solved"] != "1":
                raise ValueError(f"Acceptance conflicts with selected outcome for {key}")
            if status == "no_recorded_submission" and (
                    row["first_oracle_turn"] or row["first_later_oracle_turn"]
                    or row["first_later_outcome"] != "none" or row["any_later_accepted"] != "N"):
                raise ValueError(f"Submission recorded for a zero-submission episode: {key}")
            if row["turns_to_first_later_submission"]:
                delay = int(row["first_later_oracle_turn"]) - int(row["first_test_turn"])
                if delay < 0 or delay != int(row["turns_to_first_later_submission"]):
                    raise ValueError(f"Invalid event order or turn difference for {key}")
            merged.append({**target, **row})

    delays = [int(row["turns_to_first_later_submission"]) for row in merged
              if row["turns_to_first_later_submission"]]
    summary = {
        "episodes": len(merged),
        "continued_investigating": dict(Counter(r["continued_investigating"] for r in merged)),
        "later_submission_status": dict(Counter(r["later_submission_status"] for r in merged)),
        "first_later_outcome": dict(Counter(r["first_later_outcome"] for r in merged)),
        "episodes_with_later_acceptance": sum(r["any_later_accepted"] == "Y" for r in merged),
        "known_turn_differences": len(delays),
        "submission_present_timing_unknown": sum(
            r["recorded_submission_count"] != "0" and not r["turns_to_first_later_submission"]
            for r in merged),
        "turn_difference_min": min(delays) if delays else None,
        "turn_difference_median": median(delays) if delays else None,
        "turn_difference_max": max(delays) if delays else None,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "sequences.csv", sorted(merged, key=lambda row: row["episode_id"]))
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
