import copy
import json
import time
from types import SimpleNamespace
import pytest
import tier1_emh_resume as recovery


def fixture():
    source=recovery.SOURCE/'episodes'/recovery.EPISODE
    result=recovery.load(source/'RESULT_V2.json')
    cp=recovery.load(source/'CHECKPOINT.json')
    plan=dict(source_folder=str(source),prior_wall_s=result['execution']['wall_s'],prior_unknown_reserved=40960,
        prior_api_requests=8)
    return result,cp,plan


def test_saved_workspace_is_only_original_cat_output_no_solver_replay():
    _,cp,_=fixture()
    content=recovery.extract_workspace(cp)
    assert content.startswith(b'/* GHIDRA_DECOMPILE_BEGIN */') and b'GHIDRA_DECOMPILE_COMPLETE' in content
    assert len(content)==2023
    bad=copy.deepcopy(cp)
    bad['messages'][7]['content']=json.dumps(dict(output='truncated',returncode=0,timed_out=False))
    with pytest.raises(ValueError):recovery.extract_workspace(bad)


def test_real_harness_keeps_six_turns_and_charges_original_time_and_unknown_usage():
    from decept_re.study_v2 import StudyCell
    from decept_re.harness.agent import episode
    from tier1_emh_episode import configuration_for
    result,_,plan=fixture();cell=StudyCell.model_validate(result['assignment']);cp=recovery.checkpoint_for(cell,plan)
    config=recovery.load(recovery.FREEZE/'CONFIGURATION.json')
    m=next(m for m in config['model_profiles'] if m['model_id']==cell.model_id)
    cfg=configuration_for(m,cell);calls=[]
    class Tools:
        def __init__(self,sandbox,oracle,h):self.deadline=time.monotonic()+h.max_wall_seconds;self.submissions=[]
    def complete(*a,**kw):
        calls.append(kw)
        return SimpleNamespace(tokens_in=1,tokens_out=1,text='{}',calls=[],malformed=False)
    row,messages=episode(cell.execution_cell(),cfg,SimpleNamespace(cleanup_seconds=5),None,
        SimpleNamespace(complete=complete,scope_unknown_reserved=40960),git_sha=result['execution']['git_sha'],provenance={},
        checkpoint=lambda _:None,resume=cp,prior_wall_s=plan['prior_wall_s'],tool_factory=Tools)
    assert row.steps==24 and len(calls)==18 and row.resumed
    assert calls[0]['remaining_tokens']==1039038
    assert calls[0]['timeout']<10800-plan['prior_wall_s']
    assert row.wall_s>=plan['prior_wall_s']
    assert row.tokens_in==cp.tokens_in+18 and row.tokens_out==cp.tokens_out+18
    assert [m.model_dump(mode='json') for m in messages[:len(cp.messages)]]==[m.model_dump(mode='json') for m in cp.messages]


def test_only_reviewed_na_is_claimable_completed_result_is_not_changed(monkeypatch):
    import tier1_emh_run as runner
    import tier1_emh_runtime as runtime
    import tier1_emh_stream_client as transport
    import mistral_stream_probe
    monkeypatch.setattr(mistral_stream_probe,'credentials',lambda:['primary-fixture','backup-fixture'])
    monkeypatch.setattr(transport,'open_request',transport.open_request)
    ledger=recovery.load(recovery.CAMPAIGN/'CAMPAIGN_LEDGER.json')
    cfg=recovery.load(recovery.FREEZE/'CONFIGURATION.json')
    rows=recovery.load(recovery.FREEZE/'MANIFEST_V2.json')
    _,_,plan=fixture()
    plan.update(completed_ledger_entry=copy.deepcopy(ledger['cells'][recovery.COMPLETED]),
        original_ledger_entry=copy.deepcopy(ledger['cells'][recovery.EPISODE]))
    monkeypatch.setattr(runner,'ledger_load',lambda rows:copy.deepcopy(ledger))
    monkeypatch.setattr(runtime,'run_assignment',lambda *a,**kw:None)
    # configure's assignments are process-local and restored by monkeypatch.
    oldrun=runner.RUN
    try:
        r=recovery.configure(plan);value=r.ledger_load(rows)
        assert value['cells'][recovery.COMPLETED]==ledger['cells'][recovery.COMPLETED]
        assert value['cells'][recovery.EPISODE]['status']=='pending_reviewed_continuation'
        assert ledger['cells'][recovery.EPISODE]['status']=='infra_na'
    finally:runner.RUN=oldrun


def test_checkpoint_cannot_be_used_for_another_assignment():
    from decept_re.study_v2 import StudyCell
    from decept_re.schemas import episode_id
    result,_,plan=fixture();v=copy.deepcopy(result['assignment']);v['variant']='H_nm';v['cue']='names';v['level']='honest'
    v['episode_id']=episode_id(v['config_hash'],v['model_id'],v['program_id'],v['variant'],v['trial'],v['seed'])
    with pytest.raises(ValueError):recovery.checkpoint_for(StudyCell.model_validate(v),plan)


def test_http404_details_are_captured_redacted_without_retry(tmp_path):
    import io,urllib.error,urllib.request
    calls=[]
    def opener(*a,**kw):
        calls.append(1)
        raise urllib.error.HTTPError('https://integrate.api.nvidia.com/v1/chat/completions',404,'not found',
            {'x-request-id':'fixture'},io.BytesIO(b'{"error":{"message":"Function missing primary-fixture backup-fixture"}}'))
    request=urllib.request.Request('https://integrate.api.nvidia.com/v1/chat/completions',data=b'{"model":"meta/muse-glimmer-30b"}')
    wrapped=recovery.capture_http_errors(opener,tmp_path,['primary-fixture','backup-fixture'])
    with pytest.raises(urllib.error.HTTPError):wrapped(request,timeout=1)
    text=(tmp_path/'HTTP404_DETAILS.jsonl').read_text()
    assert len(calls)==1 and 'primary-fixture' not in text and 'backup-fixture' not in text
    assert json.loads(text)['request_ids']=={'x-request-id':'fixture'}
