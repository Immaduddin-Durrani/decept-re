"""One reviewed worker01 turn17 retry; original accounting, fresh guest disclosure."""
import contextlib,json,sys
from pathlib import Path
from . import equal_tail_worker01 as eq
ROOT=eq.ROOT
EPISODE='f951345b6f5ad5d7'
DEST=ROOT/'data/tier1-campaign/emh30x1-v1/recoveries/muse16-force-stop-v2'
PLAN=DEST/'PLAN.json'
def main():
 eq.REVIEW=PLAN
 eq.install_registration()
 from portable.tier1_windows import team_worker as team
 previous_configure=team.configure
 previous_reuse=eq.install_reviewed_reuse
 def reuse(runner):
  marker=previous_reuse(runner)
  marker.update(scope='worker01 reviewed cp16 cold continuation and retained366queue',exact_vm_resume=False,requires_amended_analysis=True,workspace_limitation='Fresh guest;restore complete decompiled C only. Ghidra internal project/log and exact RAM not restored. No completed solver/tool call replayed.')
  return marker
 eq.install_reviewed_reuse=reuse
 def configure(assignment,original=False):
  runner=previous_configure(assignment,original);plan=eq.validate_recovery()
  import portable.tier1_windows.pause_runtime as runtime
  import portable.tier1_windows.pause_state as state
  import portable.tier1_windows.milestones as scheduling
  old_run,old_load,old_order,old_supervise=runtime.run_assignment,runner.ledger_load,scheduling.ordered,runner.supervise
  scheduling.ordered=lambda cells:sorted(old_order(cells),key=lambda c:c.episode_id!=EPISODE)
  def ledger_load(rows):
   value=old_load(rows);row=value['cells'][EPISODE]
   if row['status'] not in ('completed','paused','deferred_infrastructure'):
    if row!=plan['original_entry']:raise ValueError('Interrupted entry changed; new review required')
    row['status']='pending_reviewed_continuation'
   return value
  def run(c,configuration,cell,**kw):
   if cell.episode_id!=EPISODE or EPISODE in getattr(c,'pause_receipts',{}):return old_run(c,configuration,cell,**kw)
   eq.validate_recovery()
   from decept_re.schemas import EpisodeCheckpoint
   from tier1_emh_episode import configuration_for
   cp=EpisodeCheckpoint.model_validate(eq.load(DEST/'CHECKPOINT.json'))
   if any(getattr(cp,k)!=v for k,v in cell.execution_cell().model_dump(mode='json').items()):raise ValueError('Checkpoint identity mismatch')
   cfg=configuration_for(next(m for m in configuration['model_profiles'] if m['model_id']==cell.model_id),cell)
   if cfg.model_dump(mode='json')!=eq.load(Path(plan['source_folder'])/'EPISODE_CONFIGURATION.json'):raise ValueError('Frozen configuration changed')
   marker=dict(reviewed_cold_force_stop=True,exact_vm_resume=False,requires_amended_analysis=True,checkpoint_turn=16,next_turn=17,prior_wall_s=plan['prior_wall_s'],unknown_usage_reserved=plan['prior_unknown_reserved'],prior_api_requests=22,retry_attempts_carried=2,plan_sha256=eq.sha(PLAN),workspace_restored='complete saved ghidra-decompiled.c;no solver replay',unrestored='Ghidra internal project/log,exact RAM/processes and timestamps')
   client=dict(scope_unknown_reserved=plan['prior_unknown_reserved'],reviewed_prior_turn_attempts=2,reasoning_tokens=plan['reasoning_tokens'],reasoning_observed=plan['reasoning_observed'],total_tokens=cp.tokens_in+cp.tokens_out,reasoning_history={})
   vm_identity={role:dict(settings=c.settings(role),qemu_sha256=eq.sha(c.settings(role)['qemu'])) for role in ('analysis','oracle')}
   c.reviewed_recoveries={EPISODE:dict(binding=state.binding(),vm_identity=vm_identity,cell=cell.model_dump(mode='json'),configuration=cfg.model_dump(mode='json'),checkpoint=cp.model_dump(mode='json'),client=client,prior_wall_s=plan['prior_wall_s'],api_requests=22,exposure=marker)}
   old_pair=state.restore_pair
   @contextlib.contextmanager
   def restored(*args,**kwargs):
    with old_pair(*args,**kwargs) as pair:
     _,_,manager=pair
     from portable.tier1_windows.workspace_transfer import restore_files
     contents={name:(DEST/name).read_bytes() for name in plan['workspace_files']}
     restore_files(manager.activate('analysis'),contents,plan['workspace_files'],manager.deadline)
     yield pair
   state.restore_pair=restored
   try:return old_run(c,configuration,cell,**kw)
   finally:state.restore_pair=old_pair
  def supervise(*args,**kwargs):
   kwargs['worker_entry']=ROOT/'scripts/run_worker01_muse16_stop_v2.py'
   return old_supervise(*args,**kwargs)
  runner.ledger_load=ledger_load;runtime.run_assignment=run;runner.supervise=supervise
  return runner
 team.configure=configure
 if '--reviewed-fullstate-stop' not in sys.argv:sys.argv.append('--reviewed-fullstate-stop')
 eq.main()
if __name__=='__main__':main()
