import time
from types import SimpleNamespace
import pytest
from portable.tier1_windows.retry_client import failover_class,is_inference_connection_500
ERROR=dict(http_status=500,validation=dict(type='urn:inference-connection:problem-details:internal-server-error',detail='Inference connection error while making inference request'))

@pytest.mark.parametrize('backup,delays',[('backup',[30,60,120]),(None,[60,60,120])])
@pytest.mark.parametrize('failure,count',[(ERROR,4),(dict(http_status=500),1),(dict(http_status=404),4)])
def test_scoped500_retry_accounting(backup,delays,failure,count):
    from decept_re.llm.local import ModelUnavailable
    calls=[];sleeps=[]
    class Parent:
        def complete(self,messages,**kw):
            calls.append((self.key,kw['remaining_tokens']));self.scope_unknown_reserved+=20480
            self.last_failure=failure;raise ModelUnavailable('fixture')
    obj=failover_class(Parent,backup,sleep=sleeps.append)();obj.key='primary';obj.scope_unknown_reserved=0
    obj.deadline=time.monotonic()+2000;obj.model=SimpleNamespace(max_context=20480);obj.event=lambda *a,**k:None
    with pytest.raises(ModelUnavailable):obj.complete([],seed=17,timeout=1800,remaining_tokens=500000)
    assert len(calls)==count and sleeps==(delays if count==4 else [])
    assert obj.scope_unknown_reserved==count*20480 and obj.key=='primary'
    assert [x[1] for x in calls]==[500000-20480*i for i in range(count)]

def test_saved_checkpoint_and_accounting():
    import tier1_emh_500_recovery as r
    cp=r.load(r.SOURCE/'CHECKPOINT.json');result=r.load(r.SOURCE/'RESULT_V2.json')
    assert cp['step_index']==8 and (cp['tokens_in'],cp['tokens_out'])==(44459,2977)
    assert not cp['submissions'] and r.workspace(cp)==b''
    assert result['execution']['outcome'] is None
    assert is_inference_connection_500(r.load(r.SOURCE/f'api/009-{r.EPISODE}-error.json'))
    account=r.load(r.SOURCE/'API_ACCOUNTING.json')
    assert account['after']['requests']-account['before']['requests']==9
    assert account['episode_unknown_reserved']==20480


def test_reviewed_attempt_consumed_from_four():
    from decept_re.llm.local import ModelUnavailable
    calls=[]
    class Parent:
        def complete(self,*a,**kw):
            calls.append(self.key);self.last_failure=ERROR;raise ModelUnavailable('fixture')
    o=failover_class(Parent,'backup',sleep=lambda n:None)();o.key='primary';o.scope_unknown_reserved=0
    o.deadline=time.monotonic()+2000;o.model=SimpleNamespace(max_context=20480);o.event=lambda *a,**k:None
    o.reviewed_prior_turn_attempts=1
    with pytest.raises(ModelUnavailable):o.complete([],seed=17,timeout=1800,remaining_tokens=500000)
    assert calls==['backup','primary','backup'] and o.reviewed_prior_turn_attempts==0
