"""Ownership tests; no VM, model, or campaign modifications."""
import copy
import pytest
from scripts.split_tier1_60_40 import split


def fixture():
    programs = [dict(program_id=f'{tier}-{i}', tier=tier, template=f'{tier}-family-{i // 5}')
                for tier in ('easy', 'medium', 'hard') for i in range(10)]
    rows = [dict(episode_id=f"{p['program_id']}-{j}", program_id=p['program_id'], config_hash='f' * 64)
            for p in programs for j in range(30)]
    ledger = dict(config_hash='f' * 64, cells={r['episode_id']: dict(status='pending') for r in rows})
    return rows, programs, ledger


def test_split_owns_540_360_balances_tiers_and_families():
    rows, programs, ledger = fixture()
    a, b = split(rows, programs, ledger)
    assert (len(a['episode_ids']), len(b['episode_ids'])) == (540, 360)
    assert a['tier_program_counts'] == dict(easy=6, medium=6, hard=6)
    assert b['tier_program_counts'] == dict(easy=4, medium=4, hard=4)
    assert not set(a['episode_ids']) & set(b['episode_ids'])
    for tier in ('easy', 'medium', 'hard'):
        for family in range(2):
            assert sum(p['program_id'] in a['program_ids'] for p in programs
                       if p['template'] == f'{tier}-family-{family}') == 3


def test_all_work_from_current_window_counts_toward_immad_and_is_not_replayed():
    rows, programs, ledger = fixture()
    before = copy.deepcopy(ledger)
    for i, state in enumerate(('completed', 'claimed', 'infra_na', 'interrupted_unknown')):
        ledger['cells'][f'easy-{9-i}-0']['status'] = state
    original = copy.deepcopy(ledger)
    a, b = split(rows, programs, ledger)
    assert len(a['episode_ids']) == 536 and len(b['episode_ids']) == 360
    for i in range(4):
        eid = f'easy-{9-i}-0'
        assert eid in a['owned_episode_ids'] and eid not in a['episode_ids']
        assert eid not in b['owned_episode_ids']
    assert ledger == original and before != original


def test_too_many_started_programs_fails_without_reassigning_old_work():
    rows, programs, ledger = fixture()
    for i in range(7):
        ledger['cells'][f'easy-{i}-0']['status'] = 'completed'
    with pytest.raises(ValueError, match='review required'):
        split(rows, programs, ledger)
