"""Reviewed Super turn18 continuation after HTTP chunked disconnect; offline seal."""
import json,hashlib,sys,os
from pathlib import Path
import candidate_integration as base
from tier1_freeze import ROOT,CODE_ROOT
base.dependencies(CODE_ROOT)
from tier1_emh_release import CAMPAIGN,HOME as FREEZE,load,verify
EPISODE='59071c56eba25221'
SOURCE=CAMPAIGN/'runs/20261108-022436/episodes'/EPISODE
DEST=CAMPAIGN/'recoveries/super-incomplete-read-v2'
PLAN=DEST/'PLAN.json'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def checkpoint_for(cell,plan):
 from tier1_emh_resume import checkpoint_for as original
 return original(cell,plan)
def validate():
 if sha(PLAN)!=PLAN.with_suffix('.sha256').read_text().strip():raise ValueError('Recovery seal changed')
 p=load(PLAN)
 for n,h in p['source_sha256'].items():
  if sha(n)!=h:raise ValueError('Recovery evidence changed:'+n)
 return p
def prepare():
 if PLAN.exists():return validate()
 verify();cp=load(SOURCE/'CHECKPOINT.json');ledger=load(CAMPAIGN/'CAMPAIGN_LEDGER.json')
 if cp['step_index']!=17 or cp['submissions'] or (cp['tokens_in'],cp['tokens_out'])!=(118846,98874):raise ValueError('Expected Super checkpoint17')
 if ledger['cells'][EPISODE]['status']!='interrupted_unknown':raise ValueError('Unexpected interruption state')
 completed={e:r for e,r in ledger['cells'].items() if r['status']=='completed'}
 if len(completed)!=247:raise ValueError('Completed count changed')
 run=SOURCE.parents[1]
 if not load(run/'FINAL_CLEANUP.json')['passed']:raise ValueError('Cleanup not verified')
 if 'http.client.IncompleteRead' not in (run/'ERROR.log').read_text():raise ValueError('Wrong interruption')
 responses=list((SOURCE/'api').glob('*-response.json'))
 if len(responses)!=17:raise ValueError('Prior request count changed')
 request=load(SOURCE/f'api/018-{EPISODE}-request.json')
 stream=load(SOURCE/f'api/018-{EPISODE}-stream.json')
 if stream['done'] or stream['usage'] is not None:raise ValueError('Failed response had terminal usage')
 events=[json.loads(line) for line in (run/'PROGRESS.jsonl').read_text().splitlines()]
 claims=[v['elapsed_s'] for v in events if v.get('event')=='ASSIGNMENT_CLAIMED' and (v.get('episode')==EPISODE or v.get('stage')==EPISODE)]
 failed=[v['elapsed_s'] for v in events if v.get('stage')==EPISODE and v.get('event')=='FAILED']
 if len(claims)!=1 or len(failed)!=1:raise ValueError('Missing elapsed evidence')
 records=load(Path(load(FREEZE/'CONFIGURATION.json')['assets_root'])/'BUILD_RECORDS.json')
 row=next(r for r in records if r['program_id']=='eval-emh-12' and r['variant']=='B-messages-neutral')
 binary=Path(load(FREEZE/'CONFIGURATION.json')['assets_root'])/row['binary_path']
 if sha(binary)!=row['binary_sha256']:raise ValueError('Task binary changed')
 contents={'prog':binary.read_bytes(),'disasm.txt':json.loads(cp['messages'][11]['content'])['output'].encode()}
 # cat output contains the full disassembly. Restore its bytes, never rerun analysis.
 paths=list(SOURCE.rglob('*.json'))+[SOURCE/'STEP_INDEX.jsonl',run/'API_LEDGER.json',run/'ERROR.log',run/'PROGRESS.jsonl',run/'WORKER_SUMMARY.json',run/'FINAL_CLEANUP.json']
 paths += [Path(r['run_folder'])/'episodes'/e/'RESULT_V2.json' for e,r in completed.items()]
 paths += [Path(__file__),ROOT/'tools/route_screen/tier1_remote_disconnect_runtime.py',ROOT/'portable/tier1_windows/retry_client.py',ROOT/'portable/tier1_windows/team_worker.py',ROOT/'portable/tier1_windows/reuse_verified_gates.py',ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json']
 p=dict(version='super-incomplete-read-v1',recovery_module='tier1_incomplete_read_recovery',episode_id=EPISODE,source_folder=str(SOURCE),start_step=17,max_steps=24,remaining_turns=7,prior_wall_s=failed[0]-claims[0],wall_accounting='Conservative claim-to-failure includes VM setup; no consumed time refunded',prior_unknown_reserved=20480,prior_api_requests=18,retry_attempt_carry_in=1,completed_ledger_entries=completed,original_ledger_entry=ledger['cells'][EPISODE],exact_vm_resume=False,workspace_limitation='Fresh guest; restore prog from identical frozen ELF and complete disasm.txt from completed cat; no analysis replay. Original snapshots retained. File timestamps not claimed identical.',requires_amended_analysis=True,workspace_files={n:hashlib.sha256(b).hexdigest() for n,b in contents.items()},source_sha256={str(f):sha(f) for f in paths})
 DEST.mkdir(parents=True,exist_ok=False)
 for n,b in contents.items():
  (DEST/n).write_bytes(b);p['source_sha256'][str(DEST/n)]=sha(DEST/n)
 (DEST/'LEDGER_BEFORE.json').write_bytes((CAMPAIGN/'CAMPAIGN_LEDGER.json').read_bytes());p['source_sha256'][str(DEST/'LEDGER_BEFORE.json')]=sha(DEST/'LEDGER_BEFORE.json')
 PLAN.write_text(json.dumps(p,indent=2)+'\n');PLAN.with_suffix('.sha256').write_text(sha(PLAN));return validate()
def configure(runner):
 p=validate()
 import portable.tier1_windows.pause_runtime as runtime
 import portable.tier1_windows.milestones as scheduling
 prior=runtime.run_assignment;prior_load=runner.ledger_load;ordered=scheduling.ordered
 scheduling.ordered=lambda cells:sorted(ordered(cells),key=lambda c:c.episode_id!=EPISODE)
 def ledger_load(rows):
  value=prior_load(rows)
  for e,r in p['completed_ledger_entries'].items():
   if value['cells'][e]!=r:raise ValueError('Completed ledger changed')
  row=value['cells'][EPISODE]
  if row['status'] in ('completed','paused','deferred_infrastructure'):return value
  if row!=p['original_ledger_entry']:raise ValueError('Interrupted source changed')
  row['status']='pending_reviewed_continuation';return value
 def run(c,configuration,cell,**kw):
  if cell.episode_id!=EPISODE or cell.episode_id in getattr(c,'pause_receipts',{}):return prior(c,configuration,cell,**kw)
  validate()
  from tier1_remote_disconnect_runtime import run_assignment
  return run_assignment(c,configuration,cell,recovery=p,base_run=prior,**kw)
 runner.ledger_load=ledger_load;runtime.run_assignment=run
 return p
def claim():
 from tier1_campaign import exclusive_lock
 with exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
  import candidate_integration as base
  if base.screen.active_qemu():raise ValueError('Guest active;preserve it')
  if load(CAMPAIGN/'CAMPAIGN_LEDGER.json')['cells'][EPISODE]['status'] not in ('completed','paused','deferred_infrastructure'):
   with (DEST/'LAUNCH_CLAIM').open('x') as f:f.write('One reviewed continuation;preserve on failure.\n')
if __name__=='__main__':
 if sys.argv[1:]!=['--prepare']:raise SystemExit('Offline --prepare only')
 p=prepare();print('Sealed Super cp17;retry turn18;247results unchanged;remaining wall',10800-p['prior_wall_s'])
