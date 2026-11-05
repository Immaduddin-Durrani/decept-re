"""Prepare/reconcile/activate new ownership offline. Never launches a workload."""
import argparse,json,sys,time,os,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from portable.tier1_windows.team_allocation import *

def prepare(hamza,refresh=False):
 if (HOME/'ACTIVATION.json').exists():raise ValueError('Activated ownership is immutable')
 freeze=ROOT/'data/tier1-freeze/emh30x1-v2';manifest=load(freeze/'MANIFEST_V2.json');cfg=load(freeze/'CONFIGURATION.json')
 originals={w:load(ROOT/'data/team-assignments-60-40-v1'/(w+'.json')) for w in ('worker-01','worker-02')}
 ledger=load(ROOT/'data/tier1-campaign/emh30x1-v1/CAMPAIGN_LEDGER.json')
 h=load(hamza)
 if h['worker']!='worker-02' or h['config_hash']!=manifest[0]['config_hash'] or h['assignment_sha256']!=originals['worker-02']['assignment_sha256']:raise ValueError('Wrong Hamza export')
 rows,details=plan(manifest,cfg['programs'],load(ROOT/'portable/tier1_windows/MILESTONES.json'),originals,{'worker-01':{e:v['status'] for e,v in ledger['cells'].items()},'worker-02':h['states']},{'worker-02':['5e9b8c172023f457']})
 if HOME.exists():
  if not refresh:raise ValueError('Candidate exists;use --refresh after checking new progress')
  archive=HOME/'history'/str(time.time_ns());archive.mkdir(parents=True)
  for p in HOME.glob('*.json'):shutil.copyfile(p,archive/p.name);p.unlink()
 HOME.mkdir(parents=True,exist_ok=True)
 for row in rows:write(HOME/(row['worker']+'.json'),row)
 write(HOME/'PLAN.json',dict(allocation_id=ALLOCATION_ID,status='prepared-not-active',config_hash=manifest[0]['config_hash'],targets={w:t for w,(n,t) in WORKERS.items()},details=details,original_assignment_sha256={w:a['assignment_sha256'] for w,a in originals.items()},source_hamza_export=str(hamza),source_hamza_export_sha256=sha(hamza),source_hamza_counts=h['counts'],latest_monitor_reported_hamza_completed=37,activation_requires='Fresh stopped-window ledger exports from both original owners;preserve all nonpending IDs;explicit retirement acknowledgment;then per-PC adoption. Current assignments/window untouched.'))
 for row in rows:print(row['worker'],row['owner'],row['total_owned'],row['tier_episode_counts'],row['model_episode_counts'])
 print('PREPARED ONLY;do not start5080 runner until activation/adoption. Current windows unchanged.')

def activate(paths,confirm,unchanged_worker02=False):
 if confirm!='ACTIVATE 50 15 35 AFTER BOTH WINDOWS STOPPED':raise ValueError('Explicit retirement acknowledgment required')
 if (HOME/'ACTIVATION.json').exists():raise ValueError('Already activated;never replace activation')
 details=load(HOME/'PLAN.json');assignments={w:validate_assignment(load(HOME/(w+'.json'))) for w in WORKERS}
 owner={e:w for w,a in assignments.items() for e in a['owned_episode_ids']}
 reports={load(p)['worker']:(Path(p),load(p)) for p in paths}
 if set(reports)!={'worker-01','worker-02'}:raise ValueError('Need latest original-owner exports')
 for worker,(path,report) in reports.items():
  from datetime import datetime
  age=time.time()-datetime.fromisoformat(report['exported_at']).timestamp()
  explicitly_unchanged=worker=='worker-02' and unchanged_worker02 is True and age>=0
  if (not 0<=age<=1800 and not explicitly_unchanged) or report['assignment_sha256']!=details['original_assignment_sha256'][worker]:raise ValueError('Need fresh original assignment ledger export (<=30min),or explicit unchanged-worker02 confirmation')
  if report['config_hash']!=details['config_hash'] or len(report['states'])!=(540 if worker=='worker-01' else 360):raise ValueError('Source ownership differs')
  original=load(ROOT/'data/team-assignments-60-40-v1'/(worker+'.json'))
  if set(report['states'])!=set(original['owned_episode_ids']) or dict(Counter(report['states'].values()))!=report['counts']:raise ValueError('Source export membership/counts differ')
  for eid,status in report['states'].items():
   if status in ('claimed','in_progress'):raise ValueError('Window still active;do not activate')
   if status!='pending' and owner.get(eid)!=worker:raise ValueError('Fresh progress would transfer completed/partial work;refresh candidate first: '+eid)
 if reports['worker-02'][1]['counts'].get('completed',0)<37:raise ValueError('Resolve newer37-completion Hamza report before activation')
 write(HOME/'ACTIVATION.json',dict(allocation_id=ALLOCATION_ID,assignments={w:a['assignment_sha256'] for w,a in assignments.items()},source_exports={w:dict(path=str(p),sha256=sha(p),counts=r['counts']) for w,(p,r) in reports.items()},old_windows_stopped_and_retired_acknowledged=True,worker02_unchanged_attestation=dict(user_confirmed=unchanged_worker02,confirmation='Yes, stopped; no further runs' if unchanged_worker02 else None,original_export_timestamp=reports['worker-02'][1]['exported_at'],attested_epoch=time.time(),original_export_not_modified=True),activated_epoch=time.time(),note='No runtime launched;each oldPC must adopt locally before new ownership runs. Old Windows commands are retired on adoption.'))
 print('Activated only;publish these files and adopt on allPCs. No workload launched.')

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True);g.add_argument('--prepare',action='store_true');g.add_argument('--activate',action='store_true');p.add_argument('--hamza-export',type=Path);p.add_argument('--refresh',action='store_true');p.add_argument('--source-exports',nargs=2,type=Path);p.add_argument('--confirm');p.add_argument('--confirm-worker02-unchanged',action='store_true');a=p.parse_args()
 if a.prepare:
  if not a.hamza_export:p.error('--hamza-export required')
  prepare(a.hamza_export,a.refresh)
 else:
  if not a.source_exports:p.error('--source-exports required')
  activate(a.source_exports,a.confirm,a.confirm_worker02_unchanged)
