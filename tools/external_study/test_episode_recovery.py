"""Offline I/O contention and reviewed recovery checks. No guests/providers."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import episode_state as state
import episode_recovery as recovery


def test_atomic_save_retries_reader_contention_without_replacing_old_early(tmp_path,monkeypatch):
    path=tmp_path/'state.json';path.write_text('{"old":true}')
    original=state.os.replace;attempts=[]
    def replace(source,target):
        attempts.append(Path(source))
        assert Path(source).read_text().endswith('\n')
        if len(attempts)<3:
            assert json.loads(path.read_text())=={'old':True}
            raise PermissionError('synthetic sharing contention')
        return original(source,target)
    monkeypatch.setattr(state.os,'replace',replace);monkeypatch.setattr(state.time,'sleep',lambda _:None)
    state.save(path,{'new':True})
    assert len(attempts)==3 and state.load(path)=={'new':True}
    assert not attempts[-1].exists()


def test_snapshot_denial_cannot_interrupt_stream_event_and_original_event_retained(tmp_path,monkeypatch):
    def denied(*args):raise PermissionError('synthetic reader lock')
    monkeypatch.setattr(state,'save',denied)
    log=tmp_path/'PROGRESS.jsonl';record=dict(event='STREAM_CONTENT_STARTED',episode_id='same',turn=15)
    state.publish_event(log,tmp_path/'LIVE_STATUS.json',record)
    rows=[json.loads(line) for line in log.read_text().splitlines()]
    assert rows[0]==record and rows[1]['event']=='MONITOR_SNAPSHOT_DELAYED'
    assert rows[1]['detail']['scientific_state_changed'] is False


def test_evidence_log_failure_still_stops_instead_of_silent_loss(tmp_path):
    with pytest.raises(OSError):state.publish_event(tmp_path/'missing/log',tmp_path/'status',{'event':'test'})


def test_persistent_atomic_denial_retains_previous_and_pending_bytes(tmp_path,monkeypatch):
    path=tmp_path/'state.json';path.write_text('{"old":true}')
    def denied(*args):raise PermissionError('synthetic lock')
    monkeypatch.setattr(state.os,'replace',denied);monkeypatch.setattr(state.time,'sleep',lambda _:None)
    with pytest.raises(PermissionError):state.save(path,{'pending':True})
    assert state.load(path)=={'old':True}
    assert state.load(next(tmp_path.glob('*.part')))=={'pending':True}


def test_real_captured_workspace_is_complete_and_extracted_without_execution():
    path=state.HOME/'immad/runs/20261213T141434941992Z/episodes/88de6a8e76a6822c/CHECKPOINT.json'
    if not path.exists():pytest.skip('Private evidence stays on originating host')
    cp=state.load(path);contents=recovery.workspace(cp)
    assert set(contents)=={'solve.py','ghidra-decompiled.c'}
    assert contents['ghidra-decompiled.c'].count(b'\n')==317
    altered=json.loads(json.dumps(cp));altered['messages'][21]['content']=json.dumps(dict(output='truncated',returncode=0,timed_out=False))
    with pytest.raises(ValueError):recovery.workspace(altered)


def test_recovery_plan_rejects_changed_original_and_workspace(tmp_path):
    original=tmp_path/'original';original.write_bytes(b'original')
    workspace=tmp_path/'solve.py';workspace.write_bytes(b'exact captured bytes')
    plan=tmp_path/'PLAN.json';state.save(plan,dict(source_sha256={str(original):state.sha(original)},workspace_files={'solve.py':state.sha(workspace)}))
    receipt=dict(path=str(plan),sha256=state.sha(plan));recovery.validate(receipt)
    workspace.write_bytes(b'changed')
    with pytest.raises(ValueError,match='workspace'):recovery.validate(receipt)
