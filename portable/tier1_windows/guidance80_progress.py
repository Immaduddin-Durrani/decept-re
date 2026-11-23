"""Read-only study monitor; exports compact metadata without raw model text."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import time

from .guidance80 import HOME, ROOT, STUDY, digest, load, read_csv, save


def snapshot(worker):
    home = ROOT / "data/studies" / STUDY / worker
    schedule = sorted((r for r in read_csv(HOME / "SCHEDULE.csv") if r["worker"] == worker),
                      key=lambda r: int(r["worker_sequence"]))
    ledger = load(home / "LEDGER.json") if (home / "LEDGER.json").exists() else {"cells": {}}
    rows = []
    for slot in schedule:
        eid = slot["episode_id"]
        entry = ledger["cells"].get(eid, {"status": "pending"})
        row = {k: slot[k] for k in ("episode_id", "program", "difficulty", "runtime_variant", "guidance", "trial")}
        row.update(worker=worker, study_episode_id=eid)
        row.update(status=entry["status"], solved="unknown", turns="", result_sha256="",
                   transcript_sha256="", receipt_verified=False)
        receipt = home / "receipts" / f"{eid}.json"
        if entry["status"] == "completed":
            if not receipt.exists() or digest(receipt) != entry.get("receipt_sha256"):
                row["status"] = "evidence_review"
            else:
                evidence = load(receipt)
                if evidence["study_episode_id"] != eid or evidence["worker"] != worker:
                    raise ValueError("Receipt identity differs from assignment")
                row.update(solved=evidence["solved"], turns=evidence["turns"],
                           result_sha256=evidence["result_sha256"],
                           transcript_sha256=evidence["transcript_sha256"], receipt_verified=True)
        for name in ("tokens_in", "tokens_out", "unknown_usage_reserved", "wall_s", "termination", "submissions", "request_count", "system_prompt_sha256", "configuration_hash", "accounting_sha256", "evidence_manifest_sha256"):
            row[name] = evidence.get(name, "") if row["receipt_verified"] else ""
        rows.append(row)
    runs = sorted((home / "runs").glob("*")) if (home / "runs").exists() else []
    latest = runs[-1] if runs else None
    last_event = None
    if latest and (latest / "PROGRESS.jsonl").exists():
        with (latest / "PROGRESS.jsonl").open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                    last_event = {k: event[k] for k in (
                        "event", "stage", "elapsed_s", "study_episode_id", "program", "difficulty",
                        "runtime_variant", "guidance", "trial", "wave", "current_turn", "completed_turns",
                        "active_credential", "request_number", "request_scope", "request_wait_s", "model_waiting",
                    ) if k in event}
                except json.JSONDecodeError:
                    pass  # A concurrently written final line is not yet complete.
    terminal = load(latest / "SUMMARY.json") if latest and (latest / "SUMMARY.json").exists() else None
    counts = Counter(r["status"] for r in rows)
    return {
        "study_id": STUDY, "worker": worker,
        "snapshot_utc": datetime.now(timezone.utc).isoformat(),
        "assigned": len(rows), "counts": dict(counts),
        "solved": sum(r["solved"] is True for r in rows),
        "unsolved": sum(r["solved"] is False for r in rows),
        "outcome_unavailable": sum(r["solved"] == "unknown" for r in rows),
        "current": next((r for r in rows if r["status"] == "claimed"), None),
        "last_event": last_event,
        "window_status": terminal["status"] if terminal else ("active_or_qualifying" if latest else "not_started"),
        "cleanup_passed": terminal.get("cleanup_passed") if terminal else None,
        "ledger_sha256": digest(home / "LEDGER.json") if (home / "LEDGER.json").exists() else None,
        "episodes": rows,
        "verification_scope": "Receipt bytes match ledger; underlying result/transcript hashes retained for audit, not rehashed each refresh.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", choices=("worker-01", "worker-02", "worker-03"), required=True)
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--interval", type=float, default=15)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.interval < 1:
        parser.error("Interval must be at least one second")
    while True:
        data = snapshot(args.worker)
        if args.out:
            save(args.out / "PROGRESS.json", data)
            args.out.mkdir(parents=True, exist_ok=True)
            buffer = io.StringIO(newline="")
            writer = csv.DictWriter(buffer, fieldnames=list(data["episodes"][0]))
            writer.writeheader(); writer.writerows(dict(row,solved="1" if row["solved"] is True else "0" if row["solved"] is False else "unknown") for row in data["episodes"])
            temporary = args.out / "EPISODES.csv.tmp"
            temporary.write_text(buffer.getvalue(), encoding="utf-8", newline="")
            temporary.replace(args.out / "EPISODES.csv")
        current = data["current"]
        event = data["last_event"] or {}
        detail = (f"{current['episode_id']} {current['program']} {current['difficulty']} trial={int(current['trial'])+1}/2 {current['runtime_variant']}/{current['guidance']}"
                  if current else "no claimed episode")
        done = data['counts'].get('completed',0)
        print(f"{event.get('elapsed_s','?')}s | {done}/{data['assigned']} done | "
              f"solved={data['solved']} unsolved={data['unsolved']} pending={data['counts'].get('pending',0)} | {detail} | "
              f"key={event.get('active_credential','-')} turn={event.get('current_turn','-')} req={event.get('request_number','-')} "
              f"wait={event.get('request_wait_s',0)}s | "
              f"{data['window_status']} {event.get('event','')}", flush=True)
        if not args.watch:
            return
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
