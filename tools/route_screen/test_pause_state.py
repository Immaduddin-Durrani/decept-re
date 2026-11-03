import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from portable.tier1_windows.pause_state import park,checked,Paused

class Guest:
    pending=False;saved=True;saved_sequence=7;saved_ready={'ready':True}
    def __init__(self,path):self.state_path=path;self.process=SimpleNamespace(poll=lambda:0)
    def park(self):pass

def test_exact_snapshot_bundle_and_integrity(tmp_path):
    guests={}
    for role in ['analysis','oracle']:
        path=tmp_path/(role+'.state');path.write_bytes(role.encode());guests[role]=(None,Guest(path))
    manager=SimpleNamespace(active='analysis',sessions=guests,c=SimpleNamespace(live={'analysis':1}),completed_normally=False)
    p=park(manager,tmp_path/'bundle',dict(checkpoint={'step_index':8},prior_wall_s=100,api_requests=9))
    value=checked(p)
    assert value['checkpoint']['step_index']==8 and value['roles']['analysis']['saved_sequence']==7
    assert manager.active is None and not manager.c.live and manager.completed_normally
    assert value['prior_wall_s']>=100
    (p.parent/'analysis.qcow2').write_bytes(b'changed')
    with pytest.raises(ValueError):checked(p)

def test_pending_rpc_never_saved(tmp_path):
    g=Guest(tmp_path/'state');g.pending=True
    manager=SimpleNamespace(active='analysis',sessions={'analysis':(None,g)})
    with pytest.raises(RuntimeError):park(manager,tmp_path/'bundle',{})

def test_pause_is_not_model_or_infra_error():
    assert not issubclass(Paused,Exception)

def test_pause_configuration_checks_are_present():
    root=Path(__file__).resolve().parents[2]
    source=(root/'portable/tier1_windows/pause_runtime.py').read_text()
    compile(source,'pause_runtime.py','exec')
    assert 'resume=resume,prior_wall_s=prior_wall' in source
    assert "ledger['unknown_usage_reserved']+=client.scope_unknown_reserved" in source


def test_real_harness_pauses_only_at_completed_turn_and_resumes_without_replay():
    import sys,time
    from types import SimpleNamespace
    import tier1_emh_404_recovery as recovery
    from decept_re.study_v2 import StudyCell
    from tier1_emh_episode import configuration_for
    from decept_re.harness.agent import episode
    raw=recovery.load(recovery.SOURCE/'RESULT_V2.json');cell=StudyCell.model_validate(raw['assignment']).execution_cell()
    cfg0=recovery.load(recovery.FREEZE/'CONFIGURATION.json');model=next(m for m in cfg0['model_profiles'] if m['model_id']==cell.model_id)
    cfg=configuration_for(model,StudyCell.model_validate(raw['assignment']))
    cfg=cfg.model_copy(update={'harness':cfg.harness.model_copy(update={'max_steps':2})})
    calls=[];checkpoints=[]
    class Tools:
        def __init__(self,sandbox,oracle,h):self.deadline=time.monotonic()+h.max_wall_seconds;self.submissions=[]
    def complete(*args,**kwargs):
        calls.append(1);return SimpleNamespace(tokens_in=3,tokens_out=2,text='{}',calls=[],malformed=False)
    def context(messages,**kw):
        if kw['steps']==1:raise Paused('mock-verified-state')
        return messages
    client=SimpleNamespace(complete=complete,scope_unknown_reserved=0)
    with pytest.raises(Paused):episode(cell,cfg,SimpleNamespace(cleanup_seconds=5),None,client,git_sha='a'*40,provenance={},checkpoint=checkpoints.append,tool_factory=Tools,request_context=context)
    assert len(calls)==1 and checkpoints[-1].step_index==1
    row,messages=episode(cell,cfg,SimpleNamespace(cleanup_seconds=5),None,client,git_sha='a'*40,provenance={},checkpoint=checkpoints.append,tool_factory=Tools,resume=checkpoints[-1],prior_wall_s=10)
    assert len(calls)==2 and row.steps==2 and row.tokens_in==6 and row.tokens_out==4 and row.resumed


def test_new_transport_is_seeded_from_serialized_state_without_replay(tmp_path,monkeypatch):
    from contextlib import contextmanager
    import sys
    import sequential_vm_restore_retry as runtime
    from portable.tier1_windows.pause_state import restore_pair,save,sha
    folder=tmp_path/'bundle';folder.mkdir();roles={};files={}
    for role in ['analysis','oracle']:
        state=folder/(role+'.qcow2');state.write_bytes((role+'-RAM').encode());files[state.name]=sha(state)
        roles[role]=dict(saved_sequence=23,saved_ready={'boot':'same-boot'})
    receipt=folder/'PAUSE.json';save(receipt,dict(roles=roles,files=files))
    class Parent:
        def __init__(self,*a,state_path,**kw):self.state_path=state_path;state_path.write_bytes(b'blank')
    original=lambda parent,**kw:Parent
    monkeypatch.setattr(runtime,'parkable_class',original)
    @contextmanager
    def pair(*args):
        cls=runtime.parkable_class(object)
        guests=[]
        for role in ['analysis','oracle']:
            g=cls(state_path=tmp_path/('new-'+role+'-state.qcow2'))
            assert g.saved and g.saved_sequence==23 and g.saved_ready=={'boot':'same-boot'}
            assert g.state_path.read_bytes()==(role+'-RAM').encode();guests.append(g)
        yield guests
    monkeypatch.setattr(runtime,'pair',pair)
    with restore_pair(None,None,None,'new',100,receipt) as guests:assert len(guests)==2
    assert runtime.parkable_class is original


def test_standalone_launcher_imports_portable_outside_project(tmp_path):
    import subprocess,sys
    script=Path(__file__).resolve().with_name('tier1_emh_handoff_assigned_run.py')
    code='import sys,runpy;sys.path.insert(0,'+repr(str(script.parent))+');runpy.run_path('+repr(str(script))+');import portable.tier1_windows.pause_state;print("portable import OK")'
    r=subprocess.run([sys.executable,'-B','-c',code],cwd=tmp_path,capture_output=True,text=True,timeout=60)
    assert r.returncode==0,r.stderr
    assert 'portable import OK' in r.stdout


def test_gate_check_has_full_allowance_after_slow_vm_switch():
    from portable.tier1_windows.pause_state import gate_command
    elapsed=[0];commands=[]
    class Guest:
        def shell(self,command,*,timeout):
            assert timeout==60 and elapsed[0]==57
            commands.append(command);return SimpleNamespace(returncode=0,timed_out=False,output='same-boot')
    class Manager:
        def activate(self,role):
            assert role=='oracle';elapsed[0]+=57;return Guest()
    assert gate_command(Manager(),'oracle','cat /proc/sys/kernel/random/boot_id').output=='same-boot'
    assert len(commands)==1
