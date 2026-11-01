"""Prepare a 540/360 ownership split after the unrestricted window finishes.

Offline only: no guest, provider request, credential access, or result replay.
Use --preview during the current run; run without it after the window ends.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
from itertools import combinations
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from portable.tier1_windows.assignments import identity, validate
from portable.tier1_windows.common import load, save


def split(manifest, programs, ledger):
    known = {r['episode_id'] for r in manifest}
    if len(known) != 900 or ledger['config_hash'] != manifest[0]['config_hash']:
        raise ValueError('Expected the canonical 900-episode study ledger')
    if set(ledger['cells']) != known:
        raise ValueError('Ledger and frozen manifest membership differ')
    reserved = {eid: v['status'] for eid, v in ledger['cells'].items() if v['status'] != 'pending'}
    started = {r['program_id'] for r in manifest if r['episode_id'] in reserved}
    order = list(dict.fromkeys(r['program_id'] for r in manifest))
    rank = {pid: i for i, pid in enumerate(order)}
    mine = set()
    for tier in ('easy', 'medium', 'hard'):
        group = [p for p in programs if p['tier'] == tier]
        required = started & {p['program_id'] for p in group}
        if len(group) != 10 or len(required) > 6:
            raise ValueError(f'Cannot preserve started programs and 6/4 whole-program split for {tier}; review required')
        options = []
        for choice in combinations(group, 6):
            ids = {p['program_id'] for p in choice}
            if not required <= ids:
                continue
            families = Counter(p['template'] for p in choice)
            # Prefer three programs per family; then the earliest fixed manifest
            # order. Outcomes and success rates never enter allocation.
            balance = sum(abs(families[f] - 3) for f in {p['template'] for p in group})
            options.append(((balance, tuple(sorted(rank[pid] for pid in ids))), ids))
        mine.update(min(options, key=lambda x: x[0])[1])
    outputs = []
    for worker, owner, ids in (
        ('worker-01', 'Immad', mine),
        ('worker-02', 'Teammate', {p['program_id'] for p in programs} - mine),
    ):
        owned = [r['episode_id'] for r in manifest if r['program_id'] in ids]
        row = dict(version='tier1-windows-assignment-v1', worker=worker, owner=owner,
            config_hash=manifest[0]['config_hash'], program_ids=sorted(ids),
            episode_ids=[eid for eid in owned if eid not in reserved],
            owned_episode_ids=owned, total_owned=len(owned),
            tier_program_counts=dict(Counter(p['tier'] for p in programs if p['program_id'] in ids)),
            excluded_preexisting=reserved,
            note='540/360 ownership including prior work; only pending cells are executable. Original results remain in their original outputs. Do not run the unrestricted supervisor.')
        row['assignment_sha256'] = identity(row)
        validate(row, manifest)
        outputs.append(row)
    assert [r['total_owned'] for r in outputs] == [540, 360]
    all_owned = [eid for r in outputs for eid in r['owned_episode_ids']]
    assert len(all_owned) == len(set(all_owned)) == 900
    assert set(reserved) <= set(outputs[0]['owned_episode_ids'])
    assert not set(outputs[1]['owned_episode_ids']) & set(reserved)
    return outputs


def generate(output, preview):
    freeze = ROOT / 'data/tier1-freeze/emh30x1-v2'
    home = ROOT / 'data/tier1-campaign/emh30x1-v1'
    manifest = load(freeze / 'MANIFEST_V2.json')
    config = load(freeze / 'CONFIGURATION.json')
    ledger = load(home / 'CAMPAIGN_LEDGER.json')
    rows = split(manifest, config['programs'], ledger)
    if not preview:
        # Never finalize a snapshot while any old supervisor can claim more work.
        if any(v['status'] == 'claimed' for v in ledger['cells'].values()):
            raise RuntimeError('A claimed episode remains. Finish the window or review its interruption before finalizing.')
        output.mkdir(parents=True, exist_ok=False)
        for row in rows:
            save(output / (row['worker'] + '.json'), row)
        save(output / 'LEDGER_SNAPSHOT.json', ledger)
        save(output / 'SPLIT.json', dict(created_at=datetime.now(timezone.utc).isoformat(),
            config_hash=manifest[0]['config_hash'], ledger_sha256=identity(ledger),
            total=900, immad=540, teammate=360,
            assignments={r['worker']: r['assignment_sha256'] for r in rows}))
        # Leave the old full-manifest launcher stopped after this handoff. This
        # runs only under its supervisor lock, after the existing window exits.
        with (home / 'STOP_REQUESTED').open('a', encoding='utf-8') as stream:
            stream.write('\n60/40 team handoff: use assigned workers; preserve this stop file.\n')
    for row in rows:
        print(row['owner'], ':', row['total_owned'], 'total;', len(row['episode_ids']),
              'pending;', row['tier_program_counts'])
    print('PREVIEW ONLY: rerun after the current window ends to finalize.' if preview else f'Saved assignments: {output}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview', action='store_true')
    parser.add_argument('--output', type=Path, default=ROOT / 'data/team-assignments-60-40-v1')
    args = parser.parse_args()
    if args.preview:
        generate(args.output, True)
    else:
        sys.path.insert(0, str(ROOT / 'tools/route_screen'))
        from tier1_campaign import exclusive_lock
        with exclusive_lock(ROOT / 'data/pilot-harder/capability-v1/ACTIVE.lock'):
            generate(args.output, False)


if __name__ == '__main__':
    main()
