"""Opt-in three-worker Windows launcher;existing scientific runtime is reused."""
import argparse,os,sys
from pathlib import Path
from .team_allocation import HOME,ROOT,ALLOCATION_ID,load,validate_assignment,require_activation

def configure(assignment,original=False):
 require_activation(assignment)
 marker=load(ROOT/'data/team-allocation-local/ADOPTED.json')
 if marker['assignment_sha256']!=assignment['assignment_sha256']:raise ValueError('Adopt this assignment on this PC first')
 import portable.tier1_windows.milestones as scheduling
 ranks={e:i for i,e in enumerate(assignment['episode_ids'])}
 def ordered(cells):
  if any(c.episode_id not in ranks for c in cells):raise ValueError('Ordering contains unowned episodes')
  return sorted(cells,key=lambda c:ranks[c.episode_id])
 scheduling.ordered=ordered
 if original:
  sys.path.insert(0,str(ROOT/'tools/route_screen'))
  import tier1_emh_handoff_assigned_run as runner
 else:
  import portable.tier1_windows.runner as runner
 os.environ["EMH_RUN_NAME"]=runner.RUN.name  # Parent/child must use exactly the same output folder.
 from portable.tier1_windows.heartbeat_diagnostic import install
 install(runner)
 return runner

def main():
 p=argparse.ArgumentParser();mode=p.add_mutually_exclusive_group(required=True);mode.add_argument('--run',action='store_true');mode.add_argument('--worker',action='store_true');p.add_argument('--assignment',type=Path);p.add_argument('--hours',type=float,default=12);p.add_argument('--confirm');p.add_argument('--original',action='store_true');p.add_argument('--reuse-verified-gates',action='store_true');p.add_argument('--reviewed-disconnect',action='store_true');a=p.parse_args()
 path=a.assignment or Path(os.environ['TIER1_TEAM_ASSIGNMENT'])
 assignment=validate_assignment(load(path));require_activation(assignment)
 if not 4<=a.hours<=24:p.error('Hours4..24')
 original=a.original or os.environ.get('TIER1_TEAM_ORIGINAL')=='1'
 os.environ.update(TIER1_TEAM_ASSIGNMENT=str(path.resolve()),TIER1_TEAM_ORIGINAL='1' if original else '0',TIER1_ORIGINAL_ASSIGNMENT=str(path.resolve()),TIER1_WINDOWS_ASSIGNMENT=str(path.resolve()))
 runner=configure(assignment,original)
 recovery=a.reviewed_disconnect or (a.worker and os.environ.get('TIER1_REVIEWED_DISCONNECT')=='muse23-v1')
 if recovery:
  if not original:raise ValueError('OriginalPC reviewed continuation only')
  from tier1_remote_disconnect_recovery import configure as recover
  recover(runner);os.environ['TIER1_REVIEWED_DISCONNECT']='muse23-v1'
 reuse=a.reuse_verified_gates or (a.worker and os.environ.get('TIER1_REUSE_VERIFIED_GATES')=='explicit-safe-window')
 if reuse:
  if not original:raise ValueError('This reviewed reuse applies only to the originalPC;otherPCs need their own qualification')
  os.environ['TIER1_REUSE_VERIFIED_GATES']='explicit-safe-window'
  from portable.tier1_windows.reuse_verified_gates import install
  install(runner)
 if a.worker:return runner.worker(a.hours,None,False,False)
 if a.confirm!=f'AUTHORIZE TEAM WINDOW {a.hours:.2f}H':p.error('Exact authorization required')
 if original:
  from portable.tier1_windows.pause_state import require_gate
  require_gate()
  from check_vm_handoff import require_gate
  require_gate()
  from tier1_emh_qualify import current_qualification
  current_qualification(load(runner.FREEZE/'CONFIGURATION.json'))
  if recovery:
   from tier1_remote_disconnect_recovery import DEST,EPISODE
   from tier1_campaign import exclusive_lock
   with exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
    if runner.base.screen.active_qemu():raise ValueError('Guest active;preserve it')
    if load(runner.LEDGER)['cells'][EPISODE]['status'] not in ('completed','paused','deferred_infrastructure'):
     with (DEST/'LAUNCH_CLAIM').open('x') as f:f.write('One reviewed continuation;preserve on failure.\n')
  return runner.supervise(a.hours,None,False,False,worker_entry=Path(__file__).resolve().parents[2]/'scripts/team_worker_entry.py')
 from portable.tier1_windows.pause_state import require_gate
 require_gate()
 from portable.tier1_windows.qualify import require_gates
 runner.CTX.verify();require_gates(runner.CTX)
 return runner.supervise(a.hours,None,False,False,worker_module='portable.tier1_windows.team_worker')
if __name__=='__main__':main()
