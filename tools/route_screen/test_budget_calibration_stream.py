"""Offline saved-evidence and transport/accounting checks. No live API/VM."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from contextlib import contextmanager
import pytest
sys.path.insert(0,str(Path(__file__).parent))
import candidate_integration as base
from tier1_freeze import CODE_ROOT
base.dependencies(CODE_ROOT)
import budget_calibration_stream_continuation as review


def test_five_turn_checkpoint_and_all_failed_usage_preserved():
    from budget_calibration_stream_recovery import historical_checkpoint,restore_client
    cp,r=historical_checkpoint(review.PREVIOUS)
    assert cp['step_index']==5 and len(cp['messages'])==12 and not cp['submissions']
    assert r['prior_wall_s']==pytest.approx(3941.564)
    assert r['sequence']==13 and r['reported_tokens']==26905 and r['unknown_usage_reserved']==163840
    assert r['diagnostic_answer_imported'] is False and r['commands_replayed']==0
    client=SimpleNamespace(reasoning_history={});restore_client(client,r,review.PREVIOUS)
    assert (client.sequence,client.total_tokens,client.scope_unknown_reserved)==(13,26905,163840)


def test_settings_only_step5_transport_and_identity_change():
    plan=review.effective_plan();old=base.sealed_plan(review.parent.EFFECTIVE_PLAN)
    for k in ['environment','episode','phases','programs']:assert plan[k]==old[k]
    for new,prior in zip(plan['model_profiles'],old['model_profiles']):
        new=copy.deepcopy(new);prior=copy.deepcopy(prior)
        if prior['profile']['model']=='step5':
            assert new.pop('adapter_sha256')!=prior.pop('adapter_sha256')
            assert new['profile']['profile_options'].pop('streaming') is True
        assert new==prior
    assert review.campaign_limits()['Clean']['seconds']==pytest.approx(436951.422)
    for k in ['max_requests','max_api_tokens','episodes']:
        assert review.campaign_limits()['Clean'][k]==review.parent.campaign_limits()['Clean'][k]
    assert review.NEW_CAMPAIGN_TIME_CREDIT==pytest.approx(3669.359)
    assert review.NEW_EPISODE_TIME_CREDIT==pytest.approx(2659.501)
    assert review.episode_time_limit(True)==pytest.approx(14741.564)
    summary,ledger=review.predecessor()
    assert review.campaign_limits()['Clean']['seconds']-summary['elapsed_s']-60==pytest.approx(395369.533)
    assert (ledger['requests'],ledger['tokens'],ledger['unknown_usage_reserved'])==(450,3217485,348160)
    built=Path(base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    cells=review.effective_cells(plan,base.load(built/'BUILD_RECORDS.json'),'Clean')
    done={review.key(r['assignment']) for r in review.completed() if not review.is_recovery(r['assignment'])}
    pending=[c for c in cells if review.key(c.model_dump()) not in done]
    assert len(pending)==29 and review.is_recovery(pending[0].model_dump())


def test_all_selected_rows_and_three_timeout_attempts_preserved(tmp_path):
    rows=review.retain_completed(review.PREVIOUS,tmp_path)
    assert len(rows)==31
    for row in rows:
        rel=Path('episodes')/row['assignment']['episode_id']/'RESULT_V2.json'
        assert base.SHA(review.PREVIOUS/rel)==base.SHA(tmp_path/rel)
    assert len(list((tmp_path/'original-na/episodes').glob('*/RESULT_V2.json')))==3
    for path in (review.PREVIOUS/'original-na').rglob('*'):
        if path.is_file():assert base.SHA(path)==base.SHA(tmp_path/'original-na'/path.relative_to(review.PREVIOUS/'original-na'))


class Response:
    status=200
    headers={'NVCF-REQID':'offline-id'}
    def __init__(self,raw,timeout_after=False):
        self.raw=raw;self.offset=0;self.timeout_after=timeout_after
        self.timeouts=[]
        self.fp=SimpleNamespace(raw=SimpleNamespace(_sock=SimpleNamespace(settimeout=self.timeouts.append)))
    def __enter__(self):return self
    def __exit__(self,*a):pass
    def read1(self,n):
        if self.offset>=len(self.raw):
            if self.timeout_after:raise TimeoutError('offline timeout')
            return b''
        data=self.raw[self.offset:self.offset+17];self.offset+=len(data);return data


def setup_client(monkeypatch,raw,*,timeout_after=False,model_name='step5',recovering=True):
    from budget_calibration_stream_episode import make_client,exposure_observer
    import step5_stream_client,missing_final_client,timeout_resume_retry,connection_retry
    from decept_re.schemas import Message
    model=copy.deepcopy(next(m for m in review.effective_plan()['model_profiles'] if m['profile']['model']==model_name))
    model['reviewed_timeout_recovery']=recovering
    ledger=dict(requests=450,tokens=3217485,reasoning=365666,unknown_usage_reserved=348160)
    captures=[];saved={};events=[]
    def transport(request,**kwargs):
        captures.append((json.loads(request.data),kwargs['timeout']))
        return Response(raw,timeout_after)
    monkeypatch.setattr(step5_stream_client.urllib.request,'urlopen',transport)
    # These modules share urllib; the nonstream fixture only fails before reading.
    monkeypatch.setattr(timeout_resume_retry,'retry_after',lambda value:1000)
    monkeypatch.setattr(connection_retry,'retry_after',lambda value:1000)
    class Pacer:
        @contextmanager
        def attempt(self,timeout):yield timeout
    observer=exposure_observer({})
    c=make_client(model,'offline-not-a-key',SimpleNamespace(count=lambda *a,**kw:9797),
        lambda name,v:saved.update({name:v}),lambda event,**kw:events.append((event,kw)),
        time.monotonic()+1000,ledger,dict(max_requests=14430,max_api_tokens=67000000),lambda:None,
        observer=observer,pacer=Pacer())
    if model_name=='step5':
        from budget_calibration_stream_recovery import historical_checkpoint,restore_client
        _,r=historical_checkpoint(review.PREVIOUS);restore_client(c,r,review.PREVIOUS)
    # Exact original failed provider wire, including verified public prose restoration.
    from importlib.util import spec_from_file_location,module_from_spec
    spec=spec_from_file_location('exact_diag_fixture',review.ROOT/'scripts/diagnose_step5_exact_transport.py')
    diagnostic=module_from_spec(spec);spec.loader.exec_module(diagnostic)
    payload,_=diagnostic.make_payload()
    messages=[Message(**m) for m in payload['messages']]
    return c,ledger,captures,saved,events,messages,payload


def test_real_diagnostic_stream_replay_through_full_client(monkeypatch):
    raw=(review.DIAGNOSTIC/'streaming-response.sse').read_bytes()
    c,ledger,captures,saved,events,messages,payload=setup_client(monkeypatch,raw)
    answer=c.complete(messages,seed=97205,timeout=8000,remaining_tokens=909255)
    assert captures==[(dict(payload,stream=True),360)]
    assert c.sequence==14 and answer.tokens_in==9797 and answer.tokens_out==2103
    assert len(answer.calls)==1 and answer.calls[0].arguments['command'].startswith('python3')
    assert answer.text==base.load(review.DIAGNOSTIC/'streaming-settled.json')['final_text']
    assert ledger==dict(requests=451,tokens=3229385,reasoning=365666,unknown_usage_reserved=348160)
    audit=saved['api/014-probes-reasoning-audit.json']
    assert audit['reasoning_field_present'] and audit['reasoning_tokens']==0 and not audit['double_counted']
    assert saved['api/014-probes-response.json']['body']['model']=='stepfun-ai/step-5-preview'
    assert any(name=='STREAM_REASONING_STARTED' for name,_ in events)
    assert any(name=='STREAM_FINAL_STARTED' for name,_ in events)
    assert c.request_timeout==360


def stream_bytes(*,usage=True,done=True,tool=False):
    final=json.dumps({'command':'echo final-only','reason':'fixture'})
    chunks=[dict(model='stepfun-ai/step-5-preview',choices=[dict(index=0,delta={'reasoning_content':'{"command":"echo NEVER_EXECUTE_REASONING","reason":"inert"}'})]),
            dict(model='stepfun-ai/step-5-preview',choices=[dict(index=0,delta={'content':final},finish_reason='stop')])]
    if tool:chunks[0]['choices'][0]['delta']={'tool_calls':[{}]}
    if usage:chunks.append(dict(choices=[],usage=dict(prompt_tokens=9797,completion_tokens=100,total_tokens=9897,completion_tokens_details={'reasoning_tokens':30})))
    return b''.join(b'data: '+json.dumps(chunk).encode()+b'\r\n\r\n' for chunk in chunks)+(b'data: [DONE]\n' if done else b'')


def test_only_final_is_parsed_and_reasoning_is_subset(monkeypatch):
    c,ledger,cap,saved,events,msgs,payload=setup_client(monkeypatch,stream_bytes(),recovering=False)
    result=c.complete(msgs,seed=1,timeout=8000,remaining_tokens=909255)
    assert result.calls[0].arguments['command']=='echo final-only'
    assert ledger['tokens']==3217485+9897 and ledger['reasoning']==365666+30
    assert ledger['unknown_usage_reserved']==348160 and cap[0][1]==300
    assert 'NEVER_EXECUTE_REASONING' not in result.text


@pytest.mark.parametrize('kwargs',[{'usage':False},{'done':False},{'tool':True}])
def test_incomplete_missing_usage_or_native_call_stops_with_reservation(monkeypatch,kwargs):
    from decept_re.llm.local import ModelUnavailable
    c,ledger,cap,saved,events,msgs,payload=setup_client(monkeypatch,stream_bytes(**kwargs))
    with pytest.raises(ModelUnavailable):c.complete(msgs,seed=1,timeout=8000,remaining_tokens=909255)
    assert len(cap)==1 and ledger['requests']==451
    assert ledger['tokens']==3217485 and ledger['unknown_usage_reserved']==348160+20480
    assert c.scope_unknown_reserved==163840+20480
    assert 'api/014-probes-stream.json' in saved


def test_stream_timeout_retains_partial_evidence_and_unknown_spending(monkeypatch):
    from decept_re.llm.local import ModelUnavailable
    c,ledger,cap,saved,events,msgs,payload=setup_client(monkeypatch,stream_bytes(done=False),timeout_after=True)
    with pytest.raises(ModelUnavailable):c.complete(msgs,seed=1,timeout=8000,remaining_tokens=909255)
    assert len(cap)==1 and ledger['unknown_usage_reserved']==368640
    assert saved['api/014-probes-error.json']['request_timeout'] is True
    assert saved['api/014-probes-stream.json']['chunks']


def test_real_agent_resume_retains_five_turns_and_remaining_allowance():
    from budget_calibration_stream_episode import configuration_for,run_study_episode,exposure_observer
    from budget_calibration_stream_recovery import resume_checkpoint
    from decept_re.llm.local import ModelUnavailable
    plan=review.effective_plan();built=Path(base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    cell=review.effective_cells(plan,base.load(built/'BUILD_RECORDS.json'),'Clean')[0]
    model=next(m for m in plan['model_profiles'] if m['model_id']==cell.model_id)
    cfg=configuration_for(model,cell);cfg=cfg.model_copy(update={'harness':cfg.harness.model_copy(update={'max_wall_seconds':review.episode_time_limit(True)})})
    cp,r=resume_checkpoint(review.PREVIOUS,cell);observer=exposure_observer({});seen=[]
    class Client:
        exposure_observer=observer
        frozen_adapter_sha256=model['adapter_sha256']
        scope_unknown_reserved=163840
        def complete(self,messages,**kw):seen.append((messages,kw));raise ModelUnavailable('offline stop')
    sandbox=SimpleNamespace(cleanup_seconds=5,execution_enabled=True,config=SimpleNamespace(output_head_bytes=cfg.harness.tool_output_head_bytes,output_tail_bytes=cfg.harness.tool_output_tail_bytes))
    result,_=run_study_episode(cell,cfg,sandbox,SimpleNamespace(),{'a'*64:['wrong']},Client(),observer,git_sha='a'*40,
        checkpoint=lambda cp:None,context=None,adapter_hash=model['adapter_sha256'],resume=cp,prior_wall_s=r['prior_wall_s'])
    assert result.execution.steps==5 and result.execution.resumed
    assert seen[0][1]['remaining_tokens']==909255 and 10785<seen[0][1]['timeout']<10801


@pytest.mark.parametrize('name',['super','glm'])
def test_other_models_keep_the_existing_client_and_nonstream_profile(monkeypatch,name):
    c,ledger,cap,saved,events,msgs,payload=setup_client(monkeypatch,b'',model_name=name,recovering=False)
    modules=[cls.__module__ for cls in type(c).__mro__]
    assert 'missing_final_client' in modules and 'step5_stream_client' not in modules
    assert not (c.profile_options or {}).get('streaming') and c.request_timeout==300


def test_logging_filter_preserves_public_prose_but_redacts_credentials():
    from budget_calibration_stream_runtime import redact_record
    value={'content':'task-independent nvapi-fixture sk-fixture secret-value'}
    assert redact_record(value,'secret-value')=={'content':'task-independent [REDACTED] [REDACTED] [REDACTED]'}


def test_reasoning_only_length_stop_is_charged_and_not_executed(monkeypatch):
    chunks=[dict(model='stepfun-ai/step-5-preview',choices=[dict(index=0,delta={'reasoning_content':'{"command":"echo NEVER","reason":"reasoning only"}'})]),
            dict(model='stepfun-ai/step-5-preview',choices=[dict(index=0,delta={},finish_reason='length')],usage=dict(prompt_tokens=9797,completion_tokens=100,total_tokens=9897))]
    raw=b''.join(b'data: '+json.dumps(chunk).encode()+b'\n' for chunk in chunks)+b'data: [DONE]\n'
    c,ledger,cap,saved,events,msgs,payload=setup_client(monkeypatch,raw)
    result=c.complete(msgs,seed=1,timeout=8000,remaining_tokens=909255)
    assert result.text=='' and not result.calls and result.malformed
    assert result.finish_reason=='length'
    assert ledger['tokens']==3217485+9897 and ledger['unknown_usage_reserved']==348160
    assert any(name=='TRUNCATED_FINAL_FORMAT_REPAIR' for name,_ in events)
