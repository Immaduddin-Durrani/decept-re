import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest

from decept_re.generator.templates import TEMPLATES
from decept_re.kaggle.local_linux import local_plans
from decept_re.kaggle.nim_matrix import Suite
from decept_re.kaggle.scaffold_context import ScaffoldContext, NOTES_POLICY
from decept_re.kaggle.scaffold_transfer import child_settings, validate
from decept_re.schemas import Message, ProjectConfig

ROOT = Path(__file__).resolve().parents[1]


def settings():
    data = json.loads((ROOT/'configs/nim_scaffold_comparison.json').read_bytes())
    data.pop('fresh_task')
    profile = copy.deepcopy(data['profiles'][3])
    profile.update(id='c3-reference',trial=0)
    data.update(profiles=[profile,{**copy.deepcopy(profile),'id':'c3-scheduled',
                                  'notes_schedule':'required-every-3-v1'}],
                output='data/nim-local-linux/notes-transfer-v1',version='notes-transfer-v1')
    return data


def task(index=0):
    return dict(program_id=f'cal-notes-{index+1:03d}',seed=90751,template=TEMPLATES[index],
        length=6,rounds=1,optimization='-O2',path=f'data/nim-local-linux/scaffold-transfer-assets-v1/binaries/cal-notes-{index+1:03d}/program',
        sha256=hashlib.sha256(b'ELF').hexdigest())


def test_family_plans_have_true_template_identity_and_only_scheduled_prompt_changes():
    data = settings()
    suite_data = json.loads((ROOT/'configs/nim_easy_positive.json').read_bytes())
    suite_data['easy'].update(program_id=task()['program_id'],seed=90751)
    suite = Suite.model_validate(suite_data)
    registry = json.loads((ROOT/'configs/nim_matrix_models.json').read_bytes())
    with zipfile.ZipFile(ROOT/'notebooks/qwen14-portable-bundle.zip') as archive:
        baseline = json.loads(archive.read('baseline_config.json'))
    identities = set()
    for index in range(5):
        child = child_settings({**data,'binary_tasks':[task(i) for i in range(5)]}, task(index),index)
        suite = suite.model_copy(update={'easy':suite.easy.model_copy(update={'program_id':task(index)['program_id']})})
        _,_,plans = local_plans(child,baseline,suite,registry,{'binary':task(index)['sha256']})
        assert len(plans)==2
        prompts = {}
        for label,_,config,cell in plans:
            ProjectConfig.model_validate(config.model_dump())
            assert cell.template==TEMPLATES[index] and config.generator.templates==[TEMPLATES[index]]
            assert config.harness.max_steps==24 and config.harness.max_wall_seconds==600
            assert config.harness.max_tokens==200000 and config.model.max_context==16384
            prompts['scheduled' if 'scheduled' in label else 'reference']=config.harness.system_prompt
            identities.add(cell.episode_id)
        assert prompts['scheduled']==prompts['reference']+NOTES_POLICY
    assert len(identities)==10


def test_actual_deployment_has_ten_matched_assignments_and_exact_limits():
    data=json.loads((ROOT/'configs/nim_notes_transfer.json').read_bytes())
    assert len(data['binary_tasks'])==5 and len(data['profiles'])==2
    assert {t['template'] for t in data['binary_tasks']}==set(TEMPLATES)
    assert len({t['program_id'] for t in data['binary_tasks']})==5
    assert all(t['seed']==90751 and t['length']==6 and t['rounds']==1 for t in data['binary_tasks'])
    assert data['batch_seconds']==10800 and data['max_requests']==300 and data['max_api_tokens']==2200000
    assert data['runner']=='decept_re.kaggle.scaffold_comparison'


def test_validate_pins_all_artifacts_and_rejects_task_or_budget_mutation(tmp_path):
    data = settings()
    data['binary_tasks']=[task(i) for i in range(5)]
    artifact = tmp_path/'data/nim-local-linux/scaffold-transfer-assets-v1'
    for t in data['binary_tasks']:
        p=tmp_path/t['path']
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(b'ELF')
    manifest=artifact/'MANIFEST.json'
    manifest.write_text(json.dumps(data['binary_tasks']))
    generator=tmp_path/'src/decept_re/generator/templates.py'
    generator.parent.mkdir(parents=True)
    generator.write_text('source')
    (artifact/'DONE.json').write_text(json.dumps(dict(
        manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
        generator_sha256=hashlib.sha256(generator.read_bytes()).hexdigest())))
    validate(data,tmp_path)
    bad=copy.deepcopy(data)
    bad['max_requests']=301
    with pytest.raises(ValueError):
        validate(bad,tmp_path)
    (tmp_path/data['binary_tasks'][0]['path']).write_bytes(b'changed')
    with pytest.raises(ValueError):
        validate(data,tmp_path)


def test_scheduled_notes_instruction_does_not_supply_or_mutate_evidence():
    import time
    from decept_re.harness.sandbox import ToolResult
    class Tokenizer:
        def encode(self,text,**kwargs): return SimpleNamespace(ids=list(text))
    saved={}
    hook=ScaffoldContext(dict(notes=True,budgets=False,notes_max_bytes=4096,notes_max_tokens=512,notes_read_seconds=5),
        SimpleNamespace(),SimpleNamespace(cleanup_seconds=5,file_reader=lambda *a,**k:ToolResult('agent hypothesis: misleading string at offset 7',0,False)),
        Tokenizer(),lambda n,v:saved.update({n:v}),lambda *a,**k:None,notes_schedule='required-every-3-v1')
    messages=[Message(role='system',content='instructions'),Message(role='user',content='task')]
    for step in (0,1,3):
        wire=hook(messages,tools=SimpleNamespace(deadline=time.monotonic()+60),steps=step,incoming=0,outgoing=0,client=None)
        assert 'agent hypothesis: misleading string at offset 7' in wire[2].content
        assert ('Progress record update due' in wire[2].content)==(step%3==0)
    assert len(messages)==2 and len(saved)==3


def test_invalid_schedule_rejected():
    with pytest.raises(ValueError):
        ScaffoldContext(dict(notes=False,budgets=True,notes_max_bytes=4096,notes_max_tokens=512,notes_read_seconds=5),
            None,None,None,None,None,notes_schedule='required-every-3-v1')


@pytest.mark.parametrize('notes_present',[True,False])
def test_campaign_charges_rehearsal_preserves_assignments_and_resumes_without_repeating(tmp_path,monkeypatch,notes_present):
    import time
    from decept_re.kaggle import scaffold_transfer as transfer
    data={**settings(),'binary_tasks':[task(i) for i in range(5)]}
    path=tmp_path/'config.json'
    path.write_text(json.dumps(data))
    out=tmp_path/data['output']
    out.mkdir(parents=True)
    (out/'RUN_CLOCK.json').write_text(json.dumps(dict(elapsed_s=75)))
    monkeypatch.setattr(transfer,'project_root',lambda:tmp_path)
    monkeypatch.setattr(transfer,'validate',lambda *a:None)
    monkeypatch.setattr(transfer,'digest',lambda *a:'pinned')
    calls=[]
    def run(path,*,batch_deadline):
        child=json.loads(path.read_bytes())
        assert child['shared_max_requests']==300 and child['shared_max_api_tokens']==2200000
        calls.append(child)
        folder=tmp_path/child['output']
        folder.mkdir(parents=True,exist_ok=True)
        (folder/'SUMMARY.json').write_text(json.dumps(dict(status='completed',records=[],requests=2,tokens=100)))
        ledger=tmp_path/child['shared_api_ledger']
        spending=json.loads(ledger.read_bytes())
        spending.update(requests=spending['requests']+2,tokens=spending['tokens']+100)
        ledger.write_text(json.dumps(spending))
        if len(calls)==1:
            snap=folder/'episodes/notes-probe-scheduled/context-snapshots'
            snap.mkdir(parents=True)
            (snap/'001.json').write_text(json.dumps(dict(notes=dict(
                status='present' if notes_present else 'unavailable_or_rejected',included_tokens=20))))
    monkeypatch.setattr(transfer,'run_local',run)
    transfer.run(path,batch_deadline=time.monotonic()+10000)
    summary=json.loads((out/'SUMMARY.json').read_bytes())
    assert len(json.loads((out/'ASSIGNED_EPISODES.json').read_bytes()))==10
    assert summary['requests']==(12 if notes_present else 2)
    assert summary['tokens']==(600 if notes_present else 100)
    assert summary['status']==('completed' if notes_present else 'pending')
    previous_calls=len(calls)
    transfer.run(path,batch_deadline=time.monotonic()+10000)
    assert len(calls)==previous_calls
