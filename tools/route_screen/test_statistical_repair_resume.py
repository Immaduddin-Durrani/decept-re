"""Windows lock regressions, deterministic completed-cell reuse and budget carryover."""

import copy
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import pytest

sys.path.insert(0,str(Path(__file__).parent))
import statistical_repair as old
import statistical_repair_resume as resume
import statistical_repair_resume_policy as policy
from statistical_repair_io import append_event, latest_event, save_json
from statistical_repair_sim import evaluate as original_evaluate
from statistical_repair_resume_sim import evaluate

ROOT=Path(__file__).resolve().parents[2]


@pytest.mark.skipif(os.name != "nt",reason="Windows sharing semantics")
def test_original_lock_reproduced_and_append_progress_works_with_reader(tmp_path):
    target=tmp_path / "PROGRESS.json"
    old.SAVE(target,dict(completed=1))
    with target.open("rb"):
        with pytest.raises(PermissionError):
            old.SAVE(target,dict(completed=2))
    log=tmp_path / "PROGRESS.jsonl"
    append_event(log,dict(completed=1))
    with log.open("rb"):
        append_event(log,dict(completed=2))
    assert latest_event(log)==dict(completed=2)


def test_partial_progress_line_is_not_a_crash(tmp_path):
    p=tmp_path / "PROGRESS.jsonl"
    assert latest_event(p) is None
    append_event(p,dict(completed=1))
    with p.open("ab") as stream:
        stream.write(b'{"completed":2')
    assert latest_event(p)==dict(completed=1)
    with p.open("ab") as stream:
        stream.write(b'}\n')
    assert latest_event(p)==dict(completed=2)


@pytest.mark.skipif(os.name != "nt",reason="Windows sharing semantics")
def test_checkpoint_retry_recovers_when_reader_closes(tmp_path):
    p=tmp_path / "PARTIAL.json"
    save_json(p,dict(version=1))
    reader=p.open("rb")
    thread=threading.Thread(target=lambda:(time.sleep(.1),reader.close()))
    thread.start()
    try:
        save_json(p,dict(version=2),retry_seconds=2)
        assert old.load(p)==dict(version=2)
    finally:
        thread.join(timeout=3)
        reader.close()
    assert not list(tmp_path.glob("*.tmp-*"))


@pytest.mark.skipif(os.name != "nt",reason="Windows sharing semantics")
def test_permanent_checkpoint_lock_is_bounded_and_preserves_old_value(tmp_path):
    p=tmp_path / "PARTIAL.json"
    save_json(p,dict(version=1))
    with p.open("rb"):
        with pytest.raises(PermissionError):
            save_json(p,dict(version=2),retry_seconds=0)
    assert old.load(p)==dict(version=1)
    assert not list(tmp_path.glob("*.tmp-*"))


def test_real_checkpoint_reuses_321_cells_without_changing_allowance(tmp_path):
    previous=ROOT / policy.PREVIOUS
    allowance=tmp_path / "ALLOWANCE.json"
    old.SAVE(allowance,old.load(previous / "SUPERVISOR_CLOCK.json"))
    original=allowance.read_bytes()
    plan,clock,reports,charges,reuse=policy.checkpoint(previous,allowance)
    assert allowance.read_bytes()==original
    assert [reuse[k]["completed_cells"] for k in plan["settings"]["execution_order"]]==[139,120,62]
    assert sum(len(v) for v in reports.values())==642
    assert all(0 < c < clock["elapsed_s"] for c in charges.values())
    c=dict(previous=str(previous),original_allowance=clock,allowance_sha256=old.SHA(allowance),charged_s=clock["elapsed_s"]+600)
    assert resume.reviewed_continuation(dict(continuation=c),allowance)==pytest.approx(694.797)
    c["charged_s"]=0
    with pytest.raises(ValueError):
        resume.reviewed_continuation(dict(continuation=c),allowance)
    with pytest.raises(ValueError):
        policy.validate_reports(plan["settings"],reports["previous_low"][:-1])


def test_resumed_reports_equal_fresh_reports_without_rerunning_complete_cells():
    settings=old.load(ROOT / old.CONFIG)
    settings.update(program_counts=[15],trials=[2],simulations=16)
    source=dict(label="mock",profiles=[{}, {}, {}],anchor=[.8]*3,lower_anchor=[.6]*3,episode_seconds=1800)
    fresh=original_evaluate(settings,source,lambda *a:None,lambda *a,**k:None,time.monotonic()+60)
    prefix=copy.deepcopy(fresh["reports"][:6])
    before=copy.deepcopy(prefix)
    events=[]
    result=evaluate(settings,source,lambda *a:None,lambda name,**kw:events.append((name,kw)),time.monotonic()+60,resume_reports=prefix)
    assert result["reports"]==fresh["reports"] and result["candidates"]==fresh["candidates"]
    assert prefix==before
    assert result["retained_completed_cells"]==3 and result["newly_computed_cells"]==6
    assert sum(name=="SCENARIO_REUSED" for name,_ in events)==3
    computed={kw["scenario"] for name,kw in events if name=="SIMULATIONS"}
    assert not computed.intersection(settings["scenarios"][:3])


@pytest.mark.skipif(os.name != "nt",reason="Qualified Windows process boundary")
def test_three_resumed_cpu_workers_under_shared_job(tmp_path):
    from statistical_repair_limits import CalculationJob
    env={k:os.environ[k] for k in ("SYSTEMROOT","WINDIR","TEMP","TMP") if k in os.environ}
    env.update(OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1")
    job=CalculationJob(1610612736,60,3)
    process=None
    try:
        with (tmp_path / "OUTPUT.log").open("wb") as log:
            process=subprocess.Popen([sys.executable,"-B",str(Path(__file__).with_name("statistical_repair_resume_smoke.py")),str(tmp_path)],env=env,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
            job.assign(process)
            (tmp_path / "OWNED_JOB.json").write_text("{}")
            assert process.wait(timeout=60)==0,(tmp_path / "OUTPUT.log").read_text()
        assert 0 < job.peak_committed_bytes() < 1610612736
        assert len(old.load(tmp_path / "SMOKE.json")["inputs"])==3
        assert len(list(tmp_path.glob("smoke-*/RESULT.json")))==3
        assert not list(tmp_path.glob("smoke-*/PROGRESS.json"))
    finally:
        job.close()
        if process is not None and process.poll() is None:
            process.wait(timeout=10)
