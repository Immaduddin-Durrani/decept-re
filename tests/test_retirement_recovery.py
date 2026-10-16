import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from decept_re.kaggle import retirement_recovery as recovery
from decept_re.orchestration.storage import atomic_json


ROOT = Path(__file__).resolve().parents[1]


def test_replacement_retains_exact_caps_super_profile_and_tested_glm():
    settings = recovery.validate_settings(ROOT / recovery.CONFIG, ROOT)
    original = json.loads((ROOT / 'configs/nim_scaffold_repeat.json').read_bytes())
    assert settings['profiles'][0] == original['profiles'][0]
    assert settings['binary_tasks'] == original['binary_tasks'][3:]
    assert settings['profiles'][1]['effort'] == 'high'
    assert settings['profiles'][1]['reasoning_budget'] is None
    assert settings['profiles'][1]['template_kwargs'] == {'reasoning_effort': 'low', 'clear_thinking': True}
    assert settings['profiles'][1]['profile_options']['request_fields']['reasoning_effort'] == 'low'
    assert settings['output'].endswith('reference-retirement-glm-v3')
    for key in ('batch_seconds', 'max_requests', 'max_api_tokens', 'episode_steps',
                'episode_seconds', 'context_tokens', 'generation_tokens', 'memory_mb',
                'oracle_memory_mb', 'require_fresh_rich_tools', 'skip_serialization_preflight'):
        assert settings[key] == original[key]
    rows = recovery.assignments(settings)
    assert len(rows) == 4
    assert sum(r['relationship'] == 'replacement-model calibration' for r in rows) == 2
    assert all(r['original_kimi_assignment_status'] == 'retired-unattempted'
               for r in rows if r['model'] == 'glm')
    child = recovery.child_settings(settings, settings['binary_tasks'][0], 0)
    assert child['shared_api_ledger'] == recovery.PARENT + '/SHARED_API_LEDGER.json'
    assert child['shared_max_requests'] == 300 and child['shared_max_api_tokens'] == 2200000
    assert child['profiles'][0]['model'] == 'glm'
    assert child['output'] != original['output'] + '/cal-repeat-004'


def test_no_unapproved_model_fallback():
    with pytest.raises(ValueError, match='No fallback'):
        recovery.counter_factory({'model': 'kimi'}, {})


def plan_fixture(tmp_path, monkeypatch):
    out, parent = tmp_path / recovery.OUTPUT, tmp_path / recovery.PARENT
    out.mkdir(parents=True)
    parent.mkdir(parents=True)
    settings = {'binary_tasks': [{'program_id': 'cal-repeat-004'}]}
    ledger = dict(requests=85, tokens=396200, unknown_usage_reserved=98304)
    clock = dict(elapsed_s=3940, hard_cap_s=10800)
    atomic_json(parent / 'SHARED_API_LEDGER.json', ledger)
    atomic_json(parent / 'RUN_CLOCK.json', clock)
    monkeypatch.setattr(recovery, 'sources', lambda root: {'active': 'sha'})
    monkeypatch.setattr(recovery, 'original_evidence', lambda root: {'old-result': 'sha'})
    monkeypatch.setattr(recovery, 'assignments', lambda settings: ['four-assigned'])
    (out / 'SOURCE_SNAPSHOT.zip').write_bytes(b'source')
    atomic_json(out / 'ASSIGNED_EPISODES.json', ['four-assigned'])
    plan = dict(version=recovery.VERSION, sources={'active': 'sha'}, frozen_evidence={'old-result': 'sha'},
                snapshot_sha256=recovery.digest(out / 'SOURCE_SNAPSHOT.zip'),
                launch_ledger=ledger, launch_clock=clock)
    atomic_json(out / 'AMENDMENT.json', plan)
    return settings, out, parent, plan


@pytest.mark.parametrize('mutation', ['sources', 'old_evidence', 'ledger', 'clock', 'child', 'started', 'snapshot', 'assignments'])
def test_changed_history_spending_sources_or_prior_launch_refused(tmp_path, monkeypatch, mutation):
    settings, out, parent, plan = plan_fixture(tmp_path, monkeypatch)
    assert recovery.validate_plan(tmp_path, settings) == plan
    if mutation == 'sources':
        monkeypatch.setattr(recovery, 'sources', lambda root: {'active': 'changed'})
    elif mutation == 'old_evidence':
        monkeypatch.setattr(recovery, 'original_evidence', lambda root: {'old-result': 'changed'})
    elif mutation == 'ledger':
        atomic_json(parent / 'SHARED_API_LEDGER.json', {**plan['launch_ledger'], 'requests': 86})
    elif mutation == 'clock':
        atomic_json(parent / 'RUN_CLOCK.json', {**plan['launch_clock'], 'elapsed_s': 3941})
    elif mutation == 'child':
        (out / 'cal-repeat-004').mkdir()
    elif mutation == 'started':
        atomic_json(out / 'RUN_STARTED.json', {})
    elif mutation == 'snapshot':
        (out / 'SOURCE_SNAPSHOT.zip').write_bytes(b'changed')
    else:
        atomic_json(out / 'ASSIGNED_EPISODES.json', ['replaced'])
    with pytest.raises(ValueError):
        recovery.validate_plan(tmp_path, settings)


def test_saved_flash_gate_reuses_both_checks_without_network(monkeypatch):
    import urllib.request
    monkeypatch.setattr(urllib.request, 'build_opener', lambda *a: pytest.fail('No new generic requests permitted'))
    rows = recovery.saved_generic_gate(ROOT, recovery.expected_settings(ROOT))
    assert [r['label'] for r in rows] == ['flash-first', 'flash-history']
    assert [r['local_tokens'] for r in rows] == [37, 69]
    assert all(r['reused_charged_evidence'] and r['new_requests'] == 0 for r in rows)


@pytest.mark.parametrize('mutation', ['changed_evidence', 'wrong_request_options', 'wrong_tokenizer'])
def test_saved_flash_gate_refuses_drift(monkeypatch, mutation):
    settings = recovery.expected_settings(ROOT)
    if mutation == 'changed_evidence':
        monkeypatch.setattr(recovery, 'GENERIC_GATE_SHA256', '0'*64)
    elif mutation == 'wrong_request_options':
        settings['profiles'][1]['profile_options']['request_fields']['reasoning_effort'] = 'high'
    else:
        monkeypatch.setattr(recovery, 'counter_factory', lambda *a: SimpleNamespace(count=lambda *a, **kw: 1000))
    with pytest.raises(ValueError):
        recovery.saved_generic_gate(ROOT, settings)


def test_clock_reserve_stops_before_boot_without_reset(tmp_path, monkeypatch):
    settings, out, parent, plan = plan_fixture(tmp_path, monkeypatch)
    settings['binary_tasks'] = [dict(program_id='cal-repeat-004')]
    plan['launch_clock'] = dict(elapsed_s=9300, hard_cap_s=10800)
    atomic_json(parent / 'RUN_CLOCK.json', plan['launch_clock'])
    atomic_json(out / 'AMENDMENT.json', plan)
    monkeypatch.setattr(recovery, 'project_root', lambda: tmp_path)
    monkeypatch.setattr(recovery, 'validate_settings', lambda *a: settings)
    monkeypatch.setattr(recovery, 'run_local', lambda *a, **kw: pytest.fail('Insufficient campaign time must prevent boot'))
    assert recovery.run(tmp_path / 'config.json') == 2
    assert json.loads((parent / 'RUN_CLOCK.json').read_bytes())['elapsed_s'] >= 9300
    assert json.loads((parent / 'SHARED_API_LEDGER.json').read_bytes()) == plan['launch_ledger']
    assert (out / 'RUN_STARTED.json').exists()
    assert json.loads((out / 'SUMMARY.json').read_bytes())['status'] == 'pending'
