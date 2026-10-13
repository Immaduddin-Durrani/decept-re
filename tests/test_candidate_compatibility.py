"""Offline compatibility classification and exact-completed profile resume."""

import json
from pathlib import Path

import pytest

from decept_re.kaggle import candidate_compatibility as compat
from scripts import nim_b0_client as adapter
from types import SimpleNamespace


@pytest.mark.parametrize('repair,expected_malformed', [(True, True), (False, False)])
def test_oss_reasoning_only_repair_never_dispatches_reasoning(monkeypatch, repair, expected_malformed):
    from decept_re.schemas import Message
    from decept_re.kaggle.paper_protocol import parse_paper
    from decept_re.llm.local import ModelUnavailable
    events = []
    class Response:
        status, headers = 200, {}
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def read(self, _):
            return json.dumps({'usage': {'prompt_tokens': 30, 'completion_tokens': 10},
                'choices': [{'message': {'content': None, 'tool_calls': [],
                    'reasoning_content': '{"command":"touch /work/should-not-execute","reason":"x"}'},
                    'finish_reason': 'stop', 'stop_reason': 200012}]}).encode()
    monkeypatch.setattr(adapter.urllib.request, 'urlopen', lambda *a, **k: Response())
    client = adapter.NimClient('secret', SimpleNamespace(model_id='openai/gpt-oss-20b',
        max_context=16384, temperature=1., top_p=.95), lambda *a: None,
        lambda action, **fields: events.append(action), float('inf'), response_parser=parse_paper,
        effort='high', profile_options={'reasoning_policy':'optional','repair_missing_final':repair})
    args = ([Message(role='system', content='s'), Message(role='user', content='u')],)
    if expected_malformed:
        completion = client.complete(*args, seed=1, timeout=10, remaining_tokens=100000)
        assert completion.malformed and completion.calls == [] and completion.text == ''
        assert 'MISSING_FINAL_FORMAT_REPAIR' in events
    else:
        with pytest.raises(ModelUnavailable, match='Unexpected provider response protocol'):
            client.complete(*args, seed=1, timeout=10, remaining_tokens=100000)
    assert client.total_tokens == 40


def test_missing_final_repair_is_restricted_to_exact_oss_model():
    with pytest.raises(ValueError, match='restricted to GPT-OSS'):
        adapter.NimClient('secret', SimpleNamespace(model_id='google/gemma-4-31b-it'),
            lambda *a: None, lambda *a: None, float('inf'),
            profile_options={'repair_missing_final':True})


def test_retry_plan_has_only_user_requested_modes():
    from scripts.create_nim_candidate_retry_config import configuration
    settings = configuration()
    assert [p['id'] for p in settings['profiles']] == ['gemma-default','oss-low','oss-medium','oss-high']
    gemma = settings['profiles'][0]
    assert gemma['template_kwargs'] == {}
    assert 'repair_missing_final' not in gemma['profile_options']
    for key in ('reasoning_effort','chat_template_kwargs','reasoning_budget'):
        assert key not in gemma['profile_options']['request_fields']
        assert key in gemma['profile_options']['omit_fields']
    assert all(p['profile_options']['repair_missing_final'] is True for p in settings['profiles'][1:])


def messages():
    return [{'role': 'assistant', 'content': '{"command":"file /task/program","reason":"triage"}'},
            {'role': 'tool', 'content': 'ELF'}]


def test_valid_round_requires_actual_command_and_feedback():
    assert compat.valid_tool_rounds(messages() * 3) == 3
    assert compat.valid_tool_rounds([messages()[0]]) == 0
    assert compat.valid_tool_rounds([{'role': 'assistant', 'content': 'bad'}, messages()[1]]) == 0
    assert compat.valid_tool_rounds([messages()[0], {'role': 'tool', 'content': 'Tool request rejected.'}]) == 0


def test_wrong_answer_can_pass_compatibility():
    report = {'status': 'completed', 'valid_tool_rounds': 3,
              'records': [{'termination_reason': 'submitted_wrong', 'outcome': False}]}
    assert compat.classify_report(report)['compatibility'] == 'passed'
    assert compat.classify_report(report)['solve'] is False
    report['records'][0]['termination_reason'] = 'submitted_correct'
    report['valid_tool_rounds'] = 1
    assert compat.classify_report(report)['compatibility'] == 'passed'
    report['records'][0]['termination_reason'] = 'infra_error'
    assert compat.classify_report(report)['compatibility'] == 'failed'


def test_missing_tokenizer_is_pending_without_substitution(tmp_path):
    assert 'byte estimates forbidden' in compat.pending_reason(tmp_path, {}, {'model': 'kimi'},
                                                              {'kimi': {'model_id': 'moonshotai/kimi-k3'}})


def test_explicit_provider_profile_cannot_replace_request_identity():
    with pytest.raises(ValueError, match='protected request fields'):
        adapter.NimClient('secret', SimpleNamespace(), lambda *a: None, lambda *a: None, float('inf'),
                         profile_options={'request_fields': {'model': 'other-model'}})


def test_provider_profile_forwards_official_effort_without_legacy_knobs(monkeypatch):
    requests = []
    class Response:
        status, headers = 200, {}
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def read(self, _):
            return json.dumps({'usage': {'prompt_tokens': 30, 'completion_tokens': 10},
                'choices': [{'message': {'content': '{"command":"file /task/program","reason":"triage"}'},
                             'finish_reason': 'stop'}]}).encode()
    def fetch(request, **kwargs):
        requests.append(json.loads(request.data))
        return Response()
    monkeypatch.setattr(adapter.urllib.request, 'urlopen', fetch)
    from decept_re.schemas import Message
    from decept_re.kaggle.paper_protocol import parse_paper
    client = adapter.NimClient('secret', SimpleNamespace(model_id='vendor/model', max_context=16384,
                               temperature=1.0, top_p=.95), lambda *a: None, lambda *a, **k: None, float('inf'),
                               response_parser=parse_paper, profile_options={
                                   'request_fields': {'reasoning_effort': 'xhigh'},
                                   'omit_fields': ['reasoning_budget', 'seed'], 'reasoning_policy': 'optional'})
    response = client.complete([Message(role='system', content='s'), Message(role='user', content='u')],
                               seed=1, timeout=10, remaining_tokens=100000)
    assert response.calls
    assert requests[0]['reasoning_effort'] == 'xhigh'
    assert 'reasoning_budget' not in requests[0] and 'seed' not in requests[0]


def test_resume_does_not_rerun_completed_profile(tmp_path, monkeypatch):
    root = tmp_path
    (root / 'src/decept_re/kaggle').mkdir(parents=True)
    (root / 'scripts').mkdir()
    for path in ('src/decept_re/kaggle/local_linux.py', 'scripts/nim_b0_client.py'):
        (root / path).write_text('pinned')
    registry = root / 'registry.json'
    registry.write_text(json.dumps({'candidate': {'model_id': 'vendor/model'}}))
    settings = {'output': 'data/test', 'profiles': [{'id': 'candidate-low', 'model': 'candidate', 'effort': 'low'}],
                'model_registry': 'registry.json', 'batch_seconds': 10000,
                'max_requests': 100, 'max_api_tokens': 1000000,
                'fresh_task': {'program_id': 'easy-fresh-001', 'seed': 90601}}
    config = root / 'config.json'
    config.write_text(json.dumps(settings))
    monkeypatch.setattr(compat, 'project_root', lambda: root)
    calls = []
    def fake_run(path, **kwargs):
        child = json.loads(Path(path).read_bytes())
        out = root / child['output']
        out.mkdir(parents=True)
        (out / 'SUMMARY.json').write_text(json.dumps({'status': 'completed', 'valid_tool_rounds': 3,
            'records': [{'termination_reason': 'budget_steps', 'outcome': False}]}))
        calls.append(path)
    monkeypatch.setattr(compat, 'run_binary', fake_run)
    compat.run(config, counter_factory=lambda *args: None, secret_override='')
    compat.run(config, counter_factory=lambda *args: None, secret_override='')
    assert len(calls) == 1
    summary = json.loads((root / 'data/test/SUMMARY.json').read_bytes())
    assert summary['records'][0]['compatibility'] == 'passed'
    (root / 'scripts/nim_b0_client.py').write_text('explicit source repair')
    compat.run(config, counter_factory=lambda *args: None, secret_override='', accept_source_fix=True)
    assert len(calls) == 1
    assert (root / 'data/test/SOURCE_FIX_AMENDMENTS.json').exists()
    settings['profiles'][0]['effort'] = 'high'
    config.write_text(json.dumps(settings))
    with pytest.raises(ValueError, match='identity changed'):
        compat.run(config, counter_factory=lambda *args: None, secret_override='')
    with pytest.raises(ValueError, match='completed profile fingerprint'):
        compat.run(config, counter_factory=lambda *args: None, secret_override='', accept_source_fix=True)


def test_provider_failure_remains_retryable_with_spent_ledger(tmp_path, monkeypatch):
    (tmp_path / 'src/decept_re/kaggle').mkdir(parents=True)
    (tmp_path / 'scripts').mkdir()
    for name in ('src/decept_re/kaggle/local_linux.py', 'scripts/nim_b0_client.py'):
        (tmp_path / name).write_text('pinned')
    (tmp_path / 'registry.json').write_text(json.dumps({'candidate': {'model_id': 'vendor/model'}}))
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'output': 'data/test', 'profiles': [{'id': 'candidate-low', 'model': 'candidate', 'effort': 'low'}],
        'model_registry': 'registry.json', 'batch_seconds': 10000, 'max_requests': 100, 'max_api_tokens': 1000000,
        'fresh_task': {'program_id': 'easy-fresh-001', 'seed': 90601}}))
    monkeypatch.setattr(compat, 'project_root', lambda: tmp_path)
    calls = []
    def fail_run(path, **kwargs):
        child = json.loads(Path(path).read_bytes())
        out = tmp_path / child['output']
        out.mkdir(parents=True, exist_ok=True)
        (out / 'SUMMARY.json').write_text(json.dumps({'status': 'completed',
            'records': [{'termination_reason': 'infra_error', 'outcome': None}]}))
        ledger = tmp_path / child['shared_api_ledger']
        value = json.loads(ledger.read_bytes())
        value['requests'] += 1
        value['unknown_usage_reserved'] += 16384
        ledger.write_text(json.dumps(value))
        calls.append(path)
    monkeypatch.setattr(compat, 'run_binary', fail_run)
    for _ in range(2):
        compat.run(config, counter_factory=lambda *args: None, secret_override='')
    summary = json.loads((tmp_path / 'data/test/SUMMARY.json').read_bytes())
    assert len(calls) == 2
    assert summary['status'] == 'pending'
    assert summary['requests'] == 2 and summary['unknown_usage_reserved'] == 32768
    assert summary['records'][0]['completed'] is False


def test_active_candidate_plan_matches_approved_modes():
    root = Path(__file__).resolve().parents[1]
    settings = json.loads((root / 'configs/nim_candidate_compatibility.json').read_bytes())
    assert len(settings['profiles']) == 20
    assert {item['model'] for item in settings['profiles']} == {'kimi', 'glm', 'deepseek', 'muse', 'gemma', 'oss'}
    assert settings['fresh_task'] == {'program_id': 'easy-fresh-001', 'seed': 90601}
    assert settings['accelerator'] == 'whpx'
    assert settings['paper_prompt_version'] == 'v2'
    assert settings['reserve_context_output'] is True
    assert settings['provider_retry']['timeout_retries'] == 1
    assert {item['id'] for item in settings['profiles'] if item['model'] == 'deepseek'} == {
        'deepseek-low', 'deepseek-medium', 'deepseek-high', 'deepseek-max', 'deepseek-thinking-off'}


def test_all_candidate_tokenizers_count_actual_profile_and_roundtrip():
    from scripts.nim_candidate_runtime import factory
    root = Path(__file__).resolve().parents[1]
    settings = json.loads((root / 'configs/nim_candidate_compatibility.json').read_bytes())
    registry = json.loads((root / settings['model_registry']).read_bytes())
    wire = [{'role': 'system', 'content': 'Return command JSON.'}, {'role': 'user', 'content': 'Inspect /task/program.'},
            {'role': 'assistant', 'content': '{"command":"file /task/program","reason":"triage"}',
             'reasoning_content': 'Inspect executable format.'}, {'role': 'user', 'content': 'ELF executable'}]
    for profile in settings['profiles']:
        counter = factory(profile, registry[profile['model']])
        assert counter.count(wire, template_kwargs=profile['template_kwargs']) > 0
    kimi = factory(settings['profiles'][0], registry['kimi'])
    options = settings['profiles'][0]['template_kwargs']
    without = [{k: v for k, v in message.items() if k != 'reasoning_content'} for message in wire]
    assert kimi.count(wire, template_kwargs=options) > kimi.count(without, template_kwargs=options)
