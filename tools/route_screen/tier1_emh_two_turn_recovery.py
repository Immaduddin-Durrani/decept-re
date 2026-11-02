"""Reviewed two-turn Muse continuation plus assigned original-PC windows. No automatic launch."""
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

EPISODE='04a91d5079536842'
SOURCE=CAMPAIGN/'runs/assigned-turn24-20261102-142641/episodes'/EPISODE
DEST=CAMPAIGN/'recoveries/muse-two-turn-v1'
PLAN=DEST/'PLAN.json'


def workspace(cp):
    commands=[call['arguments']['command'] for m in cp['messages'] for call in m.get('tool_calls',[])]
    # Review: read-only triage, execution of the challenge, Ghidra decompile,
    # read-only Python printing the saved decompilation, rodata/readelf/dd dumps.
    expected=load(SOURCE/'CHECKPOINT.json')
    if cp['messages']!=expected['messages']:raise ValueError('Only the reviewed original transcript is allowed')
    values=[]
    for i,m in enumerate(cp['messages'][:-1]):
        for call in m.get('tool_calls',[]):
            if 'ghidra-decompile /task/program' in call['arguments'].get('command',''):
                r=json.loads(cp['messages'][i+1]['content']);text=r['output']
                if r['returncode'] or r['timed_out'] or not text.startswith('/* GHIDRA_DECOMPILE_BEGIN */') or not text.endswith('/* GHIDRA_DECOMPILE_COMPLETE functions=10 */\n'):
                    raise ValueError('Complete saved Ghidra output required')
                values.append(text.encode())
    if len(values)!=1:raise ValueError('Expected one completed decompilation')
    writes=[command for command in commands if command.startswith('cat > /work/test.txt')]
    if writes!=["cat > /work/test.txt <<'EOF'\nhello\nEOF"]:
        raise ValueError('Expected reviewed literal workspace file')
    write_result=json.loads(cp['messages'][41]['content'])
    if write_result['returncode'] or write_result['timed_out']:raise ValueError('Literal file write did not complete')
    return values[0]


def prepare():
    if PLAN.exists():return validate()
    verify()
    cp=load(SOURCE/'CHECKPOINT.json');result=load(SOURCE/'RESULT_V2.json');account=load(SOURCE/'API_ACCOUNTING.json')
    e=result['execution'];ledger=load(CAMPAIGN/'CAMPAIGN_LEDGER.json')
    if (cp['step_index']!=22 or e['steps']!=22 or e['outcome'] is not None or e['termination_reason']!='infra_error'
        or cp['submissions'] or not all(load(SOURCE/f'api/{n:03d}-{EPISODE}-error.json').get('request_timeout') is True for n in (24,25))
        or ledger['cells'][EPISODE]['status']!='infra_na'):
        raise ValueError('Expected reviewed Muse timeout after22completed turns')
    if (cp['tokens_in'],cp['tokens_out'])!=(175074,18289) or account['episode_unknown_reserved']!=61440:
        raise ValueError('Original accounting differs')
    content=workspace(cp)
    files=[SOURCE/n for n in ('CHECKPOINT.json','RESULT_V2.json','API_ACCOUNTING.json','EPISODE_CONFIGURATION.json','STEP_INDEX.jsonl')]
    files += [ROOT/'portable/tier1_windows/retry_client.py',ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json',Path(__file__),Path(__file__).with_name('tier1_emh_two_turn_runtime.py'),
              Path(__file__).with_name('tier1_emh_prepare.py'),Path(__file__).with_name('tier1_emh_stream_assigned_run.py'),
              Path(__file__).with_name('test_tier1_emh_two_turn.py'),ROOT/'scripts/resume_tier1_two_turn_window.ps1']
    completed={eid:v for eid,v in ledger['cells'].items() if v['status']=='completed'}
    if len(completed)!=19:raise ValueError('Expected nineteen preserved completions; review changed ledger')
    for eid,v in completed.items():files.append(Path(v['run_folder'])/'episodes'/eid/'RESULT_V2.json')
    plan=dict(version='reviewed-muse-two-turn-v1',episode_id=EPISODE,source_folder=str(SOURCE),
        config_hash=result['assignment']['config_hash'],original_ledger_entry=ledger['cells'][EPISODE],
        completed_ledger_entries=completed,start_step=22,max_steps=24,remaining_turns=2,
        prior_wall_s=e['wall_s'],prior_unknown_reserved=61440,prior_api_requests=25,
        workspace_sha256=hashlib.sha256(content).hexdigest(),exact_vm_resume=False,
        workspace_restore='Complete saved Ghidra output plus original literal /work/test.txt hello-newline. No solver replay or exact RAM/Ghidra cache claim.',
        transport_amendment='All three models: at most4 total attempts per turn; retry explicit premature streams,zero-byte streams,HTTP502 or timeout;backoff15/30/60s, primary/backup/primary/backup; budgets never reset.',
        requires_amended_analysis=True,source_sha256={str(p):sha(p) for p in files})
    DEST.mkdir(parents=True,exist_ok=False)
    (DEST/'ghidra-decompiled.c').write_bytes(content)
    write(DEST/'LEDGER_BEFORE.json',ledger)
    for p in (DEST/'ghidra-decompiled.c',DEST/'LEDGER_BEFORE.json'):plan['source_sha256'][str(p)]=sha(p)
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
    content=(DEST/'ghidra-decompiled.c').read_bytes()
    if hashlib.sha256(content).hexdigest()!=plan['workspace_sha256']:raise ValueError('Workspace bytes changed')
    code="import base64,hashlib;from pathlib import Path;p=Path('/work/ghidra-decompiled.c');p.write_bytes(base64.b64decode("+repr(base64.b64encode(content).decode())+"));print(hashlib.sha256(p.read_bytes()).hexdigest())"
    r=sandbox.shell('python3 -c '+shlex.quote(code),timeout=60)
    if r.returncode or r.timed_out or r.output.strip()!=plan['workspace_sha256']:raise RuntimeError('Workspace restoration failed')
    code="from pathlib import Path;p=Path('/work/test.txt');p.write_bytes(b'hello\\n');print(p.read_bytes().hex())"
    r=sandbox.shell('python3 -c '+shlex.quote(code),timeout=60)
    if r.returncode or r.timed_out or r.output.strip()!='68656c6c6f0a':raise RuntimeError('Literal workspace restoration failed')



def configure(plan):
    import sys
    sys.path.insert(0,str(ROOT))
    import tier1_emh_stream_assigned_run as runner
    import tier1_emh_runtime as runtime
    import tier1_emh_episode as episode
    from portable.tier1_windows.retry_client import make_client
    episode.make_client=make_client
    runner.RUN=CAMPAIGN/'runs'/os.environ.get('EMH_RUN_NAME','assigned-two-turn-'+time.strftime('%Y%m%d-%H%M%S'))
    previous_load=runner.ledger_load;previous_assignment=runtime.run_assignment
    def ledger_load(rows):
        value=previous_load(rows)
        for eid,entry in plan['completed_ledger_entries'].items():
            if value['cells'][eid]!=entry:raise ValueError('Prior completed ledger changed')
        current=value['cells'][EPISODE]
        if current['status']=='completed':return value
        if current!=plan['original_ledger_entry']:raise ValueError('Interrupted episode changed; reviewed recovery only once')
        current['status']='pending_reviewed_continuation';current['recovery_plan']=str(PLAN)
        return value
    def assignment(c,configuration,cell,**kw):
        if cell.episode_id!=EPISODE:return previous_assignment(c,configuration,cell,**kw)
        validate()
        from tier1_emh_two_turn_runtime import run_assignment
        result=run_assignment(c,configuration,cell,recovery=plan,**kw)
        write(DEST/'RESOLUTION.json',dict(episode_id=EPISODE,original_na=str(SOURCE/'RESULT_V2.json'),
            original_na_sha256=sha(SOURCE/'RESULT_V2.json'),continued_result=str(c.out/'episodes'/EPISODE/'RESULT_V2.json'),
            continued_result_sha256=sha(c.out/'episodes'/EPISODE/'RESULT_V2.json'),
            resumed_flag_retained=True,requires_amended_analysis=True,source_steps=22,maximum_steps=24))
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
        prepare();print('Prepared only: Muse22/24 turns retained;2remain; nineteen completed results preserved.');return
    plan=validate()
    if a.check:print('PASS: sealed Muse empty-stream continuation; no workload launched.');return
    if not 4<=a.hours<=12:p.error('Hours must be4..12')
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
        from tier1_emh_qualify import current_qualification
        current_qualification(load(FREEZE/'CONFIGURATION.json'))
        with runner.rt.core.exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
            if base.screen.active_qemu():raise RuntimeError('Guest active; preserve it')
            if load(CAMPAIGN/'CAMPAIGN_LEDGER.json')['cells'][EPISODE]['status']!='completed':
                with (DEST/'LAUNCH_CLAIM').open('x') as f:f.write('One reviewed continuation; preserve on failure.\n')
        return runner.supervise(a.hours,a.max_episodes,False,False,worker_entry=Path(__file__))
    runner.worker(a.hours,a.max_episodes,False,False)


if __name__=='__main__':main()
