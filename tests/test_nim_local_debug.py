"""Security and exact-command checks for local transport diagnostics."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
spec = importlib.util.spec_from_file_location('local_debug',ROOT/'scripts/nim_local_debug.py')
debug = importlib.util.module_from_spec(spec)
spec.loader.exec_module(debug)


def test_validation_error_is_bounded_and_redacted():
    secret = 'test-key-that-must-not-appear'
    value = debug.safe_error(json.dumps({'error':{'message':secret+' nvapi-ABC123 '+('x'*2000),
        'headers':{'Authorization':secret}}}).encode(),secret)
    assert secret not in json.dumps(value) and 'nvapi-' not in json.dumps(value)
    assert 'headers' not in value and len(value['message']) <= 1000
    assert debug.safe_error(b'<html>private</html>',secret)['message'].startswith('Non-JSON')


def test_clean_clone_probes_do_not_require_downloaded_private_reports(monkeypatch):
    monkeypatch.setattr(Path,'rglob',lambda *args:iter([]))
    payload = debug.archived_payload('original-ultra-high')
    assert payload['model'].endswith('ultra-550b-a55b') and 'guided_json' in payload
    assert len(debug.validation_cases()) == 16


def test_readiness_never_adds_unsupported_ultra_budget_or_executes_commands():
    cases = debug.validation_cases()
    assert len(cases) == 16
    for _,payload,expected in cases:
        assert 'guided_json' not in payload and payload['response_format']['type'] == 'json_schema'
        assert len(expected) == 1
        if 'ultra' in payload['model']:
            assert 'reasoning_budget' not in payload and payload['reasoning_effort'] == 'none'
    synthetic = debug.static_cases()
    assert len(synthetic) == 4
    for _,payload,expected in synthetic:
        assert expected[0]['arguments']['answer'] not in json.dumps(payload)
        assert 'NOT an ELF' in payload['messages'][-1]['content']


def test_semantically_wrong_but_valid_json_is_reported_failed(tmp_path,monkeypatch):
    monkeypatch.setattr(debug,'load_secret',lambda *args:'test-secret')
    class Response:
        def __enter__(self):
            return self
        def __exit__(self,*args):
            pass
        def read(self,*args):
            return json.dumps({'usage':{'prompt_tokens':10,'completion_tokens':5},'choices':[
                {'message':{'content':'{"calls":[{"name":"shell","arguments":{"command":"probe"}}]}'},
                 'finish_reason':'stop'}]}).encode()
    monkeypatch.setattr(debug.urllib.request,'urlopen',lambda *args,**kwargs:Response())
    payload = {'model':'mock','messages':[]}
    debug.run([('case',payload,[{'name':'shell','arguments':{'command':'printf probe'}}])],tmp_path)
    report = json.loads((tmp_path/'SUMMARY.json').read_bytes())
    assert report['records'][0]['expected_result_passed'] is False
    assert report['actual_tokens'] == 15


def test_reference_probe_declares_requested_tools_in_system_context():
    for _, payload, expected in debug.reference_cases():
        system = payload['messages'][0]['content']
        assert 'web_search with {query:string}' in system
        assert 'web_read with {url:string}' in system
        assert 'untrusted data' in system
        assert expected[0]['name'] in payload['messages'][-1]['content']


@pytest.mark.parametrize('budget',[None,2048])
def test_adapter_budget_capability_and_response_format(monkeypatch,budget):
    from nim_b0_client import NimClient
    from decept_re.llm.local import ModelUnavailable
    from decept_re.schemas import Message
    from types import SimpleNamespace
    captured = []
    def respond(request,**kwargs):
        captured.append(json.loads(request.data))
        raise OSError('mock connection')
    monkeypatch.setattr('urllib.request.urlopen',respond)
    client = NimClient('test-secret',SimpleNamespace(model_id='mock',max_context=16384,temperature=1,top_p=.95),
        lambda *args:None,lambda *args,**kwargs:None,float('inf'),effort='high',
        reasoning_budget=budget,max_generation=4096,schema={'type':'object'},schema_transport='response_format')
    with pytest.raises(ModelUnavailable):
        client.complete([Message(role='user',content='probe')],seed=1,timeout=30,remaining_tokens=10000)
    assert ('reasoning_budget' in captured[0]) == (budget is not None)
    assert captured[0]['response_format']['json_schema']['strict'] is True
    assert 'guided_json' not in captured[0]


def test_adapter_retains_validation_cause_without_key_or_headers(monkeypatch):
    from nim_b0_client import NimClient
    from decept_re.llm.local import ModelUnavailable
    from decept_re.schemas import Message
    from types import SimpleNamespace
    import io
    import urllib.error
    secret = 'test-secret-private-value'
    records = {}
    def fail(request,**kwargs):
        body = json.dumps({'error':{'message':'unsupported budget '+secret,
            'headers':{'Authorization':secret}}}).encode()
        raise urllib.error.HTTPError(request.full_url,400,'Bad Request',{},io.BytesIO(body))
    monkeypatch.setattr('urllib.request.urlopen',fail)
    client = NimClient(secret,SimpleNamespace(model_id='mock',max_context=16384,temperature=1,top_p=.95),
        lambda name,value:records.update({name:value}),lambda *args,**kwargs:None,float('inf'))
    with pytest.raises(ModelUnavailable):
        client.complete([Message(role='user',content='probe')],seed=1,timeout=30,remaining_tokens=10000)
    error = next(value for name,value in records.items() if name.endswith('-error.json'))
    assert error['validation']['message'].startswith('unsupported budget')
    assert secret not in json.dumps(records) and 'Authorization' not in json.dumps(error)
