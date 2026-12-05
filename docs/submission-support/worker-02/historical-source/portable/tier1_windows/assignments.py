"""Coordinator-owned disjoint program allocations; no worker claims via Git commits."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from .common import Context,bootstrap,load,save,LOCAL,ROOT


def identity(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def allocate(manifest,programs,workers,existing=None):
    if not 1<=workers<=30:raise ValueError('Use1..30workers')
    expected={r['episode_id'] for r in manifest}
    excluded={eid:v['status'] for eid,v in (existing or {}).get('cells',{}).items() if v['status']!='pending'}
    if not set(excluded)<=expected:raise ValueError('Existing ledger differs from this study')
    groups=[[] for _ in range(workers)];counts=[Counter() for _ in range(workers)]
    coordinator_programs={r['program_id'] for r in manifest if r['episode_id'] in excluded}
    # Balance tier/family load, with whole-program ownership across all models
    # and conditions. Never allocate by observed success or cue outcome.
    for p in sorted(programs,key=lambda p:(p['tier'],p['template'],p['program_id'])):
        k=0 if p['program_id'] in coordinator_programs else min(range(workers),key=lambda k:(counts[k][p['tier']],len(groups[k]),k))
        groups[k].append(p['program_id']);counts[k][p['tier']]+=1
    result=[]
    for k,program_ids in enumerate(groups):
        data=dict(version='tier1-windows-assignment-v1',worker=f'worker-{k+1:02d}',config_hash=manifest[0]['config_hash'],
            program_ids=program_ids,episode_ids=[r['episode_id'] for r in manifest if r['program_id'] in program_ids and r['episode_id'] not in excluded],
            tier_program_counts=dict(counts[k]),excluded_preexisting=excluded,
            note='Complete program blocks, all models and conditions. Never run the unrestricted historical supervisor concurrently.')
        data['assignment_sha256']=identity(data);result.append(data)
    allocated=[eid for row in result for eid in row['episode_ids']]
    if len(allocated)!=len(set(allocated)) or set(allocated)!=expected-set(excluded):raise ValueError('Allocation overlap/missing cells')
    return result


def validate(value,manifest):
    if identity({k:v for k,v in value.items() if k!='assignment_sha256'})!=value['assignment_sha256']:
        raise ValueError('Assignment checksum changed')
    ids=value['episode_ids'];known={r['episode_id'] for r in manifest}
    if len(ids)!=len(set(ids)) or not set(ids)<=known or value['config_hash']!=manifest[0]['config_hash']:
        raise ValueError('Assignments must be unique frozen study cells')
    return set(ids)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--existing-ledger',type=Path)
    a=parser.parse_args();bootstrap()
    from tier1_campaign import exclusive_lock
    with exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
        context=Context.installed();context.verify()
        a.output.mkdir(parents=True,exist_ok=False)
        manifest=load(context.assets/'MANIFEST_V2.json')
        rows=allocate(manifest,context.configuration()['programs'],a.workers,load(a.existing_ledger) if a.existing_ledger else None)
        for row in rows:
            save(a.output/(row['worker']+'.json'),row)
            print(row['worker'],len(row['episode_ids']),'episodes;',row['tier_program_counts'])
