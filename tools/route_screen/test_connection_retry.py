"""Offline connection retry accounting checks; no provider or VM calls."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).parent))
from test_qualification_retry import setup as legacy_setup
from decept_re.llm.local import ModelUnavailable


def test_remote_disconnect_requires_prospective_policy():
    _,state,ledger,call=legacy_setup([dict(error_type='RemoteDisconnected',usage_unknown=True,request_timeout=False)])
    with pytest.raises(ModelUnavailable):call()
    assert ledger['requests']==1 and not state.waits


def test_connection_recovery_is_bounded_and_charges_every_attempt(monkeypatch):
    import test_qualification_retry as fixtures
    from connection_retry import retry_client_class
    monkeypatch.setattr(fixtures,'retry_client_class',retry_client_class)
    _,state,ledger,call=fixtures.setup([dict(error_type='RemoteDisconnected',usage_unknown=True)]*2)
    assert call()=='ok'
    assert ledger['requests']==3 and ledger['unknown_usage_reserved']==32768
    assert sum(state.waits)==45
    assert [v['remaining_tokens'] for v in state.calls]==[200000,183616,167232]


def test_third_disconnect_stops_and_permanent_failures_never_retry(monkeypatch):
    import test_qualification_retry as fixtures
    from connection_retry import retry_client_class
    monkeypatch.setattr(fixtures,'retry_client_class',retry_client_class)
    _,state,ledger,call=fixtures.setup([dict(error_type='RemoteDisconnected',usage_unknown=True)]*4)
    with pytest.raises(ModelUnavailable):call()
    assert ledger['requests']==3 and sum(state.waits)==45
    for error in ['ValueError','KeyError','SSLCertVerificationError','URLError','RuntimeError']:
        _,state,ledger,call=fixtures.setup([dict(error_type=error,usage_unknown=True)])
        with pytest.raises(ModelUnavailable):call()
        assert ledger['requests']==1 and not state.waits


def test_mixed_retries_share_original_four_retry_ceiling(monkeypatch):
    import test_qualification_retry as fixtures
    from connection_retry import retry_client_class
    monkeypatch.setattr(fixtures,'retry_client_class',retry_client_class)
    failures=[dict(error_type='RemoteDisconnected'),dict(http_status=429),dict(error_type='ConnectionResetError'),dict(http_status=503)]
    _,state,ledger,call=fixtures.setup(failures)
    assert call()=='ok'
    assert ledger['requests']==5 and sum(state.waits)==225
    _,state,ledger,call=fixtures.setup([dict(error_type='RemoteDisconnected')],seconds=20)
    with pytest.raises(ModelUnavailable):call()
    assert not state.waits and ledger['requests']==1


def test_actual_shared_pacer_and_existing_campaign_ledger_remain_cumulative(tmp_path):
    from types import SimpleNamespace
    from serving_validation import accounted_client_class
    from tier1_request_pacing import RequestPacer,paced_transport_class
    from connection_retry import retry_client_class
    state=SimpleNamespace(now=1000.,starts=[])
    ledger=dict(requests=34,tokens=93248,reasoning=20408,unknown_usage_reserved=102400)
    def sleep(s):state.now+=s
    class Fake:
        def __init__(self,*a,**kw):
            self.model=SimpleNamespace(max_context=20480,model_id='fake')
            self.sequence=11;self.total_tokens=36281;self.reasoning_tokens=4932
            self.scope_unknown_reserved=20480;self.pending_unknown_usage_reserved=0
            self.deadline=10000;self.scope='resumed';self.save=lambda *a:None;self.event=lambda *a,**kw:None
        def complete(self,messages,**kw):
            self.sequence+=1;state.starts.append(state.now)
            if len(state.starts)<3:
                self.last_failure=dict(error_type='RemoteDisconnected',usage_unknown=True)
                raise ModelUnavailable('synthetic disconnection')
            self.total_tokens+=100;self.reasoning_tokens+=20
            return 'ok'
    paced=paced_transport_class(Fake,RequestPacer(tmp_path/'pacing.json',clock=lambda:state.now,sleep=sleep))
    accounted=accounted_client_class(paced,ledger,dict(max_requests=14430,max_api_tokens=67000000),lambda:None)
    client=retry_client_class(accounted,clock=lambda:state.now,sleep=sleep)()
    assert client.complete([],seed=1,timeout=3600,remaining_tokens=1043239)=='ok'
    assert state.starts==[1003.,1021.,1054.]
    assert ledger==dict(requests=37,tokens=93348,reasoning=20428,unknown_usage_reserved=143360)
    assert client.scope_unknown_reserved==61440
    assert not __import__('json').loads((tmp_path/'pacing.json').read_text())['in_flight']
