"""No-run guard, authenticated embedding, and hostile recovery verification."""

import ast
import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import zipfile

import pytest


ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('gpu_notebook_builder',
    ROOT/'scripts/build_kaggle_candidate_compatibility_notebook.py')
builder=importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def test_successful_tcg_environment_limits_are_preserved():
    baseline=json.loads((ROOT/'configs/nim_kaggle_rich_validation.json').read_bytes())
    current=json.loads(builder.CONFIG.read_bytes())
    keys=('accelerator','boot_seconds','command_seconds','guest_command_seconds',
          'command_memory_bytes','memory_mb','oracle_memory_mb','process_cpu_seconds',
          'process_memory_bytes','validation_vm_lifetime','ghidra_read_only',
          'streaming_boot','validated_tools','paper_environment','paper_prompt_version',
          'context_tokens','generation_tokens','episode_seconds','episode_steps',
          'provider_retry','request_timeout')
    for key in keys:
        assert current[key] == baseline[key], key
    from decept_re.kaggle.ghidra_diagnostics import JAVA_FLAGS, WRAPPER
    assert JAVA_FLAGS == ('-Xshare:off -Xms16m -Xmx512m -XX:+UseSerialGC '
        '-XX:-UseCompressedOops -XX:-UseCompressedClassPointers '
        '-XX:ReservedCodeCacheSize=32m -XX:MaxMetaspaceSize=256m -XX:ThreadStackSize=256')
    assert b'mktemp' not in WRAPPER
    assert b'tempfile.mkdtemp' in WRAPPER
    assert b'-readOnly -scriptPath /harness -postScript Decompile.java' in WRAPPER


def notebook_source():
    nb=json.loads(builder.NOTEBOOK.read_bytes())
    return ''.join(next(c['source'] for c in nb['cells'] if c['cell_type']=='code'))


def test_disabled_notebook_never_reaches_setup(monkeypatch,capsys):
    def forbidden(*args,**kwargs):
        raise AssertionError('Disabled notebook performed filesystem/setup work')
    monkeypatch.setattr(Path,'mkdir',forbidden)
    monkeypatch.setattr(Path,'write_bytes',forbidden)
    namespace={}
    exec(compile(notebook_source(),'<guarded-notebook>','exec'),namespace)
    assert namespace['APPROVE_RUN'] is False
    assert 'No setup, GPU inference or hosted requests started' in capsys.readouterr().out


def test_embedded_archive_matches_every_source_checksum():
    assignments={}
    for node in ast.parse(notebook_source()).body:
        if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name):
            if node.targets[0].id in ('SOURCE_B64','SOURCE_SHA256'):
                assignments[node.targets[0].id]=ast.literal_eval(node.value)
    blob=base64.b64decode(assignments['SOURCE_B64'],validate=True)
    assert hashlib.sha256(blob).hexdigest()==assignments['SOURCE_SHA256']
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        manifest=json.loads(archive.read('SOURCE_CHECKSUMS.json'))
        assert set(manifest)==set(archive.namelist())-{'SOURCE_CHECKSUMS.json'}
        assert 'notebooks/qwen14-portable-bundle.zip' in manifest
        for name,digest in manifest.items():
            assert hashlib.sha256(archive.read(name)).hexdigest()==digest
        settings=json.loads(archive.read('configs/local_gpu_candidate_compatibility.json'))
        assert settings['batch_seconds']==18000
        assert settings['episode_seconds']==2400
        assert len(settings['models'])==4 and len(settings['profiles'])==10
        assert settings['fresh_tasks']==[{'program_id':'easy-fresh-001','seed':90601}]
        assert settings['ghidra_fresh_cache'] is True
        assert settings['campaign_elapsed_floor_s'] == 1469.85
        assert 'src/decept_re/kaggle/ghidra_diagnostics.py' in manifest


def recovery_zip(path,name,content):
    with zipfile.ZipFile(path,'w') as archive:
        archive.writestr(name,content)
        archive.writestr('REPORT_CHECKSUMS.json',json.dumps({name:hashlib.sha256(content).hexdigest()}))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_recovery_rejects_traversal_before_writing(tmp_path):
    namespace={}
    exec(compile(builder.BOOTSTRAP,'<bootstrap>','exec'),namespace)
    out=tmp_path/'out'
    out.mkdir()
    source=tmp_path/'saved.zip'
    digest=recovery_zip(source,'../escaped.json',b'{}')
    with pytest.raises(ValueError,match='Unsafe recovery'):
        namespace['restore_checkpoint'](source,out,digest)
    assert not (tmp_path/'escaped.json').exists()


def test_recovery_retains_campaign_elapsed_and_existing_evidence(tmp_path):
    namespace={}
    exec(compile(builder.BOOTSTRAP,'<bootstrap>','exec'),namespace)
    out=tmp_path/'out'
    out.mkdir()
    source=tmp_path/'saved.zip'
    content=json.dumps({'elapsed_s':6200,'completed':{'one':{'status':'working'}}}).encode()
    digest=recovery_zip(source,'GPU_STATE.json',content)
    namespace['restore_checkpoint'](source,out,digest)
    assert json.loads((out/'GPU_STATE.json').read_bytes())['elapsed_s']==6200
    (out/'GPU_STATE.json').write_bytes(b'different evidence')
    with pytest.raises(ValueError,match='overwrite different evidence'):
        namespace['restore_checkpoint'](source,out,digest)
    assert (out/'GPU_STATE.json').read_bytes()==b'different evidence'
