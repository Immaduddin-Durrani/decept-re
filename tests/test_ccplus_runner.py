import json
import shutil
import sqlite3
import time
from contextlib import closing
from threading import Thread

import pytest

from tools import ccplus_runner as runner
from tools import ccplus_adapter
from hashlib import sha256


def run(rows, home, **kwargs):
    return runner.simulate(rows, home, seconds=.01, log=lambda _: None, **kwargs)


def test_release(tmp_path):
    rows = runner.schedule()
    assert len(rows) == 2550
    for slot in runner.SLOTS:
        orders = [int(r["worker_order"]) for r in rows if r["worker"] == slot]
        assert orders == list(range(1, len(orders)+1))
    for path in runner.SCHEDULE.glob("*.csv"):
        shutil.copyfile(path, tmp_path / path.name)
    with (tmp_path / "W05.csv").open("ab") as out:
        out.write(b"tampered")
    with pytest.raises(ValueError, match="differs"):
        runner.schedule(tmp_path)


def test_adapter_checks_corpus_and_identity(tmp_path):
    row = dict(runner.schedule()[0])
    (tmp_path / "interfaces.json").write_text(json.dumps({
        "default": {"program_timeout": 5},
        "programs": {row["program_id"]: {
            "input": "stdin", "correct": {"exit": [0]},
            "wrong": {"exit": [3]},
            "task_line": "Provide one input line accepted by the program. Exit 0 means accepted."
        }}
    }), encoding="utf-8")
    for field, value in (("analysis_path", b"analysis"), ("oracle_path", b"oracle")):
        path = tmp_path / row[field]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
        row[field.replace("path", "sha256")] = sha256(value).hexdigest()
    job = ccplus_adapter.prepare(row, tmp_path)
    assert job.episode_id == row["episode_id"]
    assert job.scoring_spec["program_timeout"] == 5
    assert ccplus_adapter.identity(row)[0] == job.episode_id
    job.analysis.write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest"):
        ccplus_adapter.prepare(row, tmp_path)


def test_ten_slots_and_barriers(tmp_path):
    all_rows = runner.schedule()
    rows = [r for stage in runner.STAGES for r in
            [x for x in all_rows if x["milestone"] == stage][:20]]
    result = runner.simulate(rows, tmp_path, seconds=.3, log=lambda _: None)
    assert result["dummy_done"] == 60
    assert result["peak_reserved"] == 10
    report = runner.verify(rows, tmp_path)
    assert report["verified_dummy_jobs"] == 60
    assert all(1 <= peak <= 10 for peak in report["measured_peak"].values())
    with closing(sqlite3.connect(tmp_path / "dummy.sqlite")) as db:
        times = {eid: (start, end) for eid, start, end in
                 db.execute("SELECT episode,started_ns,ended_ns FROM attempts")}
    assert len(times) == 60
    for slot in runner.SLOTS:
        intervals = [times[r["episode_id"]] for r in rows if r["worker"] == slot]
        assert all(a[1] <= b[0] for a, b in zip(intervals, intervals[1:]))
    previous = 0
    for stage in runner.STAGES:
        intervals = [times[r["episode_id"]] for r in rows if r["milestone"] == stage]
        assert min(a for a, b in intervals) >= previous
        previous = max(b for a, b in intervals)
    events = [json.loads(line) for line in (tmp_path / "PROGRESS.jsonl").read_text().splitlines()]
    assert len(events) == 120 and all(e["dummy"] for e in events)
    assert run(rows, tmp_path)["launched"] == 0


def test_stop_lock_pressure_and_resume(tmp_path):
    rows = runner.schedule()[:4]
    with runner.owner(tmp_path), pytest.raises(RuntimeError, match="owns"):
        run(rows, tmp_path)
    stop = tmp_path / "STOP_REQUESTED"
    stop.touch()
    assert run(rows, tmp_path)["launched"] == 0
    stop.unlink()
    assert run(rows, tmp_path, available=lambda: 1)["launched"] == 0
    assert run(rows, tmp_path, limit=1)["launched"] == 1
    assert run(rows, tmp_path, workers=2)["launched"] == 3


def test_hold_and_interrupted_dispatch(tmp_path):
    rows = runner.schedule()[:3]
    assert run(rows, tmp_path, workers=1, fail=rows[0]["episode_id"])["launched"] == 1
    with pytest.raises(RuntimeError, match="Held"):
        run(rows, tmp_path)
    assert run(rows, tmp_path, retry=True, limit=1)["dummy_done"] == 1
    with closing(sqlite3.connect(tmp_path / "dummy.sqlite")) as db, db:
        db.execute("INSERT INTO attempts(episode,status) VALUES (?, 'running')",
                   (rows[1]["episode_id"],))
    with pytest.raises(RuntimeError, match="Held"):
        run(rows, tmp_path)
    assert run(rows, tmp_path, retry=True)["launched"] == 2


def test_recover_paused_worker_and_uncommitted_receipt(tmp_path):
    row = runner.schedule()[0]
    marker = tmp_path / "STOP_REQUESTED"
    worker = tmp_path / "workers" / row["worker"]
    progress = worker / "logs" / row["episode_id"] / "1" / "STEPS.jsonl"

    def pause_after_step():
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if progress.exists() and progress.stat().st_size:
                marker.touch()
                return
            time.sleep(.01)

    stop = Thread(target=pause_after_step)
    stop.start()
    try:
        paused = runner.simulate([row], tmp_path, seconds=1, log=lambda _: None)
    finally:
        stop.join()
    assert paused["reason"] == "paused"
    marker.unlink()
    assert run([row], tmp_path)["dummy_done"] == 1
    resumed_log = worker / "logs" / row["episode_id"] / "2" / "STEPS.jsonl"
    assert json.loads(resumed_log.read_text().splitlines()[0])["step"] > 1

    # Model a supervisor loss after the worker flushed its sealed receipt.
    with closing(sqlite3.connect(tmp_path / "dummy.sqlite")) as db, db:
        db.execute("UPDATE attempts SET status='running',receipt_sha256=NULL WHERE id=2")
    assert run([row], tmp_path)["launched"] == 0
    (worker / "evidence" / row["episode_id"] / "2" / "DUMMY.json").write_text("{}")
    with pytest.raises(ValueError, match="artifact changed"):
        run([row], tmp_path)


def test_worker_process_exit_is_held(tmp_path):
    rows = runner.schedule()[:2]
    result = run(rows, tmp_path, workers=1, crash=rows[0]["episode_id"])
    assert result["launched"] == 1 and "BrokenProcessPool" in result["reason"]
    with pytest.raises(RuntimeError, match="Held"):
        run(rows, tmp_path)
    assert run(rows, tmp_path, retry=True)["dummy_done"] == 2


def test_live_batch_is_fixed_across_restarts():
    rows = runner.schedule()
    expected = {r["episode_id"] for r in rows if int(r["worker_order"]) <= 3}
    assert len(expected) == 30
    latest = {}
    for i in range(31):
        pending = runner.batch_pending(rows, latest, "live")
        assert {r["episode_id"] for r in pending} == expected - set(latest)
        if pending:
            latest[pending[0]["episode_id"]] = ("done",)
    latest[rows[0]["episode_id"]] = ("paused",)
    assert runner.batch_pending(rows, latest, "live") == [rows[0]]
    latest[rows[30]["episode_id"]] = ("done",)
    with pytest.raises(ValueError):
        runner.batch_pending(rows, latest, "live")
