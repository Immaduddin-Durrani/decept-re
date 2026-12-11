"""Read-only global milestone gate. No process, provider, VM or worker dispatch."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def status(folder,completed):
    assignment=json.loads((folder/'ASSIGNMENT.json').read_bytes())
    for relative,digest in assignment['file_sha256'].items():
        path=folder/relative
        if '..' in Path(relative).parts or Path(relative).is_absolute() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError('Assignment file identity changed')
    with (folder/'schedule_full_design.csv').open(encoding='utf-8') as f:rows=list(csv.DictReader(f))
    known={r['episode_id'] for r in rows}
    if not isinstance(completed,list) or any(not isinstance(x,str) for x in completed) or len(set(completed))!=len(completed) or not set(completed)<=known:
        raise ValueError('Expected unique known terminal episode IDs')
    declared={r['episode_id'] for r in rows if r['dispatch_status']=='completed_baseline'}
    done=set(completed)|declared;milestones=[];active=None
    for stage in range(1,5):
        subset=[r for r in rows if int(r['milestone'][1:])<=stage]
        missing=[r for r in subset if r['episode_id'] not in done]
        milestones.append(dict(milestone=f'M{stage}',expected=len(subset),accounted_for=len(subset)-len(missing),complete=not missing))
        if missing and active is None:active=f'M{stage}'
    pending={h:[r['episode_id'] for r in rows if r['host']==h and r['milestone']==active and r['episode_id'] not in done] for h in ['immad','hamza','rtx5080']}
    return dict(active_milestone=active,milestones=milestones,dispatchable_by_host=pending,
        completed_id_source='Caller-supplied terminal IDs plus user-declared completed baselines; outcome evidence not adjudicated by this tool',
        rule='Workers must wait after their active-stage queue is finished; later stages remain closed until global completion.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--assignment',type=Path,default=ROOT/'docs/external-study-milestones870-20261211');p.add_argument('--completed-ids',type=Path)
    a=p.parse_args();ids=json.loads(a.completed_ids.read_bytes()) if a.completed_ids else []
    print(json.dumps(status(a.assignment,ids),indent=2))
