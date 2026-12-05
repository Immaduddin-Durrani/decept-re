"""Opt-in three-worker Windows launcher;existing scientific runtime is reused."""
import argparse,os,sys
from pathlib import Path
from .team_allocation import HOME,ROOT,ALLOCATION_ID,load,validate_assignment,require_activation

def configure(assignment,original=False):
 require_activation(assignment)
 marker=load(ROOT/'data/team-allocation-local/ADOPTED.json')
 if marker['assignment_sha256']!=assignment['assignment_sha256']:raise ValueError('Adopt this assignment on this PC first')
 if marker.get('reviewed_foreign_retention'):
  if assignment.get('allocation_id')=='team-equal-tail-290-135-245-v2':
   from .hamza211 import require_retained
  else:
   from .retained_foreign import require_retained
  from .common import Context
  require_retained(assignment,load(Context.installed().output/'CAMPAIGN_LEDGER.json'))
 if assignment.get('allocation_id')=='team-host-local-tail-402-176-322-v3':
  from .hamza176 import require_retained
  from .common import Context
  require_retained(assignment,load(Context.installed().output/'CAMPAIGN_LEDGER.json'))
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
 if assignment.get('allocation_id')=='team-host-local-tail-402-176-322-v3':
  if original or assignment['worker']!='worker-02':raise ValueError('Hamza176 portable host only')
  runner.DISPATCH_POLICY='worker02-nondeferred-nonmuse-first-v1'
 os.environ["EMH_RUN_NAME"]=runner.RUN.name  # Parent/child must use exactly the same output folder.
 if os.environ.get('TIER1_REVIEWED_INTERRUPTION')=='85e43c377c152cd3':
  if original or assignment['worker']!='worker-03':raise ValueError('Reviewed cold interruption belongs to portable worker-03 only')
  from portable.tier1_windows.reviewed_interrupt import install
  install(runner)
 if os.environ.get('TIER1_REVIEWED_INTERRUPTION')=='72ac9135786436fd':
  if original or assignment['worker']!='worker-03':raise ValueError('Reviewed Mistral continuation belongs to portable worker-03 only')
  from portable.tier1_windows.reviewed_mistral_stream import install
  install(runner)
 if os.environ.get('TIER1_REVIEWED_INTERRUPTION')=='5eb4c49dc2595096':
  if original or assignment['worker']!='worker-03':raise ValueError('Reviewed reboot continuation belongs to portable worker-03 only')
  from portable.tier1_windows.reviewed_reboot import install
  install(runner)
 if os.environ.get('TIER1_REVIEWED_INTERRUPTION')=='4c870595a406f919':
  if original or assignment['worker']!='worker-03':raise ValueError('Second reboot recovery belongs to portable worker-03 only')
  from portable.tier1_windows.reviewed_reboot2 import install
  install(runner)
 if os.environ.get('TIER1_REVIEWED_INTERRUPTION')=='cbea17cb2b10e0b7':
  if original or assignment['worker']!='worker-03':raise ValueError('DNS recovery belongs to portable worker-03 only')
  from portable.tier1_windows.reviewed_dns import install
  install(runner)
 if os.environ.get('TIER1_REVIEWED_INTERRUPTION')=='07e6ab7cdd10ab89':
  if original or assignment['worker']!='worker-03':raise ValueError('Force-stop recovery belongs to portable worker03 only')
  from portable.tier1_windows.reviewed_force_stop import install
  install(runner)
 if os.environ.get('TIER1_REVIEWED_INTERRUPTION')=='f603bbd9e10b39e9':
  if original or assignment['worker']!='worker-03':raise ValueError('Shutdown recovery belongs to portable worker03 only')
  from portable.tier1_windows.reviewed_shutdown import install
  install(runner)
 if os.environ.get('TIER1_REVIEWED_INTERRUPTION')=='94ed52fa7387d21e':
  if original or assignment['worker']!='worker-03':raise ValueError('Request23 recovery belongs to worker03')
  from portable.tier1_windows.reviewed_request23 import install
  install(runner)
 from portable.tier1_windows.heartbeat_diagnostic import install as install_heartbeat
 install_heartbeat(runner)
 return runner

def main():
 p=argparse.ArgumentParser();mode=p.add_mutually_exclusive_group(required=True);mode.add_argument('--run',action='store_true');mode.add_argument('--worker',action='store_true');p.add_argument('--assignment',type=Path);p.add_argument('--hours',type=float,default=12);p.add_argument('--confirm');p.add_argument('--original',action='store_true');p.add_argument('--reuse-verified-gates',action='store_true');p.add_argument('--reviewed-interruption',action='store_true');p.add_argument('--reviewed-mistral-stream',action='store_true');p.add_argument('--reviewed-reboot',action='store_true');p.add_argument('--reviewed-reboot2',action='store_true');p.add_argument('--reviewed-dns',action='store_true');p.add_argument('--reviewed-disconnect',action='store_true');p.add_argument('--reviewed-force-stop',action='store_true');p.add_argument('--reviewed-shutdown',action='store_true');p.add_argument('--reviewed-request23',action='store_true');a=p.parse_args()
 path=a.assignment or Path(os.environ['TIER1_TEAM_ASSIGNMENT'])
 assignment=validate_assignment(load(path));require_activation(assignment)
 if not 4<=a.hours<=24:p.error('Hours4..24')
 original=a.original or os.environ.get('TIER1_TEAM_ORIGINAL')=='1'
 if sum((a.reviewed_interruption,a.reviewed_mistral_stream,a.reviewed_reboot,a.reviewed_reboot2,a.reviewed_dns,a.reviewed_force_stop,a.reviewed_shutdown,a.reviewed_request23))>1:p.error('Select only one reviewed recovery')
 reviewed_id='94ed52fa7387d21e' if a.reviewed_request23 else 'f603bbd9e10b39e9' if a.reviewed_shutdown else '07e6ab7cdd10ab89' if a.reviewed_force_stop else 'cbea17cb2b10e0b7' if a.reviewed_dns else '4c870595a406f919' if a.reviewed_reboot2 else '5eb4c49dc2595096' if a.reviewed_reboot else '72ac9135786436fd' if a.reviewed_mistral_stream else '85e43c377c152cd3' if a.reviewed_interruption else os.environ.get('TIER1_REVIEWED_INTERRUPTION') if a.worker else None
 reviewed=reviewed_id in ('85e43c377c152cd3','72ac9135786436fd','5eb4c49dc2595096','4c870595a406f919','cbea17cb2b10e0b7','07e6ab7cdd10ab89','f603bbd9e10b39e9','94ed52fa7387d21e')
 if reviewed:
  if original or assignment['worker']!='worker-03':raise ValueError('Reviewed cold interruption belongs to portable worker-03 only')
  os.environ['TIER1_REVIEWED_INTERRUPTION']=reviewed_id
 else:os.environ.pop('TIER1_REVIEWED_INTERRUPTION',None)
 os.environ.update(TIER1_TEAM_ASSIGNMENT=str(path.resolve()),TIER1_TEAM_ORIGINAL='1' if original else '0',TIER1_ORIGINAL_ASSIGNMENT=str(path.resolve()),TIER1_WINDOWS_ASSIGNMENT=str(path.resolve()))
 if a.reviewed_disconnect and reviewed:p.error('Select only one reviewed recovery')
 if assignment.get('allocation_id')=='team-host-local-tail-402-176-322-v3':
  from .hamza176 import require_dispatch
  require_dispatch()
 runner=configure(assignment,original)
 recovery=a.reviewed_disconnect or (a.worker and os.environ.get('TIER1_REVIEWED_DISCONNECT')=='muse23-v1')
 if recovery:
  if not original:raise ValueError('OriginalPC reviewed continuation only')
  from tier1_remote_disconnect_recovery import configure as recover
  recover(runner);os.environ['TIER1_REVIEWED_DISCONNECT']='muse23-v1'
 reuse=a.reuse_verified_gates or (a.worker and os.environ.get('TIER1_REUSE_VERIFIED_GATES')=='explicit-safe-window')
 if reuse:
  os.environ['TIER1_REUSE_VERIFIED_GATES']='explicit-safe-window'
  if not original:
   if not reviewed or assignment['worker']!='worker-03':raise ValueError('Portable reuse requires the reviewed worker03 cold continuation')
   if reviewed_id=='94ed52fa7387d21e':
    from portable.tier1_windows.reviewed_request23 import install_reuse
   elif reviewed_id=='f603bbd9e10b39e9':
    from portable.tier1_windows.reviewed_shutdown import install_reuse
   elif reviewed_id=='07e6ab7cdd10ab89':
    from portable.tier1_windows.reviewed_force_stop import install_reuse
   elif reviewed_id=='cbea17cb2b10e0b7':
    from portable.tier1_windows.reviewed_dns import install_reuse
   elif reviewed_id=='4c870595a406f919':
    from portable.tier1_windows.reviewed_reboot2 import install_reuse
   elif reviewed_id=='5eb4c49dc2595096':
    from portable.tier1_windows.reviewed_reboot import install_reuse
   elif reviewed_id=='72ac9135786436fd':
    from portable.tier1_windows.reviewed_mistral_stream import install_reuse
   else:
    from portable.tier1_windows.reviewed_interrupt import install_reuse
   install_reuse(runner)
  else:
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
