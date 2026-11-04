"""Offline per-PC ownership adoption;preserve all cell entries and source results."""
import argparse,json,sys,os,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from portable.tier1_windows.team_allocation import *

def adopt(assignment,original=False):
 value=validate_assignment(load(assignment));active=require_activation(value)
 if original:
  sys.path.insert(0,str(ROOT/'tools/route_screen'))
  from tier1_freeze import CODE_ROOT
  import candidate_integration as base
  base.dependencies(CODE_ROOT)
  folder=ROOT/'data/tier1-campaign/emh30x1-v1'
 else:
  from portable.tier1_windows.common import bootstrap,Context
  bootstrap();folder=Context.installed().output
 from tier1_campaign import exclusive_lock
 with exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
  marker=ROOT/'data/team-allocation-local/ADOPTED.json'
  if marker.exists():
   if load(marker)['assignment_sha256']==value['assignment_sha256']:print('Already adopted;no files changed.');return
   raise ValueError('Another assignment already adopted')
  ledger_path=folder/'CAMPAIGN_LEDGER.json';before=None;backup=None
  if ledger_path.exists():
   before=ledger_path.read_bytes();ledger=json.loads(before)
   if ledger['config_hash']!=value['config_hash']:raise ValueError('Study config differs')
   old_sha=ledger.get('assignment_sha256')
   if old_sha and old_sha!=value['previous_assignment_sha256']:raise ValueError('Unexpected old assignment binding')
   if any(row['status']=='claimed' for row in ledger['cells'].values()):raise ValueError('Window active or unsettled claimed cell;review first')
   old_owned=set()
   if value['previous_assignment_sha256']:
    from portable.tier1_windows.team_allocation import load as read
    prior=read(ROOT/'portable/tier1_windows/MILESTONES.json')['ownership'][value['worker']]['program_ids']
    old_owned={e for e,row in ledger['cells'].items() if row['program_id'] in prior}
   for eid,row in ledger['cells'].items():
    if row['status']!='pending' and eid in old_owned and eid not in value['owned_episode_ids']:raise ValueError('Completed/partial episode would transfer;refresh allocation')
   if not value['previous_assignment_sha256'] and any(row['status']!='pending' for row in ledger['cells'].values()):raise ValueError('New5080worker must not inherit unrelated active/completed work')
   backup=folder/('CAMPAIGN_LEDGER.before-'+ALLOCATION_ID+'.json')
   with backup.open('xb') as f:f.write(before)
   ledger['assignment_sha256']=value['assignment_sha256'];ledger['allocation_id']=ALLOCATION_ID
   if ledger['cells']!=json.loads(before)['cells']:raise AssertionError('Cell state mutated')
   temp=ledger_path.with_suffix('.adoption.tmp')
   with temp.open('x') as f:json.dump(ledger,f,indent=2);f.flush();os.fsync(f.fileno())
   os.replace(temp,ledger_path)
  write(marker,dict(allocation_id=ALLOCATION_ID,worker=value['worker'],assignment_sha256=value['assignment_sha256'],prior_ledger_sha256=hashlib.sha256(before).hexdigest() if before else None,backup=str(backup) if backup else None,cells_and_results_unchanged=True,adopted_epoch=time.time(),activation_sha256=sha(HOME/'ACTIVATION.json')))
  print('Adopted ownership only;all cell entries/results/checkpoints unchanged. No workload launched.')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--assignment',type=Path,required=True);p.add_argument('--original',action='store_true');a=p.parse_args();adopt(a.assignment,a.original)
