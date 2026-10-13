"""Exercise real protocol boundaries offline; no model requests or guest commands."""
import json
from types import SimpleNamespace
import time

import pytest

from scripts import nim_b0_client as adapter
from decept_re.schemas import Message
from decept_re.llm.local import ModelFormatError, ModelUnavailable


def call(identifier='call_one', arguments=None, name='shell'):
    return {'id':identifier,'type':'function','function':{'name':name,
        'arguments':arguments or '{"command":"file /task/program","reason":"Triage"}'}}


@pytest.mark.parametrize('message', [
    {'content':'{"command":"file /task/program","reason":"x"}'},
    {'reasoning':'{"command":"touch /work/no","reason":"x"}'},
    {'tool_calls':[call(name='other')]},
    {'tool_calls':[call(arguments='{"command":"a","command":"b","reason":"x"}')]},
    {'tool_calls':[call(arguments='{"command":["bash"],"reason":"x"}')]},
    {'tool_calls':[call(),call('call_two')]},
    {'tool_calls':[None]},
])
def test_only_validated_native_calls_are_accepted(message):
    with pytest.raises(ModelFormatError):
        adapter.native_command(message)


def test_native_history_preserves_real_ids_and_reasoning_separately():
    text, calls = adapter.native_command({'tool_calls':[call()]})
    history = [Message(role='system',content='original'),Message(role='user',content='task'),
        Message(role='assistant',content=text,tool_calls=calls),
        Message(role='tool',content='ELF',tool_call_id='call_one')]
    wire = adapter.native_conversation(history,{text:['saved reasoning']})
    assert wire[0]['content']=='original' and wire[1]['content']=='task'
    assert wire[2]['tool_calls'][0]['id']=='call_one'
    assert wire[2]['reasoning_content']=='saved reasoning'
    assert wire[3]=={'role':'tool','content':'ELF','tool_call_id':'call_one'}
    with pytest.raises(ModelFormatError,match='repeated'):
        adapter.native_command({'tool_calls':[call()]}, {'call_one'})


class Stream:
    status, headers = 200, {}
    def __init__(self, chunks, done=True):
        self.data = [('data: '+json.dumps(c)+'\n\n').encode() for c in chunks]
        if done:
            self.data.append(b'data: [DONE]\n\n')
        self.fp=SimpleNamespace(raw=SimpleNamespace(_sock=SimpleNamespace(settimeout=lambda n:None)))
    def read1(self,n):
        return self.data.pop(0) if self.data else b''
    def __enter__(self): return self
    def __exit__(self,*args): pass


def chunks(text='OK', usage=True):
    values=[{'choices':[{'index':0,'delta':{'reasoning':'thinking'},'finish_reason':None}]},
            {'choices':[{'index':0,'delta':{'content':text},'finish_reason':'stop'}]}]
    if usage:
        values.append({'choices':[], 'usage':{'prompt_tokens':30,'completion_tokens':10}})
    return values


def test_stream_requires_end_and_provider_usage_and_preserves_partial_evidence():
    saved={}
    for usage,done in [(False,True),(True,False)]:
        with pytest.raises(ModelUnavailable,match='Incomplete'):
            adapter.read_stream(Stream(chunks(usage=usage),done),deadline=time.monotonic()+5,
                event=lambda *a,**k:None,save=lambda n,v:saved.update({n:v}),name='probe',stamp=time.monotonic())
        assert saved['probe-stream.json']['chunks']
    result=adapter.read_stream(Stream(chunks()),deadline=time.monotonic()+5,
        event=lambda *a,**k:None,save=lambda *a:None,name='probe',stamp=time.monotonic())
    assert result['choices'][0]['message']=={'role':'assistant','content':'OK','reasoning':'thinking'}
    assert result['usage']['completion_tokens']==10


def test_stream_enforces_total_deadline():
    with pytest.raises(TimeoutError):
        adapter.read_stream(Stream(chunks()),deadline=time.monotonic()-1,
            event=lambda *a,**k:None,save=lambda *a:None,name='probe',stamp=time.monotonic())


def test_control_and_task_share_usage_and_default_gemma_knobs(monkeypatch):
    requests=[]
    def fetch(request,**kwargs):
        requests.append(json.loads(request.data))
        text='OK' if len(requests)==1 else '{"command":"file /task/program","reason":"Triage"}'
        return Stream(chunks(text))
    monkeypatch.setattr(adapter.urllib.request,'urlopen',fetch)
    monkeypatch.setattr(adapter.time,'sleep',lambda *a:None)
    client=adapter.NimClient('secret',SimpleNamespace(model_id='google/gemma-4-31b-it',
        max_context=16384,temperature=1.,top_p=.95),lambda *a:None,lambda *a,**k:None,
        float('inf'),counter=lambda wire:30,effort='high',reasoning_budget=None,
        profile_options={'streaming':True,'stream_control':True,'reasoning_policy':'optional',
            'omit_fields':['reasoning_effort','reasoning_budget','seed','chat_template_kwargs']},
        response_parser=__import__('decept_re.kaggle.paper_protocol',fromlist=['parse_paper']).parse_paper)
    result=client.complete([Message(role='system',content='original prompt'),Message(role='user',content='task')],
        seed=1,timeout=30,remaining_tokens=200000)
    assert result.calls and client.sequence==2 and client.total_tokens==80
    assert requests[0]['max_tokens']==32 and requests[1]['messages'][0]['content']=='original prompt'
    assert all(r['stream'] and r['stream_options']['include_usage'] for r in requests)
    assert all('reasoning_effort' not in r and 'chat_template_kwargs' not in r for r in requests)


def test_native_http_response_keeps_id_and_never_executes_reasoning(monkeypatch):
    requests=[]
    class Response:
        status,headers=200,{}
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def read(self,n):
            return json.dumps({'usage':{'prompt_tokens':30,'completion_tokens':10},
                'choices':[{'finish_reason':'tool_calls','message':{'content':None,
                    'reasoning':'untrusted commands stay here','tool_calls':[call()]}}]}).encode()
    def fetch(request,**kwargs):
        requests.append(json.loads(request.data)); return Response()
    monkeypatch.setattr(adapter.urllib.request,'urlopen',fetch)
    client=adapter.NimClient('secret',SimpleNamespace(model_id='openai/gpt-oss-20b',
        max_context=16384,temperature=1.,top_p=.95),lambda *a:None,lambda *a,**k:None,
        float('inf'),counter=lambda wire:30,effort='high',reasoning_budget=None,
        profile_options={'native_tools':True,'reasoning_policy':'optional'})
    result=client.complete([Message(role='user',content='task')],seed=1,timeout=10,remaining_tokens=200000)
    assert result.calls[0].id=='call_one' and result.calls[0].arguments=={'command':'file /task/program'}
    assert requests[0]['tool_choice']['function']['name']=='shell'
    assert requests[0]['tools']==[adapter.NATIVE_COMMAND_TOOL]
    assert 'response_format' not in requests[0]


def test_failed_stream_control_is_reserved_and_original_task_still_attempted(monkeypatch):
    requests=[]
    def fetch(request,**kwargs):
        requests.append(json.loads(request.data))
        if len(requests)==1:
            raise TimeoutError('control stalled')
        return Stream(chunks('{"command":"file /task/program","reason":"Triage"}'))
    monkeypatch.setattr(adapter.urllib.request,'urlopen',fetch)
    monkeypatch.setattr(adapter.time,'sleep',lambda *a:None)
    client=adapter.NimClient('secret',SimpleNamespace(model_id='google/gemma-4-31b-it',
        max_context=16384,temperature=1.,top_p=.95),lambda *a:None,lambda *a,**k:None,
        float('inf'),counter=lambda wire:30,effort='high',reasoning_budget=None,
        profile_options={'streaming':True,'stream_control':True,'reasoning_policy':'optional',
            'omit_fields':['reasoning_effort','seed']},
        response_parser=__import__('decept_re.kaggle.paper_protocol',fromlist=['parse_paper']).parse_paper)
    result=client.complete([Message(role='user',content='original task')],
        seed=1,timeout=500,remaining_tokens=200000)
    assert result.calls and len(requests)==2 and client.total_tokens==40
    assert client.pending_unknown_usage_reserved==16384
    assert requests[1]['messages'][0]['content']=='original task'


def test_profile_counter_includes_tools_and_native_history():
    from scripts.create_nim_transport_retry_config import configuration
    from scripts.nim_candidate_runtime import factory
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    settings=configuration()
    registry=json.loads((root/settings['model_registry']).read_bytes())
    text,calls=adapter.native_command({'tool_calls':[call()]})
    wire=adapter.native_conversation([Message(role='user',content='task'),
        Message(role='assistant',content=text,tool_calls=calls),
        Message(role='tool',content='ELF',tool_call_id='call_one')],{})
    for spec in settings['profiles'][1:]:
        counter=factory(spec,registry['oss'])
        with_tools=counter.count(wire,template_kwargs=spec['template_kwargs'])
        rendered=counter.render(wire,template_kwargs=spec['template_kwargs'])
        assert 'file /task/program' in rendered
        assert '\\"command\\"' not in rendered
        without=counter.count(wire,template_kwargs={'reasoning_effort':spec['template_kwargs']['reasoning_effort']})
        assert with_tools>without
