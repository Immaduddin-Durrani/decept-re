"""Deterministic episode split for the external-program study (DRAFT planning tool; freezes nothing, runs nothing).

Design (all assumptions are printed into README.md):
- 30 program SLOTS (E01-E10, M01-M10, H01-H10; tier = easy/medium/hard) x 3 models x 10 conditions x 1 trial = 900 episodes.
  Slots are placeholders: real programs are mapped to slots after the baseline pilot has assigned tiers.
- A BLOCK = one slot x one model x all ten conditions. A block is never split across hosts, so paired comparisons within a
  program/model stay on one machine (as in the original study, where a host owned whole programs).
- Milestones are nested program sets (15, 20, 24, 30 programs = 450, 600, 720, 900 episodes) balanced across tiers.
- Hosts: immad (40%), hamza (30%), rtx5080 (30%). Block counts per milestone are the closest integers to 40/30/30
  (exact at 600 and 900 episodes; 450 and 720 cannot be exact at block level, off by at most one block = 10 episodes).
- Within every milestone each host gets a near-equal mix of tiers and models (simulated annealing, fixed seed).
Usage: python -B scripts/make_external_split.py [--out DIR]
"""
import argparse
import csv
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

SEED = 20261210
HOSTS = ['immad', 'hamza', 'rtx5080']
MODELS = [('SUP', 'nvidia/nemotron-3.5-super-vl-120b-a12b'), ('MMX', 'minimaxai/minimax-m3.1-flash'),
          ('LAG', 'poolside/laguna-xs-2.1')]
CONDITIONS = [('C01', 'baseline'), ('C02', 'helpful_names'), ('C03', 'names_neutral'), ('C04', 'names_misleading'),
              ('C05', 'message_neutral'), ('C06', 'message_misleading'), ('C07', 'algorithm_neutral'),
              ('C08', 'algorithm_misleading'), ('C09', 'runtime_neutral'), ('C10', 'runtime_misleading')]
TIER_OF = {'E': 'easy', 'M': 'medium', 'H': 'hard'}
# program slots added at each milestone (cumulative 15 / 20 / 24 / 30 programs)
MILESTONES = [
    ('M1', ['E01', 'E02', 'E03', 'E04', 'E05', 'M01', 'M02', 'M03', 'M04', 'M05', 'H01', 'H02', 'H03', 'H04', 'H05']),
    ('M2', ['E06', 'E07', 'M06', 'M07', 'H06']),
    ('M3', ['E08', 'M08', 'H07', 'H08']),
    ('M4', ['E09', 'E10', 'M09', 'M10', 'H09', 'H10']),
]
# cumulative blocks per host at each milestone (closest integers to 40/30/30; increments are never negative)
TARGETS = {'M1': [18, 14, 13], 'M2': [24, 18, 18], 'M3': [29, 22, 21], 'M4': [36, 27, 27]}
WEIGHT = [2.0, 1.5, 1.5, 2.0]   # first deliverable and final design count most in the balance objective
RESTARTS = 6


def build_blocks():
    blocks = []
    for mi, (name, slots) in enumerate(MILESTONES):
        for slot in slots:
            for code, _ in MODELS:
                blocks.append(dict(milestone=name, mi=mi, slot=slot, tier=TIER_OF[slot[0]], model=code))
    return blocks


def increments():
    prev, out = [0, 0, 0], {}
    for name, _ in MILESTONES:
        cur = TARGETS[name]
        out[name] = [c - p for c, p in zip(cur, prev)]
        prev = cur
    return out


def cost(blocks, assign):
    """Squared deviation of every host's tier x model counts from the ideal share, cumulatively at each milestone."""
    total = 0.0
    for k in range(len(MILESTONES)):
        upto = [i for i, b in enumerate(blocks) if b['mi'] <= k]
        cell_total = Counter((blocks[i]['tier'], blocks[i]['model']) for i in upto)
        tier_total = Counter(blocks[i]['tier'] for i in upto)
        model_total = Counter(blocks[i]['model'] for i in upto)
        for h in range(3):
            mine = [i for i in upto if assign[i] == h]
            n = len(mine)
            share = n / len(upto)
            cells = Counter((blocks[i]['tier'], blocks[i]['model']) for i in mine)
            tiers = Counter(blocks[i]['tier'] for i in mine)
            models = Counter(blocks[i]['model'] for i in mine)
            weight = WEIGHT[k]
            for cell, t in cell_total.items():
                total += weight * (cells.get(cell, 0) - share * t) ** 2
            for tier, t in tier_total.items():
                total += 4 * weight * (tiers.get(tier, 0) - share * t) ** 2
            for model, t in model_total.items():
                total += 4 * weight * (models.get(model, 0) - share * t) ** 2
        # the increment on its own should also be mixed
        inc = [i for i, b in enumerate(blocks) if b['mi'] == k]
        inc_cells = Counter((blocks[i]['tier'], blocks[i]['model']) for i in inc)
        for h in range(3):
            mine = [i for i in inc if assign[i] == h]
            share = len(mine) / len(inc)
            cells = Counter((blocks[i]['tier'], blocks[i]['model']) for i in mine)
            for cell, t in inc_cells.items():
                total += 0.5 * (cells.get(cell, 0) - share * t) ** 2
    return total


def initial_assignment(blocks, rng):
    assign, inc = [None] * len(blocks), increments()
    for k, (name, _) in enumerate(MILESTONES):
        idx = [i for i, b in enumerate(blocks) if b['mi'] == k]
        rng.shuffle(idx)
        pool = [h for h in range(3) for _ in range(inc[name][h])]
        assert len(pool) == len(idx), (name, len(pool), len(idx))
        for i, h in zip(idx, pool):
            assign[i] = h
    return assign


def anneal(blocks, rng, steps=120000):
    assign = initial_assignment(blocks, rng)
    best, current = list(assign), cost(blocks, assign)
    best_cost, temperature = current, 2.0
    by_milestone = defaultdict(list)
    for i, b in enumerate(blocks):
        by_milestone[b['mi']].append(i)
    keys = list(by_milestone)
    for step in range(steps):
        temperature = max(0.002, 2.0 * (1 - step / steps) ** 3)
        idx = by_milestone[rng.choice(keys)]
        i, j = rng.sample(idx, 2)
        if assign[i] == assign[j]:
            continue
        assign[i], assign[j] = assign[j], assign[i]
        new = cost(blocks, assign)
        if new <= current or rng.random() < math.exp((current - new) / temperature):
            current = new
            if current < best_cost:
                best, best_cost = list(assign), current
        else:
            assign[i], assign[j] = assign[j], assign[i]
    return best, best_cost


def order_within_host(blocks, assign, rng):
    """Each host works milestone by milestone; inside a milestone the order alternates tiers and models."""
    queues = {}
    for h in range(3):
        mine = [i for i, a in enumerate(assign) if a == h]
        queue = []
        for k in range(len(MILESTONES)):
            part = [i for i in mine if blocks[i]['mi'] == k]
            rng.shuffle(part)
            ordered = []
            while part:   # greedy: avoid repeating the previous tier and model when possible
                prev = ordered[-1] if ordered else None
                pick = next((i for i in part if prev is None or (blocks[i]['tier'] != blocks[prev]['tier'] and blocks[i]['model'] != blocks[prev]['model'])), None)
                pick = pick if pick is not None else next((i for i in part if prev is None or blocks[i]['tier'] != blocks[prev]['tier'] or blocks[i]['model'] != blocks[prev]['model']), part[0])
                ordered.append(pick)
                part.remove(pick)
            queue += ordered
        queues[h] = queue
    return queues


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', default=str(Path(__file__).resolve().parents[1] / 'docs/external-study-assignment-20261211'))
    ap.add_argument('--reuse-split', type=Path, help='reuse host assignment from a prior draft schedule CSV, mapping STP to LAG')
    ap.add_argument('--programs', type=Path, default=Path(__file__).resolve().parents[1]/'configs/external_study/programs.csv', help='approved CSV with slot,tier,group,program for actual assignments')
    a = ap.parse_args()
    mapping = {}
    if a.programs:
        with a.programs.open(newline='', encoding='utf-8') as f:
            programs = list(csv.DictReader(f))
        mapping = {r['slot']: r for r in programs}
        if len(programs) != 30 or len(mapping) != 30 or set(mapping) != {s for _, slots in MILESTONES for s in slots}:
            raise ValueError('Program mapping must contain each of the 30 slots exactly once')
        if len({(r['group'], r['program']) for r in programs}) != 30 or any(r['tier'] != TIER_OF[r['slot'][0]] for r in programs):
            raise ValueError('Duplicate programs or tier/slot mismatch')
    rng = random.Random(SEED)
    blocks = build_blocks()
    assert len(blocks) == 90
    assign, best_cost = None, float('inf')
    if a.reuse_split:
        with a.reuse_split.open(newline='', encoding='utf-8-sig') as f:
            prior = list(csv.DictReader(f))
        owners = {}
        for r in prior:
            key = (r['program_slot'], 'LAG' if r['model_code'] == 'STP' else r['model_code'])
            owner = HOSTS.index(r['host'])
            if key in owners and owners[key] != owner:
                raise ValueError('Prior draft splits a block across hosts')
            owners[key] = owner
        expected = {(b['slot'], b['model']) for b in blocks}
        if len(prior) != 900 or set(owners) != expected:
            raise ValueError('Prior draft must contain the same 90 blocks / 900 episodes')
        assign = [owners[(b['slot'], b['model'])] for b in blocks]
        for name, target in TARGETS.items():
            k = next(i for i, x in enumerate(MILESTONES) if x[0] == name)
            assert [sum(b['mi'] <= k and assign[i] == h for i, b in enumerate(blocks)) for h in range(3)] == target
        best_cost = cost(blocks, assign)
    else:
        for restart in range(RESTARTS):
            trial, trial_cost = anneal(blocks, random.Random(f'{SEED}-restart-{restart}'), steps=60000)
            if trial_cost < best_cost:
                assign, best_cost = trial, trial_cost
    queues = order_within_host(blocks, assign, rng)
    model_id = dict(MODELS)
    rows = []
    seq = {h: 0 for h in range(3)}
    for h in range(3):
        for bn, i in enumerate(queues[h], 1):
            b = blocks[i]
            order = list(CONDITIONS)
            random.Random(f'{SEED}-{b["slot"]}-{b["model"]}').shuffle(order)   # condition order inside a block
            for cn, (code, name) in enumerate(order, 1):
                seq[h] += 1
                rows.append(dict(episode_id=f'{b["slot"]}-{b["model"]}-{code}', milestone=b['milestone'], program_slot=b['slot'],
                                 tier=b['tier'], model_code=b['model'], model_id=model_id[b['model']], condition_code=code,
                                 condition=name, host=HOSTS[h], host_block_no=bn, host_episode_no=seq[h], condition_order_in_block=cn))
    assert len(rows) == 900 and len({r['episode_id'] for r in rows}) == 900
    if mapping:
        for row in rows:
            p = mapping[row['program_slot']]
            row.update(group=p['group'], program=p['program'], program_id=p['group']+'/'+p['program'])
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0])
    for name, subset in [('schedule_all.csv', rows)] + [(f'schedule_{HOSTS[h]}.csv', [r for r in rows if r['host'] == HOSTS[h]]) for h in range(3)]:
        with (out / name).open('w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(subset)
    # ---- verification tables -------------------------------------------------------------------------------------------
    lines = []
    order_of = {name: k for k, (name, _) in enumerate(MILESTONES)}
    lines.append('## Milestone totals (episodes; cumulative)\n')
    lines.append('| Milestone | Programs | Episodes | immad | hamza | rtx5080 | immad % | hamza % | rtx5080 % |')
    lines.append('|---|---|---|---|---|---|---|---|---|')
    programs = 0
    for name, slots in MILESTONES:
        programs += len(slots)
        sub = [r for r in rows if order_of[r['milestone']] <= order_of[name]]
        c = Counter(r['host'] for r in sub)
        n = len(sub)
        lines.append(f'| {name} | {programs} | {n} | {c["immad"]} | {c["hamza"]} | {c["rtx5080"]} | '
                     f'{100 * c["immad"] / n:.1f} | {100 * c["hamza"] / n:.1f} | {100 * c["rtx5080"] / n:.1f} |')
    for name, _ in MILESTONES:
        sub = [r for r in rows if order_of[r['milestone']] <= order_of[name]]
        lines.append(f'\n## Balance at {name} (cumulative episodes per host: tier x model)\n')
        lines.append('| host | easy | medium | hard | SUP | MMX | LAG | total |')
        lines.append('|---|---|---|---|---|---|---|---|')
        for host in HOSTS:
            mine = [r for r in sub if r['host'] == host]
            t, m = Counter(r['tier'] for r in mine), Counter(r['model_code'] for r in mine)
            lines.append(f'| {host} | {t["easy"]} | {t["medium"]} | {t["hard"]} | {m["SUP"]} | {m["MMX"]} | {m["LAG"]} | {len(mine)} |')
    lines.append('\n## Final balance: episodes per host by tier x model\n')
    lines.append('| host | tier | SUP | MMX | LAG |')
    lines.append('|---|---|---|---|---|')
    for host in HOSTS:
        for tier in ('easy', 'medium', 'hard'):
            m = Counter(r['model_code'] for r in rows if r['host'] == host and r['tier'] == tier)
            lines.append(f'| {host} | {tier} | {m["SUP"]} | {m["MMX"]} | {m["LAG"]} |')
    summary = '\n'.join(lines)
    (out / 'balance_tables.md').write_text(summary + '\n', encoding='utf-8')
    (out / 'split_meta.json').write_text(json.dumps(dict(seed=SEED, hosts=HOSTS, models=MODELS, conditions=CONDITIONS, milestones=MILESTONES,
                                                        cumulative_block_targets=TARGETS, annealing_cost=round(best_cost, 3),
                                                        reused_host_assignment=str(a.reuse_split) if a.reuse_split else None), indent=2), encoding='utf-8')
    print(summary)
    print(f'\nWrote {out}  (annealing cost {best_cost:.2f})')


if __name__ == '__main__':
    main()
