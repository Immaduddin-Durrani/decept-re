"""Read-only team progress export/merge. Never claims or resets assignments."""
import argparse,json,hashlib
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path

def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def export(assignment,ledger):
    a=json.loads(Path(assignment).read_bytes());l=json.loads(Path(ledger).read_bytes())
    expected=a['assignment_sha256']
    actual=hashlib.sha256(json.dumps({k:v for k,v in a.items() if k!='assignment_sha256'},sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if expected!=actual:raise ValueError('Assignment checksum changed')
    schedule=json.loads((Path(__file__).resolve().parents[1]/'portable/tier1_windows/MILESTONES.json').read_bytes())
    if schedule['ownership'][a['worker']]['assignment_sha256']!=expected:raise ValueError('Unknown worker assignment')
    ids=a.get('owned_episode_ids',a['episode_ids'])
    if l['config_hash']!=a['config_hash']:raise ValueError('Config mismatch')
    state={eid:l['cells'].get(eid,{'status':'not_in_local_ledger'})['status'] for eid in ids}
    turns={}
    for eid in ids:
        row=l['cells'].get(eid,{})
        checkpoint=None
        if row.get('status') in ('paused','deferred_infrastructure') and row.get('pause_receipt'):
            f=Path(row['pause_receipt'])
            if f.exists():checkpoint=json.loads(f.read_bytes()).get('checkpoint')
        elif row.get('status') in ('claimed','infra_na','interrupted_unknown') and row.get('run_folder'):
            f=Path(row['run_folder'])/'episodes'/eid/'CHECKPOINT.json'
            if f.exists():checkpoint=json.loads(f.read_bytes())
        if checkpoint is not None:turns[eid]=checkpoint.get('step_index')
    return dict(saved_turns=turns,partial_with_saved_turns=sum(isinstance(n,int) and n>0 for n in turns.values()),worker=a['worker'],assignment_sha256=a['assignment_sha256'],config_hash=a['config_hash'],exported_at=datetime.now(timezone.utc).isoformat(),ledger_sha256=digest(ledger),states=state,counts=dict(Counter(state.values())))
def merge(paths):
    reports=[json.loads(Path(p).read_bytes()) for p in paths]
    if len({r['worker'] for r in reports})!=len(reports):raise ValueError('Duplicate worker report')
    if len({r['config_hash'] for r in reports})!=1:raise ValueError('Config mismatch')
    schedule=json.loads((Path(__file__).resolve().parents[1]/'portable/tier1_windows/MILESTONES.json').read_bytes())
    for r in reports:
        expected=schedule['ownership'].get(r['worker'])
        if not expected or expected['assignment_sha256']!=r['assignment_sha256'] or len(r['states'])!=expected['total_owned']:raise ValueError('Unknown worker ownership')
    seen=set()
    for r in reports:
        ids=set(r['states'])
        if ids&seen:raise ValueError('Overlapping ownership in exports')
        seen|=ids
    combined=Counter(status for r in reports for status in r['states'].values())
    return dict(generated_at=datetime.now(timezone.utc).isoformat(),reported_counts=dict(combined),partial_with_saved_turns=sum(r.get('partial_with_saved_turns',0) for r in reports),expected_total=900,unreported_episodes=900-len(seen),ownership_overlap=False,episodes_reported=len(seen),missing_workers=sorted(set(schedule['ownership'])-{r['worker'] for r in reports}),workers=reports,note='Snapshot only; no synchronized lock or claim service. No ledger modified.')
def main():
    p=argparse.ArgumentParser();p.add_argument('--assignment',type=Path);p.add_argument('--ledger',type=Path);p.add_argument('--merge',nargs='+',type=Path);p.add_argument('--replace-summary',action='store_true');p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    if a.merge:r=merge(a.merge)
    elif a.assignment and a.ledger:r=export(a.assignment,a.ledger)
    else:p.error('Use --assignment/--ledger or --merge')
    a.output.parent.mkdir(parents=True,exist_ok=True)
    if a.replace_summary and not a.merge:p.error('--replace-summary requires --merge; ledgers are never writable outputs')
    mode='w' if a.replace_summary and a.output.name=='SUMMARY.json' else 'x'
    if a.ledger and a.output.resolve()==a.ledger.resolve():raise ValueError('Never overwrite a ledger')
    with a.output.open(mode) as f:json.dump(r,f,indent=2)
    print(json.dumps(r.get('counts',dict(episodes_reported=r.get('episodes_reported'),ownership_overlap=r.get('ownership_overlap')))))
if __name__=='__main__':main()
