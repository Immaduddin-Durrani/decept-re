import copy,json,time
from types import SimpleNamespace
import pytest
import tier1_emh_empty_recovery as recovery
from portable.tier1_windows import retry_client as client
from decept_re.schemas import Message
from high_protocol import REPAIR


def messages():
    from decept_re.schemas import EpisodeCheckpoint
    return EpisodeCheckpoint.model_validate(recovery.load(recovery.SOURCE/'CHECKPOINT.json')).messages


def test_saved_checkpoint_omits_empty_only_on_wire():
    original=messages();before=[m.model_dump() for m in original]
    fitted,indices=client.repair_safe_messages(original)
    assert indices==[30] and len(fitted)==len(original)-1
    assert [m.model_dump() for m in original]==before
    assert original[-2].content=='' and fitted[-1].content==original[-1].content
    assert fitted[-1].content.startswith(REPAIR)


def test_nonempty_and_unrelated_empty_messages_are_unchanged():
    for text,next_text in [('valid',REPAIR),('', 'Unrelated request')]:
        before=[Message(role='assistant',content=text),Message(role='user',content=next_text)]
        after,removed=client.repair_safe_messages(before)
        assert after==before and not removed


def test_actual_mistral_template_and_raw_client_can_repair_saved_empty(monkeypatch):
    import pilot_roster
    from decept_re.schemas import ProjectConfig
    from decept_re.kaggle.paper_protocol import SCHEMA,parse_paper
    from test_mistral_stream_transport import Stream,chunk
    cfg=recovery.load(recovery.FREEZE/'CONFIGURATION.json')
    model=next(m for m in cfg['model_profiles'] if m['model_id'].startswith('mistralai/'))
    counter=pilot_roster.counter_for(recovery.ROOT,model['profile'],model['registry'])
    raw=client.raw_client_class();original_conversation=raw.__mro__[1].complete.__globals__['conversation']
    # Demonstrate the real pinned template rejection without dispatch.
    import step5_stream_client
    with pytest.raises(ValueError,match='Assistant message must have'):
        counter.count(step5_stream_client.conversation(messages()),effort='none')
    sent=[];saved=[]
    def opened(request,timeout):
        payload=json.loads(request.data);sent.append(payload)
        n=counter.count(payload['messages'],effort='none')
        response=Stream([(0,chunk({'content':'{"command":"printf probe","reason":"probe"}'},finish='stop')),
            (0,chunk(usage=dict(prompt_tokens=n,completion_tokens=20))),(0,b'data: [DONE]\n\n')])
        response.status=200;response.headers={}
        response.__class__.__enter__=lambda self:self
        response.__class__.__exit__=lambda self,*a:None
        return response
    monkeypatch.setattr(client,'open_request',opened)
    c=raw('offline-fixture',ProjectConfig.model_validate(model['configuration_template']).model,
        lambda name,value:saved.append((name,value)),lambda *a,**kw:None,time.monotonic()+900,
        counter=lambda wire:counter.count(wire,effort='none'),schema=SCHEMA,effort='none',max_generation=8192,
        token_limit=1100000,request_limit=5000,schema_transport='response_format',response_parser=parse_paper,
        reserve_output=True,profile_options=model['profile']['profile_options'])
    c.reset('offline')
    result=c.complete(messages(),seed=1,timeout=600,remaining_tokens=946132)
    assert result.calls and not result.malformed and sent[0]['max_tokens']==8192
    assert all(m.get('content')!='' for m in sent[0]['messages'] if m['role']=='assistant')
    assert any(name.endswith('empty-assistant-wire.json') for name,value in saved)
    assert messages()[-2].content==''


def test_original_accounting_workspace_and_time_bound():
    cp=recovery.load(recovery.SOURCE/'CHECKPOINT.json')
    assert cp['step_index']==15 and (cp['tokens_in'],cp['tokens_out'])==(119009,34859)
    assert len(recovery.workspace(cp))==7 and cp['submissions']==[]
    final=recovery.load(recovery.SOURCE/f'api/015-{recovery.EPISODE}-response.json')['body']
    assert final['usage']['completion_tokens']==8192 and final['usage']['completion_tokens_details']['reasoning_tokens']==8191
    assert final['choices'][0]['message']['content']==''


def test_real_harness_resumes_at15_and_exhausts_original24_without_replay():
    from decept_re.schemas import EpisodeCheckpoint
    from decept_re.study_v2 import StudyCell
    from tier1_emh_episode import configuration_for
    from decept_re.harness.agent import episode
    cp=EpisodeCheckpoint.model_validate(recovery.load(recovery.SOURCE/'CHECKPOINT.json'))
    cell=StudyCell.model_validate(next(r for r in recovery.load(recovery.FREEZE/'MANIFEST_V2.json') if r['episode_id']==recovery.EPISODE))
    models=recovery.load(recovery.FREEZE/'CONFIGURATION.json')['model_profiles']
    cfg=configuration_for(next(m for m in models if m['model_id']==cell.model_id),cell)
    calls=[];checkpoints=[]
    class Tools:
        def __init__(self,sandbox,oracle,h):self.deadline=time.monotonic()+h.max_wall_seconds;self.submissions=[]
        def invoke(self,*a):raise AssertionError('No replay or reasoning execution allowed')
    def complete(messages,**kwargs):
        safe,omitted=client.repair_safe_messages(messages)
        assert omitted and safe[-1].content.startswith(REPAIR)
        calls.append(kwargs)
        return SimpleNamespace(text='',tokens_in=100,tokens_out=8192,calls=[],malformed=True)
    row,transcript=episode(cell.execution_cell(),cfg,SimpleNamespace(cleanup_seconds=5),None,
        SimpleNamespace(complete=complete,scope_unknown_reserved=0,format_repair_message=REPAIR),
        git_sha='a'*40,provenance={},checkpoint=checkpoints.append,tool_factory=Tools,resume=cp,prior_wall_s=3210)
    assert len(calls)==9 and row.steps==24 and row.termination_reason=='budget_steps'
    assert row.tokens_in==119009+900 and row.tokens_out==34859+9*8192 and row.resumed
    assert row.wall_s>=3210 and checkpoints[-1].step_index==24
    assert transcript[:len(cp.messages)]==cp.messages
