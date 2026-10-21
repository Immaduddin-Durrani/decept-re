"""Offline exact-state retry boundaries. No QEMU or socket calls."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path(__file__).parent))
import sequential_vm_restore_retry as vm


def setup_guest(tmp_path,monkeypatch,failures,*,leak=False,foreign=False,absolute=1000,elapsed=0):
    now=[0.0];active={};calls=[];events=[];starts=[]
    monkeypatch.setattr(vm.prior.time,'monotonic',lambda:now[0])
    monkeypatch.setattr(vm.prior,'port',lambda:12000+len(starts))
    (tmp_path/'qemu-img.exe').write_bytes(b'fixture executable')
    def create(args,**kwargs):Path(args[-2]).write_bytes(b'exact saved snapshot')
    monkeypatch.setattr(vm.prior.subprocess,'run',create)
    class Process:
        def __init__(self,pid):self.pid=pid
        def poll(self):return None if self.pid in active else 0
    class Parent:
        def __init__(self):
            self.command=[str(tmp_path/'qemu-system-x86_64.exe'),'-serial','file:'+str(tmp_path/'serial')]
            self.stderr_path=tmp_path/'stderr';self.lifetime_seconds=absolute
            self.startup_seconds=600;self.cleanup_seconds=5
            self.pending=b'';self.sequence=7;self.process=self.channel=None;self.startup_report=None
        def __enter__(self):
            assert not active
            starts.append((self.startup_seconds,list(self.command)))
            self.process=Process(100+len(starts));active[self.process.pid]=True;self.channel=object()
            try:
                self.startup_report=self._receive(now[0]+self.startup_seconds)
                return self
            except BaseException:
                self.__exit__(None,None,None);raise
        def _receive(self,deadline):return {'ready':True}
        def __exit__(self,*args):
            if self.process and not leak:active.pop(self.process.pid,None)
            self.process=self.channel=None;self.pending=b''
    class Control:
        def hmp(self,name):
            calls.append(name)
            if failures and failures[0]=='load':failures.pop(0);raise TimeoutError('load outcome unknown')
        def call(self,name,args=None):
            calls.append(name)
            if failures and failures[0]=='cont' and name=='cont':failures.pop(0);raise TimeoutError('resume outcome unknown')
            return {'running':True}
        def close(self):calls.append('close')
    def connect(port,deadline):
        calls.append('handshake');now[0]+=elapsed
        if failures:
            fail=failures[0]
            if fail=='greeting':failures.pop(0);raise vm.GreetingFailure('greeting',TimeoutError())
            if fail=='malformed':failures.pop(0);raise RuntimeError('Invalid greeting')
            if fail=='caps':failures.pop(0);raise TimeoutError('capabilities uncertain')
        return Control()
    monkeypatch.setattr(vm,'QMP',connect)
    query=lambda:list(active)+([999] if foreign and starts else [])
    cls=vm.parkable_class(Parent,clock=lambda:now[0],sleep=lambda n:now.__setitem__(0,now[0]+n),active_query=query,memory_query=lambda:{'available':123})
    g=cls(state_path=tmp_path/'state.qcow2',restore_event=lambda event,**fields:events.append((event,fields)))
    g.saved=True;g.saved_sequence=7;g.saved_ready={'ready':True,'uid':65534}
    return g,now,starts,calls,events,active


def test_failed_greeting_restarts_once_then_restores_exact_state(tmp_path,monkeypatch):
    g,now,starts,calls,events,active=setup_guest(tmp_path,monkeypatch,['greeting'],elapsed=120)
    original=g.state_path.read_bytes()
    assert g.__enter__() is g
    assert len(starts)==2 and starts[0][0]==600 and starts[1][0]==477
    assert g.sequence==7 and g.startup_report==g.saved_ready
    assert calls.count('loadvm parked')==calls.count('cont')==1
    assert len(active)==1 and g.state_path.read_bytes()==original
    retry=next(f for e,f in events if e=='VM_RESTORE_RETRY')
    assert retry['owned_process_joined'] and not retry['loadvm_sent'] and not retry['live_qemu_pids']
    assert len(list(tmp_path.glob('*.restore-epoch*.json')))==1


@pytest.mark.parametrize('failure',['load','cont','malformed','caps'])
def test_no_retry_after_load_or_resume_or_unclassified_handshake(tmp_path,monkeypatch,failure):
    g,now,starts,calls,events,active=setup_guest(tmp_path,monkeypatch,[failure])
    with pytest.raises((RuntimeError,TimeoutError)):g.__enter__()
    assert len(starts)==1 and not active
    assert not any(e=='VM_RESTORE_RETRY' for e,_ in events)


@pytest.mark.parametrize('guard',['owned-live','foreign','deadline'])
def test_retry_requires_joined_owned_process_clean_host_and_original_deadline(tmp_path,monkeypatch,guard):
    g,now,starts,calls,events,active=setup_guest(tmp_path,monkeypatch,['greeting'],
        leak=guard=='owned-live',foreign=guard=='foreign',absolute=7 if guard=='deadline' else 1000)
    with pytest.raises(vm.GreetingFailure):g.__enter__()
    assert len(starts)==1 and 'loadvm parked' not in calls


def test_second_greeting_failure_stops_and_never_loads_state(tmp_path,monkeypatch):
    g,now,starts,calls,events,active=setup_guest(tmp_path,monkeypatch,['greeting','greeting'])
    with pytest.raises(vm.GreetingFailure):g.__enter__()
    assert len(starts)==2 and not active and 'loadvm parked' not in calls
    receipt=json.loads(next(tmp_path.glob('*.restore-epoch*.json')).read_bytes())
    assert [a['status'] for a in receipt['attempts']]==['retry','failed']


@pytest.mark.parametrize('guard',['missing-state','pending-rpc'])
def test_never_reboots_missing_saved_state_or_incomplete_rpc(tmp_path,monkeypatch,guard):
    g,now,starts,calls,events,active=setup_guest(tmp_path,monkeypatch,[])
    if guard=='missing-state':g.state_path.unlink()
    else:g.pending=b'incomplete'
    with pytest.raises(RuntimeError):g.__enter__()
    assert not starts and not calls


def test_cold_boot_does_not_use_restore_retry(tmp_path,monkeypatch):
    g,now,starts,calls,events,active=setup_guest(tmp_path,monkeypatch,['greeting'])
    g.saved=False
    assert g.__enter__() is g and len(starts)==1 and not calls
    assert not events


@pytest.mark.parametrize('kind',['timeout','invalid','capabilities'])
def test_qmp_constructor_closes_both_handles_and_only_classifies_pre_cap_timeout(monkeypatch,kind):
    from importlib import reload
    # setup_guest patches QMP only within its own test; use the real constructor here.
    counts={'stream':0,'socket':0};reads=[0]
    class Stream:
        def readline(self,n):
            reads[0]+=1
            if kind=='timeout' or kind=='capabilities' and reads[0]>1:raise TimeoutError('fixture')
            return b'{"QMP":{}}\n' if kind=='capabilities' else b'{}\n'
        def write(self,value):pass
        def close(self):counts['stream']+=1
    class Socket:
        def makefile(self,*a,**k):return Stream()
        def settimeout(self,value):pass
        def close(self):counts['socket']+=1
    monkeypatch.setattr(vm.socket,'create_connection',lambda *a,**k:Socket())
    with pytest.raises((RuntimeError,TimeoutError)) as exc:vm.QMP(1234,vm.time.monotonic()+120)
    assert counts=={'stream':1,'socket':1}
    assert isinstance(exc.value,vm.GreetingFailure) is (kind=='timeout')
