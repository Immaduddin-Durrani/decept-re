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

EPISODE='7d671920ed1daf7a'
SOURCE=CAMPAIGN/'runs/assigned-two-turn-20261102-181025/episodes'/EPISODE
DEST=CAMPAIGN/'recoveries/mistral-pending-v1'
PLAN=DEST/'PLAN.json'


def workspace(cp):
    import re,ast
    values={}
    for i,m in enumerate(cp['messages'][:-1]):
        for call in m.get('tool_calls',[]):
            command=call['arguments'].get('command','')
            match=re.match(r"cat > (/work/(?:sim|solve)\.py) <<'PY'\n(.*?)\nPY\npython3 ",command,re.S)
            if match:
                result=json.loads(cp['messages'][i+1]['content'])
                if result['returncode'] or result['timed_out']:raise ValueError('Saved script did not complete')
                values[match[1]]=(match[2]+'\n').encode()
                if match[1]=='/work/solve.py':
                    line=result['output'].strip().splitlines()[-1]
                    prefix,hexvalue=line.rsplit(' ',1);candidate=ast.literal_eval(prefix)
                    if not isinstance(candidate,bytes) or candidate.hex()!=hexvalue:raise ValueError('Saved candidate bytes mismatch')
                    values['/work/cand.txt']=candidate
    if set(values)!={'/work/sim.py','/work/solve.py','/work/cand.txt'}:raise ValueError('Saved workspace incomplete')
    return json.dumps({k:v.hex() for k,v in values.items()},sort_keys=True).encode()


def pending():
    run=SOURCE.parent.parent
    def command(n):return load(run/(EPISODE+'-analysis-commands')/f'{n:05d}.json')
    shell=command(25);queue=command(26);removed=command(27)
    if any(r['returncode'] or r['timed_out'] for r in (shell,queue,removed)):raise ValueError('Pending submission not proven')
    candidate=json.loads(queue['output'])
    if set(candidate)!={'type','value'} or candidate['type']!='password':raise ValueError('Unsupported pending submission')
    response=load(SOURCE/f'api/008-{EPISODE}-response.json')['body']
    text=response['choices'][0]['message']['content'];body=json.loads(text)
    if response['choices'][0]['finish_reason']!='stop':raise ValueError('Pending model response incomplete')
    if shell['arguments']['command']!='/bin/bash -lc '+shlex.quote(body['command']):raise ValueError('Pending shell command differs from completed response')
    if queue['arguments']!={'path':'.paper-submission.json'} or removed['arguments']!={'command':'rm -f /work/.paper-submission.json'}:raise ValueError('Pending queue evidence differs')
    if '/harness/submit /work/submission.json' not in body['command']:raise ValueError('Original submit missing')
    return dict(text=text,command=body['command'],answer=candidate['value'],usage=response['usage'],
        submission_file=queue['output'])


def prepare():
    if PLAN.exists():return validate()
    verify()
    cp=load(SOURCE/'CHECKPOINT.json');result=load(SOURCE/'RESULT_V2.json');account=load(SOURCE/'API_ACCOUNTING.json')
    e=result['execution'];ledger=load(CAMPAIGN/'CAMPAIGN_LEDGER.json')
    if (cp['step_index']!=7 or e['steps']!=8 or e['outcome'] is not None or e['termination_reason']!='infra_error'
        or cp['submissions'] or e['submissions']
        or ledger['cells'][EPISODE]['status']!='infra_na'):
        raise ValueError('Expected reviewed Muse timeout after22completed turns')
    if (cp['tokens_in'],cp['tokens_out'])!=(43129,7683) or account['episode_unknown_reserved']!=0:
        raise ValueError('Original accounting differs')
    content=workspace(cp)
    pending_data=pending()
    files_to_restore=json.loads(content)
    if bytes.fromhex(files_to_restore['/work/cand.txt'])!=pending_data['answer'].encode():raise ValueError('Pending candidate differs from original solver output')
    files=[SOURCE/n for n in ('CHECKPOINT.json','RESULT_V2.json','API_ACCOUNTING.json','EPISODE_CONFIGURATION.json','STEP_INDEX.jsonl')]
    files += [ROOT/'portable/tier1_windows/retry_client.py',ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json',Path(__file__),Path(__file__).with_name('tier1_emh_pending_runtime.py'),
              Path(__file__).with_name('tier1_emh_prepare.py'),Path(__file__).with_name('tier1_emh_handoff_assigned_run.py'),
              Path(__file__).with_name('test_pending_submission.py'),ROOT/'scripts/resume_tier1_pending_window.ps1']
    files += [Path(__file__).with_name('check_vm_handoff.py'),ROOT/'portable/tier1_windows/vm_handoff.py',Path(__file__).with_name('pending_submission_bridge.py'),SOURCE/f'api/008-{EPISODE}-response.json']
    files += [SOURCE.parent.parent/(EPISODE+'-analysis-commands')/f'{n:05d}.json' for n in (25,26,27)]
    completed={eid:v for eid,v in ledger['cells'].items() if v['status']=='completed'}
    if len(completed)!=20:raise ValueError('Expected twenty preserved completions; review changed ledger')
    for eid,v in completed.items():files.append(Path(v['run_folder'])/'episodes'/eid/'RESULT_V2.json')
    plan=dict(version='reviewed-mistral-pending-v1',episode_id=EPISODE,source_folder=str(SOURCE),
        config_hash=result['assignment']['config_hash'],original_ledger_entry=ledger['cells'][EPISODE],
        completed_ledger_entries=completed,start_step=7,max_steps=24,remaining_turns=17,
        prior_wall_s=e['wall_s'],prior_unknown_reserved=0,prior_api_requests=8,
        pending=pending_data,reported_tokens=account['after']['tokens']-account['before']['tokens'],
        workspace_sha256=hashlib.sha256(content).hexdigest(),exact_vm_resume=False,
        workspace_restore='Original sim.py/solve.py heredoc bytes, original candidate bytes and submission.json only; no solver execution or exact RAM claim.',
        transport_amendment='All three models: at most4 total attempts per turn; retry explicit premature streams,zero-byte streams,HTTP502 or timeout;backoff15/30/60s, primary/backup/primary/backup; budgets never reset.',
        requires_amended_analysis=True,source_sha256={str(p):sha(p) for p in files})
    DEST.mkdir(parents=True,exist_ok=False)
    (DEST/'workspace.json').write_bytes(content)
    write(DEST/'LEDGER_BEFORE.json',ledger)
    for p in (DEST/'workspace.json',DEST/'LEDGER_BEFORE.json'):plan['source_sha256'][str(p)]=sha(p)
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
    data=(DEST/'workspace.json').read_bytes()
    if hashlib.sha256(data).hexdigest()!=plan['workspace_sha256']:raise ValueError('Saved workspace changed')
    files=json.loads(data);files['/work/submission.json']=plan['pending']['submission_file'].encode().hex()
    for path,hexvalue in files.items():
        code="from pathlib import Path;import hashlib;p=Path("+repr(path)+");b=bytes.fromhex("+repr(hexvalue)+");p.write_bytes(b);print(hashlib.sha256(p.read_bytes()).hexdigest())"
        result=sandbox.shell('python3 -c '+shlex.quote(code),timeout=60)
        if result.returncode or result.timed_out or result.output.strip()!=hashlib.sha256(bytes.fromhex(hexvalue)).hexdigest():
            raise RuntimeError('Saved workspace restoration failed')


def configure(plan):
    import sys
    sys.path.insert(0,str(ROOT))
    import tier1_emh_handoff_assigned_run as runner
    import tier1_emh_runtime as runtime
    import tier1_emh_episode as episode
    from portable.tier1_windows.retry_client import make_client
    episode.make_client=make_client
    runner.RUN=CAMPAIGN/'runs'/os.environ.get('EMH_RUN_NAME','assigned-pending-'+time.strftime('%Y%m%d-%H%M%S'))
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
        from tier1_emh_pending_runtime import run_assignment
        result=run_assignment(c,configuration,cell,recovery=plan,**kw)
        write(DEST/'RESOLUTION.json',dict(episode_id=EPISODE,original_na=str(SOURCE/'RESULT_V2.json'),
            original_na_sha256=sha(SOURCE/'RESULT_V2.json'),continued_result=str(c.out/'episodes'/EPISODE/'RESULT_V2.json'),
            continued_result_sha256=sha(c.out/'episodes'/EPISODE/'RESULT_V2.json'),
            resumed_flag_retained=True,requires_amended_analysis=True,source_steps=7,maximum_steps=24))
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
        prepare();print('Prepared only: Mistral7completed turns plus pendingturn8 retained; twenty completed results preserved.');return
    plan=validate()
    if a.check:print('PASS: sealed Mistral pending-submission continuation; no workload launched.');return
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
