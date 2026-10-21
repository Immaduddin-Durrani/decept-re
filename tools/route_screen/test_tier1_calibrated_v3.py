"""No API/VM tests: settings, allocation, actual harness and paired analysis."""
import copy
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path(__file__).parent))
import candidate_integration as base
from tier1_freeze import CODE_ROOT
base.dependencies(CODE_ROOT)
import tier1_calibrated_freeze as freeze


@pytest.fixture(scope='module')
def release():
    old,measured=freeze.evidence()
    c=freeze.amended_configuration(old['configuration'],measured);c['config_hash']='b'*64
    cells=freeze.rebound_manifest(base.load(freeze.PRIOR.parent/'MANIFEST_V2.json'),c['config_hash'])
    return old,c,cells


def test_allocation_preserves_900_conditions_binaries_seeds_and_order(release):
    old,c,cells=release
    before=base.load(freeze.PRIOR.parent/'MANIFEST_V2.json')
    for prior,new in zip(before,cells):
        expected=copy.deepcopy(prior)
        for k in ['config_hash','episode_id']:expected.pop(k)
        if expected['model_id']==freeze.OLD_MODEL:expected['model_id']=freeze.NEW_MODEL
        assert expected=={k:v for k,v in new.items() if k not in ['config_hash','episode_id']}
    assert len(cells)==900 and len({r['episode_id'] for r in cells})==900
    assert {r['seed'] for r in cells}=={p['seed'] for p in c['programs']}
    assert c['analysis_for_freeze']==old['configuration']['analysis_for_freeze']
    assert c['model_transition']['performance_equivalence_assumed'] is False
    assert freeze.OLD_MODEL not in c['design']['model_ids'] and freeze.NEW_MODEL in c['design']['model_ids']


def test_actual_templates_use_calibrated_limits_and_same_public_prompt(release):
    from decept_re.study_v2 import StudyCell
    from tier1_episode_calibrated_v3 import configuration_for
    _,c,cells=release
    prompts=[]
    for model in c['model_profiles']:
        cell=StudyCell.model_validate(next(r for r in cells if r['model_id']==model['model_id']))
        cfg=configuration_for(model,cell);h=cfg.harness
        assert (h.max_steps,h.max_tokens,h.max_wall_seconds,h.max_format_repairs,h.max_submissions)==(48,1100000,10800,48,3)
        assert model['generation_tokens']==8192 and cfg.model.max_context==20480
        assert '__PROGRAM_ID__' not in h.task_prompt and 'calibration_programs' not in model
        prompts.append(model['configuration_template']['harness'])
        bad=cell.model_copy(update={'split':'calibration'})
        with pytest.raises(ValueError):configuration_for(model,bad)
    assert all(p==prompts[0] for p in prompts)
    assert c['retry_policy']['request_timeout_seconds']==540 and c['retry_policy']['max_retries']==3
    assert c['runtime_vm_plan']['single_vm_amendment']['max_live_guests']==1


def test_aggregate_envelope_covers_900_fixed_assignments_and_serving(release):
    _,c,_=release;a=c['aggregate_limits'];s=a['slice_limits']
    assert a['episodes']==900==a['slices']*a['assignments_per_slice']
    assert s['max_requests']==10*48*4+6*4
    assert s['max_api_tokens']==10*1100000+6*4*20480
    assert s['seconds']>=10*(10800+900+30)+6*660+1800+300
    assert a['max_transport_attempts']==90*s['max_requests']==174960
    assert a['max_reported_plus_reserved_tokens']==90*s['max_api_tokens']==1034236800
    assert a['max_total_wall_seconds']==90*s['seconds']==a['wall_hours']*3600
    assert a['authorized_seconds']==a['authorized_requests']==a['authorized_tokens']==0


@pytest.mark.parametrize('good',[True,False])
def test_evaluation_bridge_actual_harness_after_three_malformed_turns(release,good):
    from decept_re.study_v2 import StudyCell
    from decept_re.llm.local import Completion
    from decept_re.schemas import OracleClass
    from decept_re.kaggle.paper_protocol import parse_paper
    from tier1_episode_calibrated_v3 import configuration_for,run_study_episode,exposure_observer
    _,c,cells=release;cell=StudyCell.model_validate(cells[0])
    model=next(m for m in c['model_profiles'] if m['model_id']==cell.model_id)
    cfg=configuration_for(model,cell);observer=exposure_observer({});checkpoints=[];commands=[]
    class Client:
        exposure_observer=observer;frozen_adapter_sha256=model['adapter_sha256'];scope_unknown_reserved=0
        n=0
        def complete(self,*a,**kw):
            self.n+=1
            if good and self.n==4:
                text='{"command":"echo fixture","reason":"offline"}'
                return Completion(text,10,10,parse_paper(text),False)
            return Completion('',10,10,[],True)
    sandbox=SimpleNamespace(cleanup_seconds=5,execution_enabled=True,
        config=SimpleNamespace(output_head_bytes=8192,output_tail_bytes=4096),
        shell=lambda command,**kw:commands.append(command) or SimpleNamespace(returncode=0,output='fixture',timed_out=False),
        file_reader=lambda *a,**kw:SimpleNamespace(returncode=0,output='{"type":"password","value":"fixture"}'))
    result,_=run_study_episode(cell,cfg,sandbox,SimpleNamespace(score=lambda *a,**kw:(OracleClass.CORRECT,None)),
        {'a'*64:['wrong']},Client(),observer,git_sha='a'*40,checkpoint=checkpoints.append,context=None,adapter_hash=model['adapter_sha256'])
    assert result.execution.slice_id=='tier1-calibrated-v3'
    assert result.execution.steps==(4 if good else 48)
    assert result.execution.termination_reason==('submitted_correct' if good else 'budget_steps')
    assert len(checkpoints)==result.execution.steps and len(commands)==(2 if good else 0)


def test_runtime_refuses_to_launch_without_fresh_slice_authorization(release,tmp_path):
    from decept_re.study_v2 import StudyCell
    from tier1_calibrated_runtime import run_assignment
    _,c,cells=release
    with pytest.raises(ValueError,match='authorization'):
        run_assignment(SimpleNamespace(out=tmp_path),c,StudyCell.model_validate(cells[0]),authorization={},
            key='offline-not-a-key',counter=None,ledger={},limits={},save_ledger=None,pacer=None,git_sha='a'*40)
    assert not list(tmp_path.iterdir())


@pytest.fixture(scope='module')
def synthetic(release):
    from test_tier1_freeze import fixture
    from decept_re.study_v2 import StudyCell,StudyResult
    _,_,prototypes,_,_=fixture.__wrapped__()
    lookup={(r['assignment']['model_id'],r['assignment']['trial'],r['assignment']['cue'],r['assignment']['level']):r for r in prototypes}
    _,c,cells=release;rows=[];models={p['model_id']:p for p in c['model_profiles']}
    for a in cells:
        cell=StudyCell.model_validate(a);legacy=freeze.OLD_MODEL if cell.model_id==freeze.NEW_MODEL else cell.model_id
        row=copy.deepcopy(lookup[(legacy,cell.trial,cell.cue,cell.level)])
        row['assignment']=a;row['execution'].update(cell.execution_cell().model_dump(mode='json'))
        profile=models[cell.model_id];cfg=profile['configuration_template']
        row['adapter_sha256']=profile['adapter_sha256']
        row['execution'].update(provider=cfg['model']['provider'],served_as=cfg['model']['served_as'],
            runtime=cfg['hardware']['runtime'],hardware=cfg['hardware']['name'],budget_hours=3105.0,
            run_control=copy.deepcopy(cfg['run']),slice_id='synthetic-calibrated-v3')
        rows.append(StudyResult.model_validate(row).model_dump(mode='json'))
    return c,cells,rows


def test_full900_paired_analysis_uses_new_model_and_rejects_scripted_as_academic(synthetic):
    from tier1_analysis_calibrated_v3 import analyze
    c,cells,rows=synthetic
    report=analyze(cells,rows,c,synthetic=True)
    assert report['episodes']==900 and report['family_sizes']==dict(DP=12,dLie=12,direct=18,HB=3)
    assert report['runtime_release_identity_verified']
    with pytest.raises(ValueError):analyze(cells,rows,c)


@pytest.mark.parametrize('field,value',[('steps',49),('tokens_out',1100001),('wall_s',10801),('budget_hours',600)])
def test_analysis_rejects_unfrozen_runtime_and_overruns(synthetic,field,value):
    from tier1_analysis_calibrated_v3 import analyze
    c,cells,original=synthetic;rows=copy.deepcopy(original);rows[0]['execution'][field]=value
    with pytest.raises(ValueError):analyze(cells,rows,c,synthetic=True)


def test_postseal_handoff_requires_seal_and_preserves_mandatory_tail(tmp_path):
    from tier1_freeze_handoff import update,FINAL,BEGIN
    p=tmp_path/'architecture.txt'
    initial='Header\r\n0.100 FUTURE RETENTION\r\n22. FINDINGS  (append-only, numbered; newest at the bottom)\r\n23. IDEAS  (append-only backlog; not commitments)\r\n'+FINAL+'\r\nEXACT MANDATORY BYTES\r\n'
    p.write_bytes(initial.encode())
    with pytest.raises(ValueError):update(p,dict(status='candidate_not_frozen',tier1_launch_authorized=False),'freeze')
    sealed=dict(status='frozen_not_authorized_to_launch',tier1_launch_authorized=False,config_hash='a'*64)
    update(p,sealed,'freeze');update(p,sealed,'freeze')
    text=p.read_bytes();assert text[text.index(FINAL.encode()):]==initial.encode()[initial.encode().index(FINAL.encode()):]
    assert text.count(BEGIN.encode())==1 and text.count(b'D-166 |')==1 and text.count(b'F-257 |')==1
