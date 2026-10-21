"""Offline transport fixtures only: no real API requests or subprocesses."""
import importlib.util
import io
import json
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location('exact_diagnostic',Path(__file__).with_name('diagnose_step5_exact_transport.py'))
diag=importlib.util.module_from_spec(spec);spec.loader.exec_module(diag)


def test_exact_failed_payload_and_all_settings_preserved():
    payload,meta=diag.make_payload()
    original=json.loads(diag.REFERENCE.read_bytes())['payload']
    original['messages'][0]['content']=original['messages'][0]['content'].replace(
        'Valid ta[REDACTED] multiline-script example:','Valid task-independent multiline-script example:')
    assert payload==original and len(payload['messages'])==12
    assert meta['actual_message_wire_sha256']=='c762292fb5f19ba4feb83e52c3e016b020da15d26c4d564f974237966d516565'
    assert meta['diagnostic_prompt_tokens']==9797
    streamed=dict(payload,stream=True)
    assert {k for k in original if original[k]!=streamed[k]}=={'stream'}
    assert 'stream_options' not in streamed


def test_changed_source_is_rejected(tmp_path,monkeypatch):
    path=tmp_path/'changed.json';path.write_text('{}')
    monkeypatch.setattr(diag,'REFERENCE',path)
    with pytest.raises(ValueError,match='changed'):diag.make_payload()


@pytest.mark.parametrize('streaming',[False,True])
def test_fixture_transport_records_completion_without_tools(tmp_path,monkeypatch,streaming):
    import dotenv
    payload,_=diag.make_payload()
    diag.save(tmp_path/'PAYLOAD.json',payload)
    monkeypatch.setattr(dotenv,'dotenv_values',lambda *a,**k:{'NVIDIA_KEY':'offline-fixture'})
    captured=[]
    final='{"command":"never execute this","reason":"fixture"}'
    usage={'total_tokens':9900}
    chunks=[{'choices':[{'delta':{'reasoning_content':'fixture reasoning'}}]},
            {'choices':[{'delta':{'content':final},'finish_reason':'stop'}],'usage':usage}]
    raw=b''.join(b'data: '+json.dumps(x).encode()+b'\n\n' for x in chunks)+b'data: [DONE]\n\n' if streaming else json.dumps({'choices':[{'message':{'content':final},'finish_reason':'stop'}],'usage':usage}).encode()
    class Response(io.BytesIO):
        status=200
        headers={'NVCF-REQID':'offline-id'}
    class Opener:
        def open(self,request,timeout):
            captured.append(json.loads(request.data));return Response(raw)
    monkeypatch.setattr(diag.urllib.request,'build_opener',lambda *a:Opener())
    monkeypatch.setattr(diag.subprocess,'Popen',lambda *a,**k:pytest.fail('No subprocess/tool permitted'))
    diag.child(tmp_path,streaming,360)
    result=json.loads((tmp_path/('streaming.json' if streaming else 'nonstreaming.json')).read_bytes())
    assert captured==[dict(payload,stream=streaming)]
    mode='streaming' if streaming else 'nonstreaming'
    recorded=json.loads((tmp_path/(mode+'-request.json')).read_bytes())
    assert recorded['payload']==captured[0] and recorded['authentication_logged'] is False
    recorded_raw=(tmp_path/(mode+('-response.sse' if streaming else '-response.json'))).read_bytes()
    assert raw.startswith(recorded_raw)
    assert recorded_raw.rstrip().endswith(b'[DONE]') if streaming else recorded_raw==raw
    assert result['status']=='responded_complete' and result['final_text']==final
    assert result['tools_executed'] is False and result['usage']==usage
    assert result['provider_request_id']=='offline-id'
    if streaming:assert 'first_reasoning_s' in result and 'first_final_s' in result
    else:assert 'first_body_byte_s' in result


def test_timeout_retains_partial_stream_timing(tmp_path,monkeypatch):
    import dotenv
    payload,_=diag.make_payload();diag.save(tmp_path/'PAYLOAD.json',payload)
    monkeypatch.setattr(dotenv,'dotenv_values',lambda *a,**k:{'NVIDIA_KEY':'offline-fixture'})
    class Response:
        status=200
        headers={}
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def __iter__(self):
            yield b'data: {"choices":[{"delta":{"reasoning_content":"thinking"}}]}\n'
            raise TimeoutError()
    class Opener:
        def open(self,*a,**k):return Response()
    monkeypatch.setattr(diag.urllib.request,'build_opener',lambda *a:Opener())
    diag.child(tmp_path,True,360)
    result=json.loads((tmp_path/'streaming.json').read_bytes())
    assert result['status']=='timeout' and result['http_status']==200
    assert 'first_reasoning_s' in result and result['usage'] is None


def test_existing_allowance_never_resends(tmp_path,monkeypatch):
    monkeypatch.setattr(diag,'HOME',tmp_path)
    diag.save(tmp_path/'ALLOWANCE.json',{'output':str(tmp_path/'prior')})
    monkeypatch.setattr(diag,'make_payload',lambda:pytest.fail('No repeat permitted'))
    diag.run()
