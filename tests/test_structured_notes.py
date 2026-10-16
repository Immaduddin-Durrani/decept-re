import copy
import json
import time
from types import SimpleNamespace

import pytest

from decept_re.harness.sandbox import SandboxUnavailable, ToolResult
from decept_re.kaggle.structured_notes import EMPTY, REHEARSAL_COMMANDS, StructuredNotesTools, parse, rehearsal_gate
from decept_re.llm.local import ModelFormatError


def progress(step):
    return dict(facts=[dict(text=f'Observed turn {step}',evidence_steps=[step])],hypotheses=[],
        failures=[dict(step=2,returncode=7,description='Expected failed command')] if step>=2 else [],
        next_actions=[f'Continue after {step}'])


def test_parser_accepts_only_bounded_complete_model_authored_objects():
    body=dict(command='printf test',reason='test',progress=progress(1))
    call=parse(json.dumps(body))[0]
    assert call.arguments=={'command':body['command'],'progress':body['progress']}
    for change in ({'progress':None},{'progress':{**EMPTY,'facts':[dict(text='x',evidence_steps=[25])]}},
                   {'progress':{**EMPTY,'failures':[dict(step=True,returncode=7,description='bad')]}},
                   {'progress':{**EMPTY,'next_actions':['x'*241]}},{'extra':'unexpected'}):
        with pytest.raises(ModelFormatError):
            parse(json.dumps({**body,**change}))
    with pytest.raises(ModelFormatError):
        parse('{"command":"x","reason":"x","reason":"y","progress":{}}')
    tokenizer=SimpleNamespace(encode=lambda *a,**k:SimpleNamespace(ids=[0]*513))
    with pytest.raises(ModelFormatError):
        parse(json.dumps(body),tokenizer=tokenizer)


def test_fixed_guest_writer_does_not_execute_notes_as_code(monkeypatch):
    from decept_re.kaggle.paper_protocol import PaperTools
    calls=[]
    vm=SimpleNamespace(cleanup_seconds=5,shell=lambda command,**kwargs:
        calls.append((command,kwargs)) or ToolResult('',0,False))
    tool=object.__new__(StructuredNotesTools)
    tool.sandbox=vm
    tool.deadline=time.monotonic()+60
    invoked=[]
    monkeypatch.setattr(PaperTools,'invoke',lambda self,call:invoked.append(call) or 'result')
    record=progress(1)
    record['hypotheses']=['$(touch /work/unsafe); `echo unsafe`\nquoted "data"']
    original=copy.deepcopy(record)
    call=parse(json.dumps(dict(command='printf analysis',reason='test',progress=record)))[0]
    assert tool.invoke(call)=='result'
    assert 'unsafe' not in calls[0][0] and 'base64.b64decode' in calls[0][0]
    assert calls[0][1]['timeout']==10
    assert invoked[0].arguments=={'command':'printf analysis'}
    assert record==original


def test_guest_writer_fails_closed_if_file_not_saved(monkeypatch):
    from decept_re.kaggle.paper_protocol import PaperTools
    vm=SimpleNamespace(cleanup_seconds=5,shell=lambda *a,**k:ToolResult('failed',1,False))
    tool=object.__new__(StructuredNotesTools)
    tool.sandbox=vm
    tool.deadline=time.monotonic()+60
    monkeypatch.setattr(PaperTools,'invoke',lambda *a:pytest.fail('analysis must not run after failed note write'))
    call=parse(json.dumps(dict(command='printf analysis',reason='test',progress=EMPTY)))[0]
    with pytest.raises(SandboxUnavailable):
        tool.invoke(call)


def write_rehearsal(folder,*,stale=False,missing_failure=False,invalid_pointer=False):
    snapshots=folder/'context-snapshots'
    snapshots.mkdir(parents=True)
    for step in range(1,7):
        body=dict(command=REHEARSAL_COMMANDS[step-1],reason='rehearsal',progress=EMPTY)
        feedback=dict(output='observed',returncode=7 if step==2 else 0,timed_out=False)
        (folder/f'step-{step:03d}.json').write_text(json.dumps(dict(step=step,messages=[
            dict(role='assistant',content=json.dumps(body)),dict(role='tool',content=json.dumps(feedback))])))
        record=progress(max(1,step-2)) if step>=3 and not stale else {**EMPTY,'next_actions':['Initial plan']}
        if missing_failure:
            record['failures']=[]
        if invalid_pointer and record['facts']:
            record['facts'][0]['evidence_steps']=[24]
        (snapshots/f'{step:03d}.json').write_text(json.dumps(dict(step_before_request=step-1,
            notes=dict(status='present' if step>1 else 'unavailable_or_rejected',included=json.dumps(record)))))


@pytest.mark.parametrize('flag',[None,'stale','missing_failure','invalid_pointer'])
def test_rehearsal_gate_requires_updates_real_refs_and_retained_observed_failure(tmp_path,flag):
    write_rehearsal(tmp_path,**({flag:True} if flag else {}))
    gate=rehearsal_gate(tmp_path)
    assert gate['passed']==(flag is None)
    assert gate['observed_failure']


def test_real_rehearsal_notes_not_fabricated_by_gate(tmp_path):
    write_rehearsal(tmp_path)
    raw=(tmp_path/'context-snapshots/004.json').read_bytes()
    gate=rehearsal_gate(tmp_path)
    assert gate['passed'] and gate['semantic_quality_requires_review']
    assert (tmp_path/'context-snapshots/004.json').read_bytes()==raw


def test_rehearsal_rejects_later_loss_of_recorded_failure(tmp_path):
    write_rehearsal(tmp_path)
    path=tmp_path/'context-snapshots/006.json'
    snapshot=json.loads(path.read_bytes())
    record=json.loads(snapshot['notes']['included'])
    record['failures']=[]
    snapshot['notes']['included']=json.dumps(record)
    path.write_text(json.dumps(snapshot))
    assert not rehearsal_gate(tmp_path)['passed']


def test_actual_structured_deployment_has_fresh_matched_family_cells():
    import zipfile
    from pathlib import Path
    from decept_re.kaggle.local_linux import local_plans
    from decept_re.kaggle.nim_matrix import Suite
    from decept_re.kaggle.scaffold_transfer import child_settings
    from decept_re.kaggle.structured_notes import POLICY
    from decept_re.schemas import ProjectConfig
    root=Path(__file__).resolve().parents[1]
    settings=json.loads((root/'configs/nim_structured_notes.json').read_bytes())
    registry=json.loads((root/'configs/nim_matrix_models.json').read_bytes())
    with zipfile.ZipFile(root/'notebooks/qwen14-portable-bundle.zip') as archive:
        baseline=json.loads(archive.read('baseline_config.json'))
    identifiers=set()
    for index,task in enumerate(settings['binary_tasks']):
        suite_data=json.loads((root/'configs/nim_easy_positive.json').read_bytes())
        suite_data['easy'].update(program_id=task['program_id'],seed=task['seed'])
        child=child_settings(settings,task,index)
        _,_,plans=local_plans(child,baseline,Suite.model_validate(suite_data),registry,{'binary':task['sha256']})
        for label,_,config,cell in plans:
            ProjectConfig.model_validate(config.model_dump())
            assert cell.template==task['template'] and cell.seed==90781
            assert config.harness.max_steps==24 and config.harness.max_tokens==200000
            assert config.harness.max_wall_seconds==600 and config.model.max_context==16384
            assert (POLICY in config.harness.system_prompt)==label.endswith('structured')
            if label.endswith('structured'):
                assert 'with command and reason, or done' not in config.harness.system_prompt
            identifiers.add(cell.episode_id)
    assert len(identifiers)==10


def test_structured_campaign_runs_comparison_only_after_stronger_gate(tmp_path,monkeypatch):
    from pathlib import Path
    from decept_re.kaggle import scaffold_transfer as transfer
    root=Path(__file__).resolve().parents[1]
    settings=json.loads((root/'configs/nim_structured_notes.json').read_bytes())
    path=tmp_path/'config.json'
    path.write_text(json.dumps(settings))
    out=tmp_path/settings['output']
    out.mkdir(parents=True)
    (out/'RUN_CLOCK.json').write_text(json.dumps(dict(elapsed_s=50)))
    monkeypatch.setattr(transfer,'project_root',lambda:tmp_path)
    monkeypatch.setattr(transfer,'validate',lambda *a:None)
    monkeypatch.setattr(transfer,'digest',lambda *a:'pinned')
    calls=[]
    def run(config,*,batch_deadline):
        child=json.loads(config.read_bytes())
        calls.append(child)
        folder=tmp_path/child['output']
        folder.mkdir(parents=True,exist_ok=True)
        (folder/'SUMMARY.json').write_text(json.dumps(dict(status='completed',records=[])))
        ledger=tmp_path/child['shared_api_ledger']
        spending=json.loads(ledger.read_bytes())
        spending['requests']+=1
        spending['tokens']+=10
        ledger.write_text(json.dumps(spending))
        if len(calls)==1:
            assert child['episode_steps']==6 and child['episode_seconds']==120
            assert child['profiles'][0]['notes_rehearsal']
            write_rehearsal(folder/'episodes/notes-probe-scheduled')
    monkeypatch.setattr(transfer,'run_local',run)
    transfer.run(path,batch_deadline=time.monotonic()+10000)
    assert len(calls)==6
    summary=json.loads((out/'SUMMARY.json').read_bytes())
    assert summary['status']=='completed' and summary['requests']==6 and summary['tokens']==60
    assert json.loads((out/'notes-probe/NOTES_PROTOCOL_GATE.json').read_bytes())['passed']
    transfer.run(path,batch_deadline=time.monotonic()+10000)
    assert len(calls)==6


def test_real_structured_serialization_message_factory_uses_text_content():
    from decept_re.kaggle.local_linux import structured_serialization_cases
    from decept_re.kaggle.structured_notes import POLICY
    from decept_re.schemas import Message
    cases=[
        [Message(role='system',content='old'),Message(role='user',content='probe')],
        [Message(role='system',content='old'),Message(role='user',content='feedback'),
         Message(role='assistant',content='old'),Message(role='tool',content='binary withheld'),
         Message(role='user',content='probe')]]
    assert structured_serialization_cases(cases) is cases
    for messages in cases:
        assert isinstance(messages[0].content,str) and POLICY in messages[0].content
        body=messages[-1].content.split('Copy exactly: ',1)[1]
        assert parse(body)[0].arguments=={'command':'printf probe','progress':EMPTY}
    assert parse(cases[1][2].content)[0].arguments['command']=='cat program'
