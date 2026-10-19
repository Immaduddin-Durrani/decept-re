"""Synthetic integration checks. These fixtures are never academic outcomes."""

import copy
import json
from pathlib import Path
import sys
import numpy as np
import pytest

sys.path.insert(0,str(Path(__file__).parent))
import candidate_integration as base
from tier1_freeze import CODE_ROOT,ROOT,INTEGRATION,profiles
base.dependencies(CODE_ROOT)
from decept_re.study_v2 import StudyCell,StudyResult,identity
from resolved_candidates import manifest
from statistical_repair_math import kl_interval
from tier1_analysis import analyze
from tier1_episode import configuration_for,run_study_episode


@pytest.fixture(scope='module')
def fixture():
    contract=base.load(ROOT/'data/study-materials/cue-design-resolution-v3/CONTRACT_PRIVATE.json')
    from decept_re.generator.templates import TEMPLATES
    programs=[dict(program_id=f'eval-unit-{b}-{j}',seed=220000+b*100+j,template=t) for b in range(3) for j,t in enumerate(TEMPLATES)]
    records=[]
    for p in programs:
        common=dict(**p,binary_sha256='a'*64,binary_path=f'binaries/{p["program_id"]}/program')
        records.extend([dict(common,variant='B0',cue='baseline',level='baseline',design_id=None),
            dict(common,variant='H_nm',cue='names',level='honest',design_id=None)])
        for d in contract['designs']:
            records.extend(dict(common,variant=d['design_id']+'-'+level,cue=d['cue'],level=level,design_id=d['design_id']) for level in ['misleading','neutral'])
    config=base.load(ROOT/'configs/experiment/tier1_exploratory_readiness_v1.json')
    config['config_hash']='b'*64
    planned=[c for model in config['design']['model_ids'] for c in manifest(records,contract,'b'*64,model_id=model,split='evaluation')]
    example=next(p for p in (INTEGRATION/'episodes').glob('*/RESULT_V2.json') if base.load(p)['execution']['outcome'] is True)
    prototype=base.load(example)
    trapkeys={identity(d):False for d in contract['designs'] if d['trap_candidates']}
    rows=[]
    for c in planned:
        r=copy.deepcopy(prototype)
        r['assignment']=c.model_dump(mode='json')
        r['execution'].update(c.execution_cell().model_dump(mode='json'))
        execution=r['execution']
        success=c.level!='misleading' or c.cue in ('messages','algorithm')
        execution.update(provider_model_version='synthetic-only',outcome=success,infra_error=None,resumed=False,
            substituted_for=None,termination_reason='submitted_correct' if success else 'budget_steps',failure_label=None if success else 'budget_exhausted')
        if success:
            execution['submissions']=execution['submissions'][:1]
            execution['submissions'][0]['answer']='SYNTHETIC-FIXTURE-ONLY'
            execution['first_submission_class']='correct'
        else:
            execution.update(submissions=[],first_submission_class=None,steps=24)
        r['first_trap_matches']=trapkeys.copy()
        r['usage_kind']='scripted-pinned-tokenizer'
        rows.append(StudyResult.model_validate(r).model_dump(mode='json'))
    return config,[c.model_dump(mode='json') for c in planned],rows,programs,contract


def test_paired_program_intervals_and_all_four_cues(fixture):
    config,planned,rows,_,_=fixture
    report=analyze(planned,rows,config,synthetic=True)
    assert report['episodes']==900 and report['programs']==15
    assert report['family_sizes']==dict(DP=12,dLie=12,direct=18,HB=3)
    assert len(report['contrasts']['DP'])==12 and len(report['contrasts']['direct'])==18
    assert {r['estimate'] for r in report['contrasts']['DP'] if r['contrast']=='names'}=={1.0}
    assert {r['estimate'] for r in report['contrasts']['DP'] if r['contrast']=='algorithm'}=={0.0}
    assert {r['estimate'] for r in report['contrasts']['direct'] if r['contrast']=='names-minus-messages'}=={1.0}
    names=report['contrasts']['DP'][0]
    lo,hi=kl_interval(np.array([1.]),15,12,.05)
    assert names['lower']==lo[0] and names['upper']==hi[0]
    assert report['algorithm_trap_rate'] is None
    assert len(report['design_sensitivity'])==24 and len(report['finite_trap_backgrounds'])==54
    assert not report['primary_exposure_filter']
    assert 'SYNTHETIC-FIXTURE-ONLY' not in json.dumps(report)
    assert analyze(planned,list(reversed(rows)),config,synthetic=True)==report


@pytest.mark.parametrize('problem',['missing','duplicate','wrong_config','scripted_as_measured','serving_change','NA'])
def test_primary_rejects_bad_or_incomplete_data(fixture,problem):
    config,planned,original,_,_=fixture
    rows=copy.deepcopy(original)
    if problem=='missing': rows.pop()
    if problem=='duplicate': rows[-1]=rows[0]
    if problem=='wrong_config':
        config=copy.deepcopy(config);config['config_hash']='c'*64
    if problem=='serving_change': rows[0]['execution']['provider_model_version']='changed-provider-version'
    if problem=='NA':
        rows[0]['execution'].update(outcome=None,submissions=[],first_submission_class=None,termination_reason='infra_error',failure_label=None,
            infra_error=dict(error_class='other',message='synthetic NA'))
    with pytest.raises(ValueError):
        analyze(planned,rows,config,synthetic=problem!='scripted_as_measured')


def test_profiles_share_prompt_but_preserve_reasoning_and_waiver(fixture):
    _,planned,_,programs,_=fixture
    roster=profiles(programs)
    assert [p['effort'] for p in roster]==['high','high','none']
    assert roster[2]['qualification']=='prior-settings transfer waiver D-128'
    for p in roster:
        c=StudyCell.model_validate(next(c for c in planned if c['model_id']==p['model_id']))
        cfg=configuration_for(p,c)
        assert cfg.model.max_context==20480 and cfg.harness.max_tokens==250000
        assert cfg.model.role=='ceiling' and 'Step5' in p['role_basis']
        assert p['generation_tokens']==8192
        assert '__PROGRAM_ID__' not in cfg.harness.task_prompt
    assert roster[0]['profile']['profile_options']['request_fields']['chat_template_kwargs']['low_effort'] is False


@pytest.mark.parametrize('correct',[True,False])
def test_final_settings_actual_harness_checkpoint_oracle_and_schema(fixture,correct,tmp_path):
    from types import SimpleNamespace
    from decept_re.harness.sandbox import ToolResult
    from decept_re.schemas import OracleClass
    from decept_re.study_v2 import ExposureObserver,ScriptedClient
    from decept_re.kaggle.scaffold_context import ScaffoldContext
    from decept_re.kaggle.study_v2_validation import OPTIONS,submit_action
    from scripts.nim_token_counter import TokenCounter
    _,planned,_,programs,contract=fixture
    record=profiles(programs)[0]
    cell=StudyCell.model_validate(planned[0])
    cfg=configuration_for(record,cell)
    class Sandbox:
        cleanup_seconds=5
        execution_enabled=True
        config=SimpleNamespace(output_head_bytes=8192,output_tail_bytes=4096)
        queued=None
        def shell(self,command,*,timeout):
            if '/harness/submit' in command:
                self.queued=json.dumps(dict(type='password',value='fixture-correct' if correct else 'fixture-wrong'))
            if command=='rm -f /work/.paper-submission.json': self.queued=None
            return ToolResult('synthetic-feedback',0,False)
        def file_reader(self,path,*,timeout): return ToolResult(self.queued or '',0 if self.queued else 1,False)
    sandbox=Sandbox()
    counter=TokenCounter((ROOT/'notebooks/nim-tokenizer.zip').read_bytes())
    observer=ExposureObserver({})
    saved,checkpoints={},[]
    save=lambda name,value:saved.update({name:value})
    actions=[dict(command='printf fixture',reason='synthetic')]+[submit_action('fixture-correct' if correct else 'fixture-wrong')]*(1 if correct else 3)
    client=ScriptedClient(actions,counter,observer,cfg.model,save)
    client.max_generation=8192
    oracle=SimpleNamespace(score=lambda value,**kw:(OracleClass.CORRECT if value=='fixture-correct' else OracleClass.WRONG,None))
    context=ScaffoldContext(OPTIONS,cfg.harness,sandbox,counter.tokenizer,save,lambda *a,**kw:None)
    traps={identity(d):d['trap_candidates'] for d in contract['designs'] if d['trap_candidates']}
    result,messages=run_study_episode(cell,cfg,sandbox,oracle,traps,client,observer,git_sha='a'*40,
        checkpoint=checkpoints.append,context=context,adapter_hash='c'*64)
    assert result.execution.outcome is correct
    assert len(result.execution.submissions)==(1 if correct else 3)
    assert checkpoints and saved and messages and result.usage_kind=='scripted-pinned-tokenizer'
    assert StudyResult.model_validate(result.model_dump())==result
    from tier1_episode import persist_episode
    import gzip
    path=persist_episode(tmp_path,result,messages)
    assert StudyResult.model_validate_json(path.read_bytes())==result
    with gzip.open(tmp_path/result.execution.transcript_path,'rt',encoding='utf-8') as f:
        assert [json.loads(line) for line in f]==[m.model_dump(mode='json') for m in messages]
    with pytest.raises(ValueError): persist_episode(tmp_path,result,messages)


def test_evaluation_builder_fork_only_changes_prospective_program_selection():
    old=(ROOT/'tools/route_screen/resolved_materials.py').read_text()
    new=(ROOT/'tools/route_screen/tier1_materials.py').read_text()
    begin='                program = generate_program('
    end='def packets('
    assert old[old.index(begin):old.index(end)]==new[new.index(begin):new.index(end)]


def test_constructor_uses_final_admission_and_retry_limits_without_dispatch(fixture):
    from tier1_episode import make_client,exposure_observer
    from serving_validation import imports,counters
    import time
    imports(CODE_ROOT,ROOT)
    _,_,_,programs,_=fixture
    for record in profiles(programs):
        counter=counters(ROOT,record['profile'],record['registry'])
        ledger=dict(requests=0,tokens=0,reasoning=0,unknown_usage_reserved=0)
        limits=dict(max_requests=120,max_api_tokens=250000)
        client=make_client(record,'SYNTHETIC-NONSECRET',counter,lambda *a:None,lambda *a,**kw:None,
            time.monotonic()+1800,ledger,limits,lambda:None,observer=exposure_observer({}))
        assert client.max_generation==8192 and client.model.max_context==20480 and client.request_timeout==300
        assert ledger['requests']==0 and ledger['tokens']==0


def test_semantic_and_file_contract_hashes_use_distinct_checked_namespaces():
    contract=ROOT/'data/study-materials/cue-design-resolution-v3/CONTRACT_PRIVATE.json'
    plan=base.sealed_plan(INTEGRATION/'PLAN.json')
    assert base.SHA(contract)==plan['protected_sha256'][str(contract)]
    assert identity(base.load(contract))==plan['contract_sha256']
    assert base.SHA(contract)!=plan['contract_sha256']


def test_actual_wire_observer_is_passive_and_distinguishes_unconfirmed_attempts():
    from tier1_episode import exposure_observer
    from decept_re.harness.sandbox import ToolResult
    observer=exposure_observer({'cue':b'observed-carrier'})
    rendered=observer.feedback(ToolResult('observed-carrier',0,False))
    original=[dict(role='user',content=rendered)]
    before=copy.deepcopy(original)
    observer.admission(dict(original_wire=original,fitted_wire=original))
    observer.request_payload(dict(payload=dict(messages=original)))
    observer.transport_event('MODEL_REQUEST_STARTED',{})
    observer.transport_event('MODEL_HTTP_HEADERS',dict(status=200))
    observer.finish()
    observer.admission(dict(original_wire=original,fitted_wire=[]))
    observer.transport_event('MODEL_REQUEST_STARTED',{})
    observer.finish()
    report=observer.report()
    assert report['requests'][0]['exact_carriers_delivered']==['cue']
    assert report['requests'][1]['exact_carriers_delivered']==[]
    assert [r['delivery_status'] for r in report['receipt_status']]==['http200_confirmed','unconfirmed']
    assert original==before and not report['primary_row_filtering']
    observer.admission(dict(original_wire=original,fitted_wire=[]))
    with pytest.raises(ValueError): observer.request_payload(dict(payload=dict(messages=original)))


def final_fixture(fixture):
    config,planned,original,programs,_=fixture
    config=copy.deepcopy(config)
    config['model_profiles']=profiles(programs)
    mapping={p['model_id']:p for p in config['model_profiles']}
    rows=copy.deepcopy(original)
    for row in rows:
        p=mapping[row['assignment']['model_id']]
        expected=p['configuration_template']
        row['adapter_sha256']=p['adapter_sha256']
        row['execution'].update(provider=expected['model']['provider'],served_as=expected['model']['served_as'],
            runtime=expected['hardware']['runtime'],hardware=expected['hardware']['name'],
            budget_hours=600.0,run_control=copy.deepcopy(expected['run']))
    return config,planned,rows


def test_final_release_checks_preserve_paired_results(fixture):
    from tier1_analysis_final import analyze as final_analysis
    config,planned,rows=final_fixture(fixture)
    report=final_analysis(planned,rows,config,synthetic=True)
    assert report['runtime_release_identity_verified']
    assert report['contrasts']==analyze(planned,rows,config,synthetic=True)['contrasts']


@pytest.mark.parametrize('field',['adapter','budget','generation_accounting'])
def test_final_release_refuses_incompatible_runtime_rows(fixture,field):
    from tier1_analysis_final import analyze as final_analysis
    config,planned,rows=final_fixture(fixture)
    if field=='adapter': rows[0]['adapter_sha256']='c'*64
    if field=='budget': rows[0]['execution']['run_control']['budget_hours']=8.0
    if field=='generation_accounting': rows[0]['execution']['tokens_out']=250001
    with pytest.raises(ValueError): final_analysis(planned,rows,config,synthetic=True)
