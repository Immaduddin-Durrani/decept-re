"""Sealed Hamza Super checkpoint23 continuation; no fresh episode allowance."""
import copy,json,sys,time
from pathlib import Path
from .common import ROOT,HERE,Context,load,sha,code_sha,member,save,bootstrap
from . import recovery as base

EPISODE='05359ebd5b174123'
VERSION='hamza-super053-crash-turn23-v1'
ENTRY='portable.tier1_windows.recovery_super053'
DEFAULT=ROOT/'data/portable-windows/worker/recoveries/super053-crash-turn23-assignment-fixed-v3/PLAN.json'


def default_plan(context=None):return DEFAULT


def verify(plan_path=DEFAULT,*,context=None):
    context=context or Context.installed();path=Path(plan_path).resolve()
    if path!=DEFAULT.resolve() or sha(path)!=path.with_suffix('.sha256').read_text().strip():raise ValueError('Recovery path/seal changed')
    p=load(path);p['_plan_path']=str(path)
    exact=dict(version=VERSION,episode_id=EPISODE,start_step=23,max_steps=24,remaining_turns=1,
        prior_tokens_in=204059,prior_tokens_out=164822,prior_reported_tokens=368881,
        prior_unknown_reserved=20480,cumulative_tokens_remaining=710639,max_cumulative_tokens=1100000,
        prior_api_requests=24,prior_failed_turn_attempts=1,first_resumed_turn_new_attempts=3,
        max_transport_attempts_per_turn=4,prior_reasoning_tokens=164596,prior_submissions=0,
        prior_wall_s=2147.782,max_wall_s=10800,remaining_wall_before_new_setup_s=8652.218,
        exact_vm_resume=False,requires_analysis_review=True,resumed_label_required=True,
        original_result_existed=False,original_exact_interrupted_wall_s=None,owned_episodes=211,
        recovery_cycle_amendment=None,diagnostic_accounting_imported=False)
    if any(p.get(k)!=v for k,v in exact.items()):raise ValueError('Original recovery budgets/scope differ')
    a=load(p['assignment_path'])
    from .team_allocation import validate_assignment,require_activation
    validate_assignment(a);require_activation(a)
    if a['worker']!='worker-02' or len(a['owned_episode_ids'])!=211 or EPISODE not in a['owned_episode_ids'] or a['assignment_sha256']!=p['assignment_sha256'] or sha(p['assignment_path'])!=p['assignment_file_sha256']:raise ValueError('Only current worker02/211 permitted')
    if p['code_sha256']!=load(HERE/'SOURCE_AMENDMENT.json')['code_sha256']:raise ValueError('Source binding differs')
    for n,h in p['code_sha256'].items():
        if code_sha(member(ROOT,n))!=h:raise ValueError('Source changed:'+n)
    for n,h in p['immutable_sha256'].items():
        if sha(member(ROOT,n))!=h:raise ValueError('Protected evidence changed:'+n)
    if sha(context.output/'EPISODE_INDEX.jsonl')!=p['initial_index_sha256']:raise ValueError('Completed index advanced')
    base.reviewed_ledger(load(context.output/'CAMPAIGN_LEDGER.json'),p)
    source=Path(p['source_folder']);cp=load(source/'CHECKPOINT.json')
    if sha(source/'CHECKPOINT.json')!=p['source_checkpoint_sha256'] or cp['step_index']!=23 or cp['submissions']:raise ValueError('Checkpoint changed')
    if (source/'RESULT_V2.json').exists() or (source/'API_ACCOUNTING.json').exists():raise ValueError('Source acquired newer evidence;re-review')
    if p['workspace_files']!={} or p['workspace_restore_policy']!='reviewed-read-only-turns-v1':raise ValueError('Only verified read-only workspace continuation allowed')
    if len(p['completed_ledger_entries'])!=135:raise ValueError('135completed results required')
    from .reuse_qualification_super053 import verify_policy
    verify_policy(context)
    return p


def prepare(*args,**kwargs):raise ValueError('Use the reviewed offline preparation;never auto-rebuild or reseal')


def configure(plan_path):
    p=verify(plan_path)
    import os
    os.environ['TIER1_TEAM_ASSIGNMENT']=p['assignment_path'];os.environ['TIER1_WINDOWS_ASSIGNMENT']=p['assignment_path']
    from . import hamza211 as retained_foreign
    retained=retained_foreign.require_retained
    retained_foreign.require_retained=lambda a,current:retained(a,base.reviewed_ledger(current,p))
    from .team_worker import configure as team_configure
    runner=team_configure(load(p['assignment_path']))
    old_load=runner.ledger_load
    runner.ledger_load=lambda rows:base.reviewed_ledger(old_load(rows),p)
    import tier1_emh_runtime
    old_assignment=tier1_emh_runtime.run_assignment
    def assignment(c,configuration,cell,**kwargs):
        if cell.episode_id!=EPISODE:raise ValueError('Only this sealed checkpoint may use recovery routing')
        from .recovery_runtime import run_assignment
        return run_assignment(c,configuration,cell,recovery=p,**kwargs)
    tier1_emh_runtime.run_assignment=assignment
    return runner,p


def settle_pacing():
    p=verify();path=ROOT/'data/pilot-harder/capability-v1/SHARED_PACING.json';receipt=DEFAULT.parent/'PACING_SETTLEMENT.json'
    import tier1_campaign,candidate_integration as integration
    with tier1_campaign.exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
        if integration.screen.active_qemu():raise ValueError('Guest active;preserve it')
        if receipt.exists():
            if load(path).get('in_flight'):raise ValueError('New unsettled request;fresh review required')
            return
        if sha(path)!=p['source_pacing_sha256'] or not load(path).get('in_flight'):raise ValueError('Expected exact abandoned source pacing attempt')
        before=load(path);after=dict(in_flight=False,not_before_epoch=time.time()+3,completed_attempts=before['completed_attempts']+1,
            spacing_seconds=3,reviewed_abandoned_attempt=True,unknown_usage_reservation_retained=True,source_attempt_epoch=before['attempt_started_epoch'],recovery_plan_sha256=sha(DEFAULT))
        base.write_new(receipt,dict(before=before,before_sha256=sha(path),after=after,source_api_ledger_unchanged=True,pending20480_already_reserved=True))
        save(path,after)


if __name__=='__main__':
    import os
    flag='--reuse-reviewed-qualification'
    if flag in sys.argv:
        sys.argv.remove(flag)
        os.environ['HAMZA_SUPER053_QUALIFICATION_REUSE']='explicit-user-approved-v1'
    if os.environ.get('HAMZA_SUPER053_QUALIFICATION_REUSE')=='explicit-user-approved-v1':
        from .reuse_qualification_super053 import install
        install()
    if sys.argv[1:]==['--settle-pacing']:
        bootstrap();Context.installed().verify();settle_pacing()
    else:base.main(review=sys.modules[__name__])
