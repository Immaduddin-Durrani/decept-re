"""One explicitly authorized fresh attempt; never masquerades as checkpoint resume.

The interrupted attempt remains immutable and separately accounted. This entry
only dispatches the registered135 IDs; it cannot activate the pending211 split.
"""
import argparse
import copy
import json
import os
from pathlib import Path
import sys

from .common import ROOT,HERE,Context,load,sha,code_sha,member,save,bootstrap

EPISODE='e169c7702aafa9c2'
VERSION='hamza-e169-explicit-restart-v1'
ENTRY='portable.tier1_windows.restart_reviewed'
DEFAULT=ROOT/'data/portable-windows/worker/recoveries/restart-e169-v1/PLAN.json'
COUNTERS=('requests','tokens','reasoning','unknown_usage_reserved')


def write_new(path,value):
    path=Path(path)
    with path.open('x',encoding='utf-8') as f:
        json.dump(value,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())


def project(current,plan):
    """Permit only the sealed stale claim; all original entries stay immutable."""
    expected=load(Path(plan['_plan_path']).parent/'LEDGER_BEFORE.json')
    if current!=expected or current['cells'][EPISODE]!=plan['original_ledger_entry']:
        raise ValueError('Ledger advanced since restart review; no reset/replay')
    result=copy.deepcopy(current)
    result['cells'][EPISODE].update(status='pending_reviewed_continuation',
        recovery_plan=plan['_plan_path'],restart_plan=plan['_plan_path'],
        original_interruption_preserved=True,requires_analysis_review=True)
    return result


def verify(path=DEFAULT):
    path=Path(path).resolve();context=Context.installed()
    if path!=DEFAULT.resolve() or sha(path)!=path.with_suffix('.sha256').read_text().strip():
        raise ValueError('Restart plan path/seal differs')
    p=load(path);p['_plan_path']=str(path)
    expected=dict(version=VERSION,episode_id=EPISODE,owned_episodes=135,
        mode='fresh_separate_attempt',fresh_turn_cap=24,fresh_token_cap=1100000,
        fresh_wall_cap_s=10800,original_saved_turns=2,original_reported_tokens=3072,
        original_pending_unknown_reserved=20480,original_attempt_preserved=True,
        requires_analysis_review=True,primary_analysis_eligibility='not_adjudicated',
        original_unknown_elapsed_preserved=True,count_as_one_assignment=True)
    if any(p.get(k)!=v for k,v in expected.items()):raise ValueError('Restart scope or budgets changed')
    a=load(p['assignment_path'])
    from .team_allocation import validate_assignment,require_activation
    validate_assignment(a);require_activation(a)
    if (a['assignment_sha256']!=p['assignment_sha256'] or a['worker']!='worker-02'
        or len(a['owned_episode_ids'])!=135 or EPISODE not in a['owned_episode_ids']
        or sha(p['assignment_path'])!=p['assignment_file_sha256']):raise ValueError('Only current worker02/135 ownership permitted')
    if p['code_sha256']!=load(HERE/'SOURCE_AMENDMENT.json')['code_sha256']:raise ValueError('Source binding changed')
    for n,h in p['code_sha256'].items():
        if code_sha(member(ROOT,n))!=h:raise ValueError('Pinned source changed:'+n)
    for n,h in p['evidence_sha256'].items():
        if sha(member(ROOT,n))!=h:raise ValueError('Original evidence changed:'+n)
    project(load(context.output/'CAMPAIGN_LEDGER.json'),p)
    if sha(context.output/'EPISODE_INDEX.jsonl')!=p['initial_index_sha256']:raise ValueError('Completed index changed')
    for e,entry in p['completed_ledger_entries'].items():
        if load(context.output/'CAMPAIGN_LEDGER.json')['cells'][e]!=entry:raise ValueError('Completed state changed')
    if len(p['completed_ledger_entries'])!=122:raise ValueError('122 original owned completions required')
    return p


def configure(path):
    p=verify(path)
    os.environ['TIER1_WINDOWS_ASSIGNMENT']=p['assignment_path']
    os.environ['TIER1_TEAM_ASSIGNMENT']=p['assignment_path']
    # Reuse exact-four foreign retention; permit only the independently sealed
    # interrupted claim in an in-memory projection. Ordinary launchers stay strict.
    from . import retained_foreign
    retained=retained_foreign.require_retained
    def reviewed_retention(a,current):return retained(a,project(current,p))
    retained_foreign.require_retained=reviewed_retention
    from .team_worker import configure as team_configure
    runner=team_configure(load(p['assignment_path']))
    original_load=runner.ledger_load
    runner.ledger_load=lambda rows:project(original_load(rows),p)
    import tier1_emh_runtime
    original_assignment=tier1_emh_runtime.run_assignment
    def assignment(c,configuration,cell,**kwargs):
        if cell.episode_id!=EPISODE:raise ValueError('Reviewed route is restricted to this one restart')
        from .pause_runtime import run_assignment
        from .pause_state import Paused,Deferred
        folder=c.out/'episodes'/EPISODE
        disclosure=dict(version=VERSION,mode='fresh_separate_attempt',restarted=True,
            resumed=False,original_attempt_preserved=True,original_checkpoint_sha256=p['original_checkpoint_sha256'],
            original_saved_turns=2,original_reported_tokens=3072,original_pending_unknown_reserved=20480,
            original_wall_seconds=None,original_unknown_elapsed_preserved=True,
            fresh_turn_cap=24,fresh_token_cap=1100000,fresh_wall_cap_s=10800,
            requires_analysis_review=True,primary_analysis_eligibility='not_adjudicated',
            count_as_one_assignment=True,plan_sha256=sha(path),source_binding_sha256=sha(HERE/'SOURCE_AMENDMENT.json'))
        save(c.out/(EPISODE+'-RESTART_CONTEXT.json'),disclosure)
        try:
            result=run_assignment(c,configuration,cell,**kwargs)
        except (Paused,Deferred):
            write_new(Path(path).parent/'RESOLUTION.json',dict(**disclosure,
                status='paused_or_deferred',run_folder=str(c.out),source_attempt_replaced=False))
            raise
        except BaseException:
            write_new(Path(path).parent/'RESOLUTION.json',dict(**disclosure,
                status='restart_interrupted_requires_new_review',run_folder=str(c.out),source_attempt_replaced=False))
            raise
        finally:
            if folder.is_dir():save(folder/'RESTART_CONTEXT.json',disclosure)
        result=result.model_copy(update={'exposure':dict(previous_protocol_exposure=result.exposure,
            reviewed_restart=disclosure,requires_analysis_review=True,restarted=True)})
        from candidate_integration import SAVE
        SAVE(folder/'RESULT_V2.json',result.model_dump(mode='json'))
        write_new(Path(path).parent/'RESOLUTION.json',dict(**disclosure,status='result_saved',
            continued_result=str(folder/'RESULT_V2.json'),continued_result_sha256=sha(folder/'RESULT_V2.json'),
            run_folder=str(c.out),source_attempt_replaced=False,recorded_outcome=result.execution.outcome))
        return result
    tier1_emh_runtime.run_assignment=assignment
    return runner,p


def settle_pacing(path=DEFAULT):
    """One reviewed settlement, preserving the reserved usage and source file."""
    p=verify(path);context=Context.installed()
    from .recovery import windows_process_identity
    import tier1_campaign
    pacing=ROOT/'data/pilot-harder/capability-v1/SHARED_PACING.json'
    settlement=Path(path).parent/'PACING_SETTLEMENT.json'
    with tier1_campaign.exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
        import candidate_integration as base
        if base.screen.active_qemu():raise ValueError('Guest active;preserve it')
        if settlement.exists():
            if load(pacing).get('in_flight'):raise ValueError('New unsettled attempt;fresh review required')
            return
        if sha(pacing)!=p['source_pacing_sha256']:raise ValueError('Pacing changed since review')
        before=load(pacing)
        if not before.get('in_flight'):raise ValueError('Expected the one reviewed abandoned stream')
        # Reservation already persisted BEFORE sending: keep40960,do not add or
        # subtract the pending20480. The source API ledger is never modified.
        after=dict(in_flight=False,not_before_epoch=__import__('time').time()+3,
            completed_attempts=before['completed_attempts']+1,spacing_seconds=3,
            reviewed_abandoned_attempt=True,source_attempt_epoch=before['attempt_started_epoch'],
            unknown_usage_reservation_retained=True,restart_plan_sha256=sha(path))
        write_new(settlement,dict(before_sha256=sha(pacing),before=before,after=after,
            source_api_ledger_unchanged=True,pending20480_already_in40960=True,
            reviewer_process=windows_process_identity(os.getpid()),qualification_not_yet_run=True))
        save(pacing,after)


def main():
    a=argparse.ArgumentParser();m=a.add_mutually_exclusive_group(required=True)
    for name in ('check','settle-pacing','run','worker'):m.add_argument('--'+name,action='store_true')
    a.add_argument('--hours',type=float,default=12);a.add_argument('--confirm');args=a.parse_args()
    bootstrap();context=Context.installed();context.verify();p=verify()
    if args.check:
        print('PASS: sealed restart review;122completions preserved;current135 only;no work launched.',flush=True);return
    if args.settle_pacing:settle_pacing();return
    if not 4<=args.hours<=18:raise ValueError('Hours4..18')
    from .qualify import require_gates
    from .pause_state import require_gate
    require_gates(context);require_gate()
    runner,p=configure(DEFAULT)
    claim=DEFAULT.parent/'LAUNCH_CLAIM.json'
    from .recovery import windows_process_identity,authorize_worker,carry_ledger
    if args.run:
        if args.confirm!=f'AUTHORIZE REVIEWED RESTART WINDOW {args.hours:.2f}H':raise ValueError('Exact authorization required')
        with runner.rt.core.exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
            if runner.base.screen.active_qemu():raise ValueError('Guest active')
            if load(runner.PACING).get('in_flight'):raise ValueError('Unsettled pacing;do not replay')
            if (context.output/'STOP_REQUESTED').exists():raise ValueError('Retained stop request must be explicitly archived/removed')
            if __import__('shutil').disk_usage(ROOT).free<runner.MIN_DISK:raise ValueError('Need16GiB free')
            write_new(claim,dict(version=VERSION,plan_sha256=sha(DEFAULT),supervisor_pid=os.getpid(),
                supervisor_process=windows_process_identity(os.getpid()),run_name=runner.RUN.name,
                hours=args.hours,assignment_sha256=p['assignment_sha256']))
        return runner.supervise(args.hours,None,False,False,worker_module=ENTRY)
    c=load(claim)
    if c['run_name']!=runner.RUN.name or c['hours']!=args.hours or c['plan_sha256']!=sha(DEFAULT):raise ValueError('One-shot worker binding differs')
    family=authorize_worker(c)
    write_new(DEFAULT.parent/'WORKER_CLAIM.json',dict(pid=os.getpid(),verified_process_family=family,run_name=runner.RUN.name))
    runner.worker(args.hours,None,False,False,carry_in=carry_ledger(p),reviewed_first=EPISODE)


if __name__=='__main__':main()
