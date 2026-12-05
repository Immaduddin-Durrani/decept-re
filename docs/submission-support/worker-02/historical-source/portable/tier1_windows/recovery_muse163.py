"""V3-owned176reviewed continuation;original interrupted request accounting retained."""
import os,sys
from pathlib import Path
from .common import ROOT,HERE,Context,load,sha,code_sha,member
from . import recovery as base

EPISODE='cda76d738faea989'
VERSION='hamza-muse-degraded-cda76-turn0-v1'
ENTRY='portable.tier1_windows.recovery_muse163'
DEFAULT=ROOT/'data/portable-windows/worker/recoveries/muse-cda76-163-v9/PLAN.json'

def default_plan(context=None):return DEFAULT

def verify(plan_path=DEFAULT,*,context=None):
    context=context or Context.installed();path=Path(plan_path).resolve()
    if path!=DEFAULT.resolve() or sha(path)!=path.with_suffix('.sha256').read_text().strip():raise ValueError('Recovery seal/location changed')
    p=load(path);p['_plan_path']=str(path)
    expected=dict(version=VERSION,episode_id=EPISODE,start_step=0,max_steps=24,remaining_turns=24,
        prior_tokens_in=0,prior_tokens_out=0,prior_reported_tokens=0,prior_unknown_reserved=20480,
        prior_api_requests=1,prior_failed_turn_attempts=1,first_resumed_turn_new_attempts=3,max_transport_attempts_per_turn=4,
        max_cumulative_tokens=1100000,cumulative_tokens_remaining=1079520,prior_submissions=0,owned_episodes=176,
        workspace_files={},workspace_restore_policy='reviewed-read-only-turns-v1',exact_vm_resume=False,
        requires_analysis_review=True,resumed_label_required=True,recovery_cycle_amendment=None,diagnostic_accounting_imported=False,
        window_accounting_carry_in=dict(requests=1,tokens=0,reasoning=0,unknown_usage_reserved=20480))
    if any(p.get(k)!=v for k,v in expected.items()):raise ValueError('First-turn recovery budget/scope differs')
    if p.get('dispatch_policy')!='worker02-nondeferred-nonmuse-first-v1':raise ValueError('Reviewed worker02 execution order differs')
    if p.get('model_scope_requirement')!='worker02-muse-v1':raise ValueError('Muse-only qualification scope required')
    if p['code_sha256']!=load(HERE/'SOURCE_AMENDMENT.json')['code_sha256']:raise ValueError('Recovery source binding changed')
    for n,h in p['code_sha256'].items():
        if code_sha(member(ROOT,n))!=h:raise ValueError('Source changed:'+n)
    for n,h in p['immutable_sha256'].items():
        if sha(member(ROOT,n))!=h:raise ValueError('Retained evidence changed:'+n)
    a=load(p['assignment_path'])
    from .team_allocation import validate_assignment,require_activation
    validate_assignment(a);require_activation(a)
    if (a['worker']!='worker-02' or a['total_owned']!=176 or EPISODE not in a['owned_episode_ids']
        or a['assignment_sha256']!=p['assignment_sha256'] or sha(p['assignment_path'])!=p['assignment_file_sha256']):raise ValueError('Exact176 assignment changed')
    source=Path(p['source_folder']);result=load(source/'RESULT_V2.json');account=load(source/'API_ACCOUNTING.json')
    if result['execution']['steps']!=0 or result['execution']['outcome'] is not None or result['execution']['submissions']:raise ValueError('Original failed turn state differs')
    if p['prior_wall_s']!=result['execution']['wall_s'] or p['remaining_wall_before_new_setup_s']!=10800-p['prior_wall_s']:raise ValueError('Consumed wall time changed')
    if account['episode_unknown_reserved']!=20480 or account['after']['requests']-account['before']['requests']!=1:raise ValueError('Failed attempt/accounting differs')
    checkpoint=load(p['checkpoint_path'])
    if checkpoint['step_index']!=0 or checkpoint['messages']!=p['original_messages'] or checkpoint['submissions']:raise ValueError('Saved initial conversation differs')
    if sha(p['checkpoint_path'])!=p['source_checkpoint_sha256']:raise ValueError('Checkpoint identity differs')
    if sha(context.output/'EPISODE_INDEX.jsonl')!=p['initial_index_sha256']:raise ValueError('Completed results advanced;re-review')
    base.reviewed_ledger(load(context.output/'CAMPAIGN_LEDGER.json'),p)
    if len(p['completed_ledger_entries'])!=163:raise ValueError('163completions must remain intact')
    return p

def prepare(*args,**kwargs):raise ValueError('Use offline sealed preparation;never rebuild a consumed plan')

def configure(plan_path):
    p=verify(plan_path)
    # Set assignment before runner import in both supervisor and real worker.
    os.environ['TIER1_WINDOWS_MODEL_SCOPE']='worker02-muse-v1'
    os.environ['TIER1_TEAM_ASSIGNMENT']=p['assignment_path'];os.environ['TIER1_WINDOWS_ASSIGNMENT']=p['assignment_path']
    from . import hamza176
    retained=hamza176.require_retained
    hamza176.require_retained=lambda a,current:retained(a,base.reviewed_ledger(current,p))
    from .team_worker import configure as team_configure
    runner=team_configure(load(p['assignment_path']))
    runner.DISPATCH_POLICY=p['dispatch_policy']
    if runner.ASSIGNMENT.resolve()!=Path(p['assignment_path']).resolve():raise ValueError('Runner/worker assignment handoff differs')
    original=runner.ledger_load
    runner.ledger_load=lambda rows:base.reviewed_ledger(original(rows),p)
    import tier1_emh_runtime
    def run_assignment(c,configuration,cell,**kw):
        if cell.episode_id!=EPISODE:raise ValueError('Only exact reviewed first turn may use recovery routing')
        from .recovery_runtime import run_assignment as run
        return run(c,configuration,cell,recovery=p,**kw)
    tier1_emh_runtime.run_assignment=run_assignment
    return runner,p

if __name__=='__main__':
    os.environ['TIER1_WINDOWS_MODEL_SCOPE']='worker02-muse-v1'
    from .model_scope import scope_id
    if scope_id()!='worker02-muse-v1':raise ValueError('Muse163 requires exact Muse-only enabled/qualified scope')
    if '--run' in sys.argv or '--worker' in sys.argv:
        from .hamza176 import require_dispatch
        require_dispatch()
    if '--run' in sys.argv:
        from .common import bootstrap
        bootstrap();import candidate_integration
        from .recovery_memory912f import require_headroom
        require_headroom(candidate_integration.screen.system_memory())
    base.main(review=sys.modules[__name__])
