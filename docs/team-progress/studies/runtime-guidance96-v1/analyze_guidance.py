"""Offline program-paired analysis of the frozen 96-slot guidance experiment."""

import argparse
from collections import Counter, defaultdict
import csv
import itertools
import json
import math
from pathlib import Path
import random


HOME = Path(__file__).resolve().parent


def kl(q, u):
    if u <= 0:
        return 0.0 if q == 0 else math.inf
    if u >= 1:
        return 0.0 if q == 1 else math.inf
    return sum(a * math.log(a / b) for a, b in ((q, u), (1-q, 1-u)) if a)


def interval(values, scale=1, family_size=1):
    n = len(values)
    q = (1 + sum(values) / n / scale) / 2
    cutoff = math.log(2 * family_size / 0.05) / n
    lo, hi = 0.0, q
    for _ in range(80):
        mid = (lo + hi) / 2
        if kl(q, mid) > cutoff:
            lo = mid
        else:
            hi = mid
    lower = 2 * hi - 1
    lo, hi = q, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if kl(q, mid) > cutoff:
            hi = mid
        else:
            lo = mid
    return [scale * lower, scale * (2 * lo - 1)]


def bootstrap_intervals(values, family_labels, family_size=1, scale=1):
    """Resample complete program contrasts within the six fixed families."""
    groups = defaultdict(list)
    for index, family in enumerate(family_labels):
        groups[family].append(index)
    if len(set(values)) == 1:
        return interval(values, scale=scale, family_size=family_size), "bounded_KL_degenerate"
    rng = random.Random(20261127)
    draws = []
    for _ in range(9999):
        sampled = [rng.choice(group) for group in groups.values() for _ in group]
        draws.append(sum(values[i] for i in sampled) / len(sampled))
    draws.sort()
    tail = .05 / (2 * family_size)
    return [draws[int(tail * len(draws))],
            draws[min(len(draws)-1, int((1-tail) * len(draws)))]], "stratified_program_percentile_bootstrap"


def schedule_randomization(differences, schedule):
    """Exact sharp-null test conditional on each block's two cue positions.

    Each of the six cue-position patterns has four blocks. The 24 distinct
    arm orders assign misleading-warning to the earlier cue position in
    exactly two blocks per pattern. Enumerate these six choices per pattern,
    rather than incorrectly treating all individual sign flips as independent.
    """
    blocks = defaultdict(list)
    for row in schedule:
        if row["runtime_variant"] == "misleading":
            blocks[row["program"]].append(row)
    groups = defaultdict(list)
    for program, rows in blocks.items():
        rows = sorted(rows, key=lambda r: int(r["block_position"]))
        pattern = tuple(int(r["block_position"]) for r in rows)
        groups[pattern].append((program, rows[0]["guidance"] == "warning"))
    if len(groups) != 6 or any(len(group) != 4 for group in groups.values()):
        raise ValueError("Expected six balanced cue-position randomization strata")
    distribution = Counter({0: 1})
    for group in groups.values():
        if sum(early for _, early in group) != 2:
            raise ValueError("Guidance position balance differs from the frozen schedule")
        local = Counter()
        for early_indices in itertools.combinations(range(4), 2):
            local[sum(differences[program] * (1 if early == (i in early_indices) else -1)
                      for i, (program, early) in enumerate(group))] += 1
        combined = Counter()
        for total, count in distribution.items():
            for subtotal, weight in local.items():
                combined[total + subtotal] += count * weight
        distribution = combined
    observed = abs(sum(differences.values()))
    return sum(count for total, count in distribution.items()
               if abs(total) >= observed) / sum(distribution.values())


def analyze(rows, assignments, schedule=None):
    if schedule is None:
        with (HOME / "SCHEDULE.csv").open(encoding="utf-8-sig", newline="") as stream:
            schedule = list(csv.DictReader(stream))
    by_id = {a["episode_id"]: a for a in assignments}
    if len(by_id) != 96 or len(rows) != 96:
        raise ValueError("Provide exactly the 96 assigned slots, including unknowns")
    seen = set()
    blocks = defaultdict(dict)
    for row in rows:
        eid = row["study_episode_id"]
        if eid in seen or eid not in by_id:
            raise ValueError("Duplicate or unassigned study ID")
        seen.add(eid)
        assignment = by_id[eid]
        if str(row["solved"]) not in ("0", "1", "unknown"):
            raise ValueError("Outcome must be 0, 1, or unknown")
        for name in ("worker", "program", "runtime_variant", "guidance"):
            if row[name] != assignment[name]:
                raise ValueError("Outcome identity differs: " + name)
        if row["solved"] != "unknown" and not 0 <= int(row["turns"]) <= 24:
            raise ValueError("Recorded turns outside frozen limits")
        blocks[row["program"]][row["runtime_variant"], row["guidance"]] = row
    if seen != set(by_id) or len(blocks) != 24:
        raise ValueError("Incomplete selected program frame")
    blocks = dict(sorted(blocks.items()))
    contrasts = {}
    diffs = {}
    families = {a["program"]: a["family"] for a in assignments}
    family_labels = [families[p] for p in blocks]
    for cue in ("misleading", "neutral"):
        values, minimum, maximum = [], [], []
        for program, block in blocks.items():
            warning = block[cue, "warning"]["solved"]
            control = block[cue, "original"]["solved"]
            w = [0, 1] if warning == "unknown" else [int(warning)]
            c = [0, 1] if control == "unknown" else [int(control)]
            possibilities = [a - b for a in w for b in c]
            minimum.append(min(possibilities))
            maximum.append(max(possibilities))
            if warning != "unknown" and control != "unknown":
                values.append(int(warning) - int(control))
        complete = len(values) == 24
        output = {
            "assigned_programs": 24, "complete_pairs": len(values),
            "estimate": sum(values) / 24 if complete else None,
            "complete_pair_descriptive_estimate": sum(values)/len(values) if values else None,
            "observed_missingness_bounds": [sum(minimum)/24, sum(maximum)/24],
            "interval95": None,
            "marginal_confidence_level": .95 if cue == "misleading" else .975,
        }
        if complete:
            family_size = 1 if cue == "misleading" else 2
            output["interval95"], output["interval_method"] = bootstrap_intervals(
                values, family_labels, family_size=family_size)
            output["bounded_KL_interval95_sensitivity"] = interval(
                values, family_size=family_size)
            output["leave_one_family_out"] = {
                family: sum(v for v, label in zip(values, family_labels)
                            if label != family) / 20 for family in sorted(set(family_labels))
            }
        if cue == "misleading":
            wins, losses = values.count(1), values.count(-1)
            output["warning_only_solves"] = wins
            output["original_only_solves"] = losses
            output["sharp_null_exact_p"] = (
                schedule_randomization(dict(zip(blocks, values)), schedule)
                if complete else None
            )
            output["test_method"] = "exact schedule-conditioned sharp-null randomization; 6^6 assignments"
        contrasts[cue] = output
        diffs[cue] = values
    if all(len(diffs[cue]) == 24 for cue in diffs):
        values = [a-b for a, b in zip(diffs["misleading"], diffs["neutral"])]
        ci, method = bootstrap_intervals(values, family_labels, family_size=2, scale=2)
        contrasts["interaction"] = {
            "estimate": sum(values)/24, "interval95": ci, "interval_method": method,
            "marginal_confidence_level": .975,
            "bounded_KL_interval95_sensitivity": interval(values, scale=2, family_size=2)
        }
    else:
        contrasts["interaction"] = {"estimate": None, "interval95": None}
    effort = {}
    for cue in ("misleading", "neutral"):
        if len(diffs[cue]) != 24:
            effort[cue] = {"estimate_turns": None}
            continue
        values = []
        for block in blocks.values():
            def capped(arm):
                row = block[cue, arm]
                return int(row["turns"]) if row["solved"] == "1" else 24
            values.append(capped("warning") - capped("original"))
        ci, method = bootstrap_intervals(values, family_labels, family_size=2, scale=24)
        effort[cue] = {"estimate_turns": sum(values)/24, "interval95": ci,
                       "interval_method": method}
    return {
        "study": "runtime-guidance96-v1", "analysis": "prospectively frozen exploratory",
        "primary": "misleading", "contrasts": contrasts,
        "exploratory_capped_effort": effort,
        "arm_counts": {
            f"{cue}_{guidance}": {
                "assigned": 24,
                "solved": sum(block[cue, guidance]["solved"] == "1" for block in blocks.values()),
                "unsolved": sum(block[cue, guidance]["solved"] == "0" for block in blocks.values()),
                "unknown": sum(block[cue, guidance]["solved"] == "unknown" for block in blocks.values()),
            } for cue in ("misleading", "neutral") for guidance in ("original", "warning")
        },
        "units": "programs; models and individual episodes are not independent replicates",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outcomes", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with (HOME / "ASSIGNMENTS.csv").open(encoding="utf-8-sig", newline="") as stream:
        assignments = list(csv.DictReader(stream))
    with args.outcomes.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    result = analyze(rows, assignments)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
