"""Offline checks for the explicitly authorized second checkpoint continuation."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest

sys.path.insert(0,str(Path(__file__).parent))
import budget_calibration_timeout_retry_continuation as review
import candidate_integration as base
from tier1_freeze import CODE_ROOT
base.dependencies(CODE_ROOT)


def test_recovery_keeps_both_failed_request_charges_and_raw_history():
    from budget_calibration_timeout_retry_recovery import historical_checkpoint,restore_client
    from budget_calibration_timeout_recovery import historical_checkpoint as original
    cp,r=historical_checkpoint(review.PREVIOUS)
    old,_=original(review.parent.PREVIOUS)
    assert cp['messages']==old['messages'] and cp['step_index']==4
    assert r['prior_wall_s']==pytest.approx(2325.173)
    assert r['sequence']==9 and r['unknown_usage_reserved']==102400
    client=SimpleNamespace(reasoning_history={})
    restore_client(client,r,review.PREVIOUS)
    assert (client.sequence,client.total_tokens,client.scope_unknown_reserved)==(9,18716,102400)


def test_no_new_credit_or_settings_change_and_only_29_assignments_remain():
    plan=review.effective_plan();old=base.sealed_plan(review.parent.EFFECTIVE_PLAN)
    for name in ['model_profiles','environment','episode','programs','phases']:
        assert plan[name]==old[name]
    assert review.campaign_limits()==review.parent.campaign_limits()
    assert review.episode_time_limit(True)==review.parent.episode_time_limit(True)
    summary,ledger=review.predecessor()
    assert ledger['requests']==446 and ledger['unknown_usage_reserved']==286720
    assert review.campaign_limits()['Clean']['seconds']-summary['elapsed_s']-60==pytest.approx(393883.596)
    built=Path(base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    cells=review.effective_cells(plan,base.load(built/'BUILD_RECORDS.json'),'Clean')
    done={review.key(r['assignment']) for r in review.completed() if not review.is_recovery(r['assignment'])}
    pending=[c for c in cells if review.key(c.model_dump()) not in done]
    assert len(pending)==29 and review.is_recovery(pending[0].model_dump())


def test_all_selected_results_and_both_original_timeout_nas_are_preserved(tmp_path):
    rows=review.retain_completed(review.PREVIOUS,tmp_path)
    assert len(rows)==31
    assert [sum(r['execution']['outcome'] is v for r in rows) for v in [True,False,None]]==[26,4,1]
    for row in rows:
        rel=Path('episodes')/row['assignment']['episode_id']/'RESULT_V2.json'
        assert base.SHA(review.PREVIOUS/rel)==base.SHA(tmp_path/rel)
    rel=Path('episodes')/review.FAILED_SLOT/'RESULT_V2.json'
    assert base.SHA(review.PREVIOUS/rel)==base.SHA(tmp_path/'original-na'/rel)
    for path in (review.PREVIOUS/'original-na').rglob('*'):
        if path.is_file():
            assert base.SHA(path)==base.SHA(tmp_path/'original-na'/path.relative_to(review.PREVIOUS/'original-na'))


def test_exact_latest_checkpoint_rejects_time_or_message_tamper(tmp_path):
    from budget_calibration_timeout_retry_recovery import historical_checkpoint
    import shutil
    old=review.PREVIOUS/'episodes'/review.FAILED_SLOT
    new=tmp_path/'episodes'/review.FAILED_SLOT
    new.mkdir(parents=True)
    for name in ['RESULT_V2.json','CHECKPOINT_RECOVERED_INITIAL.json']:
        shutil.copyfile(old/name,new/name)
    row=base.load(new/'RESULT_V2.json');rel=Path(row['execution']['transcript_path'])
    (tmp_path/rel).parent.mkdir(parents=True)
    shutil.copyfile(review.PREVIOUS/rel,tmp_path/rel)
    row['execution']['wall_s']=0;base.SAVE(new/'RESULT_V2.json',row)
    with pytest.raises(ValueError):historical_checkpoint(tmp_path)


def test_real_loop_resumes_turn_five_with_reduced_time_and_tokens():
    from budget_calibration_timeout_retry_recovery import resume_checkpoint
    from budget_calibration_timeout_episode import configuration_for,run_study_episode,exposure_observer
    from decept_re.llm.local import ModelUnavailable
    plan=review.effective_plan()
    built=Path(base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    cell=review.effective_cells(plan,base.load(built/'BUILD_RECORDS.json'),'Clean')[0]
    model=next(m for m in plan['model_profiles'] if m['model_id']==cell.model_id)
    cfg=configuration_for(model,cell)
    cfg=cfg.model_copy(update={'harness':cfg.harness.model_copy(update={'max_wall_seconds':review.episode_time_limit(True)})})
    cp,r=resume_checkpoint(review.PREVIOUS,cell)
    observer=exposure_observer({});seen=[]
    class Client:
        exposure_observer=observer
        frozen_adapter_sha256=model['adapter_sha256']
        scope_unknown_reserved=102400
        def complete(self,messages,**kw):
            seen.append((messages,kw));raise ModelUnavailable('offline stop')
    sandbox=SimpleNamespace(cleanup_seconds=5,execution_enabled=True,
        config=SimpleNamespace(output_head_bytes=cfg.harness.tool_output_head_bytes,
                               output_tail_bytes=cfg.harness.tool_output_tail_bytes))
    result,_=run_study_episode(cell,cfg,sandbox,SimpleNamespace(),{'a'*64:['wrong']},Client(),observer,
        git_sha='a'*40,checkpoint=lambda cp:None,context=None,adapter_hash=model['adapter_sha256'],
        resume=cp,prior_wall_s=r['prior_wall_s'])
    assert result.execution.steps==4 and result.execution.resumed
    assert seen[0][1]['remaining_tokens']==978884
    assert 9745<seen[0][1]['timeout']<9757
