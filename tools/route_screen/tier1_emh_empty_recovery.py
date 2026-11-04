"""Reviewed Mistral fifteen-turn empty-final continuation with unchanged limits. No automatic launch."""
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

EPISODE='548db7d2d980c528'
SOURCE=CAMPAIGN/'runs/assigned-stream4-v2-20261104-095943/episodes'/EPISODE
DEST=CAMPAIGN/'recoveries/mistral-empty-final-v1'
PLAN=DEST/'PLAN.json'


def workspace(cp):
    if cp!=load(SOURCE/'CHECKPOINT.json') or cp['step_index']!=15:raise ValueError('Reviewed checkpoint changed')
    import re
    files={}
    for m in cp['messages']:
        for call in m.get('tool_calls') or []:
            command=call['arguments']['command']
            for match in re.finditer(r"cat > /work/([a-zA-Z0-9_.]+) <<'PY'\n(.*?)\nPY(?:\n|$)",command,re.S):
                files[match[1]]=(match[2]+'\n').encode()
    if set(files)!={'solve.py','solve2.py','solve3.py','dbg.py','mitm.py','z3test.py','bench.py'}:raise ValueError('Reviewed workspace file set differs')
    # Some scripts intentionally contain syntax errors. Restore bytes;never repair or execute them.
    return files


def prepare():
    if PLAN.exists():return validate()
    verify()
    cp=load(SOURCE/'CHECKPOINT.json');ledger=load(CAMPAIGN/'CAMPAIGN_LEDGER.json')
    original=ledger['cells'][EPISODE]
    if original['status']!='interrupted_unknown' or Path(original['run_folder']).resolve()!=SOURCE.parents[1].resolve():raise ValueError('Interrupted source changed')
    if cp['step_index']!=15 or (cp['tokens_in'],cp['tokens_out'])!=(119009,34859) or cp['submissions']:raise ValueError('Expected saved turn15 accounting')
    responses=[load(p)['body'] for p in sorted((SOURCE/'api').glob('*-response.json'))]
    if len(responses)!=15 or sum(r['usage']['prompt_tokens'] for r in responses)!=cp['tokens_in'] or sum(r['usage']['completion_tokens'] for r in responses)!=cp['tokens_out']:raise ValueError('Response/accounting mismatch')
    final=responses[-1]
    if final['usage']['completion_tokens']!=8192 or final['choices'][0]['finish_reason']!='length' or final['choices'][0]['message'].get('content')!='':raise ValueError('Expected empty length-limited final')
    summary=load(SOURCE.parents[1]/'WORKER_SUMMARY.json')
    if not summary['cleanup_passed'] or summary['completed_total']!=108:raise ValueError('Failed window cleanup differs')
    import json,math
    indices=[json.loads(l) for l in (SOURCE/'STEP_INDEX.jsonl').read_text().splitlines()]
    if indices[-1]['step']!=15 or indices[-1]['unknown_reserved']!=0:raise ValueError('Checkpoint reservation differs')
    events=[json.loads(l) for l in (SOURCE.parents[1]/'PROGRESS.jsonl').read_text().splitlines()]
    first=next(e for e in events if e.get('event')=='SCAFFOLD_CONTEXT' and e.get('episode')==EPISODE)
    # floor(remaining)=10799 bounds episode start;charge rounded-up upper elapsed bound.
    prior_wall=math.ceil(summary['elapsed_s']-first['elapsed_s']+10800-first['budget']['active_seconds_remaining'])
    if prior_wall!=3210:raise ValueError('Prior episode time bound differs')
    content=workspace(cp)
    completed={eid:v for eid,v in ledger['cells'].items() if v['status']=='completed'}
    if len(completed)!=108:raise ValueError('Expected108 preserved completions')
    files=list(SOURCE.rglob('*.json'))+[SOURCE/'STEP_INDEX.jsonl',SOURCE.parents[1]/'PROGRESS.jsonl',SOURCE.parents[1]/'WORKER_SUMMARY.json',SOURCE.parents[1]/'ERROR.log',SOURCE.parents[1]/'FINAL_CLEANUP.json']
    files += [Path(v['run_folder'])/'episodes'/eid/'RESULT_V2.json' for eid,v in completed.items()]
    files += [Path(__file__),Path(__file__).with_name('tier1_emh_empty_runtime.py'),Path(__file__).with_name('resume_empty_with_waiver.py'),Path(__file__).with_name('test_empty_repair.py'),ROOT/'scripts/resume_tier1_empty_window.ps1',ROOT/'portable/tier1_windows/retry_client.py',ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json',ROOT/'portable/tier1_windows/pause_runtime.py',ROOT/'portable/tier1_windows/pause_state.py',Path(__file__).with_name('tier1_emh_handoff_assigned_run.py'),ROOT/'portable/tier1_windows/MILESTONES.json',ROOT/'portable/tier1_windows/milestones.py']
    plan=dict(version='reviewed-mistral-empty-final-v1',episode_id=EPISODE,source_folder=str(SOURCE),config_hash=cp['config_hash'],original_ledger_entry=original,completed_ledger_entries=completed,start_step=15,max_steps=24,remaining_turns=9,prior_wall_s=prior_wall,prior_wall_method='Rounded-up conservative upper bound from first SCAFFOLD_CONTEXT budget and failed-worker elapsed;original PROGRESS/SUMMARY retained',prior_unknown_reserved=0,prior_api_requests=15,exact_vm_resume=False,workspace_restore='Seven exact completed heredocs;no analysis replay;old parked snapshot predates checkpoint;fresh isolated guest continuation',workspace_files={name:hashlib.sha256(blob).hexdigest() for name,blob in content.items()},transport_amendment='Empty text-only assistant before existing repair omitted on wire only;all original messages/usage retained;no reasoning substituted;8192/24/20480 unchanged',requires_amended_analysis=True,source_sha256={str(p):sha(p) for p in files})
    DEST.mkdir(parents=True,exist_ok=False)
    for name,blob in content.items():
        target=DEST/name;target.write_bytes(blob);plan['source_sha256'][str(target)]=sha(target)
    write(DEST/'LEDGER_BEFORE.json',ledger);plan['source_sha256'][str(DEST/'LEDGER_BEFORE.json')]=sha(DEST/'LEDGER_BEFORE.json')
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
    runner.RUN=CAMPAIGN/'runs'/os.environ.get('EMH_RUN_NAME','assigned-empty-repair-'+time.strftime('%Y%m%d-%H%M%S'))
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
        from tier1_emh_empty_runtime import run_assignment
        result=run_assignment(c,configuration,cell,recovery=plan,base_run=previous_assignment,**kw)
        write(DEST/'RESOLUTION.json',dict(episode_id=EPISODE,original_interruption_checkpoint=str(SOURCE/'CHECKPOINT.json'),
            original_checkpoint_sha256=sha(SOURCE/'CHECKPOINT.json'),continued_result=str(c.out/'episodes'/EPISODE/'RESULT_V2.json'),
            continued_result_sha256=sha(c.out/'episodes'/EPISODE/'RESULT_V2.json'),
            resumed_flag_retained=True,requires_amended_analysis=True,source_steps=15,maximum_steps=24))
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
        prepare();print('Prepared only: Mistral15/24 turns retained;9remain; 108 completed results preserved.');return
    plan=validate()
    if a.check:print('PASS: sealed Mistral empty-final continuation; no workload launched.');return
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
