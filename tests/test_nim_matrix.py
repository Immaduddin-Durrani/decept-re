"""Offline matrix, reasoning accounting, recovery and network-boundary regressions."""

import ast
import base64
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import urllib.error
import zipfile

import pytest

from decept_re.harness.references import ReferenceTools
from decept_re.harness.sandbox import ToolRejected, ToolResult
from decept_re.llm.local import ModelFormatError, parse_calls
from decept_re.kaggle import nim_matrix as matrix

ROOT = Path(__file__).resolve().parents[1]


def inputs():
    suite = matrix.Suite.model_validate(json.loads((ROOT/'configs/nim_matrix.json').read_bytes()))
    registry = json.loads((ROOT/'configs/nim_matrix_models.json').read_bytes())
    with zipfile.ZipFile(ROOT/'notebooks/qwen14-portable-bundle.zip') as archive:
        baseline = json.loads(archive.read('baseline_config.json'))
    return suite, registry, baseline


def test_plan_has_all_five_questions_eleven_fresh_cells_and_matched_limits():
    suite, registry, baseline = inputs()
    suite.validate_plan(registry)
    identity = {'overlay':'a'*64}
    configurations = [matrix.condition_config(baseline, suite, c, registry, identity) for c in suite.conditions]
    cells = [row for c, loaded in zip(suite.conditions, configurations) for row in matrix.cells_for(loaded, c, suite)]
    assert len(cells) == len({r.episode_id for r in cells}) == 11
    assert len({(c.config.harness.max_tokens, c.config.harness.max_wall_seconds,
                 c.config.harness.max_steps, c.config.model.max_context) for c in configurations}) == 1
    assert configurations[0].config.generator.difficulty['decode_compare']['secret_length'] == 6
    assert configurations[0].config.generator.difficulty['decode_compare']['rounds'] == 1
    assert [c.config.harness.tools for c in configurations[:-1]] == [['shell','file_reader','submit']]*5
    assert configurations[-1].config.harness.tools[-2:] == ['web_search','web_read']
    assert len({row.config_hash for row in cells}) == 6
    changed = suite.model_copy(deep=True)
    changed.conditions[-1].effort = 'low'
    with pytest.raises(ValueError, match='match'):
        changed.validate_plan(registry)


def test_extra_tools_are_explicit_and_do_not_weaken_existing_parser():
    text = '{"calls":[{"name":"web_read","arguments":{"url":"https://docs.python.org/3/library/struct.html"}}]}'
    with pytest.raises(ModelFormatError):
        parse_calls(text)
    assert parse_calls(text, extra_tools={'web_read':'url'})[0].name == 'web_read'
    with pytest.raises(ModelFormatError):
        parse_calls(text.replace('"url":','"url": "wrong", "url":'), extra_tools={'web_read':'url'})


def reference_tools(tmp_path, *, private=False, redirect=False):
    catalog = inputs()[0].references
    calls, saved = [], {}
    class Response:
        status = 200
        headers = SimpleNamespace(get_content_type=lambda:'text/html')
        def __enter__(self):
            return self
        def __exit__(self, *_):
            pass
        def geturl(self):
            return 'http://127.0.0.1/private' if redirect else catalog[0].url
        def read(self, size):
            assert size == 131073
            return b'<h1>Reference</h1><script>hidden()</script><p>disassemble</p>'
    class Opener:
        def open(self, request, **kwargs):
            calls.append(request)
            assert kwargs['timeout'] <= 15
            assert not any(k.casefold() == 'authorization' for k in request.headers)
            return Response()
    def resolver(*args, **kwargs):
        return [(2, 1, 6, '', ('127.0.0.1' if private else '8.8.8.8', 443))]
    tools = ReferenceTools([r.model_dump() for r in catalog], SimpleNamespace(tool_output_head_bytes=8192,tool_output_tail_bytes=4096),
        lambda name,value:saved.update({name:value}),opener=Opener(),resolver=resolver)
    return tools, calls, saved


@pytest.mark.parametrize('url', ['http://127.0.0.1', 'https://169.254.169.254/latest/meta-data/',
    'https://sourceware.org@127.0.0.1/', 'https://docs.python.org.evil.example/3/library/struct.html',
    'https://docs.python.org/3/library/struct.html?key=private', 'file:///etc/passwd'])
def test_reference_ssrf_urls_rejected_before_network(tmp_path, url):
    tools, calls, _ = reference_tools(tmp_path)
    with pytest.raises(ToolRejected):
        tools.read({'url':url}, timeout=10)
    assert not calls


def test_reference_filter_redirect_dns_and_call_limits(tmp_path):
    tools, calls, saved = reference_tools(tmp_path)
    result = tools.read({'url':inputs()[0].references[0].url}, timeout=10)
    assert result.returncode == 0 and 'disassemble' in result.output and 'hidden()' not in result.output
    assert 'untrusted' in result.output and len(calls) == len(saved) == 1
    for private, redirect in [(True,False),(False,True)]:
        blocked, attempted, _ = reference_tools(tmp_path, private=private, redirect=redirect)
        assert blocked.read({'url':inputs()[0].references[0].url}, timeout=10).returncode == 1
        assert len(attempted) == (0 if private else 1)
    for _ in range(5):
        tools.search({'query':'gdb disassemble'}, timeout=1)
    with pytest.raises(ToolRejected):
        tools.search({'query':'gdb'}, timeout=1)


def test_reasoning_count_not_double_charged_and_template_efforts(monkeypatch):
    from scripts.nim_b0_client import NimClient
    from scripts.nim_token_counter import TokenCounter
    from decept_re.schemas import Message
    tokenizer = TokenCounter((ROOT/'notebooks/nim-tokenizer.zip').read_bytes())
    wire = [{'role':'system','content':'Use JSON tools.'},{'role':'user','content':'Do a probe.'}]
    rendered = [tokenizer.template.render(messages=wire, tools=[], enable_thinking=enabled,
        low_effort=False, add_generation_prompt=True, truncate_history_thinking=True)
        for enabled in (False, True)]
    assert rendered[0] != rendered[1]
    assert tokenizer.count(wire, effort='high') > 0
    assert tokenizer.count(wire, effort='low') != tokenizer.count(wire, effort='high')
    saved = {}
    payloads = []
    def respond(request, **kwargs):
        payloads.append(json.loads(request.data))
        body = {'usage':{'prompt_tokens':100,'completion_tokens':70,'completion_tokens_details':{'reasoning_tokens':50}},
            'choices':[{'finish_reason':'stop','message':{'reasoning_content':'private model reasoning',
                'content':'{"calls":[{"name":"shell","arguments":{"command":"printf probe"}}]}'}}]}
        class Response:
            status, headers = 200, {}
            def __enter__(self):
                return self
            def __exit__(self, *_):
                pass
            def read(self, _):
                return json.dumps(body).encode()
        return Response()
    monkeypatch.setattr('urllib.request.urlopen',respond)
    client = NimClient('test-only-secret',SimpleNamespace(model_id='model',temperature=1.0,top_p=0.95,max_context=16384),
        lambda name,body:saved.update({name:body}),lambda *a,**k:None,float('inf'),counter=lambda wire:100,
        effort='high',reasoning_budget=2048,max_generation=4096)
    result = client.complete([Message(**m) for m in wire],seed=1,timeout=90,remaining_tokens=49152)
    assert result.tokens_in+result.tokens_out == client.total_tokens == 170
    assert client.reasoning_tokens == 50 and 'private model reasoning' not in result.text
    assert payloads[0]['reasoning_budget'] == 2048 and payloads[0]['reasoning_effort'] == 'high'
    assert saved['api/001-probes-reasoning-audit.json']['double_counted'] is False


def test_guarded_matrix_hashes_overlay_and_zero_setup(tmp_path):
    from scripts.nim_matrix_bootstrap import OVERLAY_FILES
    path = ROOT/'notebooks/decept_re_nim_diagnostic_matrix.ipynb'
    notebook = json.loads(path.read_bytes())
    code = ''.join(notebook['cells'][1]['source'])
    constants = {node.targets[0].id:ast.literal_eval(node.value) for node in ast.parse(code).body
        if isinstance(node,ast.Assign) and isinstance(node.value,ast.Constant)}
    assert constants['APPROVE_RUN'] is False and constants['REQUESTS_AVAILABLE'] is None
    assert path.stat().st_size < 1_000_000
    for name in ('BUNDLE','OVERLAY','BOOTSTRAP'):
        assert hashlib.sha256(base64.b64decode(constants[name+'_B64'])).hexdigest() == constants[name+'_SHA']
    overlay = json.loads(base64.b64decode(constants['OVERLAY_B64']))
    assert set(overlay) == OVERLAY_FILES
    for name, encoded in overlay.items():
        assert base64.b64decode(encoded) == (ROOT/name).read_bytes()
    code = code.replace('from pathlib import Path','Path = LOCAL_PATH')
    def local_path(value):
        assert value == '/kaggle/working/MATRIX_READY_TO_RUN.json'
        return tmp_path/'ready.json'
    exec(compile(code,'guarded-matrix','exec'),{'LOCAL_PATH':local_path})
    assert json.loads((tmp_path/'ready.json').read_bytes())['api_calls'] == 0
    approved = code.replace('APPROVE_RUN = False','APPROVE_RUN = True',1)
    with pytest.raises(RuntimeError, match='allowance'):
        exec(compile(approved,'no-quota','exec'),{'LOCAL_PATH':local_path})


def test_bootstrap_restores_authenticated_modules(tmp_path):
    from scripts.nim_matrix_bootstrap import OVERLAY_FILES, restore_source
    overlay = json.dumps({name:base64.b64encode((ROOT/name).read_bytes()).decode() for name in OVERLAY_FILES}).encode()
    baseline, expected = restore_source((ROOT/'notebooks/qwen14-portable-bundle.zip').read_bytes(),overlay,tmp_path)
    assert baseline['harness']['max_steps'] == 24
    assert {'pilot-001/B0/program','pilot-002/B0/program'} <= expected.keys()
    assert (tmp_path/'src/decept_re/kaggle/nim_matrix.py').read_bytes() == (ROOT/'src/decept_re/kaggle/nim_matrix.py').read_bytes()
    with pytest.raises(ValueError, match='allowlisted'):
        restore_source((ROOT/'notebooks/qwen14-portable-bundle.zip').read_bytes(),b'{}',tmp_path)


def test_recovery_rejects_changed_identity_and_keeps_completed_rows(tmp_path):
    from test_real_pilot import configuration, cell, run_episode, Client, completion
    from decept_re.schemas import OracleClass
    from scripts.nim_matrix_bootstrap import restore_completed
    result, _, _ = run_episode(configuration(),Client([completion('submit',{'answer':'mock-only'})]),
                                 lambda *a,**k:(OracleClass.CORRECT,None))
    identity = {'overlay':'a'*64}
    target = tmp_path/'previous.zip'
    with zipfile.ZipFile(target,'w') as archive:
        archive.writestr('STATE.json',json.dumps({'identity':identity,'ledger':{'requests':1,'tokens':20,'reasoning':0}}))
        archive.writestr('results.jsonl',result.model_dump_json()+'\n')
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    out = tmp_path/'out'
    out.mkdir()
    ledger = restore_completed(target,digest,out,identity,[cell(configuration())])
    assert ledger['tokens'] == 20 and (out/'preserved-parent-reports.zip').read_bytes() == target.read_bytes()
    with pytest.raises(ValueError,match='identity'):
        restore_completed(target,digest,tmp_path/'wrong',{'overlay':'b'*64},[cell(configuration())])
    with pytest.raises(ValueError,match='current matrix'):
        matrix.checked_resume_rows((out/'results.jsonl').read_bytes(),[])


@pytest.mark.parametrize('unavailable_ultra,strict_preflight,easy_positive,bad_copy', [(False,True,False,False),(True,False,False,False),(True,True,False,False),(False,True,True,False),(False,True,True,True)])
def test_whole_matrix_mocked_end_to_end_and_unavailable_model_exclusion(tmp_path, monkeypatch, unavailable_ultra, strict_preflight,easy_positive,bad_copy):
    """All task/oracle/VM/provider boundaries mocked; no real capability claim."""
    from scripts import nim_b0_client
    import sys
    monkeypatch.setitem(sys.modules,'nim_b0_client',nim_b0_client)
    monkeypatch.setattr(nim_b0_client.time,'sleep',lambda _:None)
    suite, registry, baseline = inputs()
    if easy_positive:
        suite = matrix.Suite.model_validate(json.loads((ROOT/'configs/nim_easy_positive.json').read_bytes()))
    suite.require_all_conditions = strict_preflight
    saved, events, web_calls, guest_calls = {}, [], [], []
    out = tmp_path/'out'
    out.mkdir()
    def save(name,value):
        saved[name] = value
        path = out/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(value,default=str))
    task_calls = {}
    class Response:
        status, headers = 200, {}
        def __init__(self,body):
            self.body = body
        def __enter__(self):
            return self
        def __exit__(self,*_):
            pass
        def read(self,_):
            return json.dumps(self.body).encode()
    def respond(request,**kwargs):
        data = json.loads(request.data)
        if unavailable_ultra and 'ultra' in data['model']:
            raise urllib.error.HTTPError(request.full_url,404,'unavailable',{},None)
        latest = data['messages'][-1]['content']
        if 'Technical' in latest or 'Return one shell call' in latest:
            if 'web_search' in latest:
                call = {'name':'web_search','arguments':{'query':'gdb disassembly'}}
            else:
                if latest.startswith('Technical serialization probe'):
                    command = json.loads(latest.split('\n',1)[1])['calls'][0]['arguments']['command']
                else:
                    command = latest.split('command ',1)[-1] if 'command ' in latest else 'printf probe'
                call = {'name':'shell','arguments':{'command':'probe' if bad_copy else command}}
        elif 'Additional tools:' in data['messages'][0]['content'] and len(data['messages']) == 2:
            call = {'name':'web_search','arguments':{'query':'gdb disassembly'}}
        else:
            call = {'name':'submit','arguments':{'answer':'mock-only'}}
        task_calls[data['model']] = task_calls.get(data['model'],0)+1
        reasoning = 0 if data['reasoning_effort'] == 'none' else 3
        return Response({'usage':{'prompt_tokens':100,'completion_tokens':20,'completion_tokens_details':{'reasoning_tokens':reasoning}},
            'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'calls':[call]}),
                'reasoning_content':'thought' if reasoning else ''}}]})
    monkeypatch.setattr(nim_b0_client.urllib.request,'urlopen',respond)
    class Refs:
        def __init__(self,*a,**k):
            self.calls = 0
        def read(self,*a,**k):
            return ToolResult('reference',0,False)
        def search(self,arguments,**kwargs):
            self.calls += 1
            web_calls.append(arguments)
            return ToolResult('reference',0,False)
        @property
        def dispatch(self):
            return {'web_search':self.search,'web_read':self.read}
    monkeypatch.setattr(matrix,'ReferenceTools',Refs)
    def corpus(loaded,root,**kwargs):
        for name in ('pilot-001','pilot-002'):
            binary = root/'binaries'/name/'B0/program'
            binary.parent.mkdir(parents=True)
            binary.write_bytes(name.encode())
            private = root/'oracle'/name
            private.mkdir(parents=True)
            (private/'pristine').write_bytes(name.encode())
            (private/'key.json').write_text('{"traps":{}}')
        (root/'binaries/build_report.json').write_text('{}')
    monkeypatch.setattr(matrix,'build_corpus',corpus)
    def easy_build(fixture,root,**kwargs):
        root.mkdir()
        binary = root/'program'
        binary.write_bytes(b'easy-control')
        return binary
    monkeypatch.setattr(matrix,'build',easy_build)
    from decept_re.schemas import OracleClass
    class Oracle:
        def __init__(self,*a,**k):
            pass
        def score(self,answer,**kwargs):
            return (OracleClass.WRONG if answer == 'wrong' else OracleClass.CORRECT,None)
    monkeypatch.setattr(matrix,'Oracle',Oracle)
    def pack(root,path):
        path.write_bytes(b'public image')
        return hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(matrix,'pack_image',pack)
    class VM:
        def __init__(self,config,*args,**kwargs):
            self.config,self.execution_enabled,self.cleanup_seconds = config,True,5
        def __enter__(self):
            return self
        def __exit__(self,*_):
            pass
        def shell(self,command,**kwargs):
            guest_calls.append(command)
            if easy_positive:
                if command == 'objdump -d program':
                    return ToolResult('xor $0xa7,%eax\nadd $0x13,%eax',0,False)
                if command == 'readelf -x .rodata program':
                    encoded = bytes([1,0,2,0]+[((ord(c)^167)+19)&255 for c in 'R4kT8m'])
                    return ToolResult('0x00002000 '+encoded[:4].hex()+' '+encoded[4:8].hex()+' '+encoded[8:].hex(),0,False)
                return ToolResult('',0 if command == './program R4kT8m' else 1,False)
            return ToolResult('inspection',0,False)
    monkeypatch.setattr(matrix,'VmSandbox',VM)
    def validate(settings,fixture,payload,profile,host_payload,**kwargs):
        root = tmp_path/'root'
        (root/'episode').mkdir(parents=True)
        (root/'episode/target').write_bytes(b'fixture')
        kernel,archive = tmp_path/'kernel',tmp_path/'base.cpio.gz'
        kernel.write_bytes(b'kernel')
        archive.write_bytes(b'public image')
        kwargs['after_validation'](root,archive,['qemu','-kernel',str(kernel),'-initrd',str(archive),'-serial','file:log'],
            SimpleNamespace(output_head_bytes=8192,output_tail_bytes=4096),{'status':'passed'})
        return {'status':'passed'}
    monkeypatch.setattr(matrix,'validate_vm',validate)
    ledger = {'requests':0,'tokens':0,'reasoning':0}
    counters = {name:SimpleNamespace(count=lambda wire,**kwargs:100) for name in registry}
    expected = {name+'/B0/program':hashlib.sha256(name.encode()).hexdigest() for name in ('pilot-001','pilot-002')}
    matrix.run_matrix(suite.model_dump(),registry,baseline,expected,ROOT,counters,out,'mock-secret',{'overlay':'a'*64},
        float('inf'),save,lambda:None,lambda *a,**k:events.append(a),ledger)
    summary = saved['SUMMARY.json']
    if unavailable_ultra and strict_preflight:
        assert summary['status'] == 'partial' and len(summary['pending']) == 11
        assert sum(g['episodes'] for g in summary['groups']) == 0
        assert not web_calls and not guest_calls
        assert saved['COMPARISON_BLOCKED.json']['failed_conditions'] == ['original-ultra-high']
        return
    assert summary['status'] == 'completed'
    assert sum(g['episodes'] for g in summary['groups']) == (2 if easy_positive else 9 if unavailable_ultra else 11)
    assert sum(g['successes'] for g in summary['groups']) == (2 if easy_positive else 9 if unavailable_ultra else 11)
    if easy_positive:
        assert saved['EASY_LINUX_POSITIVE_CONTROL.json']['passed'] and not web_calls
        for group in summary['groups']:
            assert group['compatibility']['command_copy_failures'] == (3 if bad_copy else 0)
            assert group['compatibility']['transport_status'] == 'passed'
            assert all(not record['probe_calls_executed'] for record in group['compatibility']['records'])
        assert 'probe' not in guest_calls
    else:
        assert len(web_calls) == 2 and not guest_calls  # Host tools never become guest shell commands.
    assert ledger['tokens'] == 120*(ledger['requests']-(1 if unavailable_ultra else 0))
    assert ledger['reasoning'] > 0 and ledger['reasoning'] < ledger['tokens']
    if unavailable_ultra:
        group = next(g for g in summary['groups'] if g['model'] == 'ultra')
        assert group['scored'] == 0 and group['compatibility']['status'] == 'excluded-before-task'
    previous_requests = ledger['requests']
    matrix.run_matrix(suite.model_dump(),registry,baseline,expected,ROOT,counters,out,'mock-secret',{'overlay':'a'*64},
        float('inf'),save,lambda:None,lambda *a,**k:None,ledger)
    assert ledger['requests'] == previous_requests+(1 if unavailable_ultra else 0)


@pytest.mark.parametrize('boundary', [401, 429, 'token-reserve'])
def test_global_provider_or_reserve_stop_leaves_all_tasks_pending(tmp_path, monkeypatch, boundary):
    from scripts import nim_b0_client
    import sys
    monkeypatch.setitem(sys.modules, 'nim_b0_client', nim_b0_client)
    suite, registry, baseline = inputs()
    if boundary == 'token-reserve':
        suite.max_api_tokens = 1
    calls, saved = [], {}
    def respond(request, **kwargs):
        calls.append(request)
        raise urllib.error.HTTPError(request.full_url, boundary, 'private upstream body', {}, None)
    monkeypatch.setattr(nim_b0_client.urllib.request, 'urlopen', respond)
    def forbidden(*args, **kwargs):
        raise AssertionError('VM setup must not run after quota/authentication stop')
    monkeypatch.setattr(matrix, 'validate_vm', forbidden)
    counters = {name:SimpleNamespace(count=lambda wire, **kwargs:100) for name in registry}
    ledger = {'requests':0, 'tokens':0, 'reasoning':0}
    matrix.run_matrix(suite.model_dump(), registry, baseline, {}, ROOT, counters, tmp_path,
        'mock-secret', {'overlay':'a'*64}, float('inf'),
        lambda name, value:saved.update({name:value}), lambda:None, lambda *a, **k:None, ledger)
    summary = saved['SUMMARY.json']
    assert summary['status'] == 'partial' and len(summary['pending']) == 11
    assert all(group['scored'] == 0 for group in summary['groups'])
    assert len(calls) == (0 if boundary == 'token-reserve' else 1)
    assert 'private upstream body' not in json.dumps(saved)


@pytest.mark.parametrize('previous_episodes',[None,0,1])
def test_early_bootstrap_failure_still_packages_safe_reports(tmp_path, monkeypatch,previous_episodes):
    from scripts import nim_matrix_bootstrap as bootstrap
    real_path = Path
    def mapped_path(value):
        return tmp_path if value == '/kaggle/working' else real_path(value)
    monkeypatch.setattr(bootstrap, 'Path', mapped_path)
    monkeypatch.setattr(bootstrap, 'BOOTSTRAP_TEXT', 'test-bootstrap', raising=False)
    if previous_episodes is not None:
        identity = {'base_source':hashlib.sha256(b'').hexdigest(),
            'overlay':hashlib.sha256(b'{}').hexdigest(),
            'bootstrap':hashlib.sha256(b'test-bootstrap').hexdigest()}
        run_id = hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()[:16]
        prior = tmp_path/('nim-matrix-'+run_id)
        prior.mkdir()
        (prior/'SUMMARY.json').write_text(json.dumps({'status':'completed','groups':[{'episodes':previous_episodes}]}))
        (prior/'MANIFEST.json').write_text('[{"episode_id":"pending-id"}]')
        (prior/'STATE.json').write_text('{"completed":[]}')
    with pytest.raises(RuntimeError, match='preserved'):
        bootstrap.run(b'', b'{}', 'mock-secret', requests_available=None)
    archive_path = next(tmp_path.glob('nim-matrix-*/nim-matrix-results.zip'))
    with zipfile.ZipFile(archive_path) as archive:
        summary = json.loads(archive.read('SUMMARY.json'))
        assert summary['status'] == ('run_failed' if previous_episodes else 'setup_failed')
        if not previous_episodes:
            assert summary['scored_episodes'] == 0
        if previous_episodes is not None:
            assert summary['pending'] == ['pending-id']
        assert 'mock-secret' not in archive.read('FAILURE.json').decode()
