"""Offline milestone-balanced dispatch plan. Never runs episodes or edits results."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import random

ROOT=Path(__file__).resolve().parents[1]
HOSTS=['immad','hamza','rtx5080']
SHARES=[.4,.3,.3]
SEED=20261211


def csv_write(path,rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def blocks_for(rows):
    grouped=defaultdict(list)
    for r in rows:grouped[(r['program_slot'],r['model_code'])].append(r)
    blocks=[]
    for key,rs in sorted(grouped.items()):
        if len(rs)!=10 or len({r['host'] for r in rs})!=1:raise ValueError('Incomplete or split input block')
        r=rs[0];blocks.append(dict(key=key,rows=rs,tier=r['tier'],model=r['model_code'],stage=int(r['milestone'][1:]),weight=9 if r['model_code']=='SUP' else 10))
    return blocks


def score(blocks,assignment):
    value=0.0
    for stage in range(1,4):
        selected=[(b,h) for b,h in zip(blocks,assignment) if b['stage']<=stage]
        total=sum(b['weight'] for b,h in selected)
        tiers=Counter();models=Counter();cells=Counter()
        actual=Counter();at=Counter();am=Counter();ac=Counter()
        for b,h in selected:
            w=b['weight'];t=b['tier'];m=b['model']
            tiers[t]+=w;models[m]+=w;cells[t,m]+=w
            actual[h]+=w;at[h,t]+=w;am[h,m]+=w;ac[h,t,m]+=w
        for h,share in enumerate(SHARES):
            value+=4*((actual[h]-share*total)/10)**2
            value+=10*sum(((at[h,t]-share*n)/10)**2 for t,n in tiers.items())
            value+=10*sum(((am[h,m]-share*n)/10)**2 for m,n in models.items())
            value+=sum(((ac[h,t,m]-share*n)/10)**2 for (t,m),n in cells.items())
    return value


def optimize(blocks,steps=12000):
    initial=[HOSTS.index(b['rows'][0]['host']) for b in blocks]
    best=list(initial);best_score=score(blocks,best);initial_score=best_score
    groups=defaultdict(list)
    for i,b in enumerate(blocks):groups[b['tier'],b['model']].append(i)
    groups=list(groups.values())
    for restart in range(3):
        rng=random.Random(SEED+restart);a=list(best);current=score(blocks,a)
        for step in range(steps):
            i,j=rng.sample(rng.choice(groups),2)
            if a[i]==a[j] or blocks[i]['stage']==blocks[j]['stage']:continue
            a[i],a[j]=a[j],a[i];candidate=score(blocks,a)
            temperature=max(.02,3*(1-step/steps)**2)
            if candidate<current or rng.random()<math.exp(min(0,(current-candidate)/temperature)):
                current=candidate
                if current<best_score:best=list(a);best_score=current
            else:a[i],a[j]=a[j],a[i]
    return best,initial_score,best_score


def validate(rows,remaining,completed):
    if len(rows)!=900 or len(remaining)!=870 or len(completed)!=30:raise ValueError('Wrong totals')
    all_ids={r['episode_id'] for r in rows};pending={r['episode_id'] for r in remaining};done={r['episode_id'] for r in completed}
    if len(all_ids)!=900 or pending&done or pending|done!=all_ids:raise ValueError('Duplicate/missing episodes')
    if any(r['model_code']!='SUP' or r['condition_code']!='C01' for r in completed):raise ValueError('Only Super C01 may be marked completed')
    expected={h:n for h,n in zip(HOSTS,[348,261,261])}
    if Counter(r['host'] for r in remaining)!=expected:raise ValueError('Final share mismatch')
    for h,target in zip(HOSTS,[116,87,87]):
        mine=[r for r in remaining if r['host']==h]
        if Counter(r['tier'] for r in mine)!={t:target for t in ('easy','medium','hard')}:raise ValueError('Final tier imbalance')
        stages=[int(r['milestone'][1:]) for r in mine]
        if stages!=sorted(stages):raise ValueError('Milestones interleaved')
    grouped=defaultdict(set)
    for r in rows:grouped[r['program_slot'],r['model_code']].add(r['host'])
    if any(len(v)!=1 for v in grouped.values()):raise ValueError('Program/model block split')
    previous=set()
    for stage,n in enumerate([15,20,24,30],1):
        subset=[r for r in rows if int(r['milestone'][1:])<=stage];slots={r['program_slot'] for r in subset}
        if len(slots)!=n or not previous<=slots or len(subset)!=n*30:raise ValueError('Invalid milestone')
        for model in ('SUP','MMX','LAG'):
            if len([r for r in subset if r['model_code']==model])!=n*10:raise ValueError('Model milestone incomplete')
        previous=slots


def prepare(source,destination,steps=12000):
    if destination.exists():raise ValueError('Use a new output directory')
    rows=list(csv.DictReader(source.open(encoding='utf-8')));blocks=blocks_for(rows)
    assignment,before,after=optimize(blocks,steps)
    full=[];remaining=[];completed=[];rng=random.Random(SEED)
    for hi,host in enumerate(HOSTS):
        ordered=[]
        for stage in range(1,5):
            part=[i for i,b in enumerate(blocks) if assignment[i]==hi and b['stage']==stage];rng.shuffle(part)
            while part:
                prior=blocks[ordered[-1]] if ordered else None
                pick=next((i for i in part if prior is None or (blocks[i]['tier']!=prior['tier'] and blocks[i]['model']!=prior['model'])),part[0])
                ordered.append(pick);part.remove(pick)
        seq=0
        for bn,i in enumerate(ordered,1):
            for original in sorted(blocks[i]['rows'],key=lambda r:int(r['condition_order_in_block'])):
                r=dict(original);r['previous_assignment_host']=r['host'];r['host']=host;r['host_block_no']=str(bn)
                done=r['model_code']=='SUP' and r['condition_code']=='C01'
                r['dispatch_status']='completed_baseline' if done else 'scheduled'
                r['queue_index']=''
                if not done:seq+=1;r['queue_index']=str(seq)
                full.append(r);(completed if done else remaining).append(r)
    order=lambda r:(int(r['milestone'][1:]),HOSTS.index(r['host']),int(r['host_block_no']),int(r['condition_order_in_block']))
    full.sort(key=order);remaining.sort(key=order);completed.sort(key=order)
    validate(full,remaining,completed);destination.mkdir(parents=True)
    csv_write(destination/'schedule_full_design.csv',full)
    csv_write(destination/'queue_all.csv',remaining)
    csv_write(destination/'completed_nemotron_baselines.csv',completed)
    milestones=[];details=[];table=['# Milestone balance (cumulative remaining work)','','| Programs | Full design | Baselines counted | New episodes | immad | hamza | rtx5080 |','|---:|---:|---:|---:|---:|---:|---:|']
    for stage,n in enumerate([15,20,24,30],1):
        subset=[r for r in remaining if int(r['milestone'][1:])<=stage]
        hosts={h:dict(episodes=len([r for r in subset if r['host']==h]),tiers=dict(Counter(r['tier'] for r in subset if r['host']==h)),models=dict(Counter(r['model_code'] for r in subset if r['host']==h))) for h in HOSTS}
        incremental=[r for r in remaining if r['milestone']==f'M{stage}']
        milestone=dict(id=f'M{stage}',programs=n,full_design_episodes=n*30,completed_baselines=n,remaining_cumulative=len(subset),remaining_incremental=len(incremental),program_slots=sorted({r['program_slot'] for r in subset}),hosts=hosts)
        milestones.append(milestone);table.append(f'| {n} | {n*30} | {n} | {len(subset)} | '+ ' | '.join(str(hosts[h]['episodes']) for h in HOSTS)+' |')
        details+=['',f'## M{stage}: {n} programs','','| Host | Easy | Medium | Hard | Super | MiniMax | Laguna |','|---|---:|---:|---:|---:|---:|---:|']
        for h in HOSTS:
            s=hosts[h];details.append('| '+h+' | '+' | '.join(str(s['tiers'].get(k,0)) for k in ['easy','medium','hard'])+' | '+' | '.join(str(s['models'].get(k,0)) for k in ['SUP','MMX','LAG'])+' |')
        for h in HOSTS:csv_write(destination/f'M{stage}'/f'queue_{h}.csv',[r for r in incremental if r['host']==h])
    for h in HOSTS:csv_write(destination/f'queue_{h}.csv',[r for r in remaining if r['host']==h])
    (destination/'balance_tables.md').write_text('\n'.join(table+details)+'\n',encoding='utf-8')
    meta=dict(version='external30-milestone-dispatch-v1',seed=SEED,parent_schedule_sha256=digest(source),total_design=900,completed_baselines=30,remaining=870,
        milestones=milestones,final_remaining_targets=dict(zip(HOSTS,[348,261,261])),optimization=dict(initial_score=before,final_score=after,steps_per_restart=steps,restarts=3,method='Deterministic bounded search; preserves final tier/model cell totals; no claim of global optimum'),
        global_barrier='Do not open M(k+1) until every model has all ten conditions for every program in M(k) accounted for across all hosts. A worker finishing early waits.',
        status_basis='Completed Super C01 baselines declared by user; dispatch plan, not a verified outcome ledger.',
        evidence_retention='No original results, sources, qualification records, raw model evidence or historical schedules changed or deleted.',
        file_sha256={str(p.relative_to(destination)).replace('\\','/'):digest(p) for p in destination.rglob('*.csv')})
    (destination/'ASSIGNMENT.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(score_before=before,score_after=after,milestones=[dict(programs=m['programs'],remaining=m['remaining_cumulative'],hosts={h:s['episodes'] for h,s in m['hosts'].items()}) for m in milestones])))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,default=ROOT/'docs/external-study-qualified-20261211/schedule_all.csv');p.add_argument('--out',type=Path,required=True);p.add_argument('--steps',type=int,default=12000)
    a=p.parse_args();prepare(a.source,a.out,a.steps)
