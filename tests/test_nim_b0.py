"""Offline contracts: credentials, hosted budget bounds and fresh-session guard."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import urllib.error
import sys

import pytest

from decept_re.llm.local import AdapterStop, ModelUnavailable
from decept_re.harness.feedback import text_feedback
from decept_re.harness.sandbox import BoundedOutput, ToolResult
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
    with pytest.raises(AdapterStop):
        value.complete(MESSAGES, seed=455, timeout=90, remaining_tokens=10)
    assert value.sequence == 0
    assert saved['budget-diagnostics/probes.json']['actual_next_prompt_tokens'] is None
    assert saved['budget-diagnostics/probes.json']['not_proof_of_actual_budget_exhaustion']


@pytest.mark.parametrize('payload', [b'\x7fELF' + b'\0' * 10842 + b'\xff' * 313,
                                   bytes(range(32)) * 300, b'text\0binary'], ids=['ELF-NULs', 'control-bytes', 'mixed'])
def test_binary_reader_allows_actual_mocked_second_request(monkeypatch, payload):
    mock_response(monkeypatch)
    monkeypatch.setattr(adapter.time, 'sleep', lambda _: None)
    value, saved, _ = client()
    first = value.complete(MESSAGES, seed=455, timeout=90, remaining_tokens=49152)
    raw = ToolResult(payload.decode(errors='replace'), 0, False)
    history = [*MESSAGES, Message(role='assistant', content=first.text),
               Message(role='tool', content=text_feedback(raw), tool_call_id='0')]
    second = value.complete(history, seed=455, timeout=90,
                            remaining_tokens=49152-first.tokens_in-first.tokens_out)
    assert value.sequence == 2 and second.tokens_in == 30
    request = saved['api/002-probes-request.json']
    assert 'withheld' in request['payload']['messages'][-1]['content']
    assert request['actual_prompt_tokens'] is None
    assert '\u0000' not in json.dumps(request)
    assert len(json.dumps(request)) < 3000


def test_history_fitting_drops_complete_old_rounds_without_mutation():
    wire = adapter.conversation([*MESSAGES,
        Message(role='assistant', content='old action'),
        Message(role='tool', content='x' * 20000, tool_call_id='0'),
        Message(role='assistant', content='latest action'),
        Message(role='tool', content='latest feedback', tool_call_id='1')])
    before = json.dumps(wire)
    fitted, bound, dropped = adapter.fit_history(wire, 15000)
    assert dropped == 1 and bound < 15000
    assert fitted[:2] == wire[:2] and fitted[-2:] == wire[-2:]
    assert json.dumps(wire) == before


def test_latest_round_is_never_silently_removed():
    wire = adapter.conversation([*MESSAGES, Message(role='assistant', content='action'),
                                Message(role='tool', content='x'*20000, tool_call_id='0')])
    fitted, bound, dropped = adapter.fit_history(wire, 15000)
    assert fitted == wire and dropped == 0 and bound > 15000


def test_plain_text_and_unicode_evidence_is_preserved():
    raw = 'visible evidence\n\tUnicode: \u03bb \u6f22\n'
    assert json.loads(text_feedback(ToolResult(raw, 1, False)))['output'] == raw


def test_exact_archived_guard_failure_reproduced_then_second_request_allowed(monkeypatch):
    import gzip
    fixture = json.loads(gzip.decompress((ROOT/'tests/fixtures/nim_binary_feedback.json.gz').read_bytes()))
    mock_response(monkeypatch)
    monkeypatch.setattr(adapter.time, 'sleep', lambda _: None)
    for record in fixture['records']:
        previous = adapter.conversation(MESSAGES)
        original = [*MESSAGES, Message(role='assistant', content=record['assistant']),
                    Message(role='tool', content=record['feedback'], tool_call_id='0')]
        assert adapter.prompt_bound(adapter.conversation(original), previous, 339) == record['original_estimate']
        value, saved, _ = client()
        value.previous_wire, value.previous_tokens = previous, 339
        raw = ToolResult(**json.loads(record['feedback']))
        fixed = [*original[:-1], Message(role='tool', content=text_feedback(raw), tool_call_id='0')]
        value.complete(fixed, seed=455, timeout=90, remaining_tokens=48795)
        assert value.sequence == 1
        request = saved['api/001-probes-request.json']
        assert request['dropped_oldest_rounds'] == 0 and request['prompt_byte_upper_estimate'] < 1200


def test_both_exact_archived_public_binaries_fit_without_dropping():
    from zipfile import ZipFile
    with ZipFile(ROOT/'notebooks/nim-public-baselines.zip') as archive:
        for name in ('pilot-001', 'pilot-002'):
            blob = archive.read(f'binaries/{name}/B0/program')
            bounded = BoundedOutput(8192, 4096)
            bounded.feed(blob)
            feedback = text_feedback(ToolResult(bounded.text(), 0, False))
            wire = adapter.conversation([*MESSAGES, Message(role='assistant', content='reader'),
                                        Message(role='tool', content=feedback, tool_call_id='0')])
            _, bound, dropped = adapter.fit_history(wire, 15296)
            assert dropped == 0 and bound < 2000 and 'withheld' in feedback


@pytest.mark.parametrize('program', ['pilot-001', 'pilot-002'])
def test_agent_reader_to_next_hosted_request_and_oracle_submission(monkeypatch, program):
    from zipfile import ZipFile
    from test_real_pilot import configuration, cell, fake_sandbox
    from decept_re.harness.agent import episode
    from decept_re.schemas import OracleClass
    with ZipFile(ROOT/'notebooks/nim-public-baselines.zip') as archive:
        blob = archive.read(f'binaries/{program}/B0/program')
    bounded = BoundedOutput(8192, 4096)
    bounded.feed(blob)
    calls = iter([{'name':'file_reader', 'arguments':{'path':'program'}},
                  {'name':'shell', 'arguments':{'command':'objdump -d program'}},
                  {'name':'submit', 'arguments':{'answer':'mock-only'}}])
    requests = []
    def respond(request, **kwargs):
        requests.append(json.loads(request.data))
        call = next(calls)
        body = {'usage':{'prompt_tokens':100, 'completion_tokens':20},
                'choices':[{'finish_reason':'stop', 'message':{'content':json.dumps({'calls':[call]})}}]}
        class Response:
            status, headers = 200, {}
            def __enter__(self):
                return self
            def __exit__(self, *_):
                pass
            def read(self, _):
                return json.dumps(body).encode()
        return Response()
    monkeypatch.setattr(adapter.urllib.request, 'urlopen', respond)
    monkeypatch.setattr(adapter.time, 'sleep', lambda _: None)
    config = configuration()
    sandbox = fake_sandbox(config)
    sandbox.file_reader = lambda path, timeout: ToolResult(bounded.text(), 0, False)
    value, _, _ = client()
    result, messages = episode(cell(config), config, sandbox,
        SimpleNamespace(score=lambda answer, timeout:(OracleClass.CORRECT, None)), value,
        git_sha='a'*40, provenance={}, checkpoint=lambda _: None)
    assert len(requests) == 3 and result.outcome is True
    assert result.tokens_in == 300 and result.tokens_out == 60
    assert 'withheld' in requests[1]['messages'][-1]['content']
    assert all('\0' not in m.content for m in messages)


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


def test_embedded_shared_modules_and_actual_runner_config_validate():
    import ast
    import base64
    import copy
    import hashlib
    import zipfile
    from decept_re.config import LoadedConfig
    from decept_re.schemas import ProjectConfig
    from decept_re.harness.feedback import POLICY
    notebook = json.loads((ROOT/'notebooks/decept_re_nim_super_b0.ipynb').read_bytes())
    tree = ast.parse(''.join(notebook['cells'][1]['source']))
    constants = {node.targets[0].id:ast.literal_eval(node.value) for node in tree.body
                 if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)}
    blobs = {}
    for label in ('BUNDLE', 'ADAPTER', 'RUNNER', 'OVERLAY', 'PUBLIC', 'COUNTER', 'RESUME'):
        blobs[label] = base64.b64decode(constants[label+'_B64'], validate=True)
        assert hashlib.sha256(blobs[label]).hexdigest() == constants[label+'_SHA']
    from scripts.nim_token_counter import download_tokenizer
    import io
    with zipfile.ZipFile(ROOT/'notebooks/nim-tokenizer.zip') as assets:
        blobs['TOKENIZER'] = download_tokenizer(assets.read('PROVENANCE.json'), assets.read)
    assert hashlib.sha256(blobs['TOKENIZER']).hexdigest() == constants['TOKENIZER_SHA']
    assert '/resolve/2dc98e2afe4face0e4ce40972a915c45368bd34a/' in constants['TOKENIZER_URL']
    with pytest.raises(ValueError, match='checksum'):
        download_tokenizer(base64.b64decode(constants['TOKENIZER_PROOF_B64']), lambda name:b'corrupt')
    assert (ROOT/'notebooks/decept_re_nim_super_b0.ipynb').stat().st_size < 1_000_000
    overlay = json.loads(blobs['OVERLAY'])
    for name, encoded in overlay.items():
        assert base64.b64decode(encoded) == (ROOT/name).read_bytes()
        compile(base64.b64decode(encoded), name, 'exec')
    assert blobs['ADAPTER'] == (ROOT/'scripts/nim_b0_client.py').read_bytes()
    assert blobs['RUNNER'] == (ROOT/'scripts/nim_b0_runner.py').read_bytes()
    with zipfile.ZipFile(io.BytesIO(blobs['BUNDLE'])) as bundle:
        original = json.loads(bundle.read('baseline_config.json'))
        source_blob = bundle.read('source_snapshot.zip')
    run = next(n for n in ast.parse(blobs['RUNNER']).body if isinstance(n, ast.FunctionDef) and n.name=='run')
    block = next(n for n in run.body if isinstance(n, ast.Try)).body
    start = next(i for i,n in enumerate(block) if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id=='data')
    end = next(i for i,n in enumerate(block[start:], start) if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id=='loaded')
    namespace = dict(copy=copy, hashlib=hashlib, old_config=original, source_blob=source_blob,
                     adapter_text=blobs['ADAPTER'].decode(), overlay_blob=blobs['OVERLAY'],
                     RUNNER_TEXT=blobs['RUNNER'].decode(), POLICY=POLICY, LoadedConfig=LoadedConfig,
                     ProjectConfig=ProjectConfig, mode='continue', source=ROOT,
                     tokenizer_blob=blobs['TOKENIZER'], counter_text=blobs['COUNTER'].decode(),
                     resume_blob=blobs['RESUME'])
    exec(compile(ast.Module(body=block[start:end+1], type_ignores=[]), 'runtime-config', 'exec'), namespace)
    config = namespace['loaded'].config
    assert config.config_version == 'nim-super-b0-v3-continue'
    assert config.harness.max_tokens == 49152 and config.model.max_context == 16384
    assert config.model.reasoning_format == 'none' and not config.frozen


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


def test_pinned_tokenizer_matches_all_saved_provider_counts_and_stopped_prompt():
    from zipfile import ZipFile
    from scripts.nim_token_counter import TokenCounter
    counter = TokenCounter((ROOT/'notebooks/nim-tokenizer.zip').read_bytes())
    with ZipFile(ROOT/'notebooks/nim-v2-resume.zip') as archive:
        requests = [n for n in archive.namelist() if n.endswith('-request.json')]
        assert len(requests) == 30
        for name in requests:
            request = json.loads(archive.read(name))['payload']
            response = json.loads(archive.read(name.replace('-request', '-response')))['body']
            assert counter.count(request['messages']) == response['usage']['prompt_tokens']
        stopped = json.loads(archive.read('admission/7fdaab88ab837795-031.json'))
        assert counter.count(stopped['fitted_wire']) == 3857
        fitted, estimate, dropped = adapter.fit_history(stopped['original_wire'], 4680-64, counter=counter.count)
        assert counter.count(fitted)+64 == estimate <= 4616
        assert dropped <= stopped['dropped_oldest_rounds']
        assert estimate + min(1024, 4680-estimate) <= 4680


def test_tokenizer_budget_shrinks_generation_and_records_actual_usage(monkeypatch):
    mock_response(monkeypatch)
    value, saved, _ = client()
    value.counter = lambda wire: 30
    value.schema = {'type':'object'}
    value.complete(MESSAGES, seed=455, timeout=90, remaining_tokens=200)
    request = saved['api/001-probes-request.json']
    assert request['payload']['max_tokens'] == 106
    assert request['payload']['guided_json'] == value.schema
    assert request['prompt_byte_upper_estimate'] is None
    assert request['local_tokenizer_count'] == 30
    assert saved['api/001-probes-token-audit.json']['local_vs_provider_delta'] == 0


def test_provider_tokenizer_drift_is_adapter_stop_and_saved(monkeypatch):
    mock_response(monkeypatch)
    value, saved, _ = client()
    value.counter = lambda wire: 100
    with pytest.raises(AdapterStop, match='drift'):
        value.complete(MESSAGES, seed=455, timeout=90, remaining_tokens=49152)
    assert value.total_tokens == 50
    assert saved['api/001-probes-token-audit.json']['local_vs_provider_delta'] == -70
    assert value.last_failure is not None


def test_resume_preserves_messages_steps_token_and_time_budgets():
    from test_real_pilot import configuration, cell, fake_sandbox, completion
    from decept_re.harness.agent import episode
    from decept_re.schemas import EpisodeCheckpoint, OracleClass
    from datetime import datetime, timezone
    config = configuration()
    config = config.model_copy(update={'harness':config.harness.model_copy(update={'max_tokens':49152})})
    row = cell(config)
    resume = EpisodeCheckpoint(**row.model_dump(), checkpoint_ts=datetime.now(timezone.utc),
        messages=MESSAGES, step_index=12, tokens_in=44164, tokens_out=308, submissions=[])
    received, checkpoints = [], []
    class Client:
        def complete(self, messages, **kwargs):
            received.append((messages[:], kwargs))
            return completion('submit', {'answer':'mock-only'})
    result, _ = episode(row, config, fake_sandbox(config),
        SimpleNamespace(score=lambda answer, timeout:(OracleClass.CORRECT, None)), Client(),
        git_sha='a'*40, provenance={}, checkpoint=checkpoints.append, resume=resume, prior_wall_s=52.59)
    assert result.resumed and result.steps == 13 and result.outcome is True
    assert result.tokens_in == 44174 and result.tokens_out == 318
    assert received[0][0] == MESSAGES and received[0][1]['remaining_tokens'] == config.harness.max_tokens-44472
    assert received[0][1]['timeout'] < config.harness.max_wall_seconds-52.59
    assert result.wall_s >= 52.59 and checkpoints[0].step_index == 13
    for changed, wall in [(resume.model_copy(update={'config_hash':'b'*64}), 52.59),
                          (resume, config.harness.max_wall_seconds)]:
        with pytest.raises(ValueError):
            episode(row, config, fake_sandbox(config), None, Client(), git_sha='a'*40,
                    provenance={}, checkpoint=lambda _:None, resume=changed, prior_wall_s=wall)


@pytest.mark.parametrize('caller_timeout,elapsed,deadline_stop', [(20,20,True),(120,90,False),(20,2,False)])
def test_deadline_timeout_distinguished_from_provider_and_early_timeouts(monkeypatch, caller_timeout, elapsed, deadline_stop):
    from decept_re.llm.local import ModelDeadlineExceeded
    value, saved, _ = client()
    clock = [0.0]
    value.last_request = -100
    monkeypatch.setattr(adapter.time, 'monotonic', lambda: clock[0])
    def timeout_response(*args, **kwargs):
        assert kwargs['timeout'] == min(90, caller_timeout)
        clock[0] = elapsed
        raise TimeoutError('timed out')
    monkeypatch.setattr(adapter.urllib.request, 'urlopen', timeout_response)
    with pytest.raises(ModelUnavailable) as caught:
        value.complete(MESSAGES, seed=455, timeout=caller_timeout, remaining_tokens=49152)
    assert isinstance(caught.value, ModelDeadlineExceeded) == deadline_stop
    audit = saved['api/001-probes-error.json']
    assert (audit.get('stop_class') == 'budget_time') == deadline_stop
    assert audit['usage_unknown'] is True and value.total_tokens == 0


def test_response_reserved_before_history_fitting(monkeypatch):
    value,saved,_=client()
    value.reserve_output=True
    seen=[]
    original=adapter.fit_history
    def fitting(wire,limit,*args):
        seen.append(limit)
        return original(wire,limit,*args)
    monkeypatch.setattr(adapter,'fit_history',fitting)
    mock_response(monkeypatch)
    value.complete(MESSAGES,seed=455,timeout=90,remaining_tokens=49152)
    assert seen == [16384-value.max_generation-64]
    assert saved['api/001-probes-request.json']['payload']['max_tokens']==value.max_generation


def test_long_history_drops_rounds_and_preserves_full_generation(monkeypatch):
    value,saved,_=client()
    value.reserve_output=True
    value.max_generation=4096
    mock_response(monkeypatch)
    messages=[*MESSAGES]
    for i in range(6):
        messages += [Message(role='assistant',content='x'*1800),
                     Message(role='tool',content='y'*1800,tool_call_id=str(i))]
    value.complete(messages,seed=455,timeout=90,remaining_tokens=200000)
    req=saved['api/001-probes-request.json']
    assert req['dropped_oldest_rounds']>0
    assert req['payload']['max_tokens']==4096
    assert req['payload']['messages'][:2]==adapter.conversation(MESSAGES)
    assert req['payload']['messages'][-2:]==adapter.conversation(messages)[-2:]
