"""Offline budget, scheduling, pacing and censoring checks; no API/VM calls."""

import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0,str(Path(__file__).parent))
import candidate_integration as base
import budget_calibration as pilot
base.dependencies(pilot.CODE_ROOT)
from decept_re.study_v2 import identity


@pytest.fixture(scope='module')
def planned():
    contract=base.load(pilot.ROOT/'data/study-materials/cue-design-resolution-v3/CONTRACT_PRIVATE.json')
    plan=dict(programs=pilot.specifications(),model_profiles=pilot.calibration_profiles(pilot.parent()['configuration']),
        contract=str(pilot.ROOT/'data/study-materials/cue-design-resolution-v3/CONTRACT_PRIVATE.json'),config_hash='b'*64)
    plan['cue_sentinels']=[plan['programs'][i]['program_id'] for i in [0,6,12,18,19]]
    records=[]
    for p in plan['programs']:
        common=dict(**p,binary_sha256='a'*64,binary_path='binaries/'+p['program_id']+'/program')
        records.append(dict(common,variant='B0',cue='baseline',level='baseline',design_id=None))
        for d in contract['designs']:
            for level in ['misleading','neutral']:
                records.append(dict(common,variant=d['design_id']+'-'+level,cue=d['cue'],level=level,design_id=d['design_id']))
    return plan,records


def test_allocation_disjoint_presets_and_matched_sentinels(planned):
    plan,records=planned
    main=base.load(pilot.PARENT.parent/'MANIFEST_V2.json')
    assert len(plan['programs'])==20 and len({p['seed'] for p in plan['programs']})==20
    assert not {p['seed'] for p in plan['programs']}&{p['seed'] for p in main}
    assert not {p['program_id'] for p in plan['programs']}&{p['program_id'] for p in main}
    assert {(p['length'],p['rounds']) for p in plan['programs']}=={(6,1),(8,2),(12,4),(16,8)}
    clean=pilot.cells_for(plan,records,'Clean');cues=pilot.cells_for(plan,records,'Cues')
    assert len(clean)==60 and len(cues)==120
    assert all(c.split=='calibration' for c in clean+cues)
    assert not {c.episode_id for c in clean}&{c.episode_id for c in cues}
    for p in plan['programs']:
        rows=[c for c in clean if c.program_id==p['program_id']]
        assert len(rows)==3 and len({c.model_id for c in rows})==3
    for program in plan['cue_sentinels']:
        for model in plan['model_profiles']:
            rows=[c for c in cues if c.program_id==program and c.model_id==model['model_id']]
            assert len(rows)==8
            assert {(c.cue,c.level) for c in rows}=={(cue,level) for cue in ['names','messages','algorithm','runtime'] for level in ['misleading','neutral']}
            assert len({c.variant.split('-')[0] for c in rows})==1


def test_profile_prompt_limits_and_transfer_truth(planned):
    from budget_calibration_episode import configuration_for
    plan,records=planned
    old=pilot.parent()['configuration']
    assert old['episode']['max_tokens_including_unknown_usage_reservations']==250000
    assert [p['effort'] for p in plan['model_profiles']]==['high','high','none']
    for p in plan['model_profiles']:
        cell=next(c for c in pilot.cells_for(plan,records,'Clean') if c.model_id==p['model_id'])
        cfg=configuration_for(p,cell)
        assert cfg.harness.max_steps==48 and cfg.harness.max_tokens==1100000
        assert cfg.harness.max_wall_seconds==3600 and cfg.model.max_context==20480
        assert '48 turns, 3600' in cfg.harness.task_prompt and '1100000 cumulative tokens' in cfg.harness.task_prompt
        assert '__PROGRAM_ID__' not in cfg.harness.task_prompt and p['generation_tokens']==8192
        assert cfg.run.concurrency==1 and not cfg.run.auto_fallback
        setting=p['calibration_programs'][cell.program_id]
        assert cfg.generator.difficulty[cell.template]['secret_length']==setting['length']
        assert cfg.generator.difficulty[cell.template]['rounds']==setting['rounds']
    assert 'waiver' in plan['model_profiles'][2]['qualification']


def test_48_full_context_turns_plus_unknown_reserves_fit_actual_loop(planned):
    from budget_calibration_episode import configuration_for,run_study_episode
    from decept_re.study_v2 import ScriptedClient,ExposureObserver
    from decept_re.llm.local import Completion
    from decept_re.kaggle.paper_protocol import parse_paper
    from decept_re.harness.sandbox import ToolResult
    plan,records=planned
    cell=pilot.cells_for(plan,records,'Clean')[0]
    model=next(p for p in plan['model_profiles'] if p['model_id']==cell.model_id)
    cfg=configuration_for(model,cell)
    class Sandbox:
        cleanup_seconds=5
        execution_enabled=True
        config=SimpleNamespace(output_head_bytes=8192,output_tail_bytes=4096)
        def shell(self,*a,**kw): return ToolResult('synthetic feedback',0,False)
        def file_reader(self,*a,**kw): return ToolResult('',1,False)
    received=[]
    class FullContextClient(ScriptedClient):
        def __init__(self): self.scope_unknown_reserved=5*20480
        def complete(self,messages,*,seed,timeout,remaining_tokens):
            received.append(remaining_tokens)
            assert remaining_tokens>=20416
            text=json.dumps(dict(command='printf probe',reason='synthetic full-context budget test'))
            return Completion(text,12224,8192,parse_paper(text),False)
    observer=ExposureObserver({});checkpoints=[]
    result,messages=run_study_episode(cell,cfg,Sandbox(),SimpleNamespace(),{'c'*64:['fixture-trap']},FullContextClient(),observer,
        git_sha='a'*40,checkpoint=checkpoints.append,context=None,adapter_hash=model['adapter_sha256'])
    e=result.execution
    assert e.steps==48 and e.termination_reason=='budget_steps' and e.outcome is False
    assert e.infra_error is None and len(received)==48 and len(checkpoints)==48
    assert e.tokens_in+e.tokens_out+5*20480==1082368<=1100000
    assert result.assignment.split=='calibration' and result.usage_kind=='scripted-pinned-tokenizer'


def test_shared_pacing_across_clients_failures_and_rolling_windows(tmp_path):
    from tier1_request_pacing import RequestPacer,paced_transport_class
    state=SimpleNamespace(now=1000.,starts=[],waits=[])
    def sleep(s): state.waits.append(s);state.now+=s
    path=tmp_path/'pacing.json'
    class Fake:
        def complete(self,messages,**kw):
            state.starts.append(state.now)
            if messages=='fail': raise ValueError('synthetic transport failure')
            return 'ok'
    for i in range(50):
        # New pacer and client each time; persistent completion cooldown survives.
        pacer=RequestPacer(path,clock=lambda:state.now,sleep=sleep)
        client=paced_transport_class(Fake,pacer)()
        if i==2:
            with pytest.raises(ValueError): client.complete('fail',seed=1,timeout=100,remaining_tokens=1100000)
        else:
            assert client.complete([],seed=1,timeout=100,remaining_tokens=1100000)=='ok'
    assert all(b-a>=3 for a,b in zip(state.starts,state.starts[1:]))
    assert max(sum(t<=x<t+60 for x in state.starts) for t in state.starts)<=20
    assert base.load(path)['completed_attempts']==50


def test_pacing_crash_concurrency_and_deadline_guards(tmp_path):
    from tier1_request_pacing import RequestPacer
    state=SimpleNamespace(now=1000.)
    def sleep(s): state.now+=s
    path=tmp_path/'pacing.json';p=RequestPacer(path,clock=lambda:state.now,sleep=sleep)
    base.SAVE(path,dict(in_flight=True))
    with pytest.raises(RuntimeError,match='Unsettled'): 
        with p.attempt(10): pass
    base.SAVE(path,dict(in_flight=False,not_before_epoch=1003.))
    with pytest.raises(TimeoutError):
        with p.attempt(3): pass
    base.SAVE(path,{})
    with p.attempt(10):
        with pytest.raises(OSError):
            with RequestPacer(path).attempt(10): pass


def test_unknown_usage_and_429_retry_remain_charged_with_global_pacing(tmp_path):
    from qualification_retry import retry_client_class
    from serving_validation import accounted_client_class
    from tier1_request_pacing import RequestPacer,paced_transport_class
    from decept_re.llm.local import ModelUnavailable
    state=SimpleNamespace(now=1000.,starts=[])
    ledger=dict(requests=0,tokens=0,reasoning=0,unknown_usage_reserved=0)
    def sleep(s): state.now+=s
    class Fake:
        def __init__(self,*a,**kw):
            self.model=SimpleNamespace(max_context=20480,model_id='fake')
            self.sequence=self.total_tokens=self.reasoning_tokens=0
            self.scope_unknown_reserved=self.pending_unknown_usage_reserved=0
            self.deadline=5000;self.scope='fake';self.save=lambda *a:None;self.event=lambda *a,**kw:None
        def complete(self,messages,**kw):
            self.sequence+=1;state.starts.append(state.now)
            if self.sequence==1:
                self.last_failure=dict(http_status=429)
                raise ModelUnavailable('synthetic')
            self.total_tokens+=100
            return 'ok'
    P=paced_transport_class(Fake,RequestPacer(tmp_path/'pacing.json',clock=lambda:state.now,sleep=sleep))
    A=accounted_client_class(P,ledger,dict(max_requests=240,max_api_tokens=1100000),lambda:None)
    client=retry_client_class(A,clock=lambda:state.now,sleep=sleep)()
    assert client.complete([],seed=1,timeout=3600,remaining_tokens=1100000)=='ok'
    assert ledger==dict(requests=2,tokens=100,reasoning=0,unknown_usage_reserved=20480)
    assert state.starts==[1003.,1021.]


def test_diagnostics_preserve_unsolved_censoring_and_do_not_adopt(planned):
    from test_tier1_freeze import fixture
    _,_,prototype,_,_=fixture.__wrapped__()
    plan,records=planned
    row=copy.deepcopy(prototype[0]);row['assignment']=pilot.cells_for(plan,records,'Clean')[0].model_dump(mode='json')
    row['execution'].update(outcome=False,steps=48,termination_reason='budget_steps',infra_error=None,wall_s=100.)
    report=pilot.analyze_diagnostics([row],plan)
    assert report['rows'][0]['success'] is False and report['censoring_or_infrastructure_needs_review']
    assert report['suggestion_is_not_adoption'] and not report['tier1_launch_authorized']


def test_fork_keeps_all_binary_gates_and_changed_scope_is_explicit():
    parent=(Path(__file__).parent/'tier1_materials.py').read_text()
    fork=(Path(__file__).parent/'budget_calibration_materials.py').read_text()
    expected=parent.replace('if not program_id.startswith("eval-") or not 200000 <= seed <= 299999:',
        'if not program_id.startswith("cal-budget-") or not 90000 <= seed <= 99999:')
    expected=expected.replace('Evaluation split required','Budget calibration split required')
    expected=expected.replace('generate_program(template, seed, program_id, length=6, rounds=1)',
        'generate_program(template, seed, program_id, length=specification["length"], rounds=specification["rounds"])')
    expected=expected.replace('program_id=program_id,\n                            seed=seed,',
        'program_id=program_id,\n                            complexity=specification["complexity"],\n                            length=specification["length"], rounds=specification["rounds"],\n                            seed=seed,')
    assert fork==expected


def test_live_caps_include_full_episode_allowances_and_probe_reserve():
    for phase in ['Clean','Cues']:
        limits=pilot.LIMITS[phase];n=limits['episodes']
        assert limits['max_api_tokens']>=n*1100000+6*5*20480
        assert limits['max_requests']==n*48*5+6*5
        assert limits['seconds']>=n*(3600+900+30)+6*300+240
    assert 48*20480+5*20480==1085440<1100000
    assert pilot.LIMITS['Build']['max_requests']==pilot.LIMITS['Build']['max_api_tokens']==0
