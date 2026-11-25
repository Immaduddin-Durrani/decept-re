"""Offline analysis: ten programs, two fresh trials, four conditions."""
import argparse
from collections import Counter,defaultdict
import csv
import json
import math
from pathlib import Path
import random

HOME=Path(__file__).resolve().parent


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def kl(q,u):
    if u<=0:return 0.0 if q==0 else math.inf
    if u>=1:return 0.0 if q==1 else math.inf
    return sum(a*math.log(a/b) for a,b in ((q,u),(1-q,1-u)) if a)


def bounded(values,scale=1,family=1):
    q=(1+sum(values)/len(values)/scale)/2;cut=math.log(2*family/.05)/len(values)
    lo,hi=0.0,q
    for _ in range(80):
        mid=(lo+hi)/2
        if kl(q,mid)>cut:lo=mid
        else:hi=mid
    left=scale*(2*hi-1);lo,hi=q,1.0
    for _ in range(80):
        mid=(lo+hi)/2
        if kl(q,mid)>cut:hi=mid
        else:lo=mid
    return [left,scale*(2*lo-1)]


def bootstrap(values,labels,family=1,scale=1):
    if len(set(values))==1:return {'interval':bounded(values,scale,family),'method':'bounded_KL_degenerate'}
    groups=defaultdict(list)
    for i,label in enumerate(labels):groups[label].append(i)
    rng=random.Random(20261127);draws=[]
    for _ in range(9999):
        indices=[rng.choice(group) for group in groups.values() for _ in group]
        draws.append(sum(values[i] for i in indices)/len(indices))
    draws.sort();tail=.05/(2*family)
    return {'interval':[draws[int(tail*len(draws))],draws[min(len(draws)-1,int((1-tail)*len(draws)))]],
            'method':'approximate fixed-family stratified program percentile bootstrap'}


def analyze(rows,assignments):
    expected={a['episode_id']:a for a in assignments}
    if len(expected)!=80 or len(rows)!=80:raise ValueError('Exactly 80 slots required, including unknowns')
    blocks=defaultdict(dict);seen=set();families={}
    for row in rows:
        eid=row['study_episode_id']
        if eid not in expected or eid in seen:raise ValueError('Duplicate or unassigned episode')
        seen.add(eid);a=expected[eid]
        for key in ('worker','program','runtime_variant','guidance','trial'):
            if str(row[key])!=str(a[key]):raise ValueError('Outcome identity differs: '+key)
        if row['solved'] not in ('0','1','unknown'):raise ValueError('Use 0, 1 or unknown')
        if row['solved']!='unknown' and not 0<=int(row['turns'])<=24:raise ValueError('Invalid turns')
        blocks[row['program']][row['runtime_variant'],row['guidance'],str(row['trial'])]=row
        families[row['program']]=a['family']
    programs=sorted(blocks)
    if len(programs)!=10 or any(len(b)!=8 for b in blocks.values()):raise ValueError('Ten complete identity blocks required')
    labels=[families[p] for p in programs];outputs={};raw={};known={}
    for cue in ('misleading','neutral'):
        values=[];lower=[];upper=[];complete=[];pairs=[]
        for program in programs:
            possibilities=[];diffs=[]
            for trial in ('0','1'):
                w=blocks[program][cue,'warning',trial]['solved'];c=blocks[program][cue,'original',trial]['solved']
                poss=[a-b for a in ([0,1] if w=='unknown' else [int(w)]) for b in ([0,1] if c=='unknown' else [int(c)])]
                possibilities.append((min(poss),max(poss)))
                if w!='unknown' and c!='unknown':diffs.append(int(w)-int(c));pairs.append(int(w)-int(c))
            lower.append(sum(x[0] for x in possibilities)/2);upper.append(sum(x[1] for x in possibilities)/2)
            if len(diffs)==2:complete.append(sum(diffs)/2)
            values.append(sum(diffs)/2 if len(diffs)==2 else None)
        full=all(v is not None for v in values);f=1 if cue=='misleading' else 2
        out=dict(programs=10,complete_programs=len(complete),complete_replicate_pairs=len(pairs),
            estimate=sum(values)/10 if full else None,
            complete_program_descriptive_estimate=sum(complete)/len(complete) if complete else None,
            missing_outcome_bounds=[sum(lower)/10,sum(upper)/10],interval95_family=None)
        if full:
            out.update(interval95_family=bounded(values,family=f),bootstrap_sensitivity=bootstrap(values,labels,family=f),
                program_differences=dict(zip(programs,values)),family_descriptive={label:sum(v for v,l in zip(values,labels) if l==label)/labels.count(label) for label in sorted(set(labels))})
        if cue=='misleading':
            wins,losses=pairs.count(1),pairs.count(-1);n=wins+losses
            out.update(guidance_only_solves=wins,original_only_solves=losses,
                sharp_null_randomization_p=min(1,2*sum(math.comb(n,k) for k in range(min(wins,losses)+1))/2**n) if full else None)
        outputs[cue]=out;raw[cue]=values;known[cue]=full
    if all(known.values()):
        values=[a-b for a,b in zip(raw['misleading'],raw['neutral'])]
        outputs['interaction']=dict(estimate=sum(values)/10,interval95_family=bounded(values,scale=2,family=2),
            bootstrap_sensitivity=bootstrap(values,labels,family=2,scale=2))
    else:outputs['interaction']=dict(estimate=None,interval95_family=None)
    effort={};agreement={}
    for cue in ('misleading','neutral'):
        values=[]
        for program in programs:
            diffs=[]
            for trial in ('0','1'):
                w=blocks[program][cue,'warning',trial];c=blocks[program][cue,'original',trial]
                if 'unknown' in (w['solved'],c['solved']):continue
                cap=lambda r:int(r['turns']) if r['solved']=='1' else 24
                diffs.append(cap(w)-cap(c))
            if len(diffs)==2:values.append(sum(diffs)/2)
        effort[cue]=dict(estimate_turns=sum(values)/10 if len(values)==10 else None)
        for guidance in ('original','warning'):
            pairs=[(blocks[p][cue,guidance,'0']['solved'],blocks[p][cue,guidance,'1']['solved']) for p in programs]
            usable=[pair for pair in pairs if 'unknown' not in pair]
            agreement[cue+'_'+guidance]=dict(complete=len(usable),agree=sum(a==b for a,b in usable),unknown=10-len(usable))
    return dict(study='runtime-guidance80-nemotron-v3',independent_program_units=10,fixed_families=2,
        primary='misleading',contrasts=outputs,replicate_agreement=agreement,exploratory_capped_effort=effort,
        arm_counts={cue+'_'+g:dict(solved=sum(r['solved']=='1' for b in blocks.values() for key,r in b.items() if key[:2]==(cue,g)),
            unsolved=sum(r['solved']=='0' for b in blocks.values() for key,r in b.items() if key[:2]==(cue,g)),
            unknown=sum(r['solved']=='unknown' for b in blocks.values() for key,r in b.items() if key[:2]==(cue,g)))
            for cue in ('misleading','neutral') for g in ('original','warning')})


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('outcomes',type=Path);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
    value=analyze(read(args.outcomes),read(HOME/'ASSIGNMENTS.csv'))
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':main()
