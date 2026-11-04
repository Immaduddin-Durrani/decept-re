"""Read-only progress export/merge for activated50/15/35 ownership."""
import argparse,json,sys
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from portable.tier1_windows.team_allocation import *

def export(assignment,ledger):
 a=validate_assignment(load(assignment));require_activation(a);value=load(ledger)
 if value['config_hash']!=a['config_hash'] or value.get('assignment_sha256')!=a['assignment_sha256']:raise ValueError('Adopt the assignment before exporting new-allocation progress')
 states={e:value['cells'][e]['status'] for e in a['owned_episode_ids']};turns={}
 for eid,status in states.items():
  row=value['cells'][eid]
  checkpoint=Path(row['pause_receipt']) if status in ('paused','deferred_infrastructure') and row.get('pause_receipt') else Path(row['run_folder'])/'episodes'/eid/'CHECKPOINT.json' if row.get('run_folder') else None
  if checkpoint and checkpoint.exists() and status!='completed':
   data=load(checkpoint);cp=data.get('checkpoint',data);turns[eid]=cp.get('step_index')
 return dict(allocation_id=ALLOCATION_ID,worker=a['worker'],assignment_sha256=a['assignment_sha256'],config_hash=a['config_hash'],exported_at=datetime.now(timezone.utc).isoformat(),ledger_sha256=sha(ledger),states=states,counts=dict(Counter(states.values())),saved_turns=turns)

def merge(paths):
 reports=[load(p) for p in paths];seen=set();workers=set()
 for r in reports:
  if r.get('allocation_id')!=ALLOCATION_ID or r['worker'] in workers:raise ValueError('Mixed allocation or duplicate worker report')
  a=validate_assignment(load(HOME/(r['worker']+'.json')))
  if r['assignment_sha256']!=a['assignment_sha256'] or set(r['states'])!=set(a['owned_episode_ids']) or set(r['states'])&seen:raise ValueError('Ownership mismatch/overlap')
  seen.update(r['states']);workers.add(r['worker'])
 return dict(allocation_id=ALLOCATION_ID,generated_at=datetime.now(timezone.utc).isoformat(),reported_counts=dict(Counter(s for r in reports for s in r['states'].values())),missing_workers=sorted(set(WORKERS)-workers),unreported_episodes=900-len(seen),ownership_overlap=False,workers=reports,note='Dated snapshots only;completed results never rerun;ownership unchanged.')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--assignment',type=Path);p.add_argument('--ledger',type=Path);p.add_argument('--merge',nargs='+',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args();value=merge(a.merge) if a.merge else export(a.assignment,a.ledger);write(a.output,value);print(value.get('counts',value.get('reported_counts')))
