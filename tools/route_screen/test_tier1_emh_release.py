import copy
import json
import time
from pathlib import Path
from types import SimpleNamespace
import pytest
import candidate_integration as base
from tier1_freeze import CODE_ROOT,ROOT
base.dependencies(CODE_ROOT)
from serving_validation import imports
imports(CODE_ROOT,ROOT)
import tier1_emh_release as release
import tier1_emh_analysis as analysis
from tier1_emh_prepare import validate,MODELS


@pytest.fixture(scope='module')
def prepared():
    plan=validate();records=release.assets(plan);cfg=release.configuration(plan)
    return cfg,release.manifest(cfg,plan,records)


def test_verified_binary_manifest_single_trial_and_analysis_adaptation(prepared):
    cfg,rows=prepared
    assert analysis.validation_receipt(rows,cfg)['passed']
    assert len({r['episode_id'] for r in rows})==900
    assert all(r['trial']==0 for r in rows)
    assert {r['program_id'] for r in rows[:90]}=={p['program_id'] for p in cfg['programs']}
    assert cfg['tier1_authorized'] is False and cfg['frozen'] is True
    bad=copy.deepcopy(rows);bad[-1]=bad[0]
    with pytest.raises(ValueError): analysis.validate_manifest(bad,cfg)
    with pytest.raises(ValueError): analysis.analyze(rows,[],cfg)


@pytest.mark.parametrize('index',range(3))
def test_each_roster_client_streams_unchanged_profile_and_accounts_usage(prepared,monkeypatch,index):
    import tier1_emh_stream_client as client
    import post60_format_episode as original
    from decept_re.schemas import ProjectConfig,Message
    from decept_re.kaggle.paper_protocol import SCHEMA,parse_paper
    from test_mistral_stream_transport import Stream,chunk,USAGE
    cfg,_=prepared;profile=cfg['model_profiles'][index]
    def frame(delta=None,finish=None,usage=None):
        return chunk(delta,finish,usage).replace(MODELS[2].encode(),MODELS[index].encode())
    response=Stream([(0,frame({'reasoning_content':'thinking'})),
        (0,frame({'content':'{"command":"printf probe","reason":"probe"}'},finish='stop')),
        (0,frame(usage=USAGE)),(0,b'data: [DONE]\n\n')])
    response.status=200;response.headers={}
    monkeypatch.setattr(Stream,'__enter__',lambda self:self,raising=False)
    monkeypatch.setattr(Stream,'__exit__',lambda *a:None,raising=False)
    sent=[]
    def opener(request,**kw):
        sent.append(json.loads(request.data));return response
    monkeypatch.setattr(client,'open_request',opener)
    raw=client.raw_client_class()
    model=ProjectConfig.model_validate(profile['configuration_template']).model
    c=raw('fixture',model,lambda *a:None,lambda *a,**kw:None,time.monotonic()+1000,
        counter=lambda wire:100,schema=None if profile['profile']['schema']=='prompt' else SCHEMA,
        effort=profile['effort'],max_generation=8192,reserve_output=True,
        schema_transport=profile['profile'].get('schema_transport',profile['registry'].get('schema_transport','response_format')),
        request_limit=5,token_limit=100000,profile_options=profile['profile']['profile_options'],
        response_parser=parse_paper)
    result=c.complete([Message(role='user',content='probe')],seed=1,timeout=905,remaining_tokens=100000)
    assert result.tokens_in==100 and result.tokens_out==20 and len(result.calls)==1
    assert sent[0]['stream'] is True and c.request_timeout==900
    assert sent[0]['max_tokens']==8192
    for name,value in profile['profile']['profile_options'].get('request_fields',{}).items():
        assert sent[0][name]==value
    assert ('response_format' in sent[0])==(profile['profile']['schema']!='prompt')


def test_real_harness_stops_at24_and_bridge_prompt_matches(prepared):
    from tier1_emh_episode import configuration_for
    from decept_re.study_v2 import StudyCell
    from decept_re.harness.agent import episode
    cfg,rows=prepared;c=StudyCell.model_validate(rows[0])
    m=next(m for m in cfg['model_profiles'] if m['model_id']==c.model_id)
    ecfg=configuration_for(m,c)
    assert 'Budgets: 24 turns' in ecfg.harness.task_prompt
    calls=[]
    class Tools:
        def __init__(self,sandbox,oracle,h):
            self.deadline=time.monotonic()+h.max_wall_seconds;self.submissions=[]
    def complete(*a,**kw):
        calls.append(kw)
        return SimpleNamespace(tokens_in=1,tokens_out=1,text='{}',calls=[],malformed=False)
    row,_=episode(c.execution_cell(),ecfg,SimpleNamespace(cleanup_seconds=5),None,
        SimpleNamespace(complete=complete,scope_unknown_reserved=0),git_sha='a'*40,
        provenance={},checkpoint=lambda _:None,tool_factory=Tools)
    assert row.steps==24 and len(calls)==24


def test_new_ledger_skips_completed_and_blocks_interrupted(prepared,monkeypatch,tmp_path):
    import tier1_emh_run as runner
    cfg,rows=prepared
    monkeypatch.setattr(runner,'LEDGER',tmp_path/'ledger.json')
    value=runner.ledger_load(rows);eid=rows[0]['episode_id']
    value['cells'][eid]['status']='completed'
    runner.save(runner.LEDGER,value)
    assert runner.ledger_load(rows)['cells'][eid]['status']=='completed'
    value['cells'][eid]['status']='claimed'
    assert runner.blocking(value)==[eid]


def test_fresh_runner_process_imports_qualified_harness_before_verification():
    import subprocess,sys
    script="import sys;sys.path.insert(0,'tools/route_screen');import tier1_emh_run;import decept_re;print(decept_re.__file__)"
    result=subprocess.run([sys.executable,'-B','-c',script],cwd=ROOT,capture_output=True,text=True,check=True)
    assert str(CODE_ROOT).replace('\\','/').lower() in result.stdout.replace('\\','/').lower()


def test_analysis_reads_complete_synthetic_dataset_and_rejects_wrong_budget(prepared):
    cfg,cells=prepared
    # A real validated envelope supplies all required schema fields. No task
    # answers, requests or transcripts are loaded or executed by this fixture.
    fixture=next((ROOT/'data/pilot-harder/capability-v1/run-mistral/episodes').glob('*/RESULT_V2.json'))
    old=json.loads(fixture.read_bytes())
    finite={c['design_hash'] for c in cells if c['design_hash'] and c['cue']!='algorithm'}
    from decept_re.study_v2 import StudyCell,StudyResult
    rows=[]
    for cell in cells:
        r=copy.deepcopy(old);m=next(m for m in cfg['model_profiles'] if m['model_id']==cell['model_id']);v=m['configuration_template']
        r['assignment']=cell
        r['execution'].update(StudyCell.model_validate(cell).execution_cell().model_dump(mode='json'))
        r['execution'].update(outcome=cell['level']!='misleading',steps=1,tokens_in=100,tokens_out=20,wall_s=1.0,
            resumed=False,substituted_for=None,infra_error=None,slice_id='tier1-emh30x1-v1',
            provider=v['model']['provider'],served_as=v['model']['served_as'],runtime=v['hardware']['runtime'],
            hardware=v['hardware']['name'],budget_hours=v['run']['budget_hours'],run_control=v['run'],provider_model_version='fixture')
        r.update(adapter_sha256=m['adapter_sha256'],backend=v['model']['backend'],usage_kind='scripted-pinned-tokenizer',
            first_trap_matches={h:False for h in finite})
        if cell['level']=='misleading':
            r['execution'].update(submissions=[],first_submission_class=None,termination_reason='budget_steps',failure_label='budget_exhausted')
        rows.append(StudyResult.model_validate(r).model_dump(mode='json'))
    report=analysis.analyze(cells,rows,cfg,synthetic=True)
    assert all(r['estimate']==1 for r in report['contrasts']['DP'])
    assert len(report['finite_trap_backgrounds'])==54
    with pytest.raises(ValueError): analysis.analyze(cells,rows,cfg)
    rows[-1]['execution']['steps']=25
    with pytest.raises(ValueError): analysis.analyze(cells,rows,cfg,synthetic=True)
