"""One-VM scheduling, role separation, resource limits and continuation accounting."""
import copy
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import time
import pytest
sys.path.insert(0,str(Path(__file__).parent))
import sequential_vm_qmp_v2 as vm
import budget_calibration as original
import budget_calibration_single_qmp_continuation as recovery
original.base.dependencies(original.CODE_ROOT)


def fake_manager(tmp_path,*,park_error=False,leak=False):
    active={};order=[];opened={}
    c=SimpleNamespace(out=tmp_path,live={},event=lambda action,**kw:order.append((action,kw)))
    class Process:
        def __init__(self,pid):self.pid=pid
        def poll(self):return None if self.pid in active else 0
    class Guest:
        cleanup_seconds=5
        absolute_deadline=float('inf')
        def __init__(self,role):self.role=role;self.process=Process(100+len(opened));self.workspace={};self.starts=0
        def __enter__(self):
            assert not active,'A second VM started before the first exited'
            active[self.process.pid]=self;self.starts+=1;order.append(('start',self.role));return self
        def bound_deadline(self,deadline):self.absolute_deadline=min(self.absolute_deadline,deadline)
        def park(self):
            if park_error:raise RuntimeError('snapshot failed')
            if not leak:active.pop(self.process.pid,None)
            order.append(('park',self.role))
        def shell(self,command,*,timeout):return SimpleNamespace(output=self.role,returncode=0,timed_out=False)
        def file_reader(self,path,*,timeout):return SimpleNamespace(output=self.workspace.get(path,''),returncode=0,timed_out=False)
    class Context:
        def __init__(self,g):self.g=g
        def __exit__(self,*args):active.pop(self.g.process.pid,None)
    def open_vm(role):
        g=Guest(role);opened[role]=g;g.__enter__();return Context(g),g
    manager=vm.OneVM(c,dict(analysis=('a','test-analysis'),oracle=('o','test-oracle')),time.monotonic()+100,open_vm=open_vm,active_query=lambda:list(active))
    return manager,opened,active,order


def test_one_vm_and_analysis_state_survive_multiple_role_changes(tmp_path):
    manager,opened,active,order=fake_manager(tmp_path)
    a=manager.activate('analysis');a.workspace['notes']='agent hypotheses'
    o=manager.activate('oracle');o.workspace['secret']='oracle only'
    assert manager.activate('analysis') is a
    assert a.workspace=={'notes':'agent hypotheses'} and a.starts==2
    assert manager.activate('oracle') is o and o.workspace=={'secret':'oracle only'}
    assert len(active)==1 and len(manager.c.live)==1
    assert [e for e in order if e[0] in ['park','start']]==[('start','analysis'),('park','analysis'),('start','oracle'),('park','oracle'),('start','analysis'),('park','analysis'),('start','oracle')]
    manager.close();assert not active


@pytest.mark.parametrize('park_error,leak',[(True,False),(False,True)])
def test_failed_snapshot_or_lingering_process_never_starts_oracle(tmp_path,park_error,leak):
    manager,opened,active,_=fake_manager(tmp_path,park_error=park_error,leak=leak)
    manager.activate('analysis')
    with pytest.raises(RuntimeError):manager.activate('oracle')
    assert 'oracle' not in opened
    manager.close();assert not active


def test_foreign_vm_is_never_killed_or_overlapped(tmp_path):
    manager,opened,active,_=fake_manager(tmp_path);active[999]='foreign'
    with pytest.raises(RuntimeError,match='Another QEMU'):manager.activate('analysis')
    assert not opened and active=={999:'foreign'}
    with pytest.raises(RuntimeError,match='cleanup'):manager.close()
    assert active=={999:'foreign'}


def test_proxy_routes_role_and_rejects_closed_or_unknown_role(tmp_path):
    manager,_,active,_=fake_manager(tmp_path)
    assert manager.proxy('analysis').shell('true',timeout=30).output=='analysis'
    assert manager.proxy('oracle').shell('true',timeout=30).output=='oracle'
    with pytest.raises(ValueError,match='Unknown'):manager.activate('compiler')
    manager.close()
    with pytest.raises(TimeoutError):manager.activate('analysis')


def test_qmp_rejects_error_or_oversized_or_expired_response():
    control=object.__new__(vm.QMP);control.deadline=time.monotonic()+10
    control.sock=SimpleNamespace(settimeout=lambda value:None)
    control.stream=io.BytesIO(b'x'*131073)
    with pytest.raises(RuntimeError,match='bounded'):control.read()
    control.deadline=0
    with pytest.raises(TimeoutError):control.read()
    control.deadline=time.monotonic()+10
    control.stream=SimpleNamespace(write=lambda value:None)
    control.read=lambda:dict(error=dict(desc='unsupported WHPX snapshot'))
    with pytest.raises(RuntimeError,match='QMP rejected'):control.call('stop')
    control.hmp=vm.QMP.hmp.__get__(control)
    control.call=lambda *a,**kw:'Error: snapshot unsupported'
    with pytest.raises(RuntimeError,match='Snapshot command failed'):control.hmp('savevm parked')


def test_preserves_existing_campaign_budget_and_unknown_reserve():
    _,summary,ledger=recovery.predecessor()
    assert ledger['requests']==12 and ledger['tokens']==9558 and ledger['unknown_usage_reserved']==81920
    assert ledger.get('pending_request') is None
    assert recovery.campaign_limits()['Clean']['seconds']-(summary['elapsed_s']+60)==pytest.approx(428965.344)
    assert 14430-ledger['requests']==14418
    assert 67000000-ledger['tokens']-ledger['unknown_usage_reserved']==66908522
    assert recovery.HOME==original.HOME


def test_different_plan_ids_same_program_order_and_model_budgets():
    parent=original.base.sealed_plan(recovery.previous_protocol.EFFECTIVE_PLAN)
    plan=recovery.effective_plan()
    assert plan['config_hash']!=parent['config_hash'] and plan['phases']==parent['phases']
    for prior,model in zip(parent['model_profiles'],plan['model_profiles']):
        assert model['configuration_template']==prior['configuration_template']
        assert model['profile']==prior['profile'] and model['adapter_sha256']!=prior['adapter_sha256']
    built=Path(original.base.load(original.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    records=original.base.load(built/'BUILD_RECORDS.json')
    before=recovery.previous_protocol.effective_cells(parent,records,'Clean')
    after=recovery.effective_cells(plan,records,'Clean')
    for a,b in zip(before,after):
        va=a.model_dump();vb=b.model_dump()
        assert va.pop('episode_id')!=vb.pop('episode_id')
        assert va.pop('config_hash')!=vb.pop('config_hash')
        assert va==vb


def test_runtime_gates_models_on_real_vm_preflight_and_keeps_ledgers():
    source=(Path(__file__).parent/'budget_calibration_single_qmp_runtime.py').read_text()
    assert source.index('preflight(c,built,')<source.index('live_worker(c,plan,phase,rows,ledger,key)')
    assert "ledger=copy.deepcopy(review['initial_api_ledger'])" in source
    assert "started=time.monotonic()-review['prior_charged_s']" in source
    assert 'settle_historical_pacer(review)' in source
    assert 'with pair(c,ai,oi,' in source and "with c.guest('analysis',ai" not in source
    assert 'oracle=SequentialOracle(manager)' in source
    assert "STOP_MEMORY.json" in source
    assert 'c.need(11730)' in source and 'PACING)' in source
    assert "HOME=parent_calibration.HOME" in source
    assert 'fresh_campaign' not in source


def test_oracle_activation_precedes_pristine_command(monkeypatch,tmp_path):
    from sequential_vm_preflight_qmp_v2 import SequentialOracle
    import decept_re.kaggle.local_linux as local
    manager,opened,active,_=fake_manager(tmp_path)
    manager.activate('analysis')
    class Oracle:
        def __init__(self,guest):assert manager.active=='oracle';self.g=guest
        def score(self,answer,*,timeout):assert manager.active=='oracle';return ('wrong',None)
    monkeypatch.setattr(local,'GuestOracle',Oracle)
    assert SequentialOracle(manager).score('test',timeout=20)==('wrong',None)
    assert 'oracle' in opened and len(active)==1
    manager.close()


def test_parkable_lifecycle_saves_full_state_and_restores_serial_without_boot_handshake(monkeypatch,tmp_path):
    clock=[100.0];commands=[];controls=[];reads=[]
    monkeypatch.setattr(vm.time,'monotonic',lambda:clock[0])
    monkeypatch.setattr(vm,'port',lambda:12345)
    img=tmp_path/'qemu-img.exe';img.write_bytes(b'pinned fake executable')
    state=tmp_path/'state.qcow2'
    def create(command,**kw):commands.append(command);state.write_bytes(b'state container')
    monkeypatch.setattr(vm.subprocess,'run',create)
    class Control:
        def __init__(self,port,deadline):assert deadline<=11800
        def call(self,name,args=None):controls.append(name);return 'parked' if name=='human-monitor-command' else {}
        def hmp(self,name):controls.append(name)
        def close(self):pass
    monkeypatch.setattr(vm,'QMP',Control)
    class Parent:
        def __init__(self,*a,**kw):
            self.command=[str(tmp_path/'qemu-system-x86_64.exe'),'-nic','none','-serial','file:log']
            self.lifetime_seconds=11700;self.cleanup_seconds=5;self.stderr_path=tmp_path/'stderr';self.pending=b'';self.sequence=0
        def __enter__(self):self.startup_report=self._receive(clock[0]+420);return self
        def _receive(self,deadline):reads.append('fresh handshake');return dict(ready=True,execution_enabled=True,uid=65534,protocol=1)
        def __exit__(self,*a):self.pending=b''
    instance=vm.parkable_class(Parent)(state_path=state)
    instance.__enter__();instance.sequence=12
    instance.park()
    assert controls==['stop','savevm parked','human-monitor-command']
    clock[0]+=3600
    instance.__enter__()
    assert instance.sequence==12 and instance.lifetime_seconds==8100
    assert reads==['fresh handshake'] and controls[-2:]==['loadvm parked','cont']
    assert len(commands)==1 and '-S' in instance.command
    assert any('if=none,id=parkstate' in value for value in instance.command)
    assert instance.command.count('-qmp')==1
    assert '.epoch2' in str(instance.stderr_path)


def test_snapshot_scratch_removed_only_on_success_with_receipt(tmp_path):
    manager,_,_,_=fake_manager(tmp_path)
    scratch=tmp_path/'safe-state.qcow2';scratch.write_bytes(b'fake full VM state')
    manager.scratch_paths=[scratch];manager.completed_normally=True
    manager.close()
    assert not scratch.exists() and scratch.with_suffix('.receipt.json').exists()
    failed,_,_,_=fake_manager(tmp_path)
    scratch.write_bytes(b'failed state retained');failed.scratch_paths=[scratch]
    failed.close();assert scratch.read_bytes()==b'failed state retained'


def test_snapshot_cleanup_rejects_paths_outside_owned_output(tmp_path):
    owned=tmp_path/'owned';owned.mkdir()
    manager,_,_,_=fake_manager(owned)
    outside=tmp_path/'must-keep';outside.write_bytes(b'protected')
    manager.scratch_paths=[outside];manager.completed_normally=True
    with pytest.raises(ValueError,match='Unsafe'):manager.close()
    assert outside.read_bytes()==b'protected'


def wire_control(cls):
    control=object.__new__(cls);control.deadline=time.monotonic()+10
    sent=[]
    def write(value):sent.append(json.loads(value))
    control.stream=SimpleNamespace(write=write)
    def response():
        request=sent[-1]
        if request['execute']=='human-monitor-command':
            if 'command-line' not in request['arguments']:
                return dict(error=dict(desc="Parameter 'command-line' is missing"))
            return {'return':'parked' if request['arguments']['command-line']=='info snapshots' else ''}
        return {'return':{}}
    control.read=response;control.close=lambda:None
    return control,sent


def test_real_qmp_json_serialization_reproduces_old_bug_and_accepts_repair():
    import sequential_vm as old
    broken,sent=wire_control(old.QMP)
    with pytest.raises(RuntimeError,match="command-line.*missing"):broken.hmp('savevm parked')
    assert sent[-1]['arguments']=={'command_line':'savevm parked'}
    fixed,sent=wire_control(vm.QMP)
    fixed.hmp('savevm parked');fixed.hmp('loadvm parked')
    assert [request['arguments'] for request in sent]==[{'command-line':'savevm parked'},{'command-line':'loadvm parked'}]
    assert all('command_line' not in request['arguments'] for request in sent)


def test_actual_park_path_sends_correct_snapshot_inventory_wire(monkeypatch):
    control,sent=wire_control(vm.QMP)
    monkeypatch.setattr(vm,'QMP',lambda *a,**kw:control)
    exited=[]
    class Parent:
        def __exit__(self,*a):exited.append(True)
    cls=vm.parkable_class(Parent)
    guest=object.__new__(cls)
    guest.pending=b'';guest.absolute_deadline=time.monotonic()+100;guest.qmp_port=12345
    guest.sequence=7;guest.startup_report=dict(ready=True)
    guest.park()
    assert [r['execute'] for r in sent]==['stop','human-monitor-command','human-monitor-command']
    assert sent[1]['arguments']=={'command-line':'savevm parked'}
    assert sent[2]['arguments']=={'command-line':'info snapshots'}
    assert exited==[True] and guest.saved_sequence==7 and guest.saved
