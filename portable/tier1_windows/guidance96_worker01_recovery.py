"""Reviewed exact full-state continuation for worker-01; no automatic fresh retry."""
import argparse
import hashlib
import inspect
import json
from pathlib import Path
import sys
import threading

from portable.tier1_windows import guidance96 as study
from portable.tier1_windows import guidance96_runtime as runtime

HOME = study.ROOT / "data/studies/runtime-guidance96-v1/worker-01"
PLAN = HOME / "RECOVERY_20261123.json"


def validate():
    plan = study.load(PLAN)
    for name, expected in plan["source_hashes"].items():
        if study.digest(study.ROOT / name) != expected:
            raise ValueError("Recovery source changed: " + name)
    if study.digest(Path(__file__)) != plan["launcher_sha256"]:
        raise ValueError("Recovery launcher changed")
    for name, expected in plan["evidence_hashes"].items():
        if study.digest(study.ROOT / name) != expected:
            raise ValueError("Recovery evidence changed: " + name)
    from portable.tier1_windows.pause_state import checked, binding
    data = checked(study.ROOT / plan["pause_path"])
    if data["binding"] != binding():
        raise ValueError("Saved VM/source binding differs")
    if data["prior_wall_s"] >= 10800:
        raise ValueError("Original episode wall budget exhausted")
    ledger = study.load(HOME / "LEDGER.json")
    for episode, row in ledger["cells"].items():
        if row["status"] not in ("pending", "completed"):
            if episode != plan["episode"] or row != plan["held_entry"]:
                raise ValueError("Unexpected unresolved episode")
    return plan


class CompactConsole:
    def __init__(self, output, jobs):
        self.output = output
        self.jobs = {j["runtime_cell"]["episode_id"]: j for j in jobs}
        self.active = None
        self.turn = 0
        self.request = "-"
        self.credential = "-"
        self.buffer = ""
        self.lock = threading.RLock()

    def flush(self):
        self.output.flush()

    def write(self, text):
        with self.lock:
            self.buffer += text
            while "\n" in self.buffer:
                line, self.buffer = self.buffer.split("\n", 1)
                self.line(line)
        return len(text)

    def line(self, line):
        import re
        match = re.match(r"([0-9.]+)s \| ([A-Z_]+) \| (.*)", line)
        if not match:
            self.output.write(line + "\n")
            return
        seconds, event, raw = match.groups()
        try:
            values = json.loads(raw)
        except ValueError:
            self.output.write(line + "\n")
            return
        episode = values.get("episode")
        if episode in self.jobs and episode != self.active:
            self.active = episode
            self.turn = 0
            self.request = "-"
            self.credential = "-"
        if event == "SCAFFOLD_CONTEXT":
            budget = values.get("budget", {})
            if isinstance(budget, dict) and "turns_remaining" in budget:
                self.turn = 25 - int(budget["turns_remaining"])
        self.request = values.get("request", self.request)
        self.credential = values.get("credential", self.credential)
        if event.startswith("VM_PARK_") and event not in ("VM_PARK_SAVE_STARTED", "VM_PARK_SAVE_FINISHED"):
            return
        job = self.jobs.get(self.active)
        label = "qualification"
        if job:
            schedule = job["schedule"]
            label = f"{job['study_episode_id']} {schedule['program']} {schedule['runtime_variant']}/{schedule['guidance']}"
            owned = study.read_csv(study.HOME / "ASSIGNMENTS.csv")
            row = next(r for r in owned if r["episode_id"] == job["study_episode_id"])
            label += " " + row["difficulty"]
        ledger = study.load(HOME / "LEDGER.json")
        done = sum(r["status"] == "completed" for r in ledger["cells"].values())
        details = " ".join(f"{k}={values[k]}" for k in ("role", "seconds", "duration_s", "tokens_in", "tokens_out", "backoff_s", "reason") if k in values)
        self.output.write(f"{float(seconds):8.0f}s | {done}/28 | {label} | turn={self.turn or '-'} request={self.request} key={self.credential} | {event} {details}\n")
        self.output.flush()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hours", type=float, default=12)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    binding = study.bind("worker-01")
    # Bootstrap performs local imports/hash checks only.
    context = runtime.runtime_context(binding)
    expected = study.identity({
        "host": context[5], "parent_configuration": context[2]["config_hash"],
        "execution_sources": binding["execution_source_sha256"],
    })
    runtime.cached_qualification(HOME, expected)
    plan = validate()
    source = inspect.getsource(runtime.execute)
    original = 'if any(r["status"] not in ("pending", "completed") for r in ledger["cells"].values()):'
    replacement = 'if any(r["status"] not in ("pending", "completed") and not (eid == recovery_plan["episode"] and r == recovery_plan["held_entry"]) for eid, r in ledger["cells"].items()):'
    anchor = "campaign.pause_receipts = {}"
    assert source.count(original) == source.count(anchor) == 1
    source = source.replace(original, replacement).replace(anchor,
        'campaign.pause_receipts = {recovery_plan["runtime_id"]: {"path": str(ROOT / recovery_plan["pause_path"]), "sha256": recovery_plan["pause_sha256"]}}')
    namespace = dict(runtime.__dict__, recovery_plan=plan)
    exec(compile(source, str(Path(__file__)) + "::reviewed-continuation", "exec"), namespace)
    runtime.execute = namespace["execute"]
    print("PASS reviewed recovery: 3 completed retained; saved turn2, prior time/tokens/reservations retained; host qualification reuse required.")
    if not args.run:
        return
    if not 4 <= args.hours <= 24:
        raise ValueError("Hours must be 4..24")
    phrase = f"AUTHORIZE GUIDANCE96 worker-01 {args.hours:.2f}H"
    if input("Type " + phrase + ": ") != phrase:
        raise ValueError("Confirmation mismatch")
    sys.stdout = CompactConsole(sys.stdout, binding["jobs"])
    runtime.run(binding, args.hours)


if __name__ == "__main__":
    main()
