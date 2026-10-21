"""Offline continuation retention/accounting. No model or VM execution."""
import json
from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).parent))
import candidate_integration as base
from tier1_freeze import CODE_ROOT
base.dependencies(CODE_ROOT)
import budget_calibration_restore_continuation as review


def test_all_completed_results_and_failed_zero_turn_setup_are_identified():
    rows=review.completed();summary,ledger=review.predecessor();proof=review.protocol_evidence()
    assert len(rows)==33 and sum(r['execution']['outcome'] is True for r in rows)==28
    assert (ledger['requests'],ledger['tokens'],ledger['unknown_usage_reserved'])==(481,3460727,409600)
    assert proof['model_calls_in_failed_slot']==0 and proof['individual_remaining_s']==10800
    assert proof['remaining_turns']==48 and proof['remaining_tokens']==1100000
    assert review.NEW_EPISODE_TIME_CREDIT==0
    assert review.NEW_CAMPAIGN_TIME_CREDIT==pytest.approx(412.282)
    assert review.campaign_limits()['Clean']['seconds']-summary['elapsed_s']-60==pytest.approx(391179.877)


def test_model_settings_stay_unchanged_and_only27_slots_are_pending():
    plan=review.effective_plan();old=base.sealed_plan(review.parent.EFFECTIVE_PLAN)
    for k in ['environment','episode','phases','programs','model_profiles']:assert plan[k]==old[k]
    built=Path(base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    cells=review.effective_cells(plan,base.load(built/'BUILD_RECORDS.json'),'Clean')
    done={review.key(r['assignment']) for r in review.completed()}
    pending=[c for c in cells if review.key(c.model_dump()) not in done]
    assert len(pending)==27 and (pending[0].model_id,pending[0].program_id)==('z-ai/glm-5.3-flash','cal-budget-007')
    assert review.episode_time_limit()==10800


def test_retains_all33_records_and_prior_archives_without_replay(tmp_path):
    rows=review.retain_completed(review.PREVIOUS,tmp_path)
    assert len(rows)==33 and len(list((tmp_path/'original-na/episodes').glob('*/RESULT_V2.json')))==4
    for row in rows:
        rel=Path('episodes')/row['assignment']['episode_id']/'RESULT_V2.json'
        assert base.SHA(review.PREVIOUS/rel)==base.SHA(tmp_path/rel)
    assert (tmp_path/'failed-startup/episodes'/review.FAILED_SLOT/'analysis-S4.json').exists()
    proof=base.load(tmp_path/'FAILED_STARTUP_ANCESTRY.json')
    assert proof['successful_model_requests_replayed']==0


def test_runtime_uses_safe_retry_and_has_no_checkpoint_recovery_for_finished_cases():
    import budget_calibration_restore_runtime as runtime
    import inspect
    source=inspect.getsource(runtime.live_worker)
    assert 'from sequential_vm_restore_retry import pair' in source
    assert 'resume_checkpoint' not in source
    assert 'recovering=False' in source
    assert 'inject' not in source
