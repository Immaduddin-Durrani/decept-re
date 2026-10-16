import copy
import json
from types import SimpleNamespace

import pytest

from decept_re.kaggle import repeat_continuation as continuation
from decept_re.orchestration.storage import atomic_json


def fixture(tmp_path, monkeypatch):
    out = tmp_path / 'repeat'
    out.mkdir()
    assignments = [dict(program_id=f'cal-repeat-{i:03d}', profile=p)
                   for i in range(1, 6) for p in ('reference-super-low', 'reference-kimi-low')]
    atomic_json(out / 'ASSIGNED_EPISODES.json', assignments)
    (out / 'SOURCE_SNAPSHOT.zip').write_bytes(b'original source evidence')
    original = dict(settings='config', registry='registry', sources={k: 'old' for k in continuation.CHANGED_SOURCES})
    active = copy.deepcopy(original)
    active['sources'] = {k: 'new' for k in continuation.CHANGED_SOURCES}
    atomic_json(out / 'IDENTITY.json', original)
    atomic_json(out / 'RUN_CLOCK.json', dict(elapsed_s=3875.37, hard_cap_s=10800))
    atomic_json(out / 'SHARED_API_LEDGER.json', dict(requests=80, tokens=396037, reasoning=42659, unknown_usage_reserved=32768))
    atomic_json(out / 'cal-repeat-003/API_LEDGER.json', dict(requests=19, tokens=40525, reasoning=5887, unknown_usage_reserved=32768))
    rows_by_folder = {}
    for i in range(1, 4):
        child = out / f'cal-repeat-{i:03d}'
        child.mkdir(exist_ok=True)
        ids = [f'episode-{i}-super', 'c842ea838ebb77cf' if i == 3 else f'episode-{i}-kimi']
        rows_by_folder[child.name] = [SimpleNamespace(episode_id=identifier, resumed=False,
            termination_reason='budget_time' if identifier == 'c842ea838ebb77cf' else
                'model_format_error_limit' if identifier == 'episode-1-kimi' else 'submitted_correct',
            outcome=identifier not in ('c842ea838ebb77cf', 'episode-1-kimi')) for identifier in ids]
        for name in ('results.jsonl', 'IDENTITY.json', 'SETTINGS.json'):
            (child / name).write_text('original evidence')
        atomic_json(child / 'MANIFEST.json', [dict(episode_id=identifier) for identifier in ids])
        atomic_json(child / 'SUMMARY.json', dict(status='pending' if i == 3 else 'completed'))
    atomic_json(out / continuation.ERROR, dict(stop_class='budget_time', usage_unknown=True))
    monkeypatch.setattr(continuation, 'read_results', lambda path: rows_by_folder[path.parent.name])
    return out, active


def test_reviewed_accounting_is_idempotent_and_keeps_six_final_attempts(tmp_path, monkeypatch):
    out, active = fixture(tmp_path, monkeypatch)
    before = continuation.inventory(out)
    plan = continuation.prepare(out, active)
    assert continuation.prepare(out, active) == plan
    assert continuation.inventory(out) == before
    assert plan['unattempted_children'] == ['cal-repeat-004', 'cal-repeat-005']
    assert len(plan['final_episode_ids']) == 6
    ledger = json.loads((out / 'SHARED_API_LEDGER.json').read_bytes())
    assert ledger == dict(requests=80, tokens=396037, reasoning=42659, unknown_usage_reserved=49152)
    assert json.loads((out / 'cal-repeat-003/API_LEDGER.json').read_bytes())['unknown_usage_reserved'] == 49152
    assert json.loads((out / 'cal-repeat-003/SUMMARY.json').read_bytes())['status'] == 'pending'
    assert json.loads((out / 'RUN_CLOCK.json').read_bytes())['elapsed_s'] == 3875.37


def test_partial_ledger_write_rolls_forward_once(tmp_path, monkeypatch):
    out, active = fixture(tmp_path, monkeypatch)
    real_write = continuation.atomic_json
    failed = [False]

    def crash(path, value):
        if path == out / 'cal-repeat-003/API_LEDGER.json' and not failed[0]:
            failed[0] = True
            raise OSError('interrupted between durable ledger writes')
        real_write(path, value)

    monkeypatch.setattr(continuation, 'atomic_json', crash)
    with pytest.raises(OSError):
        continuation.prepare(out, active)
    assert json.loads((out / 'SHARED_API_LEDGER.json').read_bytes())['unknown_usage_reserved'] == 49152
    continuation.prepare(out, active)
    assert json.loads((out / 'cal-repeat-003/API_LEDGER.json').read_bytes())['unknown_usage_reserved'] == 49152


@pytest.mark.parametrize('change', ['config', 'source', 'result', 'started', 'ledger'])
def test_continuation_fails_closed_on_unreviewed_change(tmp_path, monkeypatch, change):
    out, active = fixture(tmp_path, monkeypatch)
    continuation.prepare(out, active)
    if change == 'config':
        active['settings'] = 'changed'
    elif change == 'source':
        active['sources']['unreviewed.py'] = 'changed'
    elif change == 'result':
        (out / 'cal-repeat-003/results.jsonl').write_text('changed')
    elif change == 'started':
        (out / 'cal-repeat-004').mkdir()
    else:
        atomic_json(out / 'SHARED_API_LEDGER.json', dict(requests=81, tokens=396037, unknown_usage_reserved=49152))
    with pytest.raises(ValueError):
        continuation.validate(out, active, before_launch=True)


def test_incomplete_coverage_cannot_be_marked_completed(tmp_path, monkeypatch):
    out, active = fixture(tmp_path, monkeypatch)
    atomic_json(out / 'cal-repeat-003/MANIFEST.json', [dict(episode_id='missing')])
    with pytest.raises(ValueError, match='both original'):
        continuation.prepare(out, active)
    assert json.loads((out / 'SHARED_API_LEDGER.json').read_bytes())['unknown_usage_reserved'] == 32768
