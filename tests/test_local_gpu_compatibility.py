"""Offline diagnostic boundaries: exact profile transport, evidence and resume caps."""

import hashlib
import json
from types import SimpleNamespace
import zipfile

import pytest

from decept_re.kaggle import compatibility_artifacts as artifacts
from decept_re.kaggle import local_gpu_compatibility as gpu
from decept_re.kaggle import vm_diagnostics as diagnostics
from decept_re.kaggle.llama_compatibility import LlamaCompatibilityClient
from decept_re.llm.local import ModelUnavailable
from decept_re.schemas import Message


def client(**options):
    return LlamaCompatibilityClient('',SimpleNamespace(model_id='pinned-gguf',
        max_context=16384,temperature=1,top_p=.95),lambda *args:None,
        lambda *args,**kwargs:None,float('inf'),request_limit=40,token_limit=100000,
        max_generation=4096,**options)


def response(reasoning='thought'):
    return {'usage':{'prompt_tokens':30,'completion_tokens':10},
        'choices':[{'message':{'content':'{"command":"file /task/program","reason":"triage"}',
            'reasoning_content':reasoning},'finish_reason':'stop'}]}


def test_sampling_and_thinking_match_counter_and_generation(monkeypatch):
    adapter=client(profile_options={'request_fields':{'temperature':.7,'top_p':.8,
        'top_k':20,'chat_template_kwargs':{'enable_thinking':True}}})
    calls=[]
    def request(path,body,timeout):
        calls.append((path,body))
        return {'prompt':'serialized'} if path=='/apply-template' else (
            {'tokens':list(range(30))} if path=='/tokenize' else response())
    monkeypatch.setattr(adapter,'request',request)
    messages=[Message(role='system',content='fixed'),Message(role='user',content='task')]
    first=adapter.complete(messages,seed=1,timeout=30,remaining_tokens=100000)
    messages.extend([Message(role='assistant',content=first.text),Message(role='tool',content='ELF')])
    adapter.complete(messages,seed=1,timeout=30,remaining_tokens=99960)
    generations=[body for path,body in calls if path=='/v1/chat/completions']
    assert generations[0]['temperature']==.7 and generations[0]['top_k']==20
    assert generations[1]['messages'][2]['reasoning_content']=='thought'
    for path,body in calls:
        if path=='/apply-template':
            assert body['chat_template_kwargs']=={'enable_thinking':True}
        if path=='/tokenize':
            assert body['add_special'] is False


def test_missing_usage_reserves_without_claiming_zero_spend(monkeypatch):
    adapter=client()
    monkeypatch.setattr(adapter,'count',lambda *args:30)
    monkeypatch.setattr(adapter,'request',lambda *args:{**response(),'usage':{}})
    with pytest.raises(ModelUnavailable,match='Missing exact'):
        adapter.complete([Message(role='user',content='task')],seed=1,timeout=30,remaining_tokens=100000)
    assert adapter.sequence==1 and adapter.total_tokens==0
    assert adapter.pending_unknown_usage_reserved==4190
    assert adapter.last_failure['error_type']=='MissingServerUsage'


def test_profile_cannot_override_model_identity():
    with pytest.raises(ValueError,match='Unsupported GPU profile'):
        client(profile_options={'request_fields':{'model':'replacement'}})


def test_resume_archive_roundtrip_and_rejects_guest_binary(tmp_path):
    source=tmp_path/'source'
    source.mkdir()
    (source/'SUMMARY.json').write_text('{"status":"running"}')
    (source/'hs_err_pid1.log').write_text('crash evidence')
    archive=tmp_path/'reports.zip'
    artifacts.pack_reports(source,archive)
    target=tmp_path/'restored'
    artifacts.restore_reports(archive,target,artifacts.sha(archive))
    assert (target/'hs_err_pid1.log').read_text()=='crash evidence'
    bad=tmp_path/'bad.zip'
    blob=b'guest'
    with zipfile.ZipFile(bad,'w') as stream:
        stream.writestr('models/private.gz',blob)
        stream.writestr('REPORT_CHECKSUMS.json',json.dumps({'models/private.gz':hashlib.sha256(blob).hexdigest()}))
    with pytest.raises(ValueError,match='non-report'):
        artifacts.restore_reports(bad,tmp_path/'rejected',artifacts.sha(bad))
    assert not (tmp_path/'rejected').exists()


def test_expired_crash_export_never_contacts_guest(tmp_path,monkeypatch):
    vm=SimpleNamespace(shell=lambda *args,**kwargs:pytest.fail('Guest called after deadline'))
    monkeypatch.setattr(diagnostics.time,'monotonic',lambda:10)
    diagnostics.export_guest(vm,tmp_path/'diagnostics',deadline=9)
    result=json.loads((tmp_path/'diagnostics/EXPORT.json').read_bytes())
    assert result['files']==[] and result['stop_reason']=='diagnostic_deadline'


def test_invocation_logs_export_with_distinct_paths_and_reject_traversal(tmp_path):
    import base64
    paths = ['/work/ghidra-invocations/run.first/analysis.log',
             '/work/ghidra-invocations/run.second/analysis.log',
             '/work/ghidra-invocations/run.bad/../../secret.log']
    calls = []
    def shell(command, **kwargs):
        calls.append(command)
        if len(calls) == 1:
            return SimpleNamespace(returncode=0, timed_out=False, output=json.dumps(paths))
        return SimpleNamespace(returncode=0, timed_out=False,
                               output=base64.b64encode(b'bounded diagnostic').decode())
    diagnostics.export_guest(SimpleNamespace(shell=shell), tmp_path/'diagnostics')
    evidence = json.loads((tmp_path/'diagnostics/EXPORT.json').read_bytes())
    assert len(evidence['files']) == 2
    assert (tmp_path/'diagnostics/ghidra-invocations/run.first/analysis.log').read_bytes() == b'bounded diagnostic'
    assert (tmp_path/'diagnostics/ghidra-invocations/run.second/analysis.log').exists()
    assert len(calls) == 3


def test_exhausted_resume_does_not_download_or_boot(tmp_path,monkeypatch):
    out=tmp_path/'data/test'
    out.mkdir(parents=True)
    (out/'GPU_STATE.json').write_text(json.dumps({'elapsed_s':18000,'completed':{},'pending':{},'attempts':{}}))
    config=tmp_path/'config.json'
    config.write_text(json.dumps({'runtime':'kaggle','accelerator':'tcg','batch_seconds':18000,
        'output':'data/test','models':[],'profiles':[]}))
    monkeypatch.setattr(gpu,'project_root',lambda:tmp_path)
    monkeypatch.setattr(gpu,'sha',lambda path:'fixed')
    monkeypatch.setattr(gpu,'install_diagnostics',lambda *args,**kwargs:lambda:None)
    monkeypatch.setattr(gpu.subprocess,'check_output',lambda *args,**kwargs:'Tesla T4, 15360 MiB\nTesla T4, 15360 MiB\n')
    monkeypatch.setattr(gpu,'download',lambda *args:pytest.fail('Download after cap'))
    monkeypatch.setattr(gpu,'validate_tools',lambda *args:pytest.fail('Boot after cap'))
    assert gpu.run(config)==1
    assert json.loads((out/'SUMMARY.json').read_bytes())['failure_type']=='TimeoutError'


def test_completed_fingerprint_includes_prompt_model_and_limits():
    settings={'paper_prompt_version':'v2','episode_seconds':2400}
    spec={'id':'model-thinking','template_kwargs':{'enable_thinking':True}}
    model={'sha256':'original'}
    original=gpu.profile_fingerprint(settings,spec,model)
    assert original!=gpu.profile_fingerprint({**settings,'episode_seconds':600},spec,model)
    assert original!=gpu.profile_fingerprint(settings,spec,{'sha256':'other'})


def test_source_resume_requires_amendment_and_preserves_completed_cells(tmp_path,monkeypatch):
    out=tmp_path/'data/test'
    out.mkdir(parents=True)
    (out/'GPU_STATE.json').write_text(json.dumps({'elapsed_s':18000,'completed':{},'pending':{},'attempts':{}}))
    config=tmp_path/'config.json'
    settings={'runtime':'kaggle','accelerator':'tcg','batch_seconds':18000,
        'output':'data/test','models':[{'id':'local','sha256':'weights'}],
        'profiles':[{'id':'local-on','model':'local'}]}
    config.write_text(json.dumps(settings))
    monkeypatch.setattr(gpu,'project_root',lambda:tmp_path)
    monkeypatch.setattr(gpu,'sha',lambda path:'original')
    monkeypatch.setattr(gpu,'install_diagnostics',lambda *args,**kwargs:lambda:None)
    monkeypatch.setattr(gpu.subprocess,'check_output',lambda *args,**kwargs:'T4, 15360 MiB\nT4, 15360 MiB\n')
    assert gpu.run(config)==1
    state=json.loads((out/'GPU_STATE.json').read_bytes())
    fingerprint=gpu.profile_fingerprint(settings,settings['profiles'][0],settings['models'][0])
    state['completed']['local-on']={'fingerprint':fingerprint,'status':'working'}
    (out/'GPU_STATE.json').write_text(json.dumps(state))
    before=(out/'GPU_STATE.json').read_bytes()
    monkeypatch.setattr(gpu,'sha',lambda path:'fixed')
    with pytest.raises(ValueError,match='explicit source-fix'):
        gpu.run(config)
    assert (out/'GPU_STATE.json').read_bytes()==before
    assert gpu.run(config,accept_source_fix=True)==1
    amended=json.loads((out/'GPU_STATE.json').read_bytes())
    assert amended['completed']['local-on']['fingerprint']==fingerprint
    assert amended['source_fix_amendments'][-1]['completed_fingerprints_preserved'] is True
    settings['profiles'][0]['template_kwargs']={'enable_thinking':False}
    config.write_text(json.dumps(settings))
    with pytest.raises(ValueError,match='completed profile fingerprint'):
        gpu.run(config,accept_source_fix=True)
