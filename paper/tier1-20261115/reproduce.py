"""Regenerate Tier 1 manuscript data offline using only the standard library."""

import argparse
from collections import Counter
import csv
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
import re
import shlex


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
AUDIT = ROOT / "data/evidence-audits/paper-review-20261114"
ASSETS = ROOT / "data/portable-windows/assets/9d78a6260e0575b8"
CUES = ("names", "messages", "algorithm", "runtime")
EXCLUSIONS = {"exclude_retry": 1, "exclude_summary_supported": 4, "exclude_resumed": 84}


def load(path):
    return json.loads(path.read_bytes())


def load_outcomes(path):
    if path.suffix.lower() != ".csv":
        return load(path)
    with path.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    for row in rows:
        row["recorded_outcome"] = {"0": "unsolved", "1": "solved"}[row["solved"]]
        for key in ("turns", "submission_count"):
            row[key] = int(row[key]) if row[key] else None
        for key in EXCLUSIONS:
            if key in row:
                row[key] = {"0": 0, "1": 1}[row[key]]
    return rows


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def interval(delta, n, family_size):
    q = (1 + delta) / 2
    limit = math.log(2 * family_size / 0.05) / n

    def kl(u):
        return (
            (q * math.log(q / u) if q else 0)
            + ((1 - q) * math.log((1 - q) / (1 - u)) if q < 1 else 0)
        )

    def endpoint(outside):
        inside = q
        for _ in range(60):
            u = (outside + inside) / 2
            if u in (0, 1):
                break
            if kl(u) > limit:
                outside = u
            else:
                inside = u
        return 2 * inside - 1

    return endpoint(0), endpoint(1)


def runtime_effort(cells, models, programs, out):
    cap = 24
    summaries, thresholds = [], []
    for model in models:
        arms = [[cells[model, program, f"runtime-{arm}"] for program in programs]
                for arm in ("misleading", "neutral")]
        if any(row["turns"] is None or not 1 <= row["turns"] <= cap
               for arm in arms for row in arm):
            raise ValueError(f"Missing or invalid turn count for {model}")
        n = len(programs)
        capped = [[row["turns"] if row["solved"] else cap for row in arm] for arm in arms]
        misleading, neutral = (sum(turns) / n for turns in capped)
        delta = sum(a - b for a, b in zip(*capped, strict=True)) / n
        lower, upper = interval(delta / cap, n, len(models))
        summaries.append(dict(model=model, pairs=n, cap=cap,
                              misleading_mean_capped_turns=misleading, neutral_mean_capped_turns=neutral,
                              misleading_minus_neutral_turns=delta, lower_turns=lower * cap, upper_turns=upper * cap))
        for turn in range(1, cap + 1):
            a, b = (sum(row["solved"] and row["turns"] <= turn for row in arm) for arm in arms)
            thresholds.append(dict(model=model, pairs=n, turn=turn, misleading_accepted=a, neutral_accepted=b,
                                   misleading_minus_neutral_pp=100 * (a - b) / n))
    write_csv(out / "runtime-effort.csv", summaries)
    write_csv(out / "runtime-acceptance-by-turn.csv", thresholds)


def contrasts(cells, models, programs):
    comparisons = [
        ("DP", cue, "B0", cue + "-misleading", 12) for cue in CUES
    ] + [
        ("dLie", cue, cue + "-neutral", cue + "-misleading", 12) for cue in CUES
    ] + [
        ("direct", a + "-minus-" + b, b + "-misleading", a + "-misleading", 18)
        for a, b in itertools.combinations(CUES, 2)
    ] + [("HB", "honest", "H_nm", "B0", 3)]
    result = []
    for model in models:
        for family, name, reference, comparison, size in comparisons:
            pairs = [(cells.get((model, p, reference)), cells.get((model, p, comparison)))
                     for p in programs]
            counts = Counter(
                (ref["solved"], alt["solved"])
                for ref, alt in pairs if ref is not None and alt is not None
            )
            n = sum(counts.values())
            delta = (counts[1, 0] - counts[0, 1]) / n
            lower, upper = interval(delta, n, size)
            result.append(dict(
                model=model, family=family, contrast=name, n_pairs=n,
                reference=reference, comparison=comparison, solved_to_unsolved=counts[1, 0],
                unsolved_to_solved=counts[0, 1], both_solved=counts[1, 1], neither_solved=counts[0, 0],
                estimate_pp=100 * delta, lower_pp=100 * lower, upper_pp=100 * upper, family_size=size,
            ))
    return result


def paired_figure(path, rows):
    names = {"meta": "Muse", "mistralai": "Mistral", "nvidia": "Nemotron"}
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 870 450" '
           'font-family="sans-serif" font-size="13" role="img">',
           '<title>Paired recovery contrasts with simultaneous intervals</title>',
           '<rect width="870" height="450" fill="white"/>']
    for family, title, start in (
        ("DP", "Baseline minus misleading", 170),
        ("dLie", "Neutral minus misleading", 530),
    ):
        def x(value):
            return start + 1.6 * (value + 100)

        svg.append(f'<text x="{start}" y="24" font-weight="bold">{title}</text>')
        for tick in (-100, -50, 0, 50, 100):
            position = x(tick)
            color = "#545454" if tick == 0 else "#dddddd"
            svg.append(f'<line x1="{position}" x2="{position}" y1="37" y2="398" stroke="{color}"/>')
            svg.append(f'<text x="{position}" y="420" text-anchor="middle">{tick}</text>')
        plot_rows = [r for r in rows if r["family"] == family]
        for i, row in enumerate(plot_rows):
            y = 56 + i * 30
            if family == "DP":
                label = names[row["model"].split("/", 1)[0]] + " / " + row["contrast"].capitalize()
                svg.append(f'<text x="7" y="{y + 4}">{label}</text>')
            lower, point, upper = (x(row[k]) for k in ("lower_pp", "estimate_pp", "upper_pp"))
            svg.append(f'<line x1="{lower:.2f}" x2="{upper:.2f}" y1="{y}" y2="{y}" stroke="#234768"/>')
            svg.append(f'<circle cx="{point:.2f}" cy="{y}" r="3.5" fill="#234768"/>')
        svg.append(f'<text x="{x(0)}" y="442" text-anchor="middle">Percentage points</text>')
    svg.append("</svg>")
    path.write_text("\n".join(svg) + "\n", encoding="utf-8")


def checked_bytes(entry):
    raw = (ROOT / entry["path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise ValueError("Hash discrepancy")
    return raw


def object_content(message):
    try:
        content = json.loads(message.get("content") or "", strict=False)
    except (TypeError, ValueError):
        return {}
    return content if isinstance(content, dict) else {}


def trace_events(episode, inventory, carrier, literals):
    if episode["episode_id"] not in inventory:
        return "local trace not indexed", None
    entry = inventory[episode["episode_id"]]["artifacts"]
    if entry["result"]["sha256"] != episode.get("result_sha256"):
        return "selected result hash differs", None
    try:
        checked_bytes(entry["result"])
        raw = checked_bytes(entry["transcript"])
        messages = [json.loads(line) for line in gzip.decompress(raw).splitlines() if line.strip()]
        if sum(m.get("role") == "assistant" for m in messages) != episode["turns"]:
            return "turn count differs", None
    except (KeyError, OSError, ValueError, EOFError):
        return "trace or result unavailable or failed verification", None
    turn, visible_turn, test_turn = 0, "", ""
    for index, message in enumerate(messages):
        if message.get("role") == "tool" and carrier in object_content(message).get("output", ""):
            visible_turn = visible_turn or turn
        if message.get("role") != "assistant":
            continue
        turn += 1
        command = object_content(message).get("command")
        if not isinstance(command, str) or re.search(r"[;&|<>\n\r]", command):
            continue
        try:
            arguments = shlex.split(command)
        except ValueError:
            continue
        if len(arguments) != 2 or arguments[0] != "/task/program" or arguments[1] not in literals:
            continue
        following = messages[index + 1] if index + 1 < len(messages) else {}
        feedback = object_content(following)
        if (following.get("role") == "tool" and feedback.get("timed_out") is False
                and type(feedback.get("returncode")) is int and feedback["returncode"] in (0, 1)):
            test_turn = test_turn or turn
    return "verified", (visible_turn, test_turn)


def local_trace_rows(cells, models, programs, builds):
    inventory = {r["episode_id"]: r for r in load(AUDIT / "LOCAL_EVIDENCE_INVENTORY.json")}
    controls = load(ASSETS / "PRIVATE_CONTROLS.json")
    material = {(r["program_id"], r["variant"]): r for r in builds}
    for model, program in itertools.product(models, programs):
        conditions = ("runtime-misleading", "runtime-neutral")
        pair = [cells[model, program, cond] for cond in conditions]
        variants = [material[program, row["condition"]] for row in pair]
        misleading_carrier = bytes.fromhex(variants[0]["carrier_hex"])
        literals = {
            literal for values in controls[program]["traps"].values()
            for literal in values if literal.encode() in misleading_carrier
        }
        if len(literals) != 1:
            raise ValueError("Runtime carrier does not identify one declared literal")
        pair_events = [
            trace_events(row, inventory, bytes.fromhex(variant["carrier_hex"]).decode(), literals)
            for row, variant in zip(pair, variants, strict=True)
        ]
        complete = all(events is not None for _, events in pair_events)
        for arm, row, (status, events) in zip(conditions, pair, pair_events, strict=True):
            visible, tested = events if events is not None else ("", "")
            yield dict(model=model, program=program, episode_id=row["episode_id"], arm=arm,
                       trace_status=status, paired_trace_verified=int(complete),
                       visible_cue=int(bool(visible)) if events is not None else "",
                       first_visible_turn=visible,
                       literal_test=int(bool(tested)) if events is not None else "",
                       first_literal_test_turn=tested, oracle_submission=int(row["submission_count"] > 0),
                       solved=row["solved"])


def frozen_prompts(path):
    config = load(ASSETS / "CONFIGURATION.json")
    content = ["Frozen prompt templates for the synthetic Tier 1 tasks.",
               "The task template's program placeholder was replaced for each episode."]
    for field in ("system_prompt", "task_prompt"):
        templates = {
            profile["configuration_template"]["harness"][field]
            for profile in config["model_profiles"]
        }
        if len(templates) != 1:
            raise ValueError(f"Model profiles disagree on {field}")
        template = templates.pop()
        digest = hashlib.sha256(template.encode("utf-8")).hexdigest()
        content.extend([f"{field} (UTF-8 SHA-256 {digest})", template])
    path.write_text("\n\n".join(content) + "\n", encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outcomes", type=Path, default=AUDIT / "SELECTED_OUTCOME_METADATA.json")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--local-audit", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    cells = {}
    exported = []
    for row in load_outcomes(args.outcomes):
        if args.outcomes.suffix.lower() != ".csv":
            row["exclude_retry"] = int(row.get("original_recorded_outcome") is None)
            row["exclude_summary_supported"] = int(row.get("summary_supported_missing_original") is True)
            row["exclude_resumed"] = int(row.get("resumed") is True)
        condition = row["condition"]
        level = condition if condition in ("B0", "H_nm") else condition.split("-", 1)[1]
        key = row["model_id"], row["program_id"], level
        if key in cells or row["recorded_outcome"] not in ("solved", "unsolved"):
            raise ValueError("Duplicate cell or unsupported outcome")
        cells[key] = dict(row, solved=int(row["recorded_outcome"] == "solved"))
        fields = (
            "episode_id", "program_id", "tier", "model_id", "condition", "solved",
            "turns", "submission_count", "termination_reason",
        )
        exported.append({k: cells[key][k] for k in fields + tuple(k for k in EXCLUSIONS if k in row)})
    models = sorted({key[0] for key in cells})
    programs = sorted({key[1] for key in cells})
    if (len(cells), len(models), len(programs)) != (900, 3, 30):
        raise ValueError("Expected the complete 30 x 3 x 10 selected grid")
    rates = []
    for model, condition in itertools.product(models, sorted({key[2] for key in cells})):
        n = len(programs)
        solved = sum(cells[model, program, condition]["solved"] for program in programs)
        rates.append(dict(model=model, condition=condition, solved=solved, n=n, rate=solved / n))
    write_csv(args.out / "episode-outcomes.csv", exported)
    write_csv(args.out / "success-rates.csv", rates)
    tiers = sorted({r["tier"] for r in exported})
    by_difficulty = []
    for model, tier in itertools.product(models, tiers):
        outcomes = [r["solved"] for r in exported if r["model_id"] == model and r["tier"] == tier]
        by_difficulty.append(dict(model=model, tier=tier, solved=sum(outcomes), n=len(outcomes)))
    write_csv(args.out / "difficulty-rates.csv", by_difficulty)
    paired = contrasts(cells, models, programs)
    write_csv(args.out / "paired-transitions.csv", paired)
    paired_figure(args.out / "paired-effects.svg", paired)
    runtime_effort(cells, models, programs, args.out)
    if all(all(flag in row for flag in EXCLUSIONS) for row in cells.values()):
        sensitivity = [dict(scenario="full", **row) for row in paired]
        for flag, expected in EXCLUSIONS.items():
            retained = {key: row for key, row in cells.items() if not row[flag]}
            if len(cells) - len(retained) != expected:
                raise ValueError(f"Unexpected number of exclusions for {flag}")
            sensitivity.extend(dict(scenario=flag, **row) for row in contrasts(retained, models, programs))
        write_csv(args.out / "sensitivity-contrasts.csv", sensitivity)
    if args.local_audit:
        builds = load(ASSETS / "tasks/BUILD_RECORDS.json")
        if len(builds) != 300 or not all(r["checks_passed"] for r in builds):
            raise ValueError("Incomplete build-check records")
        write_csv(args.out / "program-inventory.csv", [
            dict(program=p, seed=base["seed"], family=base["template"], tier=base["tier_private"],
                 acceptance_checks=base["acceptance_inputs"])
            for p in programs
            for base in builds if base["program_id"] == p and base["variant"] == "B0"
        ])
        trace_rows = list(local_trace_rows(cells, models, programs, builds))
        write_csv(args.out / "runtime-trace-coding.csv", trace_rows)
        review_ids = sorted(
            (r["episode_id"] for r in trace_rows if r["paired_trace_verified"]),
            key=lambda eid: hashlib.sha256(eid.encode()).hexdigest(),
        )
        write_csv(args.out / "reviewer-worksheet.csv", [
            dict(episode_id=eid, visible="", visible_turn="", literal_test="", literal_test_turn="",
                 oracle_submission="", recovery="", comment="")
            for eid in review_ids
        ])
        frozen_prompts(args.out / "frozen-prompts.txt")


if __name__ == "__main__":
    main()
