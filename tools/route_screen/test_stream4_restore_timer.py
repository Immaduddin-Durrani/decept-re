import contextlib,time
from pathlib import Path
from types import SimpleNamespace
import tier1_emh_stream4_v2_recovery as recovery
from tier1_emh_stream4_v2_runtime import run_assignment
from portable.tier1_windows import pause_state
from decept_re.study_v2 import StudyCell


def test_slow_vm_start_does_not_consume_restore_rpc_timeout(monkeypatch):
    cp=recovery.load(recovery.SOURCE/'CHECKPOINT.json')
    cell=StudyCell.model_validate(recovery.load(recovery.SOURCE/'RESULT_V2.json')['assignment'])
    cfg=recovery.load(recovery.FREEZE/'CONFIGURATION.json')
    import hashlib
    plan=dict(source_folder=str(recovery.SOURCE),prior_wall_s=990.532,prior_api_requests=7,prior_unknown_reserved=20480,workspace_sha256=hashlib.sha256(recovery.workspace(cp)).hexdigest())
    c=SimpleNamespace(settings=lambda role:dict(qemu=__file__))
    clock=[0];calls=[]
    monkeypatch.setattr(time,'monotonic',lambda:clock[0])
    class Proxy:
        def shell(self,*a,**kw):raise AssertionError('Proxy would debit boot time')
    class Guest:
        def shell(self,command,timeout):
            calls.append(timeout)
            assert timeout==60 and 'python3 /work/solve.py' not in command
            return SimpleNamespace(returncode=0,timed_out=False,output=plan['workspace_sha256'])
    class Manager:
        deadline=1000
        def activate(self,role):
            assert role=='analysis';clock[0]+=208
            return Guest()
    @contextlib.contextmanager
    def pair(*a,**kw):yield Proxy(),None,Manager()
    monkeypatch.setattr(pause_state,'restore_pair',pair)
    def original_run(*a,**kw):
        with pause_state.restore_pair():pass
        return 'offline'
    assert run_assignment(c,cfg,cell,recovery=plan,base_run=original_run)=='offline'
    assert calls==[60] and clock[0]==208
    assert pause_state.restore_pair is pair
    state=c.reviewed_recoveries[cell.episode_id]
    assert state['checkpoint']['step_index']==6 and state['api_requests']==7
    assert state['client']['scope_unknown_reserved']==20480
