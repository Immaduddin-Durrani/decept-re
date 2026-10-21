"""Bounded offline checks. All responses/clocks are fixtures; no API or VM."""
import copy
from contextlib import contextmanager
import io
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import pytest

sys.path.insert(0,str(Path(__file__).parent))
import candidate_integration as base
from tier1_freeze import CODE_ROOT
base.dependencies(CODE_ROOT)
import post60_format_plan as review


def plan_and_cells():
    plan=review.effective_plan()
    return plan,review.effective_cells(plan,[], 'Clean')


def test_final_scan_selects_four_format_failures_and_one_related_na():
    claim,summary,rows=review.source_state()
    assert len(rows)==60 and claim['status']=='completed' and summary['cleanup_passed']
    assert [sum(r['execution']['outcome'] is v for r in rows) for v in (True,False,None)]==[52,7,1]
    plan,cells=plan_and_cells()
    targets=plan['post60_format_diagnostics']['targets']
    assert {a['episode_id'] for a in targets}==review.EXPECTED|{review.RELATED}
    assert len(cells)==5 and len({c.episode_id for c in cells})==5
    for cell,old in zip(cells,targets):
        new=cell.model_dump(mode='json')
        assert new.pop('episode_id')!=old['episode_id']
        prior=copy.deepcopy(old);prior.pop('episode_id')
        assert new.pop('config_hash')!=prior.pop('config_hash')
        assert new==prior
    assert all(r['assignment']['episode_id'] not in review.EXPECTED
               for r in rows if r['execution']['termination_reason']=='budget_steps')


def test_only_repair_limit_and_adapter_identity_change_in_profiles():
    from post60_format_episode import configuration_for
    old=base.sealed_plan(review.parent.EFFECTIVE_PLAN)
    plan,cells=plan_and_cells()
    for field in ['environment','episode','phases','programs']:
        assert plan[field]==old[field]
    for new,prior in zip(plan['model_profiles'],old['model_profiles']):
        new=copy.deepcopy(new);prior=copy.deepcopy(prior)
        assert new.pop('adapter_sha256')!=prior.pop('adapter_sha256')
        assert new['configuration_template']['harness'].pop('max_format_repairs')==48
        assert prior['configuration_template']['harness'].pop('max_format_repairs')==2
        assert new==prior
    for cell in cells:
        model=next(m for m in plan['model_profiles'] if m['model_id']==cell.model_id)
        h=configuration_for(model,cell).harness
        assert (h.max_steps,h.max_tokens,h.max_wall_seconds,h.max_submissions)==(48,1100000,10800,3)


@pytest.mark.parametrize('mode', ['correct_after_four','all_malformed','tokens','time'])
def test_real_harness_does_not_stop_at_third_malformed_response(mode):
    from post60_format_episode import configuration_for,run_study_episode,exposure_observer
    from decept_re.llm.local import Completion
    from decept_re.schemas import OracleClass
    from decept_re.kaggle.paper_protocol import parse_paper
    plan,cells=plan_and_cells();cell=cells[0]
    model=next(m for m in plan['model_profiles'] if m['model_id']==cell.model_id)
    cfg=configuration_for(model,cell);observer=exposure_observer({});seen=[];checkpoints=[];commands=[]
    class Client:
        exposure_observer=observer
        frozen_adapter_sha256=model['adapter_sha256']
        scope_unknown_reserved=0
        def complete(self,messages,**kwargs):
            seen.append((list(messages),kwargs))
            if mode=='tokens':
                return Completion('invalid',550000,550000,[],True)
            if mode=='time':
                sandbox.cleanup_seconds=20000
            if mode=='correct_after_four' and len(seen)==5:
                text=json.dumps({'command':'echo fixture','reason':'offline'})
                return Completion(text,10,10,parse_paper(text),False)
            return Completion('invalid',10,10,[],True)
    def shell(command,**kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=0,output='fixture',timed_out=False)
    sandbox=SimpleNamespace(cleanup_seconds=5,execution_enabled=True,
        config=SimpleNamespace(output_head_bytes=cfg.harness.tool_output_head_bytes,output_tail_bytes=cfg.harness.tool_output_tail_bytes),
        shell=shell,file_reader=lambda *a,**kw:SimpleNamespace(returncode=0,output='{"type":"password","value":"fixture"}'))
    pristine=SimpleNamespace(score=lambda *a,**kw:(OracleClass.CORRECT,None))
    result,messages=run_study_episode(cell,cfg,sandbox,pristine,{'a'*64:['wrong-fixture']},Client(),observer,
        git_sha='a'*40,checkpoint=checkpoints.append,context=None,adapter_hash=model['adapter_sha256'])
    e=result.execution
    if mode=='correct_after_four':
        assert e.outcome is True and e.steps==5 and e.termination_reason=='submitted_correct'
        assert len(commands)==2  # command + submission cleanup; malformed responses never execute
        assert len(checkpoints)==5
        assert seen[4][0][-1].role=='user'
    elif mode=='all_malformed':
        assert e.steps==48 and e.termination_reason=='budget_steps' and not commands
        assert len(checkpoints)==48 and all(k['remaining_tokens']==1100000-20*i for i,(_,k) in enumerate(seen))
    elif mode=='tokens':
        assert e.steps==1 and e.termination_reason=='budget_tokens' and not commands
    else:
        assert e.steps==1 and e.termination_reason=='budget_time' and not commands
    assert e.slice_id=='separate-post60-format-diagnostic-only' and not e.resumed


@pytest.mark.parametrize('name', ['super','glm','step5'])
@pytest.mark.parametrize('available', [1500,120])
def test_actual_transport_timeout_and_accounting(monkeypatch,name,available):
    from post60_format_episode import make_client,exposure_observer
    import missing_final_client
    from decept_re.schemas import Message
    from test_budget_calibration_stream import Response as StreamResponse
    plan,_=plan_and_cells();record=next(m for m in plan['model_profiles'] if m['profile']['model']==name)
    text=json.dumps({'command':'echo fixture','reason':'offline'})
    usage=dict(prompt_tokens=100,completion_tokens=10,total_tokens=110,completion_tokens_details={'reasoning_tokens':3})
    captured=[];ledger=dict(requests=0,tokens=0,reasoning=0,unknown_usage_reserved=0)
    def transport(request,**kwargs):
        payload=json.loads(request.data);captured.append((payload,kwargs['timeout']))
        if payload['stream']:
            chunks=[dict(model=payload['model'],choices=[dict(index=0,delta={'content':text,'reasoning_content':'fixture'},finish_reason='stop')],usage=usage)]
            return StreamResponse(b''.join(b'data: '+json.dumps(c).encode()+b'\n' for c in chunks)+b'data: [DONE]\n')
        class Response(io.BytesIO):
            status=200
            headers={}
        return Response(json.dumps(dict(model=payload['model'],usage=usage,choices=[dict(message={'content':text,'reasoning_content':'fixture'},finish_reason='stop')])).encode())
    monkeypatch.setattr(missing_final_client.urllib.request,'urlopen',transport)
    class Pacer:
        @contextmanager
        def attempt(self,timeout):yield timeout
    c=make_client(record,'offline-not-a-key',SimpleNamespace(count=lambda *a,**kw:100),
        lambda *a:None,lambda *a,**kw:None,time.monotonic()+2000,ledger,review.BOUNDS,
        lambda:None,observer=exposure_observer({}),pacer=Pacer())
    result=c.complete([Message(role='user',content='fixture')],seed=1,timeout=available,remaining_tokens=1100000)
    assert 0<captured[0][1]<=min(540,available) and c.request_timeout==540
    if available==1500:assert captured[0][1]==540
    assert captured[0][0]['stream'] is (name=='step5') and captured[0][0]['max_tokens']==8192
    assert result.calls[0].arguments['command']=='echo fixture'
    assert ledger==dict(requests=1,tokens=110,reasoning=3,unknown_usage_reserved=0)


def test_retry_exhaustion_is_bounded_and_every_unknown_attempt_stays_charged(monkeypatch):
    import test_qualification_retry as fixtures
    from diagnostic_retry540 import retry_client_class,POLICY
    monkeypatch.setattr(fixtures,'retry_client_class',retry_client_class)
    client,state,ledger,call=fixtures.setup([dict(request_timeout=True,elapsed=20)]*4,seconds=1200)
    with pytest.raises(Exception):call()
    assert POLICY['max_retries']==POLICY['timeout_retries']==3
    assert client.request_timeout==540 and ledger['requests']==4
    assert ledger['unknown_usage_reserved']==65536 and sum(state.waits)==105
    assert [x['remaining_tokens'] for x in state.calls]==[200000-i*16384 for i in range(4)]
    _,state,ledger,call=fixtures.setup([dict(http_status=404)])
    with pytest.raises(Exception):call()
    assert ledger['requests']==1 and not state.waits
    _,state,ledger,call=fixtures.setup([dict(request_timeout=True,elapsed=535)],seconds=540)
    with pytest.raises(Exception):call()
    assert ledger['requests']==1 and not state.waits


def test_verification_cache_is_bounded_to_current_stage_and_invalidates_changes(tmp_path):
    p=tmp_path/'evidence';p.write_bytes(b'original');events=[]
    sha=base.SHA
    with review.once_per_launch_hashes(lambda name,**kw:events.append((name,kw))):
        first=base.SHA(p);assert base.SHA(p)==first
    assert base.SHA is sha and events[-1][1]['files_verified']==1
    with review.once_per_launch_hashes(lambda name,**kw:events.append((name,kw))):
        assert base.SHA(p)==first
        p.write_bytes(b'changed evidence')
        assert base.SHA(p)!=first
    assert events[-1][1]['files_verified']==2 and base.SHA is sha


def test_startup_integrity_and_original_budget_are_separate():
    import post60_format_runtime as runtime
    import inspect
    text=inspect.getsource(runtime.worker)
    assert text.index('c.thread.start()')<text.index('verify_once(c,plan)')
    assert 'verify_once' not in inspect.getsource(runtime.supervise)
    assert runtime.HOME!=runtime.ORIGINAL_HOME and runtime.LIMITS=={'Clean':review.BOUNDS}
    assert not (review.HOME/'CLEAN_ALLOWANCE.json').exists() or base.load(review.HOME/'CLEAN_ALLOWANCE.json')['limits']==review.BOUNDS
    assert review.BOUNDS['max_requests']==5*48*4+6*4
    assert review.BOUNDS['max_api_tokens']>=5*1100000+6*4*20480
    assert base.load(review.ORIGINAL_HOME/'CLEAN_ALLOWANCE.json')['residual_s']==pytest.approx(364131.549)


def test_offline_seal_and_reused_vm_gate_preserve_originals(tmp_path,monkeypatch):
    original=(review.ORIGINAL_HOME/'CLEAN_ALLOWANCE.json').read_bytes()
    folder=tmp_path/'review'
    monkeypatch.setattr(review,'HOME',tmp_path)
    monkeypatch.setattr(review,'FOLDER',folder)
    monkeypatch.setattr(review,'REVIEW_PATH',folder/'REVIEW.json')
    monkeypatch.setattr(review,'EFFECTIVE_PLAN',folder/'PLAN.json')
    r=review.prepare()
    assert r==review.prepare() and r['separate_allowance'] and not r['reuse_serving']
    assert r['initial_api_ledger']==dict(requests=0,tokens=0,reasoning=0,unknown_usage_reserved=0)
    review.validated_review(check_root=True)
    plan=base.sealed_plan(review.EFFECTIVE_PLAN)
    out=tmp_path/'run';out.mkdir()
    review.admit_tcg_preflight(SimpleNamespace(out=out,event=lambda *a,**kw:None),plan,r)
    for name in ['TOOL600_PREFLIGHT.json','BOOT_PREFLIGHT.json','SINGLE_VM_PREFLIGHT.json']:
        gate=base.load(out/name)
        assert gate['passed'] and gate['accepted_current_config_hash']==plan['config_hash']
    base.SAVE(tmp_path/'CLEAN_ALLOWANCE.json',{'status':'claimed'})
    with pytest.raises(ValueError,match='already claimed'):
        review.validated_review(check_root=True)
    assert (review.ORIGINAL_HOME/'CLEAN_ALLOWANCE.json').read_bytes()==original
