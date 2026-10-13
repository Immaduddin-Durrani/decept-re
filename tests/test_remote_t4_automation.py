"""Verify launch provenance, stale log rejection and end-to-end orchestration offline."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('automation', ROOT / 'scripts/start_kaggle_remote_model_test.py')
automation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(automation)


def test_run_copy_and_fresh_quota():
    if not (ROOT / 'notebooks/decept_re_remote_t4_message_test.ipynb').exists():
        pytest.skip('Private deployment notebook must be generated locally from .env')
    original = json.loads((ROOT / 'notebooks/decept_re_remote_t4_message_test.ipynb').read_bytes())
    run = automation.prepare_notebook(copy.deepcopy(original), 3, 'new-run')
    code = ''.join(run['cells'][1]['source'])
    assert 'APPROVE_RUN = True' in code and 'QUOTA_HOURS_REMAINING = 3' in code
    assert 'RESET_TEAM_CHECKS_WAIVED = True' in code
    assert 'AUTOMATION_RUN_ID=' in code
    assert 'APPROVE_RUN = False' in ''.join(original['cells'][1]['source'])
    for quota in (2.49, float('inf'), float('nan')):
        with pytest.raises(ValueError):
            automation.prepare_notebook(copy.deepcopy(original), quota, 'test')


def test_automation_ignores_old_ready_and_requires_shutdown_archive(tmp_path, monkeypatch):
    if not (ROOT / 'notebooks/decept_re_remote_t4_message_test.ipynb').exists():
        pytest.skip('Private deployment notebook must be generated locally from .env')
    calls = []
    events = []
    tick = [0]
    monkeypatch.setattr(automation.time, 'monotonic', lambda: tick[0])
    monkeypatch.setattr(automation.time, 'sleep', lambda _: tick.__setitem__(0, tick[0] + 31))

    def run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(automation.subprocess, 'run', run)

    class Feed:
        def __init__(self, api):
            self.api = api
            self.stop = SimpleNamespace(set=lambda: None)
        def read(self):
            return self.api.kernels_logs(automation.REF)
    monkeypatch.setattr(automation, 'LogFeed', Feed)

    class FakeApi:
        attempts = 0

        def kernels_push(self, folder, **kwargs):
            metadata = json.loads((Path(folder) / 'kernel-metadata.json').read_text())
            assert kwargs == {'timeout': 5400, 'acc': 'NvidiaTeslaT4'}
            assert metadata['enable_gpu'] and metadata['is_private'] and metadata['enable_internet']
            assert metadata['machine_shape'] == 'NvidiaTeslaT4'
            return SimpleNamespace(error=None)

        def kernels_logs(self, ref):
            self.attempts += 1
            old = 'AUTOMATION_RUN_ID=old\n1s | READY | {"url":"https://old.trycloudflare.com"}\n'
            if self.attempts == 1:
                return old
            return old + 'AUTOMATION_RUN_ID=new\n2s | READY | {"url":"https://new.trycloudflare.com"}\n3s | NOTEBOOK_FINISHED | {"status":"stopped","gpu_processes_stopped":true}\n'

        def kernels_status(self, ref):
            return SimpleNamespace(status='complete' if self.attempts != 1 else 'queued')

        def kernels_output(self, ref, path, **kwargs):
            Path(path).mkdir()
            archive = Path(path) / 'remote-t4-test-results.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('SUMMARY.json', json.dumps({'status': 'stopped', 'stop_reason': 'authenticated_shutdown'}))
            archive.with_suffix('.zip.sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest())

    result = automation.workflow(FakeApi(), tmp_path, 3, 'new', lambda stage, **kw: events.append((stage, kw)))
    assert result['passed'] and result['notebook_completed']
    client = [c for c in calls if any('test_kaggle_remote_model.py' in arg for arg in c)]
    assert len(client) == 1 and 'https://new.trycloudflare.com' in client[0]
    assert 'https://old.trycloudflare.com' not in client[0]
    assert [e[0] for e in events].index('MODEL_READY') < [e[0] for e in events].index('RESULTS_DOWNLOADED')


def test_failed_remote_archive_exposes_reason(tmp_path):
    archive = tmp_path / 'remote-t4-test-results.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('SUMMARY.json', json.dumps({'status': 'failed'}))
        z.writestr('FAILURE.json', json.dumps({'error_type': 'RuntimeError', 'traceback': 'model load failed'}))
    archive.with_suffix('.zip.sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest())
    events = []
    with pytest.raises(RuntimeError):
        automation.check_archive(archive, lambda stage, **kw: events.append((stage, kw)))
    assert events == [('KAGGLE_ERROR_DETAIL', {'error_type': 'RuntimeError', 'error': 'model load failed'})]


def test_cancel_requested_is_still_active(tmp_path, monkeypatch):
    if not (ROOT / 'notebooks/decept_re_remote_t4_message_test.ipynb').exists():
        pytest.skip('Private deployment notebook must be generated locally from .env')
    monkeypatch.setattr(automation.subprocess, 'run', lambda *a, **kw: SimpleNamespace(returncode=0))
    api = SimpleNamespace(kernels_status=lambda _: SimpleNamespace(status='KernelWorkerStatus.CANCEL_REQUESTED'))
    # No push method: reaching upload would fail this test.
    with pytest.raises(RuntimeError, match='already active'):
        automation.workflow(api, tmp_path, 3, 'run', lambda *a, **kw: None)

