import copy
from pathlib import Path
import time
from types import SimpleNamespace
import pytest
import tier1_emh_empty_client as client
import tier1_emh_two_turn_recovery as recovery


@pytest.mark.parametrize('failure,count',[(dict(http_status=502),3),(dict(empty_response=True),3),(dict(http_status=404),1),(dict(http_status=401),1),(dict(request_timeout=True),2)])
def test_retry_bound_and_accounting(failure,count):
    from decept_re.llm.local import ModelUnavailable
    calls=[];sleeps=[]
    class Parent:
        def complete(self,messages,**kw):
            calls.append((self.key,kw['remaining_tokens'],kw['seed']))
            self.scope_unknown_reserved+=20480
            self.last_failure=failure
            raise ModelUnavailable('fixture')
    cls=client.failover_class(Parent,'backup',sleep=sleeps.append)
    obj=cls();obj.key='primary';obj.scope_unknown_reserved=0
    obj.deadline=time.monotonic()+1000;obj.model=SimpleNamespace(max_context=20480);obj.event=lambda *a,**k:None
    with pytest.raises(ModelUnavailable):obj.complete([],seed=17,timeout=900,remaining_tokens=500000)
    assert len(calls)==count and obj.scope_unknown_reserved==count*20480
    assert [r[1] for r in calls]==[500000-i*20480 for i in range(count)]
    assert all(r[2]==17 for r in calls) and obj.key=='primary'
    if failure.get('http_status')==502:assert sleeps==[15,30] and all(r[0]=='primary' for r in calls)


def test_real_harness_continues_two_turn_prefix_with_one_remaining():
    from decept_re.study_v2 import StudyCell
    from decept_re.harness.agent import episode
    from tier1_emh_episode import configuration_for
    result=recovery.load(recovery.SOURCE/'RESULT_V2.json');raw=recovery.load(recovery.SOURCE/'CHECKPOINT.json')
    plan=dict(source_folder=str(recovery.SOURCE),prior_wall_s=result['execution']['wall_s'])
    cell=StudyCell.model_validate(result['assignment']);cp=recovery.checkpoint_for(cell,plan)
    cfg=recovery.load(recovery.FREEZE/'CONFIGURATION.json')
    model=next(m for m in cfg['model_profiles'] if m['model_id']==cell.model_id)
    config=configuration_for(model,cell);calls=[]
    assert config.model_dump(mode='json')==recovery.load(recovery.SOURCE/'EPISODE_CONFIGURATION.json')
    class Tools:
        def __init__(self,sandbox,oracle,h):self.deadline=time.monotonic()+h.max_wall_seconds;self.submissions=[]
    def complete(*a,**kw):
        calls.append(kw);return SimpleNamespace(tokens_in=1,tokens_out=1,text='{}',calls=[],malformed=False)
    row,messages=episode(cell.execution_cell(),config,SimpleNamespace(cleanup_seconds=5),None,
        SimpleNamespace(complete=complete,scope_unknown_reserved=61440),git_sha=result['execution']['git_sha'],provenance={},
        checkpoint=lambda _:None,resume=cp,prior_wall_s=plan['prior_wall_s'],tool_factory=Tools)
    assert row.steps==24 and len(calls)==2 and row.resumed
    assert calls[0]['remaining_tokens']==845197
    assert calls[0]['timeout']<10800-plan['prior_wall_s']
    assert row.tokens_in==175074+2 and row.tokens_out==18289+2
    assert [m.model_dump(mode='json') for m in messages[:len(cp.messages)]]==[m.model_dump(mode='json') for m in cp.messages]
    assert recovery.workspace(raw).endswith(b'/* GHIDRA_DECOMPILE_COMPLETE functions=10 */\n')
    bad=copy.deepcopy(raw);bad['messages'][-1]['content']='{}'
    with pytest.raises((ValueError,KeyError)):recovery.workspace(bad)


def test_only_zero_byte_incomplete_streams_are_retried():
    report=dict(bytes=0,done=False,chunks=[],usage=None)
    assert client.is_empty_stream(report)
    for change in (dict(bytes=1),dict(done=True),dict(chunks=[{}]),dict(usage={})):
        assert not client.is_empty_stream(dict(report,**change))


def test_workspace_restores_saved_content_and_literal_without_replaying_tools(tmp_path,monkeypatch):
    import ast,shlex,hashlib
    cp=recovery.load(recovery.SOURCE/'CHECKPOINT.json')
    content=recovery.workspace(cp)
    (tmp_path/'ghidra-decompiled.c').write_bytes(content)
    monkeypatch.setattr(recovery,'DEST',tmp_path)
    commands=[]
    class Sandbox:
        def shell(self,command,timeout):
            code=shlex.split(command)[2];ast.parse(code);commands.append(code)
            return SimpleNamespace(returncode=0,timed_out=False,
                output=hashlib.sha256(content).hexdigest() if len(commands)==1 else b'hello\n'.hex())
    recovery.restore_workspace(Sandbox(),dict(workspace_sha256=hashlib.sha256(content).hexdigest()))
    assert len(commands)==2 and 'ghidra-decompile /task/program' not in ''.join(commands)


@pytest.mark.parametrize('size,classified',[(0,True),(1,False)])
def test_actual_raw_wrapper_classifies_only_saved_empty_stream(monkeypatch,size,classified):
    from decept_re.llm.local import ModelUnavailable
    cls=client.raw_client_class()
    def failed(self,*args,**kwargs):
        self.save('002-stream.json',dict(bytes=size,done=False,chunks=[],usage=None))
        self.last_failure=dict(error_type='ValueError',request_timeout=False)
        raise ModelUnavailable('fixture')
    monkeypatch.setattr(cls.__mro__[1],'complete',failed)
    obj=cls.__new__(cls);saved=[];obj.save=lambda n,v:saved.append((n,v));previous=obj.save
    obj.event=lambda *a,**kw:None
    with pytest.raises(ModelUnavailable):obj.complete([],seed=1,timeout=900,remaining_tokens=500000)
    assert bool(obj.last_failure.get('empty_response')) is classified
    assert obj.save is previous and len(saved)==1
