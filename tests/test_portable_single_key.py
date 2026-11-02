import sys
from pathlib import Path
import time
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools/route_screen'))
from portable.tier1_windows.common import portable_credentials
from portable.tier1_windows.retry_client import failover_class


def test_one_key_and_optional_distinct_backup(monkeypatch):
    monkeypatch.setenv('NVIDIA_KEY','primary')
    monkeypatch.delenv('BACKUP_NVIDIA_KEY',raising=False)
    assert portable_credentials()==['primary']
    monkeypatch.setenv('BACKUP_NVIDIA_KEY','primary')
    assert portable_credentials()==['primary']
    monkeypatch.setenv('BACKUP_NVIDIA_KEY','backup')
    assert portable_credentials()==['primary','backup']
    monkeypatch.delenv('NVIDIA_KEY')
    with pytest.raises(ValueError):portable_credentials()


@pytest.mark.parametrize('failure,attempts',[(dict(http_status=502),4),(dict(request_timeout=True),4),(dict(http_status=404),1)])
def test_single_key_retry_is_bounded_and_charged(failure,attempts):
    from decept_re.llm.local import ModelUnavailable
    calls=[];delays=[]
    class Parent:
        def complete(self,messages,**kw):
            calls.append((self.key,kw['remaining_tokens']))
            self.scope_unknown_reserved+=20480;self.last_failure=failure
            raise ModelUnavailable('fixture')
    obj=failover_class(Parent,None,sleep=delays.append)()
    obj.key='primary';obj.scope_unknown_reserved=0;obj.deadline=time.monotonic()+1000
    obj.model=SimpleNamespace(max_context=20480);obj.event=lambda *a,**kw:None
    with pytest.raises(ModelUnavailable):obj.complete([],seed=1,timeout=900,remaining_tokens=500000)
    assert calls==[('primary',500000-i*20480) for i in range(attempts)]
    assert obj.scope_unknown_reserved==attempts*20480 and obj.key=='primary'
    assert delays==[60]*(attempts-1)
    if failure.get('http_status')==502:assert delays==[60,60,60]


def test_source_amendment_covers_original_assets_and_new_client():
    from portable.tier1_windows.common import ROOT,HERE,load,code_sha
    amendment=load(HERE/'SOURCE_AMENDMENT.json')
    assert set(amendment['original_code_sha256'])<=set(amendment['code_sha256'])
    assert 'portable/tier1_windows/retry_client.py' in amendment['code_sha256']
    for name,digest in amendment['code_sha256'].items():assert code_sha(ROOT/name)==digest
