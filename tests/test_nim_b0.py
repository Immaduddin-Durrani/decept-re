"""Offline contracts: credentials, hosted budget bounds and fresh-session guard."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import urllib.error
import sys

import pytest

from decept_re.llm.local import ContextFull, ModelUnavailable
from decept_re.schemas import Message

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('nim_b0_test_adapter', ROOT / 'scripts/nim_b0_client.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


def client():
    saved, events = {}, []
    value = adapter.NimClient('test-secret-not-for-output', SimpleNamespace(
        model_id='nvidia/nemotron-3-super-120b-a12b', max_context=16384,
        temperature=1.0, top_p=0.95,
    ), lambda name, body: saved.update({name: body}), lambda *args, **kwargs: events.append((args, kwargs)), float('inf'))
    return value, saved, events


MESSAGES = [Message(role='system', content='Use JSON tools.'), Message(role='user', content='Do a probe.')]


def mock_response(monkeypatch, *, reasoning=None, finish='stop', tokens=20):
    body = {'model':'served-alias', 'usage': {'prompt_tokens':30, 'completion_tokens':tokens},
            'choices':[{'finish_reason':finish, 'message':{'content':'{"calls":[{"name":"shell","arguments":{"command":"printf probe"}}]}', 'reasoning_content':reasoning}}]}

    class Response:
        status, headers = 200, {'x-request-id':'public-request-id'}

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self, _):
            return json.dumps(body).encode()

    monkeypatch.setattr(adapter.urllib.request, 'urlopen', lambda *args, **kwargs: Response())


def test_tool_results_keep_order_and_alternate_roles():
    history = [*MESSAGES, Message(role='assistant', content='calls'),
               Message(role='tool', content='first', tool_call_id='0'),
               Message(role='tool', content='second', tool_call_id='1')]
    wire = adapter.conversation(history)
    assert [m['role'] for m in wire] == ['system','user','assistant','user']
    assert wire[-1]['content'] == 'first\n\nsecond'


def test_usage_charged_and_key_excluded_from_artifacts(monkeypatch):
    mock_response(monkeypatch)
    value, saved, _ = client()
    result = value.complete(MESSAGES, seed=455, timeout=90, remaining_tokens=49152)
    assert result.tokens_in == 30 and result.tokens_out == 20 and not result.malformed
    assert value.total_tokens == 50
    assert value.key not in json.dumps(saved)
    assert saved['api/001-probes-request.json']['payload']['reasoning_effort'] == 'none'


def test_unreported_reasoning_stops_before_task_can_be_scored(monkeypatch):
    mock_response(monkeypatch, reasoning='unexpected reasoning')
    value, saved, _ = client()
    with pytest.raises(ModelUnavailable, match='Unexpected reasoning'):
        value.complete(MESSAGES, seed=455, timeout=90, remaining_tokens=49152)
    assert 'api/001-probes-response.json' in saved


def test_budget_stop_is_estimate_and_makes_no_request(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Network should not be used')
    monkeypatch.setattr(adapter.urllib.request, 'urlopen', forbidden)
    value, saved, _ = client()
    with pytest.raises(ContextFull):
        value.complete(MESSAGES, seed=455, timeout=90, remaining_tokens=10)
    assert value.sequence == 0
    assert saved['budget-diagnostics/probes.json']['actual_next_prompt_tokens'] is None
    assert saved['budget-diagnostics/probes.json']['not_proof_of_actual_budget_exhaustion']


def test_rate_limit_stops_without_retry_or_credential_error_body(monkeypatch):
    value, saved, _ = client()
    called = []
    def reject(*args, **kwargs):
        called.append(True)
        raise urllib.error.HTTPError(value.endpoint, 429, value.key, {'Retry-After':'60'}, None)
    monkeypatch.setattr(adapter.urllib.request, 'urlopen', reject)
    with pytest.raises(ModelUnavailable, match='HTTP 429'):
        value.complete(MESSAGES, seed=455, timeout=90, remaining_tokens=49152)
    assert len(called) == 1
    assert value.key not in json.dumps(saved)
    assert saved['api/001-probes-error.json']['retry_after'] == '60'


def test_deployed_notebook_defaults_to_zero_api_setup(tmp_path):
    notebook = json.loads((ROOT / 'notebooks/decept_re_nim_super_b0.ipynb').read_bytes())
    cells = [c for c in notebook['cells'] if c['cell_type']=='code']
    assert len(cells) == 1
    code = ''.join(cells[0]['source'])
    code = code.replace('from pathlib import Path', 'Path = LOCAL_PATH')
    def local_path(value):
        assert value == '/kaggle/working/READY_TO_RUN.json'
        return tmp_path / 'ready.json'
    exec(compile(code, 'guarded-notebook', 'exec'), {'LOCAL_PATH':local_path})
    status = json.loads((tmp_path/'ready.json').read_bytes())
    assert status['api_calls'] == 0 and status['gpu_required'] is False


def test_missing_secret_stops_before_embedded_runner(monkeypatch):
    notebook = json.loads((ROOT / 'notebooks/decept_re_nim_super_b0.ipynb').read_bytes())
    code = ''.join(notebook['cells'][1]['source']).replace('APPROVE_RUN = False','APPROVE_RUN = True',1)
    class MissingSecrets:
        def get_secret(self, name):
            assert name == 'NVIDIA_KEY'
            raise RuntimeError('not attached')
    monkeypatch.setitem(sys.modules, 'kaggle_secrets', SimpleNamespace(UserSecretsClient=MissingSecrets))
    def forbidden(*args):
        raise AssertionError('Runner must not execute')
    with pytest.raises(RuntimeError, match='No API calls or setup started'):
        exec(compile(code,'no-secret-notebook','exec'), {'exec':forbidden})


def test_early_bootstrap_failure_packages_diagnostics(tmp_path, monkeypatch):
    runner_spec = importlib.util.spec_from_file_location('nim_test_runner', ROOT/'scripts/nim_b0_runner.py')
    runner = importlib.util.module_from_spec(runner_spec)
    runner_spec.loader.exec_module(runner)
    monkeypatch.setattr(runner, 'Path', lambda path: tmp_path if path=='/kaggle/working' else Path(path))
    with pytest.raises(RuntimeError, match='Diagnostic stopped'):
        runner.run(b'corrupt archive','unused adapter','private-test-secret')
    from zipfile import ZipFile
    archive = next(tmp_path.rglob('nim-b0-results.zip'))
    with ZipFile(archive) as z:
        assert {'FAILURE.json','SUMMARY.json','LIVE_TIMINGS.jsonl'} <= set(z.namelist())
        assert 'private-test-secret' not in z.read('FAILURE.json').decode()
