"""Offline transport fakes only; never checks an actual endpoint."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import pytest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
import check_step5_availability as health


class FakePacer:
    @contextmanager
    def attempt(self,seconds):
        yield seconds-3


def test_offline_preview_never_reads_key_or_sends(monkeypatch,tmp_path):
    monkeypatch.setattr(health,'HOME',tmp_path/'check')
    assert health.preview()['status']=='offline_preview_no_network'
    assert health.preview()['limits']['max_requests']==2
    assert not health.HOME.exists()


def test_exact_model_two_requests_no_vm_and_key_restored(monkeypatch,tmp_path):
    monkeypatch.setattr(health,'HOME',tmp_path/'check')
    monkeypatch.setenv('NVIDIA_KEY','original-test-value')
    calls=[]
    def invoke(kind,model,seconds):
        calls.append((kind,model,seconds))
        if kind=='list': return dict(status='listed',ids=[health.MODEL,'other/model'],http_status=200)
        return dict(status='responded_correct',http_status=200,usage=dict(total_tokens=123),final_text='391')
    report=health.run(invoke=invoke,pacer=FakePacer(),load_key=lambda:'test-only-secret')
    assert calls==[('list',None,30),('probe',health.MODEL,120)]
    assert report['ledger']==dict(requests=2,reported_tokens=123,unknown_usage_reserved=0)
    assert report['vm_launches']==0 and not report['calibration_resumed'] and not report['tier1_launched']
    assert health.os.environ['NVIDIA_KEY']=='original-test-value'
    all_text=''.join(p.read_text() for p in health.HOME.rglob('*.json'))
    assert 'test-only-secret' not in all_text
    with pytest.raises(ValueError,match='already claimed'):
        health.run(invoke=invoke,pacer=FakePacer(),load_key=lambda:'test-only-secret')
    assert len(calls)==2


def test_unknown_timeout_reserves_tokens_and_does_not_retry(monkeypatch,tmp_path):
    monkeypatch.setattr(health,'HOME',tmp_path/'check')
    calls=[]
    def invoke(kind,model,seconds):
        calls.append(kind)
        return dict(status='listed',ids=[health.MODEL]) if kind=='list' else dict(status='total_request_deadline',usage=None)
    report=health.run(invoke=invoke,pacer=FakePacer(),load_key=lambda:'test-only-secret')
    assert calls==['list','probe']
    assert report['ledger']['unknown_usage_reserved']==32768
    assert report['results'][1]['status']=='total_request_deadline'


def test_catalogue_failure_does_not_prove_endpoint_down(monkeypatch,tmp_path):
    monkeypatch.setattr(health,'HOME',tmp_path/'check')
    def invoke(kind,model,seconds):
        return dict(status='transport_timeout') if kind=='list' else dict(status='responded_truncated',usage=dict(total_tokens=512))
    report=health.run(invoke=invoke,pacer=FakePacer(),load_key=lambda:'test-only-secret')
    assert report['results'][1]['status']=='responded_truncated'
    assert report['results'][1]['study_eligible'] is False
    assert report['results'][1]['exact_step5_listed'] is False


def test_interrupted_request_keeps_write_ahead_reserve(monkeypatch,tmp_path):
    monkeypatch.setattr(health,'HOME',tmp_path/'check')
    def invoke(kind,model,seconds):
        if kind=='list': return dict(status='listed',ids=[health.MODEL])
        raise RuntimeError('synthetic interruption')
    with pytest.raises(RuntimeError,match='synthetic interruption'):
        health.run(invoke=invoke,pacer=FakePacer(),load_key=lambda:'test-only-secret')
    claim=json.loads((health.HOME/'ALLOWANCE.json').read_text())
    assert claim['status']=='failed' and claim['ledger']['unknown_usage_reserved']==32768
    assert claim['ledger']['pending_request']['kind']=='probe'
