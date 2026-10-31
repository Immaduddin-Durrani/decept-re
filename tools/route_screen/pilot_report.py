"""Read-only report for the pilot capability batch: solved per tier and model, soft ordering check (D-180).

Runs no model, VM or provider call. `python pilot_report.py` prints and writes run/PILOT_REPORT.md and .json.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT / 'data/pilot-harder/capability-v1'
TIERS = ('very_easy', 'easy', 'medium', 'hard', 'very_hard')
SHORT = ('VE', 'E', 'M', 'H', 'VH')


def summarize(rows):
    """rows: PILOT_RESULTS.jsonl records. Returns per-tier and per-model solved counts and the soft ordering notes."""
    tiers = {t: dict(solved=0, n=0, models={}) for t in TIERS}
    for r in rows:
        t = tiers[r['tier_private']]
        m = t['models'].setdefault(r['model_id'].split('/')[-1], dict(solved=0, n=0))
        for bucket in (t, m):
            bucket['n'] += 1
            bucket['solved'] += 1 if r.get('solved') else 0
    counts = [tiers[t]['solved'] for t in TIERS]
    sizes = [tiers[t]['n'] for t in TIERS]
    notes = []
    for i in range(len(TIERS) - 1):
        a, b = TIERS[i], TIERS[i + 1]
        if sizes[i] and sizes[i + 1] and counts[i + 1] - counts[i] >= 2:
            notes.append(f'{SHORT[i + 1]} solved {counts[i + 1] - counts[i]} more than {SHORT[i]}: clear inversion, consider moving a template')
    if sizes[-1] and counts[-1] >= max(1, sizes[-1] - 1):
        notes.append('very hard is still (almost) fully solved: raise length/rounds/levers for H and VH and re-test those')
    if sizes[0] and counts[0] <= sizes[0] // 2:
        notes.append('very easy is solved less than half the time: the bottom of the ladder is too hard')
    if sizes[0] and sizes[-1] and counts[0] <= counts[-1]:
        notes.append('no overall decline from very easy to very hard')
    complete = all(sizes)
    return dict(tiers=tiers, solved_by_tier=dict(zip(SHORT, counts)), n_by_tier=dict(zip(SHORT, sizes)),
                complete=complete, notes=notes or ['no clear inversion (soft check)'])


def main():
    path = HOME / 'run' / 'PILOT_RESULTS.jsonl'
    if not path.exists():
        print('No pilot results yet.')
        return
    rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    s = summarize(rows)
    lines = ['# Pilot capability batch report', '', f"episodes recorded: {len(rows)} | tiers complete: {s['complete']}", '',
             '| tier | solved/n | per model |', '|---|---|---|']
    for t, short in zip(TIERS, SHORT):
        d = s['tiers'][t]
        per = ', '.join(f"{k}: {v['solved']}/{v['n']}" for k, v in sorted(d['models'].items()))
        lines.append(f"| {short} | {d['solved']}/{d['n']} | {per} |")
    lines += ['', 'Soft checks (D-180; tiers are targets, not gates):'] + [f'- {n}' for n in s['notes']]
    text = '\n'.join(lines)
    print(text)
    (HOME / 'run' / 'PILOT_REPORT.md').write_text(text + '\n', encoding='utf-8')
    (HOME / 'run' / 'PILOT_REPORT.json').write_text(json.dumps(s, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
