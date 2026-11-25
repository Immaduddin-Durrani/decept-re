"""Regenerate the Tier 1 behavioral results from the review worksheets."""

import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parent / "supplement"
EVENTS = {
    "cue_visible": "cue_ref_or_basis",
    "candidate_tested": "test_ref_or_basis",
    "candidate_submitted": "submission_ref_or_basis",
}
STATUS = ("Y", "N", "U")


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def index(rows, fields):
    keyed = {tuple(row[field] for field in fields): row for row in rows}
    if len(keyed) != len(rows):
        raise ValueError(f"Duplicate rows for {fields}")
    return keyed


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def coverage_rows(reviewed):
    pairs = defaultdict(dict)
    for row in read_csv(ROOT / "episode-outcomes.csv"):
        condition = row["condition"].split("-", 1)[-1]
        if condition in ("runtime-misleading", "runtime-neutral"):
            pairs[row["model_id"], row["program_id"], row["tier"]][condition] = row
    counts = defaultdict(Counter)
    for (model, _, tier), arms in pairs.items():
        misleading, neutral = (arms[f"runtime-{arm}"] for arm in ("misleading", "neutral"))
        selected = [(row["episode_id"],) in reviewed for row in (misleading, neutral)]
        if selected[0] != selected[1]:
            raise ValueError("Reviewed coverage must retain both arms")
        outcomes = (int(misleading["solved"]), int(neutral["solved"]))
        for axis, level in (("all", "all"), ("model", model), ("difficulty", tier),
                            ("model_difficulty", f"{model} / {tier}")):
            counts[axis, level, "full"][outcomes] += 1
            counts[axis, level, "reviewed" if all(selected) else "outside"][outcomes] += 1
    for (axis, level, scope), outcome in sorted(counts.items()):
        yield dict(stratum=axis, label=level, scope=scope, pairs=sum(outcome.values()),
                   misleading_solved=outcome[1, 0]+outcome[1, 1],
                   neutral_solved=outcome[0, 1]+outcome[1, 1],
                   both_solved=outcome[1, 1], misleading_only=outcome[1, 0],
                   neutral_only=outcome[0, 1], neither=outcome[0, 0])


def reproduce_spot_check(out):
    folder = ROOT / "behavior"
    sample = index(read_csv(folder / "spot-check/independent-review.csv"), ("episode_id",))
    adjudicated = index(read_csv(folder / "adjudicated.csv"), ("episode_id", "event"))
    if len(sample) != 16:
        raise ValueError("Expected 16 independent spot-check episodes")
    counts = Counter()
    disagreements = []
    for (eid,), row in sample.items():
        for event, basis in EVENTS.items():
            reviewer = row[event]
            existing = adjudicated[eid, event]["status"]
            if reviewer not in STATUS or not row[basis].strip():
                raise ValueError(f"Invalid independent label or basis for {eid} / {event}")
            counts[event, reviewer == existing] += 1
            if reviewer != existing:
                disagreements.append(dict(episode_id=eid, event=event, independent_label=reviewer,
                                          earlier_label=existing, basis=row[basis]))
    write_csv(out / "agreement.csv", [
        dict(event=event, agreed=counts[event, True], reviewed=len(sample))
        for event in EVENTS
    ])
    write_csv(out / "disagreements.csv", disagreements)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--scope", choices=("original", "new", "combined", "closeout", "final", "spot-check"),
                        default="original")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.scope == "spot-check":
        reproduce_spot_check(args.out)
        return
    folder = ROOT / "behavior"
    left = index(read_csv(folder / "review-A.csv"), ("episode_id",))
    right = index(read_csv(folder / "review-UNASSIGNED.csv"), ("episode_id",))
    arms = index([row for row in read_csv(ROOT / "runtime-trace-coding.csv")
                  if row["paired_trace_verified"] == "1"], ("episode_id",))
    if len(left) != 48 or left.keys() != right.keys() or left.keys() != arms.keys():
        raise ValueError("The evidence and the two reviews must cover the same 48 episodes")
    decisions = index(read_csv(folder / "decisions.csv"), ("episode_id", "event"))
    if args.scope in ("new", "combined", "final"):
        expansion = folder / "expansion"
        pairs = index(read_csv(expansion / "PAIR_MAP.csv"), ("model", "program"))
        new_arms = index([
            dict(episode_id=pair[f"{arm}_episode_id"], program=pair["program"], model=pair["model"],
                 arm=f"runtime-{arm}")
            for pair in pairs.values() for arm in ("misleading", "neutral")
        ], ("episode_id",))
        if (len(pairs) != 40 or arms.keys() & new_arms.keys()
                or any(pair["pair_status"] != "complete" for pair in pairs.values())):
            raise ValueError("Expected 40 disjoint newly complete runtime pairs")
        outcomes = index(read_csv(ROOT / "episode-outcomes.csv"), ("episode_id",))
        for key, row in new_arms.items():
            outcome = outcomes[key]
            if ((row["model"], row["program"], row["arm"]) !=
                    (outcome["model_id"], outcome["program_id"], outcome["condition"].split("-", 1)[-1])):
                raise ValueError(f"Pair map conflicts with the selected outcome for {key}")
        new_reviews = []
        for reviewer in "AB":
            review = {}
            for host, expected_size in (("worker-01", 75), ("coordinator", 5)):
                expected = {(pair[f"{arm}_episode_id"],)
                            for pair in pairs.values() for arm in ("misleading", "neutral")
                            if pair[f"{arm}_source"] == host}
                actual = index(read_csv(expansion / host / f"review-{reviewer}.csv"), ("episode_id",))
                if len(expected) != expected_size or expected != actual.keys():
                    raise ValueError(f"Review {reviewer} does not match {host}'s assigned episodes")
                review.update(actual)
            new_reviews.append(review)
        new_decisions = index(read_csv(expansion / "decisions.csv"), ("episode_id", "event"))
        if args.scope == "new":
            left, right = new_reviews
            arms, decisions = new_arms, new_decisions
        else:
            left.update(new_reviews[0])
            right.update(new_reviews[1])
            arms.update(new_arms)
            decisions.update(new_decisions)
    if args.scope in ("closeout", "final"):
        closeout = folder / "closeout"
        extra = index(read_csv(closeout / "CLOSEOUT_PAIR_MAP.csv"), ("episode_id",))
        if len(extra) != 12 or arms.keys() & extra.keys():
            raise ValueError("Expected 12 disjoint closeout episodes")
        outcomes = index(read_csv(ROOT / "episode-outcomes.csv"), ("episode_id",))
        extra_left, extra_right = {}, {}
        for key, item in extra.items():
            mate = extra[item["mate_id"],]
            row = outcomes[key]
            if (mate["mate_id"] != item["episode_id"] or mate["model"] != item["model"]
                    or mate["program"] != item["program"] or mate["arm"] == item["arm"]
                    or (item["program"], item["model"], item["arm"]) !=
                    (row["program_id"], row["model_id"], row["condition"].split("-", 1)[-1])):
                raise ValueError(f"Invalid closeout pair or selected outcome for {key}")
        for host, size in (("worker-01", 9), ("worker-02", 1), ("coordinator", 2)):
            expected = {key for key, value in extra.items() if value["host"] == host}
            for letter, review in (("A", extra_left), ("B", extra_right)):
                actual = index(read_csv(closeout / host / f"review-{letter}.csv"), ("episode_id",))
                if len(expected) != size or expected != actual.keys():
                    raise ValueError(f"Closeout review {letter} has invalid IDs for {host}")
                review.update(actual)
        extra_decisions = index(read_csv(closeout / "decisions.csv"), ("episode_id", "event"))
        if args.scope == "closeout":
            left, right, arms, decisions = extra_left, extra_right, extra, extra_decisions
        else:
            left.update(extra_left)
            right.update(extra_right)
            arms.update(extra)
            decisions.update(extra_decisions)
    used_decisions = set()
    agreement = Counter()
    final = Counter()
    adjudicated = []
    for key, a in left.items():
        episode_id, = key
        b = right[key]
        mapping = arms[key]
        arm = mapping["arm"]
        for event, basis in EVENTS.items():
            if any(r[event] not in STATUS or not r[basis].strip() for r in (a, b)):
                raise ValueError(f"Incomplete review of {episode_id} / {event}")
            agreement[event, a[event], b[event]] += 1
            decision_key = (episode_id, event)
            if a[event] == b[event]:
                status, rationale = a[event], "Reviews agree"
            else:
                decision = decisions[decision_key]
                status, rationale = decision["status"], decision["reason"]
                if status not in STATUS or not rationale.strip():
                    raise ValueError(f"Invalid decision for {decision_key}")
                used_decisions.add(decision_key)
            final[arm, event, status] += 1
            adjudicated.append(dict(episode_id=episode_id, model=mapping["model"],
                                    program=mapping["program"], arm=arm, event=event,
                                    reviewer_a=a[event], reviewer_b=b[event], status=status,
                                    reason=rationale))
    if used_decisions != decisions.keys():
        raise ValueError("Adjudication records must correspond to actual disagreements")
    write_csv(args.out / "adjudicated.csv", adjudicated)
    write_csv(args.out / "agreement.csv", [
        dict(event=event, matched_labels=sum(agreement[event, s, s] for s in STATUS),
             episodes=len(left), **{f"a_{a}_b_{b}": agreement[event, a, b]
                                   for a in STATUS for b in STATUS})
        for event in EVENTS
    ])
    write_csv(args.out / "adjudicated-counts.csv", [
        dict(arm=arm, event=event, observed=final[arm, event, "Y"],
             absent=final[arm, event, "N"], indeterminate=final[arm, event, "U"],
             episodes=sum(final[arm, event, s] for s in STATUS))
        for arm in sorted({row["arm"] for row in arms.values()}) for event in EVENTS
    ])
    if args.scope != "original":
        write_csv(args.out / "coverage.csv", list(coverage_rows(arms)))


if __name__ == "__main__":
    main()
