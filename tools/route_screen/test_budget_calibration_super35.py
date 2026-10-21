"""Offline checks: model boundaries, budgets and full evidence retention."""
import copy,json,sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).parent))
import candidate_integration as base
from tier1_freeze import CODE_ROOT
base.dependencies(CODE_ROOT)
import budget_calibration_super35_continuation as review


def test_accounting_restores_failed_time_once_without_resetting_usage():
    summary,ledger=review.predecessor();proof=review.protocol_evidence()
    assert len(review.completed())==37
    assert proof['individual_previously_charged_s']==review.NEW_EPISODE_TIME_CREDIT
    assert proof['individual_remaining_s']==10800
    assert review.NEW_CAMPAIGN_TIME_CREDIT==pytest.approx(349.938)
    assert review.NEW_EPISODE_TIME_CREDIT==pytest.approx(15.688)
    assert review.campaign_limits()['Clean']['seconds']-summary['elapsed_s']-60==pytest.approx(386681.283)
    assert (ledger['requests'],ledger['tokens'],ledger['unknown_usage_reserved'])==(514,3558431,430080)


def test_only_unfinished_super_slots_change_model_and_all60_logical_slots_remain():
    plan=review.effective_plan();old=base.sealed_plan(review.parent.EFFECTIVE_PLAN)
    for k in ['environment','episode','phases','programs']:assert plan[k]==old[k]
    other=lambda p:[m for m in p['model_profiles'] if m['profile']['model']!='super']
    assert other(plan)==other(old)
    super_new=next(m for m in plan['model_profiles'] if m['model_id']==review.NEW_MODEL)
    super_old=next(m for m in old['model_profiles'] if m['model_id']==review.OLD_MODEL)
    assert super_new['configuration_template']['harness']==super_old['configuration_template']['harness']
    assert super_new['profile']['template_kwargs']==super_old['profile']['template_kwargs']
    assert super_new['registry']['tokenizer']!=super_old['registry']['tokenizer']
    built=Path(base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    cells=review.effective_cells(plan,base.load(built/'BUILD_RECORDS.json'),'Clean')
    retained={review.key(r['assignment']):r for r in review.completed()}
    pending=[c for c in cells if review.key(c.model_dump()) not in retained]
    assert len(cells)==60 and len(pending)==23
    assert len([c for c in pending if c.model_id==review.NEW_MODEL])==9
    assert not any(c.model_id==review.OLD_MODEL for c in pending)
    assert (pending[0].model_id,pending[0].program_id)==(review.NEW_MODEL,'cal-budget-008')
    assert pending[0].episode_id!=review.FAILED_SLOT
    for c in cells:
        if review.key(c.model_dump()) in retained:assert c.model_dump(mode='json')==retained[review.key(c.model_dump())]['assignment']
    for c in pending:
        from budget_calibration_720_episode import configuration_for
        m=next(m for m in plan['model_profiles'] if m['model_id']==c.model_id)
        assert configuration_for(m,c).harness.max_wall_seconds==10800


def test_structured_probe_payload_matches_failed_request_except_model_and_neutral_messages():
    probe=base.load(review.STRUCTURED_PROBE)
    original=base.load(probe['reference'])['payload']
    expected=copy.deepcopy(original);expected['model']=review.NEW_MODEL;expected['messages']=probe['payload']['messages']
    assert probe['payload']==expected and probe['passed']
    body=probe['response'];choice=body['choices'][0]
    assert json.loads(choice['message']['content'])['command']=='echo 391'
    assert choice['message']['reasoning_content'] and body['usage']['completion_tokens_details']['reasoning_tokens']>0
    from super35_counter import counters
    p=review.effective_plan();m=next(m for m in p['model_profiles'] if m['model_id']==review.NEW_MODEL)
    counter=counters(review.ROOT,m['profile'],m['registry'])
    assert counter.count(probe['payload']['messages'],effort='high',template_kwargs=m['profile']['template_kwargs'])==body['usage']['prompt_tokens']
    from decept_re.kaggle.paper_protocol import parse_paper
    assert parse_paper(choice['message']['content']) is not None


def test_retains_all38_originals_and_archives_superseded404_without_replay(tmp_path):
    rows=review.retain_completed(review.PREVIOUS,tmp_path)
    assert len(rows)==37 and len(list((tmp_path/'episodes').glob('*/RESULT_V2.json')))==37
    assert (tmp_path/'superseded-na/episodes'/review.FAILED_SLOT/'RESULT_V2.json').exists()
    for path in (review.PREVIOUS/'episodes').glob('*/RESULT_V2.json'):
        rel=Path('superseded-na/episodes' if path.parent.name==review.FAILED_SLOT else 'episodes')/path.parent.name/path.name
        assert base.SHA(path)==base.SHA(tmp_path/rel)
    assert len(list((tmp_path/'original-na/episodes').glob('*/RESULT_V2.json')))==4
    assert (tmp_path/'failed-startup').exists()


def test_runtime_cannot_reuse_old_serving_and_discloses_transfer_assumption():
    import inspect,budget_calibration_super35_runtime as runtime
    source=inspect.getsource(runtime.live_worker)
    assert 'from super35_counter import counters' in source
    assert 'New model tokenizer/server prompt count mismatch' in source
    assert 'from sequential_vm_restore_retry import pair' in source
    diagnostics=runtime.analyze_diagnostics(review.completed(),review.effective_plan())
    assert diagnostics['performance_transfer_is_untested_assumption']
    assert diagnostics['actual_model_ids_retained']
    assert review.effective_plan()['super35_amendment']['performance_transfer_assumption']['empirically_validated'] is False


def test_small_retention_fixture_preserves_all_original_identities_and_transcripts(tmp_path,monkeypatch):
    source=tmp_path/'source';target=tmp_path/'target';target.mkdir()
    rows=[base.load(p) for p in sorted((review.PREVIOUS/'episodes').glob('*/RESULT_V2.json'))]
    selected=[r for r in rows if r['assignment']['episode_id']!=review.FAILED_SLOT]
    for row in rows:
        folder=source/'episodes'/row['assignment']['episode_id'];folder.mkdir(parents=True)
        base.SAVE(folder/'RESULT_V2.json',row)
        path=source/row['execution']['transcript_path'];path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(b'fixture: transcript bytes retained unchanged')
    for name in ['original-na','failed-startup']:
        path=source/name/'evidence.txt';path.parent.mkdir(parents=True);path.write_bytes(b'old evidence')
    monkeypatch.setattr(review,'completed',lambda previous: selected)
    monkeypatch.setattr(review,'protocol_evidence',lambda: {'fixture':True})
    result=review.retain_completed(source,target)
    assert result==selected and len(result)==37
    assert len(list((target/'episodes').glob('*/RESULT_V2.json')))==37
    assert (target/'superseded-na/episodes'/review.FAILED_SLOT/'RESULT_V2.json').exists()
    for row in rows:
        rel=row['execution']['transcript_path']
        assert (source/rel).read_bytes()==(target/rel).read_bytes()
