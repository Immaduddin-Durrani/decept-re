"""Versioned original-PC retained-ID adoption support. No remote-host activation."""
import argparse,hashlib,json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ALLOCATION='team-equal-tail-290-135-245-v2'
HOME=ROOT/'portable/tier1_windows/allocations'/ALLOCATION
ASSIGNMENT=HOME/'worker-01.json'
REVIEW=ROOT/'data/tier1-campaign/emh30x1-v1/recoveries/muse10-fullstate-stop-v1/PLAN.json'
LEDGER=ROOT/'data/tier1-campaign/emh30x1-v1/CAMPAIGN_LEDGER.json'
def load(p):return json.loads(Path(p).read_bytes())
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
 return h.hexdigest()
def validate_assignment(value,manifest=None):
 if value!=load(ASSIGNMENT) or value['worker']!='worker-01' or value['allocation_id']!=ALLOCATION or value['total_owned']!=366:raise ValueError('Expected registered worker01 equal-tail366')
 digest=hashlib.sha256(json.dumps({k:v for k,v in value.items() if k!='assignment_sha256'},sort_keys=True,separators=(',',':')).encode()).hexdigest()
 if digest!=value['assignment_sha256'] or load(HOME/'PLAN.json')['assignments']['worker-01']!=digest:raise ValueError('Assignment seal differs')
 if manifest is not None and (not set(value['owned_episode_ids'])<={r['episode_id'] for r in manifest} or value['config_hash']!=manifest[0]['config_hash']):raise ValueError('Frozen identity differs')
 return value
def require_local_adoption(value):
 validate_assignment(value)
 marker=load(ROOT/'data/team-allocation-local/ADOPTED.json')
 if marker['assignment_sha256']!=value['assignment_sha256'] or marker['allocation_id']!=ALLOCATION or marker.get('worker')!='worker-01':raise ValueError('Local stopped-host adoption required')
 receipt=load(marker['receipt'])
 if sha(marker['receipt'])!=marker['receipt_sha256'] or receipt['dispatch_scope']!='retained_worker01_ids_only':raise ValueError('Adoption receipt changed')
 if set(value['owned_episode_ids'])-set(receipt['previous_owned_episode_ids']):raise ValueError('Incoming transfers need coordinated adoption readiness')
 ledger=load(LEDGER)
 if ledger['assignment_sha256']!=value['assignment_sha256'] or ledger['allocation_id']!=ALLOCATION:raise ValueError('Local ledger not adopted')
 return receipt
def install_registration():
 from portable.tier1_windows import team_allocation as allocation
 allocation.validate_assignment=validate_assignment
 allocation.require_activation=require_local_adoption
 def guard(value):require_local_adoption(value);return True
 allocation.guard_original=guard
def validate_recovery():
 if sha(REVIEW)!=REVIEW.with_suffix('.sha256').read_text().strip():raise ValueError('Recovery seal changed')
 p=load(REVIEW)
 for name,digest in p['source_sha256'].items():
  if sha(name)!=digest:raise ValueError('Recovery dependency changed: '+name)
 return p
def install_reviewed_reuse(runner):
 p=validate_recovery()
 candidates=[x for x in (ROOT/'data/tier1-campaign/emh30x1-v1/runs').iterdir() if x.resolve()!=runner.RUN.resolve() and (x/'PROCESS.json').exists()]
 source=max(candidates,key=lambda x:(x/'PROCESS.json').stat().st_mtime)
 if source.resolve()!=Path(p['reviewed_launch_run']).resolve():raise ValueError('Reviewed stop is not latest window; do not reuse consumed recovery')
 if load(source/'TRANSPORT_AMENDMENT.json')['client_sha256']!=hashlib.sha256((ROOT/'portable/tier1_windows/retry_client.py').read_bytes().replace(b'\r\n',b'\n')).hexdigest():raise ValueError('Transport changed; review qualification')
 from portable.tier1_windows.reuse_verified_gates import without_age,historical_qualification
 import portable.tier1_windows.pause_state as pause
 import check_vm_handoff as handoff
 import tier1_emh_qualify as qualification
 pause_receipt=load(pause.GATE);handoff_receipt=load(handoff.GATE)
 checked_pause=without_age(pause.require_gate,pause_receipt);checked_handoff=without_age(handoff.require_gate,handoff_receipt)
 checked_pause();checked_handoff()
 checked_qualification=historical_qualification(qualification.current_qualification)
 historical=checked_qualification(load(runner.FREEZE/'CONFIGURATION.json'))
 pause.require_gate=checked_pause;handoff.require_gate=checked_handoff;qualification.current_qualification=checked_qualification
 marker=dict(user_authorized=True,fresh_qualification_waived=True,current_streaming_qualification_passed=False,source_is_safe_completed_window=False,reviewed_force_stop=True,source_evidence_path=str(REVIEW),source_evidence_sha256=sha(REVIEW),historical_safe_window=p['historical_safe_window'],historical_qualification_path=historical.get('receipt_path'),historical_completed_epoch=historical.get('completed_epoch'),original_vm_completed_epoch=pause_receipt['completed_epoch'],scope='originalPC reviewed full-state continuation and unchanged retained-ID dispatch',limits_changed=False,new_probes_or_vm_tests=0)
 import tier1_emh_episode as episode
 old_persist=episode.persist_episode
 def persist(output,result,messages):return old_persist(output,result.model_copy(update={'exposure':dict(result.exposure or {},verified_evidence_reuse=marker)}),messages)
 episode.persist_episode=persist
 old_base_save=runner.base.SAVE;old_save=runner.save
 def annotate(path,value):
  if isinstance(value,dict) and Path(path).name in ('TIER1_RUNTIME_PREFLIGHT.json','AUTHORIZATION.json','TRANSPORT_AMENDMENT.json','WORKER_SUMMARY.json','SUMMARY.json'):
   value=dict(value,verified_evidence_reuse=marker)
   if Path(path).name=='TIER1_RUNTIME_PREFLIGHT.json':value.update(qualification_current=False,note='Explicit historical qualification waiver; force-stop reviewed; no fresh VM/API qualification performed.')
  if isinstance(value,dict) and Path(path).name=='RESULT_V2.json':value=dict(value,exposure=dict(value.get('exposure') or {},verified_evidence_reuse=marker))
  return value
 runner.base.SAVE=lambda path,value:old_base_save(path,annotate(path,value))
 runner.save=lambda path,value:old_save(path,annotate(path,value))
 return marker
def main():
 p=argparse.ArgumentParser(description=__doc__);m=p.add_mutually_exclusive_group(required=True);m.add_argument('--run',action='store_true');m.add_argument('--worker',action='store_true')
 p.add_argument('--hours',type=float,default=16);p.add_argument('--confirm');p.add_argument('--reviewed-fullstate-stop',action='store_true');a=p.parse_args()
 if not 4<=a.hours<=24:p.error('Hours4..24')
 if not a.worker and a.confirm!=f'AUTHORIZE WORKER01 EQUALTAIL366 {a.hours:.2f}H':p.error('Exact confirmation required')
 install_registration();assignment=validate_assignment(load(ASSIGNMENT));adoption=require_local_adoption(assignment)
 reviewed=a.reviewed_fullstate_stop or (a.worker and os.environ.get('TIER1_REVIEWED_ORIGINAL_FULLSTATE')=='muse10-v1')
 if reviewed:
  review=validate_recovery();os.environ['TIER1_REVIEWED_ORIGINAL_FULLSTATE']='muse10-v1'
  from portable.tier1_windows import reuse_verified_gates
  reuse_verified_gates.install=install_reviewed_reuse
 else:os.environ.pop('TIER1_REVIEWED_ORIGINAL_FULLSTATE',None)
 from portable.tier1_windows import team_worker as team
 previous=team.configure
 def configure(selected,original=False):
  if not original:raise ValueError('OriginalPC only')
  runner=previous(selected,True);old_supervise=runner.supervise;old_save=runner.save
  def save(path,value):
   result=old_save(path,value)
   if Path(path).name=='PROCESS.json':
    policy=dict(allocation_id=ALLOCATION,assignment_sha256=assignment['assignment_sha256'],total_owned=366,dispatch_scope='retained_worker01_ids_only',local_adoption_receipt_sha256=sha(ROOT/'data/team-allocation-local/equal-tail-v2/ADOPTION.json'),remote_adoption_claimed=False,budgets_reset=False)
    (Path(path).parent/'ALLOCATION_ADOPTION.json').write_text(json.dumps(policy,indent=2)+'\n',encoding='utf-8')
   return result
  def supervise(*args,**kw):
   if reviewed:
    from tier1_campaign import exclusive_lock
    with exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
     if runner.base.screen.active_qemu():raise ValueError('Guest active; preserve it')
     with (REVIEW.parent/'LAUNCH_CLAIM').open('x') as f:f.write('One reviewed full-state continuation. Preserve on failure.\n')
   kw['worker_entry']=ROOT/'scripts/run_worker01_equal_tail.py'
   return old_supervise(*args,**kw)
  runner.save=save;runner.supervise=supervise
  return runner
 team.configure=configure
 sys.argv=[str(ROOT/'scripts/run_worker01_equal_tail.py'),'--worker' if a.worker else '--run','--hours',str(a.hours),'--assignment',str(ASSIGNMENT),'--original','--reuse-verified-gates']
 if not a.worker:sys.argv+=['--confirm',f'AUTHORIZE TEAM WINDOW {a.hours:.2f}H']
 team.main()
if __name__=='__main__':main()
