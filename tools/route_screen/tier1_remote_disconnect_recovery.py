"""One reviewed Muse disconnect continuation;offline preparation only by default."""
import json,hashlib,sys,os,time
from pathlib import Path
import candidate_integration as base
from tier1_freeze import ROOT,CODE_ROOT
base.dependencies(CODE_ROOT)
from tier1_emh_release import CAMPAIGN,HOME as FREEZE,load,verify
EPISODE='636a0f259e48b147'
SOURCE=CAMPAIGN/'runs/20261106-233439/episodes'/EPISODE
DEST=CAMPAIGN/'recoveries/muse-remote-disconnect-v1'
PLAN=DEST/'PLAN.json'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def workspace(cp):
 if cp!=load(SOURCE/'CHECKPOINT.json') or cp['step_index']!=23:raise ValueError('Checkpoint changed')
 # Completed turn4 read the complete decompiled C;later commands only read ELF or run inline calculations.
 text=json.loads(cp['messages'][9]['content'])['output']
 if len(text)!=3192 or 'GHIDRA_DECOMPILE' not in text:raise ValueError('Complete decompilation evidence differs')
 return {'ghidra-decompiled.c':text.encode()}
def prepare():
 if PLAN.exists():return validate()
 verify();cp=load(SOURCE/'CHECKPOINT.json');result=load(SOURCE/'RESULT_V2.json');acct=load(SOURCE/'API_ACCOUNTING.json');ledger=load(CAMPAIGN/'CAMPAIGN_LEDGER.json')
 if ledger['cells'][EPISODE]['status']!='infra_na' or cp['submissions'] or (cp['tokens_in'],cp['tokens_out'])!=(175315,5661):raise ValueError('Expected reviewed cp23')
 error=load(SOURCE/f'api/020-{EPISODE}-error.json')
 if error['error_type']!='RemoteDisconnected' or acct['episode_unknown_reserved']!=61440:raise ValueError('Disconnect/accounting differs')
 if not load(SOURCE.parents[1]/'WORKER_SUMMARY.json')['cleanup_passed']:raise ValueError('Cleanup not verified')
 completed={e:r for e,r in ledger['cells'].items() if r['status']=='completed'}
 if len(completed)!=174:raise ValueError('Completed count changed')
 content=workspace(cp);files=list(SOURCE.rglob('*.json'))+[SOURCE/'STEP_INDEX.jsonl',SOURCE.parents[1]/'WORKER_SUMMARY.json',SOURCE.parents[1]/'ERROR.log',SOURCE.parents[1]/'FINAL_CLEANUP.json']
 files += [Path(r['run_folder'])/'episodes'/eid/'RESULT_V2.json' for eid,r in completed.items()]
 files += [Path(__file__),Path(__file__).with_name('tier1_remote_disconnect_runtime.py'),ROOT/'portable/tier1_windows/retry_client.py',ROOT/'portable/tier1_windows/team_worker.py',ROOT/'portable/tier1_windows/reuse_verified_gates.py',ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json']
 p=dict(version='muse-remote-disconnect-v1',episode_id=EPISODE,source_folder=str(SOURCE),start_step=23,max_steps=24,remaining_turns=1,prior_wall_s=result['execution']['wall_s'],prior_unknown_reserved=61440,prior_api_requests=26,completed_ledger_entries=completed,original_ledger_entry=ledger['cells'][EPISODE],workspace_files={n:hashlib.sha256(b).hexdigest() for n,b in content.items()},exact_vm_resume=False,workspace_limitation='Fresh guest;restore complete decompiled C from completed read;Ghidra internal project/log not restored or claimed identical;original VM snapshots retained;no analysis replay',requires_amended_analysis=True,retry_attempt_carry_in=1,source_sha256={str(f):sha(f) for f in files})
 DEST.mkdir(parents=True,exist_ok=False)
 for n,b in content.items():
  path=DEST/n;path.write_bytes(b);p['source_sha256'][str(path)]=sha(path)
 (DEST/'LEDGER_BEFORE.json').write_bytes((CAMPAIGN/'CAMPAIGN_LEDGER.json').read_bytes());p['source_sha256'][str(DEST/'LEDGER_BEFORE.json')]=sha(DEST/'LEDGER_BEFORE.json')
 PLAN.write_text(json.dumps(p,indent=2)+'\n');PLAN.with_suffix('.sha256').write_text(sha(PLAN));return validate()
def validate():
 if sha(PLAN)!=PLAN.with_suffix('.sha256').read_text().strip():raise ValueError('Recovery plan changed')
 p=load(PLAN)
 for n,d in p['source_sha256'].items():
  if sha(n)!=d:raise ValueError('Pinned recovery dependency changed:'+n)
 return p
def checkpoint_for(cell,plan):
 from tier1_emh_resume import checkpoint_for as original
 return original(cell,plan)
def configure(runner):
 p=validate()
 import portable.tier1_windows.pause_runtime as runtime
 previous=runtime.run_assignment;previous_load=runner.ledger_load
 import portable.tier1_windows.milestones as scheduling
 ordinary=scheduling.ordered
 scheduling.ordered=lambda cells:sorted(ordinary(cells),key=lambda c:c.episode_id!=EPISODE)
 def ledger_load(rows):
  value=previous_load(rows)
  for e,r in p['completed_ledger_entries'].items():
   if value['cells'][e]!=r:raise ValueError('Completed ledger changed')
  row=value['cells'][EPISODE]
  if row['status'] in ('completed','paused','deferred_infrastructure'):return value
  if row!=p['original_ledger_entry']:raise ValueError('Interrupted source changed')
  row['status']='pending_reviewed_continuation';return value
 def run(c,configuration,cell,**kw):
  if cell.episode_id!=EPISODE or cell.episode_id in getattr(c,'pause_receipts',{}):return previous(c,configuration,cell,**kw)
  validate()
  from tier1_remote_disconnect_runtime import run_assignment
  return run_assignment(c,configuration,cell,recovery=p,base_run=previous,**kw)
 runner.ledger_load=ledger_load;runtime.run_assignment=run
 return p
if __name__=='__main__':
 if sys.argv[1:]!=['--prepare']:raise SystemExit('Use --prepare;launch only through team launcher')
 prepare();print('PASS sealed Muse23/24 continuation;174completed unchanged;no workload launched.')
