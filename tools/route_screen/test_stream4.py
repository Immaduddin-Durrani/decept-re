import json
from types import SimpleNamespace
import pytest
import tier1_emh_stream4_recovery as recovery
from portable.tier1_windows import retry_client as client
from test_mistral_stream_transport import Stream,chunk,USAGE


def private_reader(monkeypatch,model):
    cls=client.raw_client_class();parent=cls.__mro__[1];g=parent.complete.__globals__;found=[]
    monkeypatch.setattr(client,'audited_read_stream',lambda response,**kw:found.append(kw['reader']))
    def complete(self,*a,**kw):g['read_stream'](None,deadline=900,event=lambda *a,**kw:None,save=lambda *a:None,name='test',stamp=0)
    monkeypatch.setattr(parent,'complete',complete)
    obj=cls.__new__(cls);obj.model=SimpleNamespace(model_id=model);obj.save=lambda *a:None;obj.complete([])
    return found[0]


@pytest.mark.parametrize('model',client.MODELS)
def test_actual_private_reader_accepts_over_one_mib_and_rejects_over_four(monkeypatch,model):
    reader=private_reader(monkeypatch,model)
    assert reader.__globals__['POLICY']['max_response_bytes']==4194304
    assert client.POLICY['max_response_bytes']==1048576
    def run(n):
        frames=[(0,chunk({'reasoning_content':'x'*1024})) for _ in range(n)]
        frames += [(0,chunk({'content':'{}'},finish='stop')),(0,chunk(usage=USAGE)),(0,b'data: [DONE]\n\n')]
        stream=Stream(frames);saved=[]
        result=reader(stream,stamp=0,clock=lambda:stream.now,event=lambda *a,**kw:None,save=lambda n,v:saved.append(v))
        return result,saved
    result,saved=run(1200)
    assert 1048576<saved[-1]['bytes']<4194304 and saved[-1]['done']
    assert result['usage']['completion_tokens']==20
    with pytest.raises(ValueError,match='Streaming response too large'):run(4000)


def test_checkpoint_workspace_and_accounting():
    cp=recovery.load(recovery.SOURCE/'CHECKPOINT.json')
    assert cp['step_index']==6 and (cp['tokens_in'],cp['tokens_out'])==(29111,13251)
    script=recovery.workspace(cp)
    assert script.startswith(b'from z3 import *\n') and script.endswith(b"open('/work/candidate.txt','w').write(cand)\n")
    compile(script,'solve.py','exec')
    account=recovery.load(recovery.SOURCE/'API_ACCOUNTING.json')
    assert account['after']['requests']-account['before']['requests']==7
    assert account['episode_unknown_reserved']==20480
    request=recovery.load(recovery.SOURCE/f'api/007-{recovery.EPISODE}-request.json')
    assert request['payload']['max_tokens']==8192
