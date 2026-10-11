"""Gate ordering and exact one-episode handoff, without live provider requests."""
import ast
import base64
import hashlib
import io
import json
from pathlib import Path
import zipfile

import pytest
from decept_re.kaggle import wrapper_smoke


def test_wrapper_failure_never_starts_model(monkeypatch, tmp_path):
    monkeypatch.setattr(wrapper_smoke, 'project_root', lambda: tmp_path)
    def fail(*args, **kwargs):
        assert kwargs['checks']['ghidra'] == 'ghidra-decompile /task/program'
        raise RuntimeError('wrapper failed')
    monkeypatch.setattr(wrapper_smoke, 'validate_tools', fail)
    monkeypatch.setattr(wrapper_smoke, 'run_episode', lambda *a, **k: pytest.fail('Model started after failed gate'))
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'profiles': [{}], 'fresh_tasks': [{}], 'output': 'output'}))
    assert wrapper_smoke.run(config) == 1
    summary = json.loads((tmp_path / 'output/SUMMARY.json').read_bytes())
    assert summary['stage'] == 'fresh_vm_wrapper_gate' and summary['error'] == 'wrapper failed'


def test_one_episode_receives_same_task_and_budgets(monkeypatch, tmp_path):
    monkeypatch.setattr(wrapper_smoke, 'project_root', lambda: tmp_path)
    monkeypatch.setattr(wrapper_smoke, 'validate_tools', lambda *a, **k: None)
    called = []
    def episode(path, **kwargs):
        settings = json.loads(path.read_bytes())
        called.append(settings)
        assert settings['fresh_task'] == {'program_id': 'easy-fresh-001', 'seed': 90601}
        assert 'fresh_tasks' not in settings and len(settings['profiles']) == 1
        out = Path(settings['output'])
        out.mkdir()
        (out / 'SUMMARY.json').write_text(json.dumps({'status': 'completed', 'records': [{'outcome': True}]}))
    monkeypatch.setattr(wrapper_smoke, 'run_episode', episode)
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'profiles': [{'id': 'ultra-high', 'budget': 200000}],
        'fresh_tasks': [{'program_id': 'easy-fresh-001', 'seed': 90601}],
        'output': 'output', 'batch_seconds': 7200, 'command_memory_bytes': 2147483648}))
    assert wrapper_smoke.run(config) == 0 and len(called) == 1
    assert called[0]['command_memory_bytes'] == 2147483648


def test_notebook_authenticated_payload_and_fixed_limits():
    root = Path(__file__).resolve().parents[1]
    notebook = json.loads((root / 'notebooks/decept_re_nim_wrapper_smoke.ipynb').read_bytes())
    values = {node.targets[0].id: ast.literal_eval(node.value)
        for cell in notebook['cells'] if cell['cell_type'] == 'code'
        for node in ast.parse(''.join(cell['source'])).body if isinstance(node, ast.Assign)}
    assert values['APPROVE_RUN'] is False
    source = base64.b64decode(values['SOURCE_B64'], validate=True)
    bootstrap = base64.b64decode(values['BOOTSTRAP_B64'], validate=True)
    assert hashlib.sha256(source).hexdigest() == values['SOURCE_SHA']
    assert hashlib.sha256(bootstrap).hexdigest() == values['BOOTSTRAP_SHA']
    with zipfile.ZipFile(io.BytesIO(source)) as archive:
        config = json.loads(archive.read('configs/nim_kaggle_wrapper_smoke.json'))
        assert len(config['profiles']) == len(config['fresh_tasks']) == 1
        assert config['profiles'][0]['id'] == 'ultra-high'
        assert config['memory_mb'] == 4096 and config['command_memory_bytes'] == 2147483648
        assert config['command_seconds'] == config['guest_command_seconds'] == 900
        assert config['episode_steps'] == 24 and config['paper_prompt_version'] == 'v2'
    assert b'from decept_re.kaggle.wrapper_smoke import run as validate' in bootstrap
    assert b'"episodes": 1' in bootstrap
    assert b'nim-wrapper-smoke-results.zip' in bootstrap
