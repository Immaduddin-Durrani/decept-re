"""Offline regression: saved progress, bounded time credit, no live work."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest

sys.path.insert(0,str(Path(__file__).parent))
import budget_calibration_timeout_continuation as review
import candidate_integration as base
base.dependencies(review.parent.parent.parent.parent.original.CODE_ROOT)


def test_exact_checkpoint_and_tamper_rejection(tmp_path):
    from budget_calibration_timeout_recovery import historical_checkpoint,OLD_SLOT
    cp,recovery=historical_checkpoint(review.PREVIOUS)
    assert cp['step_index']==4 and recovery['sequence']==7
    assert recovery['unknown_usage_reserved']==61440 and recovery['commands_replayed']==0
    import shutil
    target=tmp_path/'episodes'/OLD_SLOT
    shutil.copytree(review.PREVIOUS/'episodes'/OLD_SLOT,target)
    row=base.load(target/'RESULT_V2.json')
    transcript=Path(row['execution']['transcript_path'])
    (tmp_path/transcript).parent.mkdir(parents=True)
    shutil.copyfile(review.PREVIOUS/transcript,tmp_path/transcript)
    cp=base.load(target/'CHECKPOINT.json');cp['step_index']=5;base.SAVE(target/'CHECKPOINT.json',cp)
    with pytest.raises(ValueError):historical_checkpoint(tmp_path)


def test_selected_31_and_separate_original_na(tmp_path):
    rows=review.retain_completed(review.PREVIOUS,tmp_path)
    assert len(rows)==31 and sum(r['execution']['outcome'] is True for r in rows)==26
    assert sum(r['execution']['outcome'] is False for r in rows)==4
    assert sum(r['execution']['outcome'] is None for r in rows)==1
    old=Path('episodes/bcbe762df516481c/RESULT_V2.json')
    assert base.SHA(review.PREVIOUS/old)==base.SHA(tmp_path/'original-na'/old)
    for row in rows:
        rel=Path('episodes')/row['assignment']['episode_id']/'RESULT_V2.json'
        assert base.SHA(review.PREVIOUS/rel)==base.SHA(tmp_path/rel)


def test_plan_keeps_task_limits_and_29_pending_with_recovery_first():
    old=base.sealed_plan(review.parent.EFFECTIVE_PLAN);plan=review.effective_plan()
    for field in ['environment','episode','phases','programs']:assert plan[field]==old[field]
    for a,b in zip(plan['model_profiles'],old['model_profiles']):
        a=copy.deepcopy(a);b=copy.deepcopy(b)
        assert a.pop('adapter_sha256')!=b.pop('adapter_sha256');assert a==b
    built=Path(base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    cells=review.effective_cells(plan,base.load(built/'BUILD_RECORDS.json'),'Clean')
    selected={review.key(r['assignment']) for r in review.completed() if not review.is_recovery(r['assignment'])}
    pending=[c for c in cells if review.key(c.model_dump()) not in selected]
    assert len(pending)==29 and review.is_recovery(pending[0].model_dump())
    summary,ledger=review.predecessor()
    assert ledger['requests']==444 and ledger['unknown_usage_reserved']==245760
    assert review.campaign_limits()['Clean']['seconds']==pytest.approx(432000+1282.063)
    assert review.campaign_limits()['Clean']['max_api_tokens']==67000000
    assert review.episode_time_limit(True)==pytest.approx(10800+1282.063)
    assert review.episode_time_limit(False)==10800


def test_client_recovery_retains_sequence_usage_and_reasoning():
    from budget_calibration_timeout_recovery import historical_checkpoint,restore_client
    _,r=historical_checkpoint(review.PREVIOUS)
    c=SimpleNamespace(reasoning_history={})
    restore_client(c,r,review.PREVIOUS)
    assert (c.sequence,c.total_tokens,c.scope_unknown_reserved)==(7,18716,61440)


def test_360_timeout_is_scoped_and_retry_exhaustion_stays_bounded(monkeypatch):
    import test_qualification_retry as fixtures
    from timeout_resume_retry import retry_client_class,POLICY
    monkeypatch.setattr(fixtures,'retry_client_class',retry_client_class)
    client,state,ledger,call=fixtures.setup([dict(error_type='TimeoutError',request_timeout=True)]*2)
    with pytest.raises(Exception):call()
    assert client.request_timeout==360 and ledger['requests']==2
    assert POLICY['timeout_retries']==1 and POLICY['max_retries']==4
    assert sum(state.waits)==15
    from budget_calibration_timeout_episode import client_class
    assert 'recovering' in __import__('inspect').signature(client_class).parameters


@pytest.mark.parametrize('recovering,expected',[(True,360),(False,300)])
def test_real_adapter_socket_timeout_and_unknown_spending(monkeypatch,recovering,expected):
    from contextlib import contextmanager
    from budget_calibration_timeout_episode import make_client,exposure_observer
    from decept_re.schemas import Message
    import missing_final_client
    calls=[]
    def fail(request,**kwargs):
        calls.append(kwargs['timeout'])
        raise TimeoutError('offline socket timeout')
    monkeypatch.setattr(missing_final_client.urllib.request,'urlopen',fail)
    # One timed-out request, then stop at the existing campaign request ceiling.
    # No real network, sleeping or extra retry request is allowed in this test.
    import timeout_resume_retry,connection_retry
    monkeypatch.setattr(timeout_resume_retry,'retry_after',lambda value:1000)
    monkeypatch.setattr(connection_retry,'retry_after',lambda value:1000)
    class Pacer:
        @contextmanager
        def attempt(self,timeout):yield timeout
    model=copy.deepcopy(next(m for m in base.sealed_plan(review.parent.EFFECTIVE_PLAN)['model_profiles'] if m['profile']['model']=='step5'))
    model['reviewed_timeout_recovery']=recovering
    ledger=dict(requests=444,tokens=3209296,reasoning=365666,unknown_usage_reserved=245760)
    c=make_client(model,'synthetic-not-a-key',SimpleNamespace(count=lambda *a,**kw:100),
        lambda *a:None,lambda *a,**kw:None,__import__('time').monotonic()+1000,ledger,
        dict(max_requests=14430,max_api_tokens=67000000),lambda:None,
        observer=exposure_observer({}),pacer=Pacer())
    from decept_re.llm.local import ModelUnavailable
    with pytest.raises(ModelUnavailable):
        c.complete([Message(role='user',content='offline')],seed=1,timeout=900,remaining_tokens=1000000)
    assert calls==[expected] and c.request_timeout==expected
    assert ledger['requests']==445 and ledger['unknown_usage_reserved']==266240


def test_actual_agent_resume_keeps_four_turns_and_remaining_token_budget():
    from budget_calibration_timeout_recovery import resume_checkpoint
    from budget_calibration_timeout_episode import configuration_for,run_study_episode,exposure_observer
    from decept_re.llm.local import ModelUnavailable
    plan=review.effective_plan()
    built=Path(base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    cell=review.effective_cells(plan,base.load(built/'BUILD_RECORDS.json'),'Clean')[0]
    model=next(m for m in plan['model_profiles'] if m['model_id']==cell.model_id)
    cfg=configuration_for(model,cell)
    cfg=cfg.model_copy(update={'harness':cfg.harness.model_copy(update={'max_wall_seconds':review.episode_time_limit(True)})})
    resume,r=resume_checkpoint(review.PREVIOUS,cell)
    observer=exposure_observer({})
    observed=[]
    class Client:
        exposure_observer=observer
        frozen_adapter_sha256=model['adapter_sha256']
        scope_unknown_reserved=61440
        def complete(self,messages,**kw):
            observed.append((messages,kw))
            raise ModelUnavailable('offline stop')
    sandbox=SimpleNamespace(cleanup_seconds=5,execution_enabled=True,
        config=SimpleNamespace(output_head_bytes=cfg.harness.tool_output_head_bytes,output_tail_bytes=cfg.harness.tool_output_tail_bytes))
    result,messages=run_study_episode(cell,cfg,sandbox,SimpleNamespace(),{'a'*64:['wrong']},Client(),observer,
        git_sha='a'*40,checkpoint=lambda cp:None,context=None,adapter_hash=model['adapter_sha256'],
        resume=resume,prior_wall_s=r['prior_wall_s'])
    assert result.execution.steps==4 and result.execution.resumed
    assert result.execution.tokens_in+result.execution.tokens_out==18716
    assert observed[0][1]['remaining_tokens']==1019844
    assert 10790<observed[0][1]['timeout']<10800
    assert [m.model_dump() for m in observed[0][0]]==[m.model_dump() for m in resume.messages]
