import io
import json
import urllib.request
import urllib.error
import subprocess
import sys
from types import SimpleNamespace

import pytest

from scripts import diagnose_kimi_410 as diagnostic
from decept_re.orchestration.storage import atomic_json
from decept_re.kaggle.provider_retry import complete_with_retry
from decept_re.llm.local import ModelUnavailable


def test_unknown_reserve_journal_is_idempotent_and_preserves_actual_usage(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostic, 'OUT', tmp_path)
    before = dict(requests=81, tokens=396037, unknown_usage_reserved=49152)
    after = {**before, 'unknown_usage_reserved': 65536}
    atomic_json(tmp_path / 'SHARED_API_LEDGER.json', before)
    changes = {'SHARED_API_LEDGER.json': dict(before=before, after=after)}
    diagnostic.apply_journal(tmp_path / 'journal.json', changes)
    diagnostic.apply_journal(tmp_path / 'journal.json', changes)
    assert json.loads((tmp_path / 'SHARED_API_LEDGER.json').read_bytes()) == after
    atomic_json(tmp_path / 'SHARED_API_LEDGER.json', {**after, 'requests': 82})
    with pytest.raises(ValueError, match='ledger change'):
        diagnostic.apply_journal(tmp_path / 'journal.json', changes)


def test_diagnostic_refuses_auth_redirect():
    request = urllib.request.Request('https://integrate.api.nvidia.com/v1/chat/completions')
    assert diagnostic.NoRedirect().redirect_request(request, io.BytesIO(), 302, 'move', {},
                                                    'https://other.example/') is None


def test_direct_script_cli_loads_without_calling_provider():
    result = subprocess.run([sys.executable, str(diagnostic.ROOT / 'scripts/diagnose_kimi_410.py'), '--help'],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 0 and '--run' in result.stdout


def test_410_is_reserved_once_and_never_retried():
    saved, events, reserves = {}, [], []
    client = SimpleNamespace(sequence=0, scope_unknown_reserved=0, scope='probe',
        model=SimpleNamespace(max_context=16384),
        save=lambda name, value: saved.update({name: value}))

    def attempt(kwargs):
        client.sequence += 1
        client.last_failure = dict(http_status=410, timestamp_utc='2026-10-16T00:00:00Z',
            validation={'detail': 'The requested model reached end of life.'})
        raise ModelUnavailable('HTTP 410')

    with pytest.raises(ModelUnavailable):
        complete_with_retry(client, attempt, dict(timeout=25, remaining_tokens=200000),
                            reserves.append, lambda *a, **kw: events.append((a, kw)))
    assert client.sequence == 1 and reserves == [16384]
    assert client.last_failure['model_unavailable'] is True
    assert client.last_failure['action'] == 'provider_stop'
    assert events[-1][1]['http_status'] == 410


def test_adapter_retains_only_sanitized_410_explanation(monkeypatch):
    from test_nim_b0 import adapter, client, MESSAGES
    value, saved, _ = client()
    blob = json.dumps(dict(type='about:blank', detail='Model retired; ' + value.key,
                           ignored='not an allowed diagnostic field')).encode()

    def reject(*args, **kwargs):
        raise urllib.error.HTTPError(diagnostic.ENDPOINT, 410, 'Gone', {}, io.BytesIO(blob))

    monkeypatch.setattr(adapter.urllib.request, 'urlopen', reject)
    with pytest.raises(ModelUnavailable):
        value.complete(MESSAGES, seed=455, timeout=25, remaining_tokens=49152)
    error = saved['api/001-probes-error.json']
    assert error['validation']['detail'] == 'Model retired; [REDACTED]'
    assert value.key not in json.dumps(saved)
    assert 'ignored' not in error['validation']
