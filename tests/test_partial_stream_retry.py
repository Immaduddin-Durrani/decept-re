import json
import sys
from pathlib import Path
import time
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools/route_screen'))
from portable.tier1_windows import retry_client as client


class Response:
    def __init__(self,blobs):
        self.blobs=iter(blobs)
        self.fp=SimpleNamespace(raw=SimpleNamespace(_sock=SimpleNamespace(settimeout=lambda _:None)))
    def read1(self,n):return next(self.blobs,b'')


def run(blobs):
    saved=[]
    result=client.audited_read_stream(Response(blobs),stamp=time.monotonic(),
        event=lambda *a,**k:None,save=lambda n,v:saved.append((n,v)))
    return result,saved


def test_real_reader_marks_partial_eof_without_executing_fragment():
    saved=[]
    chunk=b'data: '+json.dumps(dict(choices=[dict(index=0,delta=dict(content='{"command":'))])).encode()+b'\n\n'
    with pytest.raises(ValueError,match='Incomplete SSE response'):
        client.audited_read_stream(Response([chunk,b'']),stamp=time.monotonic(),event=lambda *a,**k:None,
            save=lambda n,v:saved.append((n,v)))
    report=saved[-1][1]
    assert report['transport_failure']=='premature_eof' and report['bytes']>0
    assert report['partial_content_executable'] is False and report['done'] is False
    assert len(report['chunks'])==1 and report['usage'] is None


def test_malformed_json_frame_is_not_classified_as_retryable_eof():
    saved=[]
    with pytest.raises(ValueError):
        client.audited_read_stream(Response([b'data: broken\n\n']),stamp=time.monotonic(),
            event=lambda *a,**k:None,save=lambda n,v:saved.append((n,v)))
    assert 'transport_failure' not in saved[-1][1]


def test_successful_stream_is_returned_unchanged():
    chunk=dict(model='fixture',choices=[dict(index=0,delta=dict(content='OK'),finish_reason='stop')],
               usage=dict(prompt_tokens=5,completion_tokens=1))
    result,saved=run([b'data: '+json.dumps(chunk).encode()+b'\n\ndata: [DONE]\n\n'])
    assert result['choices'][0]['message']['content']=='OK'
    assert saved[-1][1]['done'] and 'transport_failure' not in saved[-1][1]


def test_partial_retry_keeps_request_seed_and_unknown_usage():
    from decept_re.llm.local import ModelUnavailable
    calls=[];sleep=[];messages=[dict(role='user',content='same request')]
    class Parent:
        def complete(self,received,**kw):
            calls.append((received,kw));self.scope_unknown_reserved+=20480
            self.last_failure=dict(incomplete_stream=True)
            raise ModelUnavailable('fixture')
    obj=client.failover_class(Parent,None,sleep=sleep.append)()
    obj.key='fixture';obj.scope_unknown_reserved=0;obj.deadline=time.monotonic()+1000
    obj.model=SimpleNamespace(max_context=20480);obj.event=lambda *a,**kw:None
    with pytest.raises(ModelUnavailable):obj.complete(messages,seed=17,timeout=900,remaining_tokens=500000)
    assert len(calls)==4 and sleep==[60,60,60] and obj.scope_unknown_reserved==81920
    assert all(m is messages and kw['seed']==17 for m,kw in calls)
    assert [kw['remaining_tokens'] for _,kw in calls]==[500000,479520,459040,438560]


def test_four_timeouts_alternate_credentials_and_keep_allowances():
    from decept_re.llm.local import ModelUnavailable
    calls=[];delays=[]
    class Parent:
        def complete(self,messages,**kwargs):
            calls.append((self.key,kwargs['remaining_tokens']))
            self.scope_unknown_reserved+=20480
            self.last_failure=dict(request_timeout=True)
            raise ModelUnavailable('fixture')
    obj=client.failover_class(Parent,'backup',sleep=delays.append)()
    obj.key='primary';obj.scope_unknown_reserved=0;obj.deadline=time.monotonic()+1000
    obj.model=SimpleNamespace(max_context=20480);obj.event=lambda *a,**kw:None
    with pytest.raises(ModelUnavailable):obj.complete([],seed=1,timeout=900,remaining_tokens=500000)
    assert [key for key,_ in calls]==['primary','backup','primary','backup']
    assert delays==[15,30,60] and obj.key=='primary' and obj.scope_unknown_reserved==81920


def test_one_key_wait_never_exceeds_remaining_deadline():
    from decept_re.llm.local import ModelUnavailable
    calls=[];waits=[]
    class Parent:
        def complete(self,*a,**kw):
            calls.append(1);self.scope_unknown_reserved+=20480
            self.last_failure=dict(request_timeout=True)
            raise ModelUnavailable('fixture')
    obj=client.failover_class(Parent,None,sleep=waits.append)()
    obj.key='primary';obj.scope_unknown_reserved=0;obj.deadline=time.monotonic()+50
    obj.model=SimpleNamespace(max_context=20480);obj.event=lambda *a,**kw:None
    with pytest.raises(ModelUnavailable):obj.complete([],seed=1,timeout=900,remaining_tokens=500000)
    assert len(calls)==1 and waits==[] and obj.scope_unknown_reserved==20480
