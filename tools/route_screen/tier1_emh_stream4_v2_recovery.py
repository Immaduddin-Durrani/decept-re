"""Reviewed Super six-turn continuation with shared4MiB streaming. No automatic launch."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import shlex
import time
import candidate_integration as base
from tier1_freeze import ROOT,CODE_ROOT
base.dependencies(CODE_ROOT)
from tier1_emh_release import HOME as FREEZE,CAMPAIGN,load,sha,write,verify

EPISODE='cb2ee531050ff610'
SOURCE=CAMPAIGN/'runs/assigned-defer240-20261104-033835/episodes'/EPISODE
DEST=CAMPAIGN/'recoveries/super-stream4-v2'
PLAN=DEST/'PLAN.json'


def workspace(cp):
    expected=load(SOURCE/'CHECKPOINT.json')
    if cp!=expected or cp['step_index']!=6:raise ValueError('Reviewed checkpoint changed')
    commands=[m['tool_calls'][0]['arguments']['command'] for m in cp['messages'] if m.get('tool_calls')]
    command=commands[3]
    prefix="cat > /work/solve.py <<'PY'\n"
    suffix="\nPY\npython3 /work/solve.py"
    if len(commands)!=6 or not command.startswith(prefix) or not command.endswith(suffix):raise ValueError('Unexpected saved script command')
    # Exact bytes deterministically written by completed turn4;solver timed out before candidate output.
    return (command[len(prefix):-len(suffix)]+'\n').encode()


def prepare():
    if PLAN.exists():return validate()
    verify()
    cp=load(SOURCE/'CHECKPOINT.json');result=load(SOURCE/'RESULT_V2.json');account=load(SOURCE/'API_ACCOUNTING.json')
    e=result['execution'];ledger=load(CAMPAIGN/'CAMPAIGN_LEDGER.json')
    if (cp['step_index']!=6 or e['steps']!=6 or e['outcome'] is not None or e['termination_reason']!='infra_error'
        or cp['submissions'] or load(SOURCE/f'api/007-{EPISODE}-stream.json')['bytes']<=1048576
        or ledger['cells'][EPISODE]['status']!='interrupted_unknown'):
        raise ValueError('Expected reviewed Super stream overflow after6completed turns')
    if (cp['tokens_in'],cp['tokens_out'])!=(29111,13251) or account['episode_unknown_reserved']!=20480:
        raise ValueError('Original accounting differs')
    failed=CAMPAIGN/'runs/assigned-stream4-20261104-095251'
    summary=load(failed/'WORKER_SUMMARY.json')
    if not summary.get('cleanup_passed') or summary.get('completed_total')!=103:raise ValueError('Failed startup cleanup differs')
    folder=failed/'episodes'/EPISODE
    if {p.name for p in folder.iterdir()}!={'EPISODE_CONFIGURATION.json'}:raise ValueError('Unexpected work in failed startup;review required')
    if ledger['cells'][EPISODE].get('run_folder')!=str(failed):raise ValueError('Unexpected interrupted run')
    content=workspace(cp)
    files=[SOURCE/n for n in ('CHECKPOINT.json','RESULT_V2.json','API_ACCOUNTING.json','EPISODE_CONFIGURATION.json','STEP_INDEX.jsonl')]
    files += [ROOT/'portable/tier1_windows/retry_client.py',ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json',Path(__file__),Path(__file__).with_name('tier1_emh_stream4_v2_runtime.py'),
              Path(__file__).with_name('tier1_emh_prepare.py'),Path(__file__).with_name('tier1_emh_handoff_assigned_run.py'),
              Path(__file__).with_name('test_tier1_milestones.py'),ROOT/'scripts/resume_tier1_stream4_v2_window.ps1']
    files += [ROOT/'tools/route_screen/resume_stream4_v2_with_waiver.py',ROOT/'tools/route_screen/test_stream4.py',SOURCE/f'api/007-{EPISODE}-error.json']
    files += [ROOT/'portable/tier1_windows/pause_runtime.py',ROOT/'portable/tier1_windows/pause_state.py',ROOT/'tools/route_screen/qualify_tier1_defer.py',ROOT/'scripts/qualify_tier1_defer.ps1']
    files += [ROOT/'portable/tier1_windows/MILESTONES.json',ROOT/'portable/tier1_windows/milestones.py',ROOT/'portable/tier1_windows/vm_handoff.py',ROOT/'portable/tier1_windows/transport_trace.py']
    files += list((SOURCE/'api').glob('*.json'))
    files += [failed/'WORKER_SUMMARY.json',failed/'WORKER_ERROR.log',folder/'EPISODE_CONFIGURATION.json',ROOT/'tools/route_screen/tier1_emh_stream4_recovery.py',ROOT/'tools/route_screen/tier1_emh_stream4_runtime.py']
    completed={eid:v for eid,v in ledger['cells'].items() if v['status']=='completed'}
    if len(completed)!=103:raise ValueError('Expected 103 preserved completions; review changed ledger')
    for eid,v in completed.items():files.append(Path(v['run_folder'])/'episodes'/eid/'RESULT_V2.json')
    plan=dict(version='reviewed-super-stream4-v2',episode_id=EPISODE,source_folder=str(SOURCE),
        config_hash=result['assignment']['config_hash'],original_ledger_entry=ledger['cells'][EPISODE],
        completed_ledger_entries=completed,start_step=6,max_steps=24,remaining_turns=18,
        prior_wall_s=e['wall_s'],prior_unknown_reserved=20480,prior_api_requests=7,
        workspace_sha256=hashlib.sha256(content).hexdigest(),exact_vm_resume=False,
        workspace_restore='Restore exact solve.py bytes from completed turn4 heredoc;solver timed out before candidate output;other commands read-only. Fresh isolated guest, original transcript, no analysis replay or exact RAM claim.',
        transport_amendment='All three models: at most4 total attempts per turn; retry explicit premature streams,zero-byte streams,HTTP502 or timeout;backoff30/60/120s (one key60/60/120s), primary/backup/primary/backup; budgets never reset.',
        recovery_retry_cycle='New window under amended4MiB stream guard;old7requests and20480unknown reservation retained;8192generation tokens unchanged.',
        requires_amended_analysis=True,source_sha256={str(p):sha(p) for p in files})
    DEST.mkdir(parents=True,exist_ok=False)
    (DEST/'solve.py').write_bytes(content)
    write(DEST/'LEDGER_BEFORE.json',ledger)
    for p in (DEST/'solve.py',DEST/'LEDGER_BEFORE.json'):plan['source_sha256'][str(p)]=sha(p)
    write(PLAN,plan);PLAN.with_suffix('.sha256').write_text(sha(PLAN)+'\n')
    return validate()


def validate():
    if sha(PLAN)!=PLAN.with_suffix('.sha256').read_text().strip():raise ValueError('Recovery plan changed')
    p=load(PLAN)
    for file,digest in p['source_sha256'].items():
        if sha(file)!=digest:raise ValueError('Recovery evidence/code changed: '+file)
    return p


def checkpoint_for(cell,plan):
    from tier1_emh_resume import checkpoint_for as original
    return original(cell,plan)


def restore_workspace(sandbox,plan):
    workspace(load(SOURCE/'CHECKPOINT.json'))



def configure(plan):
    import sys
    sys.path.insert(0,str(ROOT))
    import tier1_emh_handoff_assigned_run as runner
    import portable.tier1_windows.pause_runtime as runtime
    import tier1_emh_episode as episode
    from portable.tier1_windows.retry_client import make_client
    episode.make_client=make_client
    import portable.tier1_windows.milestones as scheduling
    ordinary_order=scheduling.ordered
    def recovery_first(cells):
        return sorted(ordinary_order(cells),key=lambda cell:cell.episode_id!=EPISODE)
    scheduling.ordered=recovery_first
    runner.RUN=CAMPAIGN/'runs'/os.environ.get('EMH_RUN_NAME','assigned-stream4-v2-'+time.strftime('%Y%m%d-%H%M%S'))
    previous_load=runner.ledger_load;previous_assignment=runtime.run_assignment
    def ledger_load(rows):
        value=previous_load(rows)
        for eid,entry in plan['completed_ledger_entries'].items():
            if value['cells'][eid]!=entry:raise ValueError('Prior completed ledger changed')
        current=value['cells'][EPISODE]
        if current['status'] in ('completed','paused','deferred_infrastructure'):return value
        if current!=plan['original_ledger_entry']:raise ValueError('Interrupted episode changed; reviewed recovery only once')
        current['status']='pending_reviewed_continuation';current['recovery_plan']=str(PLAN)
        return value
    def assignment(c,configuration,cell,**kw):
        if cell.episode_id!=EPISODE:return previous_assignment(c,configuration,cell,**kw)
        validate()
        if cell.episode_id in getattr(c,'pause_receipts',{}):return previous_assignment(c,configuration,cell,**kw)
        from tier1_emh_stream4_v2_runtime import run_assignment
        result=run_assignment(c,configuration,cell,recovery=plan,base_run=previous_assignment,**kw)
        write(DEST/'RESOLUTION.json',dict(episode_id=EPISODE,original_na=str(SOURCE/'RESULT_V2.json'),
            original_na_sha256=sha(SOURCE/'RESULT_V2.json'),continued_result=str(c.out/'episodes'/EPISODE/'RESULT_V2.json'),
            continued_result_sha256=sha(c.out/'episodes'/EPISODE/'RESULT_V2.json'),
            resumed_flag_retained=True,requires_amended_analysis=True,source_steps=6,maximum_steps=24))
        return result
    runner.ledger_load=ledger_load;runtime.run_assignment=assignment
    return runner


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    for name in ('prepare','check','run','worker'):mode.add_argument('--'+name,action='store_true')
    p.add_argument('--assignment',type=Path);p.add_argument('--hours',type=float,default=12)
    p.add_argument('--confirm');p.add_argument('--max-episodes',type=int)
    a=p.parse_args()
    if a.prepare:
        prepare();print('Prepared only: Super6/24 turns retained;18remain; 103 completed results preserved.');return
    plan=validate()
    if a.check:print('PASS: sealed Super stream-cap continuation; no workload launched.');return
    if not 4<=a.hours<=18:p.error('Hours must be4..18')
    if a.assignment:os.environ['TIER1_ORIGINAL_ASSIGNMENT']=str(a.assignment.resolve())
    if 'TIER1_ORIGINAL_ASSIGNMENT' not in os.environ:p.error('Provide --assignment worker-01.json')
    runner=configure(plan)
    if a.run:
        import sys
        sys.path.insert(0,str(ROOT))
        from portable.tier1_windows.assignments import validate as validate_assignment
        owner=load(Path(os.environ['TIER1_ORIGINAL_ASSIGNMENT']))
        validate_assignment(owner,load(FREEZE/'MANIFEST_V2.json'))
        if owner.get('owner')!='Immad' or EPISODE not in owner.get('owned_episode_ids',[]):
            raise ValueError('Only original-PC assignment containing the reviewed episode is allowed')
        if a.confirm!=f'RESUME ASSIGNED WINDOW {a.hours:.2f}H':p.error('Exact authorization required')
        verify()
        from portable.tier1_windows.pause_state import require_gate as require_pause_gate
        require_pause_gate()
        from check_vm_handoff import require_gate
        require_gate()
        from tier1_emh_qualify import current_qualification
        current_qualification(load(FREEZE/'CONFIGURATION.json'))
        with runner.rt.core.exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
            if base.screen.active_qemu():raise RuntimeError('Guest active; preserve it')
            if load(CAMPAIGN/'CAMPAIGN_LEDGER.json')['cells'][EPISODE]['status']!='completed':
                with (DEST/'LAUNCH_CLAIM').open('x') as f:f.write('One reviewed continuation; preserve on failure.\n')
        return runner.supervise(a.hours,a.max_episodes,False,False,worker_entry=Path(__file__))
    runner.worker(a.hours,a.max_episodes,False,False)


if __name__=='__main__':main()
