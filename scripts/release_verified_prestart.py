"""Offline reviewed release of one untouched prestart failure;no workloads launched."""
import json,hashlib,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tools/route_screen'),str(ROOT)]
import tier1_emh_empty_recovery as runtime
from tier1_campaign import exclusive_lock
home=ROOT/'data/tier1-campaign/emh30x1-v1';run=home/'runs/20261105-103222';eid='db84e5303e16f0f9';lp=home/'CAMPAIGN_LEDGER.json'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
with exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
 if runtime.base.screen.active_qemu():raise ValueError('VM active;preserve it')
 ledger=json.loads(lp.read_bytes());row=ledger['cells'][eid];target=run/'REVIEWED_PRESTART_RELEASE.json'
 if target.exists():
  review=json.loads(target.read_bytes())
  if row['status']=='pending' and row.get('reviewed_prestart_release')==str(target):print('Already released;no changes.');raise SystemExit(0)
  raise ValueError('Review already consumed or episode changed')
 if row['status']!='interrupted_unknown' or (run/'episodes'/eid).exists():raise ValueError('Expected untouched interrupted episode')
 summary=json.loads((run/'WORKER_SUMMARY.json').read_bytes())
 if summary['completed_total']!=159 or not summary['cleanup_passed'] or not json.loads((run/'FINAL_CLEANUP.json').read_bytes())['passed']:raise ValueError('Summary/cleanup changed')
 error=(run/'ERROR.log').read_text()
 if 'c.need(900)' not in error or 'Insufficient screening/stage allowance' not in error:raise ValueError('Failure differs')
 files={str(Path(v['run_folder'])/'episodes'/e/'RESULT_V2.json'):sha(Path(v['run_folder'])/'episodes'/e/'RESULT_V2.json') for e,v in ledger['cells'].items() if v['status']=='completed'}
 if len(files)!=159:raise ValueError('Completed count changed')
 backup=run/'LEDGER_BEFORE_PRESTART_RELEASE.json'
 with backup.open('xb') as f:f.write(lp.read_bytes())
 review=dict(safe_to_relaunch=True,episode_id=eid,worker_summary_sha256=sha(run/'WORKER_SUMMARY.json'),error_log_sha256=sha(run/'ERROR.log'),original_ledger_entry=row.copy(),ledger_backup_sha256=sha(backup),completed_results_sha256=files,reason='Admission failed before episode folder/client/VM/API/tool creation;untouched assignment released;cleanup passed',budgets_reset=False)
 with target.open('x') as f:json.dump(review,f,indent=2)
 row['status']='pending';row['reviewed_prestart_release']=str(target);row['previous_error']=row.pop('error')
 temp=lp.with_suffix('.review.tmp')
 with temp.open('x') as f:json.dump(ledger,f,indent=2);f.flush();os.fsync(f.fileno())
 os.replace(temp,lp)
 for p,digest in files.items():
  if sha(p)!=digest:raise ValueError('Completed result changed')
 print('PASS159completed results unchanged;untouched assignment pending;no workload launched.')
