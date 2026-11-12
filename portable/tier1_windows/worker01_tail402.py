"""Versioned stopped-host402 migration and nonMuse-first dispatcher."""
import argparse,ast,copy,hashlib,inspect,json,os,subprocess,sys,datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ID='team-host-local-tail-402-176-322-v3'
HOME=ROOT/'portable/tier1_windows/allocations'/ID
LEDGER=ROOT/'data/tier1-campaign/emh30x1-v1/CAMPAIGN_LEDGER.json'
LOCAL=ROOT/'data/team-allocation-local/tail402-v3'
MUSE='meta/muse-glimmer-30b'
SORT_LINE='    cells.sort(key=lambda cell:cell.episode_id not in paused_ids)'
NEW_SORT='    cells.sort(key=lambda cell:(cell.model_id=="meta/muse-glimmer-30b",cell.episode_id not in paused_ids))'
def load(p):return json.loads(Path(p).read_bytes())
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
 return h.hexdigest()
def write(p,v):
 with Path(p).open('x',encoding='utf-8',newline='\n') as f:json.dump(v,f,indent=2);f.write('\n')
def assignment():
 a=load(HOME/'worker-01.json');activation=load(HOME/'ACTIVATION.json')
 digest=hashlib.sha256(json.dumps({k:v for k,v in a.items() if k!='assignment_sha256'},sort_keys=True,separators=(',',':')).encode()).hexdigest()
 if len(a['owned_episode_ids'])!=402 or a['assignment_sha256']!=digest or activation['assignments']['worker-01']!=digest:raise ValueError('Authorized402assignment differs')
 flat=[]
 for w in ['worker-01','worker-02','worker-03']:flat+=load(HOME/(w+'.json'))['owned_episode_ids']
 if len(flat)!=900 or len(set(flat))!=900:raise ValueError('Ownership overlaps or omits IDs')
 return a
def incoming(a):
 old=load(ROOT/'portable/tier1_windows/allocations/team-equal-tail-290-135-245-v2/worker-01.json')
 if not set(old['owned_episode_ids'])<=set(a['owned_episode_ids']):raise ValueError('Retained ownership lost')
 ids=set(a['owned_episode_ids'])-set(old['owned_episode_ids'])
 if len(ids)!=36:raise ValueError('Expected36incoming')
 return ids
def queue(a,ledger):
 manifest={r['episode_id']:r for r in load(ROOT/'data/tier1-freeze/emh30x1-v2/MANIFEST_V2.json')}
 ids=[i for i in a['episode_ids'] if ledger['cells'][i]['status']!='completed']
 return sorted(ids,key=lambda i:(manifest[i]['model_id']==MUSE,ledger['cells'][i]['status'] not in ('paused','deferred_infrastructure')))
def check_untouched(ids,ledger):
 for i in ids:
  row=ledger['cells'].get(i,{})
  if row and (row.get('status')!='pending' or row.get('attempts') or row.get('run_folder') or row.get('pause_receipt')):raise ValueError('Incoming ID has local start evidence:'+i)
 for run in LEDGER.parent.joinpath('runs').iterdir():
  for i in ids:
   if (run/'episodes'/i).exists() or list(run.glob(i+'-*')):raise ValueError('Incoming execution artifact:'+i)
 index=LEDGER.parent/'EPISODE_INDEX.jsonl'
 for line in index.read_text(encoding='utf-8').splitlines():
  if load_line(line).get('episode_id') in ids:raise ValueError('Incoming execution index evidence')
def load_line(line):return json.loads(line)
def published(path):
 path=Path(path);rel=path.resolve().relative_to(ROOT.resolve()).as_posix()
 data=subprocess.check_output(['git','show','origin/main:'+rel],cwd=ROOT)
 if data!=path.read_bytes():raise ValueError('Receipt differs from fetched main:'+rel)
 return json.loads(data)
def donor_receipts(release,adoption,a):
 """Explicit receipt contract; unsupported schemas fail for human review."""
 r=published(release);d=published(adoption);ids=incoming(a)
 canonical={}
 for name,value in [('release',r),('adoption',d)]:
  if value.get('compatibility_projection_only') is not True or value.get('canonical_sealed_receipt_unchanged') is not True:raise ValueError('Explicit canonical compatibility projection required')
  path=ROOT/value['canonical_receipt_path'];original=published(path)
  if sha(path)!=value['canonical_receipt_sha256']:raise ValueError('Canonical donor receipt hash differs')
  for k,v in original.items():
   if k!='schema' and value.get(k)!=v:raise ValueError('Compatibility projection changes canonical field:'+k)
  canonical[name]=dict(path=str(path),sha256=sha(path))
 if r.get('worker')!='worker-02' or r.get('allocation_id')!=ID or set(r.get('released_episode_ids',[]))!=ids or r.get('old_queue_retired') is not True or r.get('all_released_ids_untouched') is not True:raise ValueError('Exact36donor release/retirement not verified;review receipt schema')
 donor=load(HOME/'worker-02.json')
 if d.get('worker')!='worker-02' or d.get('allocation_id')!=ID or d.get('assignment_sha256')!=donor['assignment_sha256'] or d.get('adopted') is not True or d.get('total_owned')!=176:raise ValueError('Published176donor adoption not verified;review receipt schema')
 if set(r.get('retired_outgoing_ids',[]))!=ids or d.get('donor_release_sha256')!=canonical['release']['sha256'] or d.get('cells_and_results_preserved') is not True:raise ValueError('Canonical retirement/adoption linkage differs')
 return dict(release_path=str(Path(release).resolve()),release_sha256=sha(release),adoption_path=str(Path(adoption).resolve()),adoption_sha256=sha(adoption),canonical=canonical)
def stopped():
 import candidate_integration as base
 if base.screen.active_qemu():raise ValueError('Guest active')
 runs=[p for p in LEDGER.parent.joinpath('runs').iterdir() if (p/'PROCESS.json').exists()];last=max(runs,key=lambda p:(p/'PROCESS.json').stat().st_mtime)
 s=load(last/'SUMMARY.json');w=load(last/'WORKER_SUMMARY.json');c=load(last/'FINAL_CLEANUP.json')
 if s.get('status')=='failed' or s.get('error') or not w.get('cleanup_passed') or not c.get('passed'):raise ValueError('Latest window is not verified safe')
 if load(ROOT/'data/pilot-harder/capability-v1/SHARED_PACING.json').get('in_flight'):raise ValueError('Unsettled request pacing')
 return last
def bindings():
 names=['portable/tier1_windows/worker01_tail402.py','scripts/run_worker01_tail402.py','scripts/resume_worker01_tail402.ps1','portable/tier1_windows/team_worker.py','portable/tier1_windows/pause_runtime.py','portable/tier1_windows/pause_state.py','portable/tier1_windows/retry_client.py','portable/tier1_windows/reuse_verified_gates.py','tools/route_screen/tier1_emh_handoff_assigned_run.py']
 return {n:sha(ROOT/n) for n in names}
def verify_receipts(ledger):
 from portable.tier1_windows.pause_state import checked
 result={}
 for i,row in ledger['cells'].items():
  if row['status'] in ('paused','deferred_infrastructure') and i in assignment()['owned_episode_ids']:
   path=Path(row['pause_receipt'])
   if sha(path)!=row['pause_receipt_sha256']:raise ValueError('Pause receipt changed')
   checked(path);result[i]=dict(path=str(path),sha256=sha(path),budgets_preserved=True)
 return result
def adopt(release,donor_adoption):
 a=assignment();evidence=donor_receipts(release,donor_adoption,a)
 from tier1_campaign import exclusive_lock
 with exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
  last=stopped();ledger=load(LEDGER);before=LEDGER.read_bytes();ids=incoming(a);check_untouched(ids,ledger)
  marker=load(ROOT/'data/team-allocation-local/ADOPTED.json')
  if marker['allocation_id']!='team-equal-tail-290-135-245-v2':raise ValueError('Unexpected source adoption')
  partials=verify_receipts(ledger);results={}
  for i,row in ledger['cells'].items():
   if row['status']=='completed':
    p=Path(row['run_folder'])/'episodes'/i/'RESULT_V2.json';results[str(p)]=sha(p)
  LOCAL.mkdir(exist_ok=False);(LOCAL/'LEDGER_BEFORE.json').write_bytes(before)
  (LOCAL/'ADOPTED_BEFORE.json').write_bytes((ROOT/'data/team-allocation-local/ADOPTED.json').read_bytes())
  for i in ids:
   if i not in ledger['cells']:
    m=next(x for x in load(ROOT/'data/tier1-freeze/emh30x1-v2/MANIFEST_V2.json') if x['episode_id']==i);ledger['cells'][i]=dict(status='pending',program_id=m['program_id'],model_id=m['model_id'],variant=m['variant'])
  ledger.update(allocation_id=ID,assignment_sha256=a['assignment_sha256'],active_owned_episode_ids=a['owned_episode_ids'],outgoing_retained_as_historical_nonowned_ids=sorted(set(load(LOCAL/'LEDGER_BEFORE.json').get('outgoing_retained_as_historical_nonowned_ids',[]))-ids))
  if any(ledger['cells'][i]!=row for i,row in json.loads(before)['cells'].items()):raise ValueError('Existing cell changed')
  receipt=dict(schema='worker01-tail402-adoption-v1',worker='worker-01',allocation_id=ID,assignment_sha256=a['assignment_sha256'],total_owned=402,adopted=True,donor=evidence,ledger_before_sha256=sha(LOCAL/'LEDGER_BEFORE.json'),ledger_after_sha256=hashlib.sha256((json.dumps(ledger,indent=2)+'\n').encode()).hexdigest(),completed_results=results,preserved_partial_receipts=partials,source_bindings=bindings(),queue=queue(a,ledger),ordering='stable nonMuse first including before deferredMuse;continuations first within model class',qualification='Existing checks remain;explicit historical originalPC reuse only,not fresh qualification',source_safe_run=str(last),created_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
  write(LOCAL/'ADOPTION.json',receipt)
  for p,digest in results.items():
   if sha(p)!=digest:raise ValueError('Completed result changed')
  if LEDGER.read_bytes()!=before:raise ValueError('Concurrent ledger update')
  tmp=LEDGER.with_suffix('.tail402-part');write(tmp,ledger);os.replace(tmp,LEDGER)
  pointer=dict(worker='worker-01',allocation_id=ID,assignment_sha256=a['assignment_sha256'],receipt=str(LOCAL/'ADOPTION.json'),receipt_sha256=sha(LOCAL/'ADOPTION.json'))
  tmp=LOCAL/'ADOPTED_NEXT.json';write(tmp,pointer);os.replace(tmp,ROOT/'data/team-allocation-local/ADOPTED.json')
  print('Adopted locally. Publish sanitized adoption receipt before launching incoming work.')
def require(a):
 marker=load(ROOT/'data/team-allocation-local/ADOPTED.json');r=load(LOCAL/'ADOPTION.json')
 if marker.get('allocation_id')!=ID or marker['assignment_sha256']!=a['assignment_sha256'] or marker['receipt_sha256']!=sha(LOCAL/'ADOPTION.json'):raise ValueError('Local402adoption absent/changed')
 if bindings()!=r['source_bindings']:raise ValueError('Source binding changed since adoption')
 ledger=load(LEDGER)
 if ledger.get('allocation_id')!=ID or ledger.get('assignment_sha256')!=a['assignment_sha256']:raise ValueError('Active ledger402binding differs')
 donor_receipts(r['donor']['release_path'],r['donor']['adoption_path'],a)
 pointer=load(LOCAL/'PUBLICATION.json');published_receipt=published(pointer['report_path'])
 if published_receipt.get('local_adoption_sha256')!=sha(LOCAL/'ADOPTION.json'):raise ValueError('Own adoption not published/verified')
 return r
def install_runner(a):
 from portable.tier1_windows import team_allocation as allocation,team_worker as team
 def validate(value,manifest=None):
  if value!=a:raise ValueError('Unregistered402assignment')
  return value
 allocation.validate_assignment=validate;allocation.require_activation=require;allocation.guard_original=lambda value:(require(value) and True)
 team.validate_assignment=validate;team.require_activation=require
 previous=team.configure
 def configure(value,original=False):
  if not original:raise ValueError('OriginalPC only')
  runner=previous(value,True);source=inspect.getsource(runner.worker)
  if source.count(SORT_LINE)!=1:raise ValueError('Runner layout changed;review final queue')
  namespace={};exec(compile(source.replace(SORT_LINE,NEW_SORT),str(Path(__file__))+'::nonMuse-first','exec'),runner.worker.__globals__,namespace);runner.worker=namespace['worker']
  old=runner.supervise
  def supervise(*args,**kwargs):kwargs['worker_entry']=ROOT/'scripts/run_worker01_tail402.py';return old(*args,**kwargs)
  runner.supervise=supervise
  return runner
 team.configure=configure
 return team
def main():
 p=argparse.ArgumentParser();p.add_argument('--adopt',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--run',action='store_true');p.add_argument('--worker',action='store_true');p.add_argument('--export-adoption',type=Path);p.add_argument('--ack-publication',type=Path);p.add_argument('--donor-release',type=Path);p.add_argument('--donor-adoption',type=Path);p.add_argument('--hours',type=float,default=24);p.add_argument('--confirm');args=p.parse_args()
 sys.path.insert(0,str(ROOT/'tools/route_screen'))
 if args.adopt:return adopt(args.donor_release,args.donor_adoption)
 if args.export_adoption:
  r=load(LOCAL/'ADOPTION.json');write(args.export_adoption,dict(schema='published-worker01-tail402-adoption-v1',worker='worker-01',allocation_id=ID,assignment_sha256=r['assignment_sha256'],adopted=True,total_owned=402,cells_and_results_preserved=True,budgets_reset=False,donor_release_sha256=r['donor']['canonical']['release']['sha256'],donor_release_compat_sha256=r['donor']['release_sha256'],donor_adoption_sha256=r['donor']['canonical']['adoption']['sha256'],local_adoption_sha256=sha(LOCAL/'ADOPTION.json'),receipt=r));return
 if args.ack_publication:
  receipt=published(args.ack_publication)
  if receipt.get('local_adoption_sha256')!=sha(LOCAL/'ADOPTION.json'):raise ValueError('Published adoption differs')
  write(LOCAL/'PUBLICATION.json',dict(report_path=str(args.ack_publication.resolve()),sha256=sha(args.ack_publication)));return
 a=assignment()
 if args.check:
  ledger=load(LEDGER);check_untouched(incoming(a),ledger);partials=verify_receipts(ledger)
  import tier1_emh_handoff_assigned_run as runner
  source=inspect.getsource(runner.worker)
  if source.count(SORT_LINE)!=1:raise ValueError('Runner sort layout changed')
  ast.parse(source.replace(SORT_LINE,NEW_SORT))
  manifest={x['episode_id']:x for x in load(ROOT/'data/tier1-freeze/emh30x1-v2/MANIFEST_V2.json')};final=queue(a,ledger)
  if len(final)!=37 or sum(manifest[i]['model_id']!=MUSE for i in final[:24])!=24 or any(manifest[i]['model_id']!=MUSE for i in final[24:]):raise ValueError('Final24nonMuse/13Musequeue not verified')
  for i,row in ledger['cells'].items():
   if i in a['owned_episode_ids'] and row['status']=='completed':
    saved=Path(row['run_folder'])/'episodes'/i/'RESULT_V2.json';result=load(saved)
    if result['assignment']!=manifest[i]:raise ValueError('Completed identity differs')
  stopped()
  print(json.dumps(dict(status='independent_checks_only_not_adopted',queue=final,preserved_partial_receipts=partials,source_bindings=bindings(),final_sort_replacement_compiles=True,donor_receipts_verified=False,qualification_not_run=True),indent=2));return
 if not(args.run or args.worker) or not 4<=args.hours<=24:p.error('Select check/adopt/run/worker;hours4..24')
 if not args.worker and args.confirm!=f'AUTHORIZE WORKER01 TAIL402 {args.hours:.2f}H':p.error('Exact confirmation required')
 require(a);team=install_runner(a)
 sys.argv=[__file__,'--worker' if args.worker else '--run','--assignment',str(HOME/'worker-01.json'),'--hours',str(args.hours),'--original','--reuse-verified-gates']
 if not args.worker:sys.argv+=['--confirm',f'AUTHORIZE TEAM WINDOW {args.hours:.2f}H']
 team.main()
if __name__=='__main__':main()
