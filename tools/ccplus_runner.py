"""RTX 5080 CodeContests+ R2 queue coordinator and dummy rehearsals."""
import argparse
import csv
import hashlib
import io
import json
import multiprocessing
import os
import re
import shutil
import sqlite3
import time
from collections import Counter, deque
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from contextlib import contextmanager, closing, ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path
try:
    from . import ccplus_adapter, ccplus_worker
except ImportError:
    import ccplus_adapter
    import ccplus_worker

ROOT = Path(__file__).resolve().parents[1]
SCHEDULE = ROOT / "configs/ccplus_r2_schedule"
HOME = ROOT / "tmp/ccplus-r2-dummy"
RUNTIME_HOME = ROOT / "data/ccplus-r2"
# Commit 81183fe, ordered filename + NUL + CSV bytes with LF endings.
PIN = "3a6d420c6f0b6d44e071cc239f7c9810a8bf88a2da8cfb9b314881b70b2dfd67"
SLOTS = tuple(f"W{i:02}" for i in range(1, 11))
STAGES = {"M2": 750, "M3": 900, "M4": 900}
PKT = timezone(timedelta(hours=5))
CORPUS = ROOT / "data/external-study-assets/external120-offline-r2"


class LockBusy(RuntimeError):
    pass


def schedule(folder=SCHEDULE):
    digest = hashlib.sha256()
    rows = []
    for name in ["milestones.csv", *(s + ".csv" for s in SLOTS)]:
        data = (folder / name).read_bytes().replace(b"\r\n", b"\n")
        digest.update(name.encode() + b"\0" + data)
        if name != "milestones.csv":
            rows.extend(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
    if digest.hexdigest() != PIN:
        raise ValueError("Schedule differs from the CodeContests+ R2 release 81183fe")
    if (Counter(r["milestone"] for r in rows) != STAGES
            or len({r["episode_id"] for r in rows}) != 2550
            or len({r["program_id"] for r in rows}) != 85
            or any((r["host"], r["group"], r["corpus_id"]) !=
                   ("rtx5080", "ccplus", "external120-offline-r2") for r in rows)):
        raise ValueError("Unexpected roster")
    return sorted(rows, key=lambda r: (r["milestone"], int(r["worker_order"]), r["worker"]))


@contextmanager
def owner(home):
    home.mkdir(parents=True, exist_ok=True)
    with (home / "owner.lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise LockBusy("Another process owns this directory") from exc
        yield


def memory_free():
    if os.name == "nt":
        import ctypes as ct
        class Memory(ct.Structure):
            _fields_ = [("length", ct.c_uint32), ("load", ct.c_uint32),
                        ("total", ct.c_uint64), ("available", ct.c_uint64),
                        ("other", ct.c_uint64 * 5)]
        status = Memory()
        status.length = ct.sizeof(status)
        if not ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(status)):
            raise OSError("Cannot measure available RAM")
        return status.available / 2**30
    return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30


def dispatch(attempt, prior, database, backend, args):
    with owner(attempt.worker_home):
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
            claimed = db.execute("SELECT episode,status FROM attempts WHERE id=?",
                                 (attempt.number,)).fetchone()
        if claimed != (attempt.row["episode_id"], "running"):
            raise RuntimeError("Supervisor no longer owns this dispatch")
        ccplus_worker.execute(attempt, prior, backend, *args)


def settle(db, attempt, receipt, digest):
    with db:
        db.execute("UPDATE attempts SET status=?,pid=?,started_ns=?,ended_ns=?,receipt_sha256=? "
                   "WHERE id=?", (receipt["status"], receipt["pid"], receipt["started_ns"],
                                  receipt["ended_ns"], digest, attempt.number))


def clock(seconds):
    h, rest = divmod(int(seconds), 3600)
    return f"{h:02}:{rest // 60:02}:{rest % 60:02}"


def simulate(rows, home, *, seconds=.1, limit=None, workers=10, fail=None,
             crash=None, retry=False, log=print, available=memory_free):
    return coordinate(rows, home, mode="dummy", limit=limit, workers=workers,
                      retry=retry, log=log, available=available, backend=ccplus_worker.dummy,
                      arguments=lambda row: (
                          seconds, "exit" if row["episode_id"] == crash else
                          "raise" if row["episode_id"] == fail else None,
                          home / "STOP_REQUESTED"))


def first_batch(rows):
    """Freeze eligibility before consulting completion state on every restart."""
    selected = []
    for slot in SLOTS:
        queue = sorted((row for row in rows if row["worker"] == slot),
                       key=lambda row: int(row["worker_order"]))
        block = queue[:3]
        if ([int(row["worker_order"]) for row in block] != [1, 2, 3]
                or any(row["milestone"] != "M2" for row in block)):
            raise ValueError("Invalid first M2 batch for " + slot)
        selected.extend(block)
    ids = {row["episode_id"] for row in selected}
    if len(ids) != 30:
        raise ValueError("Expected 30 distinct assigned episodes")
    return ids


def batch_pending(rows, latest, mode):
    allowed = first_batch(rows) if mode == "live" else {r["episode_id"] for r in rows}
    if latest.keys() - allowed:
        raise ValueError("Existing ledger contains episodes outside the approved schedule")
    return [r for r in rows if r["episode_id"] in allowed
            and latest.get(r["episode_id"], ("pending",))[0] != "done"]


def coordinate(rows, home, *, mode, limit, workers, retry, log, available, backend, arguments,
               backend_binding=None, minimum_ram=2, minimum_disk=1):
    home = home.resolve()
    database = home / f"{mode}.sqlite"
    with owner(home), closing(sqlite3.connect(database)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS meta(pin TEXT PRIMARY KEY)")
        db.execute("CREATE TABLE IF NOT EXISTS backend_binding(value TEXT PRIMARY KEY)")
        db.execute("""CREATE TABLE IF NOT EXISTS attempts(
            id INTEGER PRIMARY KEY, episode TEXT, status TEXT, pid INTEGER,
            started_ns INTEGER, ended_ns INTEGER)""")
        if "receipt_sha256" not in {col[1] for col in db.execute("PRAGMA table_info(attempts)")}:
            db.execute("ALTER TABLE attempts ADD COLUMN receipt_sha256 TEXT")
        if db.execute("SELECT pin FROM meta").fetchall() not in ([], [(PIN,)]):
            raise ValueError("Different schedule in simulation state")
        with db:
            db.execute("INSERT OR IGNORE INTO meta VALUES (?)", (PIN,))
            if backend_binding is not None:
                if db.execute("SELECT value FROM backend_binding").fetchall() not in (
                        [], [(backend_binding,)]):
                    raise ValueError("Backend changed since first dispatch")
                db.execute("INSERT OR IGNORE INTO backend_binding VALUES (?)", (backend_binding,))
        launched = peak = 0
        started = time.monotonic()
        positions = {r["episode_id"]: i for i, r in enumerate(rows, 1)}
        active = {}
        stop = None

        def event(row, action):
            stamp = datetime.now(PKT)
            elapsed = time.monotonic() - started
            eid = row["episode_id"]
            record = dict(at=stamp.isoformat(), elapsed_s=elapsed, event=action,
                          episode_id=eid, worker=row["worker"], milestone=row["milestone"],
                          dummy=(mode == "dummy"))
            with (home / "PROGRESS.jsonl").open("a", encoding="utf8") as stream:
                print(json.dumps(record), file=stream)
            log(f"{stamp:%H:%M:%S} +{clock(elapsed)} | ep {positions[eid]}/{len(rows)} "
                f"[{eid}] {row['program_slot']} {row['program']} {row['tier']} "
                f"{row['model_code']} {row['condition_code']} turn 0/24 req 0 key - "
                f"req-time 00:00:00 | {action} {row['worker']} {row['milestone']}")

        indexed = {r["episode_id"]: r for r in rows}
        latest = {}
        checkpoints = {}
        entries = db.execute("SELECT id,episode,status,receipt_sha256 FROM attempts "
                             "ORDER BY id").fetchall()
        for number, eid, status, digest in entries:
            if eid not in indexed:
                raise ValueError("Foreign episode in supervisor state")
            attempt = ccplus_worker.Attempt(home, indexed[eid], number, PIN, mode)
            if status == "running":
                # An orphan that still owns its slot must finish or exit first.
                with owner(attempt.worker_home):
                    if attempt.receipt.exists():
                        receipt, digest = ccplus_worker.checked_receipt(attempt)
                        settle(db, attempt, receipt, digest)
                        status = receipt["status"]
                    else:
                        status = "held"
                        with db:
                            db.execute("UPDATE attempts SET status='held' WHERE id=?", (number,))
                event(indexed[eid], mode.upper() + "_RECOVERED_" + status.upper())
            elif digest or status == "paused":
                receipt, _ = ccplus_worker.checked_receipt(attempt, digest)
                if receipt["status"] != status:
                    raise ValueError("Supervisor state disagrees with attempt receipt")
            elif status == "done" and mode != "dummy":
                raise ValueError("Live result without retained receipt")
            latest[eid] = status, attempt, digest
            if status == "paused":
                checkpoints[eid] = attempt, digest
        if any(item[0] == "held" for item in latest.values()) and (not retry or mode != "dummy"):
            raise RuntimeError("Held attempts require review. --retry-held applies to dummy jobs only")
        todo = batch_pending(rows, latest, mode)
        batch_size = len(first_batch(rows)) if mode == "live" else len(rows)
        context = multiprocessing.get_context("spawn")
        with ExitStack() as stack:
            pools = {}
            for stage in STAGES:
                queues = {s: deque(r for r in todo if r["milestone"] == stage
                                   and r["worker"] == s) for s in SLOTS}
                while active or any(queues.values()):
                    busy = {r["worker"] for r, _ in active.values()}
                    for slot, queue in queues.items():
                        if stop or len(active) >= workers:
                            break
                        if not queue or slot in busy:
                            continue
                        if (home / "STOP_REQUESTED").exists():
                            stop = "stop requested"
                        elif limit is not None and launched >= limit:
                            stop = "limit"
                        elif available() < minimum_ram or shutil.disk_usage(home).free < minimum_disk * 2**30:
                            stop = "low RAM or disk"
                        if stop:
                            break
                        row = queue.popleft()
                        eid = row["episode_id"]
                        if slot not in pools:
                            pools[slot] = stack.enter_context(ProcessPoolExecutor(1, mp_context=context))
                        with db:
                            number = db.execute("INSERT INTO attempts(episode,status) "
                                                "VALUES (?, 'running')", (eid,)).lastrowid
                        attempt = ccplus_worker.Attempt(home, row, number, PIN, mode)
                        prior = checkpoints.get(eid)
                        future = pools[slot].submit(dispatch, attempt, prior, database, backend,
                                                    arguments(row))
                        active[future] = row, attempt
                        launched += 1
                        peak = max(peak, len(active))
                        event(row, mode.upper() + "_DISPATCHED")
                    if not active:
                        break
                    finished, _ = wait(active, return_when=FIRST_COMPLETED)
                    for future in finished:
                        row, attempt = active.pop(future)
                        try:
                            future.result()
                            receipt, digest = ccplus_worker.checked_receipt(attempt)
                            settle(db, attempt, receipt, digest)
                            status = receipt["status"]
                            if status == "paused":
                                stop = stop or "paused"
                        except Exception as exc:
                            stop = "held " + row["episode_id"] + " " + type(exc).__name__
                            status = "held"
                            with db:
                                db.execute("UPDATE attempts SET status=? WHERE id=?",
                                           (status, attempt.number))
                        event(row, mode.upper() + "_" + status.upper())
                if stop:
                    break
        done = db.execute("SELECT count(DISTINCT episode) FROM attempts WHERE status='done'").fetchone()[0]
        return {f"{mode}_done": done, "remaining": batch_size-done, "launched": launched,
                "peak_reserved": peak, "reason": stop or "complete"}


def verify(rows, home):
    """Check a completed rehearsal using child intervals from one machine boot."""
    with owner(home), closing(sqlite3.connect((home / "dummy.sqlite").as_uri() + "?mode=ro",
                                             uri=True)) as db:
        jobs = db.execute("SELECT episode,started_ns,ended_ns FROM attempts "
                          "WHERE status='done' ORDER BY id").fetchall()
        if db.execute("SELECT pin FROM meta").fetchall() != [(PIN,)]:
            raise ValueError("Schedule binding mismatch")
    times = {eid: (start, end) for eid, start, end in jobs}
    if len(jobs) != len(rows) or set(times) != {r["episode_id"] for r in rows}:
        raise ValueError("Incomplete, duplicate or foreign jobs")
    for slot in SLOTS:
        ids = [r["episode_id"] for r in rows if r["worker"] == slot]
        owned = set(ids)
        if [eid for eid, _, _ in jobs if eid in owned] != ids:
            raise ValueError(f"Queue order changed for {slot}")
        if any(times[a][1] > times[b][0] for a, b in zip(ids, ids[1:])):
            raise ValueError(f"Overlapping jobs or clock reset for {slot}")
    peaks = {}
    previous = 0
    for stage in STAGES:
        intervals = [times[r["episode_id"]] for r in rows if r["milestone"] == stage]
        if not intervals:
            continue
        if any(start < previous or end < start for start, end in intervals):
            raise ValueError(f"Invalid timestamps or milestone overlap at {stage}")
        previous = max(end for _, end in intervals)
        active = peak = 0
        for _, delta in sorted(pair for a, b in intervals if a < b for pair in ((a, 1), (b, -1))):
            active += delta
            peak = max(peak, active)
        peaks[stage] = peak
    return dict(verified_dummy_jobs=len(jobs), measured_peak=peaks,
                below_clock_resolution=sum(a == b for a, b in times.values()))


def prepare_layout(rows, corpus, runtime_home=RUNTIME_HOME):
    manifest = json.loads((corpus / "CORPUS.json").read_text(encoding="utf-8"))
    if manifest.get("corpus_id") != ccplus_adapter.CORPUS_ID:
        raise ValueError("Wrong release corpus identity")
    variants = {(v["slot"], v["condition"]): v for v in manifest["variants"]}
    oracles = {o["slot"]: o for o in manifest["oracles"]}
    for row in rows:
        variant = variants.get((row["program_slot"], row["condition_code"]))
        oracle = oracles.get(row["program_slot"])
        if (variant is None or oracle is None
                or any(variant.get(k) != row[v] for k, v in (
                    ("program_id", "program_id"), ("path", "analysis_path"),
                    ("sha256", "analysis_sha256")))
                or oracle.get("path") != row["oracle_path"]
                or oracle.get("sha256") != row["oracle_sha256"]):
            raise ValueError("Schedule disagrees with release corpus manifest")
    jobs = [ccplus_adapter.prepare(row, corpus) for row in rows]
    binding = {
        "schedule_sha256": PIN,
        "corpus_id": ccplus_adapter.CORPUS_ID,
        "corpus_path": str(corpus.resolve()),
        "assigned_episodes": len(jobs),
        "worker_slots": list(SLOTS),
    }
    supervisor = runtime_home / "supervisor"
    path = supervisor / "BINDING.json"
    if path.exists() and json.loads(path.read_text(encoding="utf-8")) != binding:
        raise ValueError("Existing runtime layout has a different corpus or schedule binding")
    supervisor.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(json.dumps(binding, indent=2) + "\n", encoding="utf-8")
    for slot in SLOTS:
        for name in ("runtime", "checkpoints", "logs", "evidence"):
            (runtime_home / "workers" / slot / name).mkdir(parents=True, exist_ok=True)
    return binding


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "dummy", "verify", "prepare-layout", "run"])
    parser.add_argument("--workers", type=int, choices=range(1, 11), default=10)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--seconds", type=float, default=.1)
    parser.add_argument("--retry-held", action="store_true")
    parser.add_argument("--session", help="Separate named dummy rehearsal, reused on restart")
    parser.add_argument("--corpus", type=Path, help="Validate local R2 corpus files for check")
    parser.add_argument("--live-plan", type=Path)
    parser.add_argument("--plan-sha256")
    args = parser.parse_args()
    if not .001 <= args.seconds <= 30 or (args.limit is not None and args.limit < 1):
        parser.error("Use 0.001–30 seconds and a positive limit")
    if args.session is not None and not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", args.session):
        parser.error("Session names allow 1–48 letters, digits, underscores and hyphens")
    home = HOME / ("session-" + args.session) if args.session else HOME
    rows = schedule()
    print("Verified 85 CodeContests+ validators, 2550 episodes, 10 queues", STAGES)
    if args.action == "prepare-layout" and not args.corpus:
        parser.error("prepare-layout requires --corpus")
    if args.action == "check" and args.corpus:
        for row in rows:
            ccplus_adapter.prepare(row, args.corpus)
        print("Verified scheduled analysis and oracle bytes for every episode")
    if args.action == "prepare-layout":
        print(json.dumps(prepare_layout(rows, args.corpus), indent=2))
        print("Verified scheduled analysis and oracle bytes for every episode")
    if args.action == "verify":
        print(json.dumps(verify(rows, home)))
    if args.action == "dummy":
        result = simulate(rows, home, workers=args.workers, limit=args.limit,
                          seconds=args.seconds, retry=args.retry_held)
        print(json.dumps(result))
        return int(result["reason"] not in ("complete", "limit", "stop requested", "paused"))
    if args.action == "run":
        if (os.name != "nt" or not args.live_plan or not args.plan_sha256
                or args.session or args.retry_held):
            parser.error("Live dispatch requires Windows, --live-plan and --plan-sha256")
        try:
            from . import ccplus_live
        except ImportError:
            import ccplus_live
        corpus = (args.corpus or CORPUS).resolve()
        plan_path = args.live_plan.resolve()
        plan = ccplus_live.read_plan(plan_path, args.plan_sha256, PIN)
        ccplus_live.validate_plan(plan, rows, args.workers)
        if __package__:
            from . import ccplus_controls
        else:
            import ccplus_controls
        ccplus_controls.verify_private_plan(plan, corpus)
        prepare_layout(rows, corpus)
        fingerprint = hashlib.sha256(b"".join(p.read_bytes().replace(b"\r\n", b"\n") for p in (
            Path(__file__), Path(ccplus_live.__file__), Path(ccplus_worker.__file__),
            Path(ccplus_adapter.__file__),
        )) + args.plan_sha256.encode()).hexdigest()
        admission = plan["qualification"]
        positions = {row["episode_id"]: n for n, row in enumerate(rows, 1)}
        result = coordinate(
            rows, RUNTIME_HOME / "supervisor", mode="live", limit=args.limit,
            workers=args.workers, retry=False, log=lambda line: print(line, flush=True),
            available=memory_free, backend=ccplus_live.run,
            arguments=lambda row: (corpus, plan_path, args.plan_sha256,
                                   positions[row["episode_id"]], len(rows)),
            backend_binding=fingerprint, minimum_ram=admission["minimum_available_gib"],
            minimum_disk=admission["minimum_disk_gib"],
        )
        print(json.dumps(result))
        return int(result["reason"] not in ("complete", "limit", "stop requested", "paused"))


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())

