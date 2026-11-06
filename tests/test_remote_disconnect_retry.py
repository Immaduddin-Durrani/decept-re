import time
from types import SimpleNamespace
import pytest
import tier1_remote_disconnect_recovery
from portable.tier1_windows import retry_client as client
from decept_re.llm.local import ModelUnavailable

@pytest.mark.parametrize('backup,expected', [('backup',['backup','primary','backup']),(None,['primary']*3)])
def test_disconnect_carries_prior_attempt_and_stays_bounded(backup,expected):
 calls=[];waits=[]
 class Parent:
  def complete(self,*a,**kw):
   calls.append(self.key);self.scope_unknown_reserved+=20480;self.last_failure={'remote_disconnected':True};raise ModelUnavailable('fixture')
 obj=client.failover_class(Parent,backup,sleep=waits.append)();obj.key='primary';obj.deadline=time.monotonic()+2000;obj.model=SimpleNamespace(max_context=20480);obj.scope_unknown_reserved=61440;obj.reviewed_prior_turn_attempts=1;obj.event=lambda *a,**kw:None
 with pytest.raises(ModelUnavailable):obj.complete([],seed=1,timeout=1500,remaining_tokens=800000)
 assert calls==expected and obj.transient_attempts_exhausted
 assert waits==[60,120] and obj.scope_unknown_reserved==122880


def test_shared_raw_client_marks_exact_error(monkeypatch):
 cls=client.raw_client_class();parent=cls.__mro__[1]
 def fail(self,*a,**kw):self.last_failure={'error_type':'RemoteDisconnected'};raise ModelUnavailable('fixture')
 monkeypatch.setattr(parent,'complete',fail)
 obj=cls.__new__(cls);obj.model=SimpleNamespace(model_id='meta/muse-glimmer-30b');obj.save=lambda *a:None;obj.event=lambda *a,**kw:None
 with pytest.raises(ModelUnavailable):obj.complete([])
 assert obj.last_failure['remote_disconnected'] is True and client.transient_failure(obj.last_failure)
 assert not client.transient_failure({'error_type':'ValueError'})
