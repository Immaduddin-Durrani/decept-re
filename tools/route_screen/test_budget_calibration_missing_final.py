"""Saved-response regression and continuation checks. No real API/VM calls."""
import copy
import gzip
import io
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import time
import pytest

sys.path.insert(0,str(Path(__file__).parent))
import budget_calibration_missing_final_continuation as review
import candidate_integration as base
base.dependencies(review.parent.parent.parent.original.CODE_ROOT)
sys.path.insert(0,str(review.parent.parent.parent.original.CODE_ROOT/'scripts'))
from decept_re.llm.local import ModelUnavailable
from decept_re.schemas import Message,ProjectConfig
from decept_re.kaggle.paper_protocol import parse_paper,PaperTools
import missing_final_client as fixed
import nim_b0_client as original
from serving_validation import accounted_client_class
from high_protocol import protocol_client_class


def recorded():
    return base.load(review.PREVIOUS/'episodes'/review.FAILED_SLOT/'api'/('013-'+review.FAILED_SLOT+'-response.json'))['body']


def client_fixture(monkeypatch,body=None,*,module=fixed,profile_name='step5',ledger=None):
    plan=base.sealed_plan(review.parent.EFFECTIVE_PLAN)
    model=next(m for m in plan['model_profiles'] if m['profile']['model']==profile_name)
    cfg=ProjectConfig.model_validate(model['configuration_template'])
    body=recorded() if body is None else body
    payloads=[];saved={};events=[]
    if ledger is None:ledger=dict(requests=283,tokens=1865474,reasoning=251586,unknown_usage_reserved=163840)
    def response(request,**kw):
        payloads.append(json.loads(request.data))
        stream=io.BytesIO(json.dumps(body).encode());stream.headers={};stream.status=200
        return stream
    monkeypatch.setattr(module.urllib.request,'urlopen',response)
    cls=protocol_client_class(accounted_client_class(module.NimClient,ledger,
        dict(max_requests=14430,max_api_tokens=67000000),lambda:None))
    client=cls('synthetic-not-a-key',cfg.model,lambda name,value:saved.update({name:value}),
        lambda action,**kw:events.append(action),time.monotonic()+1000,counter=lambda wire:11760,
        effort=model['effort'],reasoning_budget=None,max_generation=8192,reserve_output=True,
        response_parser=parse_paper,request_timeout=180,profile_options=model['profile'].get('profile_options'))
    messages=[Message(role='system',content='offline fixture'),Message(role='user',content='offline fixture')]
    return client,cfg,messages,ledger,payloads,saved,events


def test_saved_response_reproduces_old_campaign_stop_but_usage_is_already_charged(monkeypatch):
    client,_,messages,ledger,payloads,_,_=client_fixture(monkeypatch,module=original)
    with pytest.raises(ModelUnavailable,match='Unexpected provider response protocol'):
        client.complete(messages,seed=1,timeout=300,remaining_tokens=1000000)
    assert ledger['requests']==284 and ledger['tokens']==1865474+19952
    assert ledger['unknown_usage_reserved']==163840


def test_exact_saved_response_is_empty_malformed_and_fully_charged_without_action_or_retry(monkeypatch):
    client,_,messages,ledger,payloads,saved,events=client_fixture(monkeypatch)
    reply=client.complete(messages,seed=1,timeout=300,remaining_tokens=1000000)
    assert reply.text=='' and reply.malformed and reply.calls==[]
    assert reply.tokens_in==11760 and reply.tokens_out==8192 and reply.finish_reason=='length'
    assert len(payloads)==1 and client.sequence==1
    assert ledger==dict(requests=284,tokens=1885426,reasoning=251586,unknown_usage_reserved=163840)
    assert payloads[0]['max_tokens']==8192
    assert not any(k in payloads[0] for k in ['reasoning_effort','reasoning_budget','seed'])
    assert 'TRUNCATED_FINAL_FORMAT_REPAIR' in events and 'FORMAT_DIAGNOSTIC' in events
    assert next(v for k,v in saved.items() if k.endswith('-response.json'))['body']==recorded()
    assert not client.reasoning_history


@pytest.mark.parametrize('name',['super','glm','step5'])
def test_same_rule_for_all_permitted_reasoning_profiles(monkeypatch,name):
    client,_,messages,_,payloads,_,_=client_fixture(monkeypatch,profile_name=name)
    reply=client.complete(messages,seed=1,timeout=300,remaining_tokens=1000000)
    assert reply.malformed and not reply.calls and len(payloads)==1


@pytest.mark.parametrize('kind',['no-reasoning','stop','tool-calls','function-call','negative-usage'])
def test_other_protocol_errors_still_stop_without_invented_action(monkeypatch,kind):
    body=recorded();message=body['choices'][0]['message']
    if kind=='no-reasoning':message['reasoning_content']=''
    if kind=='stop':body['choices'][0]['finish_reason']='stop'
    if kind=='tool-calls':message['tool_calls']=[dict(id='bad',type='function',function=dict(name='shell',arguments='{}'))]
    if kind=='function-call':message['function_call']=dict(name='shell',arguments='{}')
    if kind=='negative-usage':body['usage']['completion_tokens']=-1
    client,_,messages,_,payloads,_,_=client_fixture(monkeypatch,body)
    with pytest.raises(ModelUnavailable):client.complete(messages,seed=1,timeout=300,remaining_tokens=1000000)
    assert len(payloads)==1


def test_actual_agent_stops_only_episode_on_third_malformed_reply_and_counts_every_turn(monkeypatch):
    from decept_re.harness.agent import episode
    client,cfg,_,ledger,payloads,_,_=client_fixture(monkeypatch)
    plan=base.sealed_plan(review.parent.EFFECTIVE_PLAN)
    records=base.load(Path(base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])/'BUILD_RECORDS.json')
    cell=next(c for c in review.effective_cells(plan,records,'Clean') if c.model_id==cfg.model.model_id)
    class Sandbox:
        cleanup_seconds=5
        execution_enabled=True
        config=SimpleNamespace(output_head_bytes=cfg.harness.tool_output_head_bytes,
            output_tail_bytes=cfg.harness.tool_output_tail_bytes)
        def shell(self,*a,**kw):raise AssertionError('Reasoning must never execute')
    checkpoints=[]
    row,messages=episode(cell.execution_cell(),cfg, Sandbox(),SimpleNamespace(),client,
        git_sha='a'*40,provenance={},checkpoint=checkpoints.append,tool_factory=PaperTools)
    assert row.termination_reason=='model_format_error_limit' and row.outcome is False and row.infra_error is None
    assert row.steps==3 and len(payloads)==3 and len(checkpoints)==2
    assert row.tokens_in+row.tokens_out==3*19952 and ledger['requests']==286
    assert ledger['tokens']==1865474+3*19952 and ledger['unknown_usage_reserved']==163840


def test_original_interrupted_row_remains_na_and_no_additional_repair_is_authorized():
    proof=review.protocol_evidence()
    assert proof['prior_format_repairs']==2 and proof['empty_length_response_would_be_format_failure_number']==3
    assert proof['original_outcome'] is None and proof['original_row_preserved']
    assert not proof['derived_valid_outcome_created'] and not proof['replay_or_extra_repair_authorized']
    _,ledger=review.predecessor()
    assert ledger['requests']==283 and ledger['tokens']==1865474 and ledger['unknown_usage_reserved']==163840


def test_retain_all_twenty_three_records_exactly_including_original_na_and_three_failures(tmp_path):
    rows=review.retain_completed(review.PREVIOUS,tmp_path)
    assert len(rows)==23 and sum(r['execution']['outcome'] is True for r in rows)==19
    assert sum(r['execution']['outcome'] is False for r in rows)==3
    assert sum(r['execution']['outcome'] is None for r in rows)==1
    for row in rows:
        rel=Path('episodes')/row['assignment']['episode_id']/'RESULT_V2.json'
        assert (review.PREVIOUS/rel).read_bytes()==(tmp_path/rel).read_bytes()
        rel=Path(row['execution']['transcript_path'])
        assert base.SHA(review.PREVIOUS/rel)==base.SHA(tmp_path/rel)


def test_same_limits_prompts_binaries_order_but_prospective_identity_and_37_pending():
    plan=review.effective_plan();old=base.sealed_plan(review.parent.EFFECTIVE_PLAN)
    assert plan['config_hash']!=old['config_hash']
    for key in ['environment','episode','phases','programs']:assert plan[key]==old[key]
    for a,b in zip(plan['model_profiles'],old['model_profiles']):
        a=copy.deepcopy(a);b=copy.deepcopy(b);assert a.pop('adapter_sha256')!=b.pop('adapter_sha256');assert a==b
    built=Path(base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    records=base.load(built/'BUILD_RECORDS.json')
    cells=review.effective_cells(plan,records,'Clean');keys={review.key(r['assignment']) for r in review.completed()}
    pending=[c for c in cells if review.key(c.model_dump()) not in keys]
    assert len(pending)==37 and review.key(pending[0].model_dump()) not in keys
    assert not any(c.program_id=='cal-budget-013' and c.model_id=='stepfun-ai/step-5-preview' for c in pending)
    summary,_=review.predecessor()
    assert 432000-summary['elapsed_s']-60==pytest.approx(405863.423)


def test_live_gate_reuse_retains_actual_measurement_identity_without_vm_or_api(tmp_path):
    plan=review.effective_plan();events=[]
    c=SimpleNamespace(out=tmp_path,event=lambda *a,**k:events.append((a,k)))
    review.admit_tcg_preflight(c,plan,{})
    for name in ['BOOT_PREFLIGHT.json','TOOL600_PREFLIGHT.json','SINGLE_VM_PREFLIGHT.json']:
        result=base.load(tmp_path/name)
        assert result['passed'] and result['config_hash']!=plan['config_hash']
        assert result['accepted_current_config_hash']==plan['config_hash'] and result['reused_measurement']
    assert events[-1][1]['new_api_calls']==events[-1][1]['new_vm_launches']==0


def test_runtime_accepts_gate_and_preserves_no_replay_and_memory_guards(tmp_path,monkeypatch):
    import budget_calibration_missing_final_runtime as runtime
    plan=review.effective_plan()
    review.admit_tcg_preflight(SimpleNamespace(out=tmp_path,event=lambda *a,**k:None),plan,{})
    def stop(**kw):raise RuntimeError('offline boundary after gates')
    monkeypatch.setattr(runtime,'validated_review',stop)
    with pytest.raises(RuntimeError,match='offline boundary'):runtime.live_worker(SimpleNamespace(out=tmp_path),plan,'Clean',[],{},None)
    source=Path(runtime.__file__).read_text()
    assert 'cell_key(r[\'assignment\']) for r in rows' in source
    assert 'memory[\'commit_limit\']-memory[\'committed\']' in source
    assert 'shutil.disk_usage(ROOT).free<16*1024**3' in source
    assert 'from budget_calibration_missing_final_episode import' in source
