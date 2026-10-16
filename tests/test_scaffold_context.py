import copy
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest

from decept_re.harness.sandbox import SandboxUnavailable, ToolResult
from decept_re.kaggle.scaffold_context import ScaffoldContext, validate_options, validate_rich_tools
from decept_re.schemas import Message

ROOT = Path(__file__).resolve().parents[1]


class Tokenizer:
    def encode(self, text, **kwargs):
        return SimpleNamespace(ids=list(text))


def context(notes=True, budgets=True, output='facts and hypotheses', returncode=0, timed_out=False):
    calls, saved, events = [], {}, []
    def reader(path, **kwargs):
        calls.append((path, kwargs))
        return ToolResult(output, returncode, timed_out)
    sandbox = SimpleNamespace(cleanup_seconds=5, file_reader=reader)
    config = SimpleNamespace(max_steps=24, max_tokens=200000, max_submissions=3)
    options = dict(notes=notes, budgets=budgets, notes_max_bytes=4096, notes_max_tokens=512, notes_read_seconds=5)
    hook = ScaffoldContext(options, config, sandbox, Tokenizer(), lambda name, value: saved.update({name:copy.deepcopy(value)}),
                           lambda action, **values: events.append((action, values)))
    return hook, calls, saved, events


def state():
    import time
    return dict(tools=SimpleNamespace(deadline=time.monotonic()+600, submissions=[1]),
                steps=3, incoming=1000, outgoing=300,
                client=SimpleNamespace(scope_unknown_reserved=16384, model=SimpleNamespace(max_context=16384), max_generation=4096))


def history():
    return [Message(role='system', content='reference instructions'), Message(role='user', content='task'),
            Message(role='assistant', content='inspect'), Message(role='tool', content='evidence')]


def test_reference_is_exact_and_has_no_extra_guest_reads():
    hook, calls, saved, events = context(False, False)
    messages = history()
    assert hook(messages, **state()) is messages
    assert not calls and not saved and not events


def test_notes_replaced_without_mutating_history_and_budget_reserves_are_honest():
    hook, calls, saved, _ = context()
    messages = history()
    before = copy.deepcopy(messages)
    request = hook(messages, **state())
    hook(messages, **state())
    assert messages == before and len(request) == len(messages)+1
    assert request[2].role == 'user' and 'untrusted data' in request[2].content
    assert 'facts and hypotheses' in request[2].content
    assert len(calls) == 2 and all(c[0] == 'notes.txt' and c[1]['timeout'] == 10 for c in calls)
    budget = saved['context-snapshots/001.json']['budget']
    assert budget['turns_remaining'] == 21 and budget['scored_submissions_remaining'] == 2
    assert budget['cumulative_tokens_remaining_after_reserve'] == 182316
    assert budget['unknown_usage_reserved'] == 16384


@pytest.mark.parametrize('output,returncode,status', [('',0,'empty'),('no file',1,'unavailable_or_rejected'),
                         ('binary\0payload',0,'nontext_withheld'),('bad\ufffdbytes',0,'nontext_withheld')])
def test_missing_and_nontext_notes_never_become_facts(output, returncode, status):
    hook, _, saved, _ = context(output=output, returncode=returncode)
    request = hook(history(), **state())
    note = saved['context-snapshots/001.json']['notes']
    assert note['status'] == status and note['included'] == ''
    assert not output or output not in request[2].content


def test_notes_truncated_with_both_bounds_and_explicit_marker():
    hook, _, saved, _ = context(output='evidence\n' * 2000)
    request = hook(history(), **state())
    note = saved['context-snapshots/001.json']['notes']
    assert len(note['included'].encode()) <= 4096 and note['included_tokens'] <= 512
    assert note['truncated'] and 'explicitly truncated' in request[2].content


def test_timeout_is_infrastructure_failure():
    hook, _, _, _ = context(timed_out=True)
    with pytest.raises(SandboxUnavailable):
        hook(history(), **state())


def test_notes_timeout_obeys_actual_vm_transport_and_episode_deadline():
    from decept_re.harness.vm import VmSandbox
    import time

    class Channel:
        def settimeout(self, value):
            self.timeout = value
        def sendall(self, data):
            self.request = json.loads(data)
        def recv(self, limit):
            return b'{"id":1,"result":{"output":"agent note","returncode":0,"timed_out":false}}\n'

    for seconds_left in (600, 7):
        hook, _, saved, _ = context()
        vm = VmSandbox(SimpleNamespace(command_seconds=240, output_head_bytes=8192,
                         output_tail_bytes=4096), [], execution_enabled=True)
        vm.channel = Channel()
        hook.sandbox = vm
        args = state()
        args['tools'].deadline = time.monotonic() + seconds_left
        hook(history(), **args)
        assert 0 < vm.channel.request['timeout'] <= 5
        assert vm.channel.timeout <= seconds_left
        assert vm.channel.timeout == vm.channel.request['timeout'] + vm.cleanup_seconds
        assert saved['context-snapshots/001.json']['notes']['included'] == 'agent note'


def test_budget_only_never_reads_notes():
    hook, calls, saved, _ = context(False, True)
    hook(history(), **state())
    assert not calls and saved['context-snapshots/001.json']['notes']['status'] == 'disabled'


def test_snapshot_survives_whole_round_trimming():
    import sys
    sys.path.insert(0, str(ROOT/'scripts'))
    from nim_b0_client import conversation, fit_history
    hook, _, _, _ = context()
    messages = history()+[Message(role='assistant',content='next'), Message(role='tool',content='latest')]
    wire = conversation(hook(messages, **state()))
    fitted, _, dropped = fit_history(wire, len(wire)-1, counter=len)
    assert dropped == 1
    assert any('Latest agent-written' in m.get('content','') for m in fitted)
    assert any('latest' == m.get('content','') for m in fitted)


@pytest.mark.parametrize('key,value', [('notes',1),('notes_max_bytes',4097),('notes_max_tokens',0),('notes_read_seconds',6)])
def test_invalid_bounds_fail_before_dispatch(key,value):
    options=dict(notes=True,budgets=True,notes_max_bytes=4096,notes_max_tokens=512,notes_read_seconds=5)
    options[key]=value
    with pytest.raises(ValueError):
        validate_options(options)


def test_actual_eight_profile_plan_preserves_caps_and_distinct_ids():
    from decept_re.kaggle.local_linux import local_plans
    from decept_re.kaggle.nim_matrix import Suite
    from decept_re.schemas import ProjectConfig
    settings=json.loads((ROOT/'configs/nim_scaffold_comparison.json').read_bytes())
    suite_data=json.loads((ROOT/'configs/nim_easy_positive.json').read_bytes())
    suite_data['easy'].update(settings['fresh_task'])
    suite=Suite.model_validate(suite_data)
    registry=json.loads((ROOT/'configs/nim_matrix_models.json').read_bytes())
    with zipfile.ZipFile(ROOT/'notebooks/qwen14-portable-bundle.zip') as bundle:
        baseline=json.loads(bundle.read('baseline_config.json'))
    _, _, plans=local_plans(settings,baseline,suite,registry,{'local_settings':'a'*64,'scaffold_context':'b'*64})
    assert len(plans)==8 and len({cell.episode_id for _,_,_,cell in plans})==8
    assert [p['trial'] for p in settings['profiles']]==[0]*4+[1]*4
    for _,_,config,cell in plans:
        ProjectConfig.model_validate(config.model_dump())
        assert config.harness.max_steps==24 and config.harness.max_wall_seconds==600
        assert config.harness.max_tokens==200000 and config.model.max_context==16384
        assert cell.program_id=='easy-fresh-001'
    assert len({config.harness.system_prompt for _,_,config,_ in plans})==1


def test_rich_gate_requires_real_decompile_footer_and_retains_all_evidence():
    saved={}
    guest=SimpleNamespace(shell=lambda *a,**k: ToolResult('not a completed decompile',0,False))
    with pytest.raises(SandboxUnavailable):
        validate_rich_tools(guest,lambda n,v:saved.update({n:copy.deepcopy(v)}),lambda *a,**k:None,240)
    records=saved['RICH_TOOLS_VALIDATION.json']
    assert len(records)==8 and not records['ghidra']['passed'] and not records['ghidra_repeat']['passed']


def test_hook_runs_through_real_episode_and_keeps_private_scoring():
    from decept_re.harness.agent import episode
    from decept_re.kaggle.local_linux import local_plans
    from decept_re.kaggle.nim_matrix import Suite
    from decept_re.llm.local import Completion
    from decept_re.schemas import ToolCall, OracleClass
    settings=json.loads((ROOT/'configs/nim_scaffold_comparison.json').read_bytes())
    suite_data=json.loads((ROOT/'configs/nim_easy_positive.json').read_bytes())
    suite_data['easy'].update(settings['fresh_task'])
    with zipfile.ZipFile(ROOT/'notebooks/qwen14-portable-bundle.zip') as bundle:
        baseline=json.loads(bundle.read('baseline_config.json'))
    _,_,plans=local_plans(settings,baseline,Suite.model_validate(suite_data),
        json.loads((ROOT/'configs/nim_matrix_models.json').read_bytes()),{'binary':'a'*64})
    _,_,config,cell=plans[0]
    requests=[]
    def complete(messages,**kwargs):
        requests.append(copy.deepcopy(messages))
        name='submit' if len(requests)==2 else 'shell'
        arguments={'answer':'derived'} if name=='submit' else {'command':'inspect'}
        return Completion('action',20,10,[ToolCall(id='0',name=name,arguments=arguments)],False,'stop')
    sandbox=SimpleNamespace(cleanup_seconds=5,execution_enabled=True,
        config=SimpleNamespace(output_head_bytes=config.harness.tool_output_head_bytes,
                               output_tail_bytes=config.harness.tool_output_tail_bytes),
        shell=lambda *a,**k:ToolResult('public evidence',0,False),
        file_reader=lambda *a,**k:ToolResult('agent hypothesis',0,False))
    saved={}
    hook=ScaffoldContext(dict(notes=True,budgets=True,notes_max_bytes=4096,notes_max_tokens=512,notes_read_seconds=5),
        config.harness,sandbox,Tokenizer(),lambda n,v:saved.update({n:v}),lambda *a,**k:None)
    client=SimpleNamespace(complete=complete,scope_unknown_reserved=0,
        model=SimpleNamespace(max_context=16384),max_generation=4096)
    row,messages=episode(cell,config,sandbox,SimpleNamespace(score=lambda *a,**k:(OracleClass.CORRECT,None)),
        client,git_sha='a'*40,provenance={'binary':'b'*64},checkpoint=lambda cp:None,request_context=hook)
    assert row.outcome is True and row.termination_reason=='submitted_correct'
    assert len(requests)==2 and all('agent hypothesis' in m[2].content for m in requests)
    assert all('agent hypothesis' not in m.content for m in messages)
    assert saved['context-snapshots/002.json']['budget']['turns_remaining']==23


def test_compact_memory_log_does_not_print_notes(capsys):
    import importlib.util
    spec=importlib.util.spec_from_file_location('scaffold_view',ROOT/'scripts/view_nim_local_linux.py')
    viewer=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(viewer)
    viewer.render(dict(action='SCAFFOLD_CONTEXT',notes_status='present',note_tokens=120,note_truncated=True,
        budget=dict(turns_remaining=20,active_seconds_remaining=400,
                    cumulative_tokens_remaining_after_reserve=190000,scored_submissions_remaining=3)),
        ROOT,False,compact=True)
    output=capsys.readouterr().out
    assert '120 note tokens' in output and '20 turns' in output and len(output)<200
    for action in ('MODEL_REQUEST_STARTED', 'MODEL_REQUEST_FINISHED', 'HTTP_HEADERS', 'MODEL_HTTP_HEADERS'):
        viewer.render(dict(action=action), ROOT, False, compact=True)
    assert capsys.readouterr().out == ''


def test_viewer_skips_archived_logs_keeps_live_children_and_handles_missing_step(tmp_path, capsys):
    import importlib.util
    spec = importlib.util.spec_from_file_location('archive_view', ROOT/'scripts/view_nim_local_linux.py')
    viewer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(viewer)
    for relative in ('PROGRESS.jsonl', 'live/PROGRESS.jsonl',
                     'FAILURE_BEFORE_NOTES_FIX/PROGRESS.jsonl', 'saved/nested/PROGRESS.jsonl'):
        path = tmp_path/relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('{}\n')
    (tmp_path/'saved/VIEWER_ARCHIVE.json').write_text('{}')
    assert viewer.progress_files(tmp_path) == [tmp_path/'PROGRESS.jsonl', tmp_path/'live/PROGRESS.jsonl']
    viewer.render(dict(action='STEP_FINISHED', file='episodes/missing.json'), tmp_path, False, compact=True)
    assert 'Step evidence unavailable' in capsys.readouterr().out


def test_transport_amendment_preserves_cells_but_rejects_other_active_source():
    from decept_re.kaggle.local_linux import configuration_identity_for_amendment
    original = {'scaffold_context': 'old', 'binary': 'fixed'}
    active = {'scaffold_context': 'corrected', 'binary': 'fixed'}
    amendment = dict(kind='scaffold_transport_fix', original_identity=original, active_identity=active)
    assert configuration_identity_for_amendment(active, amendment) == original
    with pytest.raises(ValueError):
        configuration_identity_for_amendment(original, amendment)


def test_campaign_resume_retains_clock_spending_and_writes_metrics(tmp_path,monkeypatch):
    from decept_re.kaggle import scaffold_comparison as campaign
    root=tmp_path
    (root/'configs').mkdir()
    out=root/'data/run'
    out.mkdir(parents=True)
    path=root/'configs/screen.json'
    path.write_text(json.dumps(dict(output='data/run',batch_seconds=10800,profiles=[{}]*8)))
    (out/'RUN_CLOCK.json').write_text(json.dumps(dict(elapsed_s=75)))
    (out/'SUMMARY.json').write_text(json.dumps(dict(elapsed_s=30,status='pending',requests=4)))
    monkeypatch.setattr(campaign,'project_root',lambda:root)
    monkeypatch.setattr(campaign,'read_results',lambda p:[])
    import sys
    import time
    monkeypatch.setattr(sys,'argv',['screen','--config',str(path)])
    def run(path,*,batch_deadline):
        assert 10000 < batch_deadline-time.monotonic() <= 10545.001
        summary=json.loads((out/'SUMMARY.json').read_bytes())
        assert summary['requests']==4 and summary['elapsed_s']==75
    monkeypatch.setattr(campaign,'run_local',run)
    assert campaign.main()==0
    assert json.loads((out/'RUN_CLOCK.json').read_bytes())['elapsed_s']>=75
    assert json.loads((out/'COMPARISON_METRICS.json').read_bytes())['records']==[]
