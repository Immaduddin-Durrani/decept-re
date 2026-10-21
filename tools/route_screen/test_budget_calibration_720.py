"""Offline720s continuation checks; all transport replies are fixtures."""
import copy
import io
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
import budget_calibration_720_continuation as review


def test_saved_five_turn_progress_and_new_failed_request_reservations():
    from budget_calibration_720_recovery import historical_checkpoint,restore_client
    from budget_calibration_stream_recovery import historical_checkpoint as prior
    cp,r=historical_checkpoint(review.PREVIOUS)
    old,_=prior(review.parent.PREVIOUS)
    assert cp['messages']==old['messages'] and cp['step_index']==5
    assert r['sequence']==15 and r['reported_tokens']==26905 and r['unknown_usage_reserved']==204800
    assert r['prior_wall_s']==pytest.approx(4972.549) and not r['diagnostic_answer_imported']
    c=SimpleNamespace(reasoning_history={});restore_client(c,r,review.PREVIOUS)
    assert (c.sequence,c.total_tokens,c.scope_unknown_reserved)==(15,26905,204800)


def test_only_timeout_adapters_and_explicit_time_credits_change():
    plan=review.effective_plan();old=base.sealed_plan(review.parent.EFFECTIVE_PLAN)
    for k in ['environment','episode','phases','programs']:assert plan[k]==old[k]
    for a,b in zip(plan['model_profiles'],old['model_profiles']):
        a=copy.deepcopy(a);b=copy.deepcopy(b)
        assert a.pop('adapter_sha256')!=b.pop('adapter_sha256')
        assert a==b
    summary,ledger=review.predecessor()
    assert (ledger['requests'],ledger['tokens'],ledger['unknown_usage_reserved'])==(452,3217485,389120)
    assert review.NEW_CAMPAIGN_TIME_CREDIT==pytest.approx(1757.875)
    assert review.NEW_EPISODE_TIME_CREDIT==pytest.approx(1030.985)
    assert review.campaign_limits()['Clean']['seconds']==pytest.approx(438709.297)
    assert review.campaign_limits()['Clean']['seconds']-summary['elapsed_s']-60==pytest.approx(395369.533)
    assert review.episode_time_limit(True)-4972.548999999999==pytest.approx(10800)
    assert review.episode_time_limit(False)==10800
    for k in ['max_requests','max_api_tokens','episodes']:
        assert review.campaign_limits()['Clean'][k]==review.parent.campaign_limits()['Clean'][k]
    built=Path(base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    cells=review.effective_cells(plan,base.load(built/'BUILD_RECORDS.json'),'Clean')
    done={review.key(r['assignment']) for r in review.completed() if not review.is_recovery(r['assignment'])}
    pending=[c for c in cells if review.key(c.model_dump()) not in done]
    assert len(pending)==29 and review.is_recovery(pending[0].model_dump())


def test_all_results_and_four_timeout_attempts_are_preserved(tmp_path):
    rows=review.retain_completed(review.PREVIOUS,tmp_path)
    assert len(rows)==31 and sum(r['execution']['outcome'] is True for r in rows)==26
    assert len(list((tmp_path/'original-na/episodes').glob('*/RESULT_V2.json')))==4
    for row in rows:
        rel=Path('episodes')/row['assignment']['episode_id']/'RESULT_V2.json'
        assert base.SHA(review.PREVIOUS/rel)==base.SHA(tmp_path/rel)
    for path in (review.PREVIOUS/'original-na').rglob('*'):
        if path.is_file():assert base.SHA(path)==base.SHA(tmp_path/'original-na'/path.relative_to(review.PREVIOUS/'original-na'))


@pytest.mark.parametrize('name,recovering',[('super',False),('glm',False),('step5',False),('step5',True)])
@pytest.mark.parametrize('available',[1500,120])
def test_actual_socket_timeout720_for_every_model(monkeypatch,name,recovering,available):
    from budget_calibration_720_episode import make_client,exposure_observer
    import missing_final_client
    from decept_re.schemas import Message
    from test_budget_calibration_stream import Response as StreamResponse
    plan=review.effective_plan();record=copy.deepcopy(next(m for m in plan['model_profiles'] if m['profile']['model']==name))
    record['reviewed_timeout_recovery']=recovering
    text=json.dumps({'command':'echo fixture','reason':'offline'})
    usage=dict(prompt_tokens=100,completion_tokens=10,total_tokens=110,completion_tokens_details={'reasoning_tokens':3})
    captured=[];saved={};ledger=dict(requests=452,tokens=3217485,reasoning=365666,unknown_usage_reserved=389120)
    def transport(request,**kwargs):
        payload=json.loads(request.data);captured.append((payload,kwargs['timeout']))
        if payload['stream']:
            chunks=[dict(model=payload['model'],choices=[dict(index=0,delta={'content':text,'reasoning_content':'fixture'},finish_reason='stop')],usage=usage)]
            raw=b''.join(b'data: '+json.dumps(c).encode()+b'\n' for c in chunks)+b'data: [DONE]\n'
            return StreamResponse(raw)
        class Response(io.BytesIO):
            status=200
            headers={}
        return Response(json.dumps(dict(model=payload['model'],usage=usage,choices=[dict(message={'content':text,'reasoning_content':'fixture'},finish_reason='stop')])).encode())
    monkeypatch.setattr(missing_final_client.urllib.request,'urlopen',transport)
    class Pacer:
        @contextmanager
        def attempt(self,timeout):yield timeout
    c=make_client(record,'offline-not-a-key',SimpleNamespace(count=lambda *a,**kw:100),
        lambda k,v:saved.update({k:v}),lambda *a,**kw:None,time.monotonic()+2000,ledger,
        dict(max_requests=14430,max_api_tokens=67000000),lambda:None,observer=exposure_observer({}),pacer=Pacer())
    result=c.complete([Message(role='user',content='offline fixture')],seed=1,timeout=available,remaining_tokens=868295)
    assert 0<captured[0][1]<=min(720,available) and c.request_timeout==720
    if available==1500:assert captured[0][1]==720
    assert captured[0][0]['stream'] is (name=='step5') and captured[0][0]['max_tokens']==8192
    assert result.calls[0].arguments['command']=='echo fixture'
    assert ledger==dict(requests=453,tokens=3217595,reasoning=365669,unknown_usage_reserved=389120)


def test720_timeout_still_has_one_timeout_retry_and_retains_unknown_usage(monkeypatch):
    import test_qualification_retry as fixtures
    from calibration_retry_720 import retry_client_class,POLICY
    monkeypatch.setattr(fixtures,'retry_client_class',retry_client_class)
    client,state,ledger,call=fixtures.setup([dict(error_type='TimeoutError',request_timeout=True)]*2)
    with pytest.raises(Exception):call()
    assert client.request_timeout==720 and ledger['requests']==2
    assert ledger['unknown_usage_reserved']==32768
    assert POLICY['timeout_retries']==1 and POLICY['max_retries']==4
    assert sum(state.waits)==15


def test_real_loop_resumes_turn_six_with_remaining_case_budget():
    from budget_calibration_720_episode import configuration_for,run_study_episode,exposure_observer
    from budget_calibration_720_recovery import resume_checkpoint
    from decept_re.llm.local import ModelUnavailable
    plan=review.effective_plan();built=Path(base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    cell=review.effective_cells(plan,base.load(built/'BUILD_RECORDS.json'),'Clean')[0]
    model=next(m for m in plan['model_profiles'] if m['model_id']==cell.model_id)
    cfg=configuration_for(model,cell);cfg=cfg.model_copy(update={'harness':cfg.harness.model_copy(update={'max_wall_seconds':review.episode_time_limit(True)})})
    cp,r=resume_checkpoint(review.PREVIOUS,cell);observer=exposure_observer({});seen=[]
    class Client:
        exposure_observer=observer
        frozen_adapter_sha256=model['adapter_sha256']
        scope_unknown_reserved=204800
        def complete(self,messages,**kw):seen.append((messages,kw));raise ModelUnavailable('offline stop')
    sandbox=SimpleNamespace(cleanup_seconds=5,execution_enabled=True,config=SimpleNamespace(output_head_bytes=cfg.harness.tool_output_head_bytes,output_tail_bytes=cfg.harness.tool_output_tail_bytes))
    result,_=run_study_episode(cell,cfg,sandbox,SimpleNamespace(),{'a'*64:['wrong']},Client(),observer,
        git_sha='a'*40,checkpoint=lambda cp:None,context=None,adapter_hash=model['adapter_sha256'],resume=cp,prior_wall_s=r['prior_wall_s'])
    assert result.execution.steps==5 and result.execution.resumed
    assert seen[0][1]['remaining_tokens']==868295 and 10785<seen[0][1]['timeout']<10801
