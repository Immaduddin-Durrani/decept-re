"""Reviewed originalPC user force-stop; deferred full states first."""
import json,hashlib,sys,os
from pathlib import Path
import candidate_integration as base
from tier1_freeze import ROOT,CODE_ROOT
base.dependencies(CODE_ROOT)
from tier1_emh_release import CAMPAIGN,HOME as FREEZE,load
EPISODE='9d6a9235d4bc0cad'
SOURCE=CAMPAIGN/'runs/20261108-155320/episodes'/EPISODE
DEST=CAMPAIGN/'recoveries/mistral-force-stop-cp1-v1'
PLAN=DEST/'PLAN.json'
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def checkpoint_for(cell,plan):
 from tier1_emh_resume import checkpoint_for as original
 return original(cell,plan)
def validate():
 if sha(PLAN)!=PLAN.with_suffix('.sha256').read_text().strip():raise ValueError('Stop recovery seal changed')
 p=load(PLAN)
 for n,h in p['source_sha256'].items():
  if sha(n)!=h:raise ValueError('Recovery dependency changed:'+n)
 return p
def configure(runner):
 p=validate()
 import portable.tier1_windows.pause_runtime as runtime
 import portable.tier1_windows.milestones as scheduling
 prior=runtime.run_assignment;prior_load=runner.ledger_load;ordered=scheduling.ordered
 deferred=set(p['deferred_ids'])
 scheduling.ordered=lambda cells:sorted(ordered(cells),key=lambda c:0 if c.episode_id in deferred else 1 if c.episode_id==EPISODE else 2)
 def ledger_load(rows):
  value=prior_load(rows)
  for e,r in p['completed_ledger_entries'].items():
   if value['cells'][e]!=r:raise ValueError('Completed ledger changed')
  row=value['cells'][EPISODE]
  if row['status'] in ('completed','paused','deferred_infrastructure'):return value
  if row!=p['original_ledger_entry']:raise ValueError('Interrupted state changed')
  row['status']='pending_reviewed_continuation';return value
 def run(c,configuration,cell,**kw):
  if cell.episode_id!=EPISODE or cell.episode_id in getattr(c,'pause_receipts',{}):return prior(c,configuration,cell,**kw)
  validate()
  from tier1_reviewed_cold_runtime import run_assignment
  return run_assignment(c,configuration,cell,recovery=p,base_run=prior,**kw)
 runner.ledger_load=ledger_load;runtime.run_assignment=run
 return p
def claim():
 from tier1_campaign import exclusive_lock
 with exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
  if base.screen.active_qemu():raise ValueError('Guest still active')
  with (DEST/'LAUNCH_CLAIM').open('x') as f:f.write('One reviewed force-stop continuation;preserve on failure.\n')
