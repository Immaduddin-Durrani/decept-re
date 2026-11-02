"""User-only, one-shot reviewed continuation of Muse after HTTP404; no episode reset."""
import argparse
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import time

import candidate_integration as base
from tier1_freeze import ROOT,CODE_ROOT
base.dependencies(CODE_ROOT)
from tier1_emh_release import HOME as FREEZE,CAMPAIGN,load,sha,write,verify

EPISODE='e2e71c898ddc51c4'
COMPLETED='0ad2436afd4c4a66'
SOURCE=CAMPAIGN/'runs/20261101-221612'
DEST=CAMPAIGN/'recoveries/muse-404-v1'
PLAN=DEST/'PLAN.json'


def extract_workspace(checkpoint):
    messages=checkpoint['messages']
    values=[]
    for i,message in enumerate(messages[:-1]):
        if message['role']!='assistant':continue
        for call in message.get('tool_calls',[]):
            if call.get('arguments',{}).get('command')=='cat /work/ghidra-decompiled.c':
                following=messages[i+1]
                if following['role']!='tool':raise ValueError('Missing original cat result')
                result=json.loads(following['content'])
                text=result['output']
                if result['returncode'] or result['timed_out'] or not text.startswith('/* GHIDRA_DECOMPILE_BEGIN */') or 'GHIDRA_DECOMPILE_COMPLETE' not in text:
                    raise ValueError('Saved decompilation incomplete; never invent missing workspace')
                values.append(text.encode('utf-8'))
    if len(values)!=1:raise ValueError('Exactly one verified original decompilation required')
    return values[0]


def prepare():
    if PLAN.exists():return validate()
    verify()
    folder=SOURCE/'episodes'/EPISODE
    result=load(folder/'RESULT_V2.json');cp=load(folder/'CHECKPOINT.json');account=load(folder/'API_ACCOUNTING.json')
    e=result['execution'];a=result['assignment']
    if (e['outcome'] is not None or e['termination_reason']!='infra_error' or cp['step_index']!=6 or e['steps']!=6
        or a['model_id']!='meta/muse-glimmer-30b' or cp['submissions'] or load(folder/'api/008-e2e71c898ddc51c4-error.json')['http_status']!=404):
        raise ValueError('Expected exact retained Muse404 after six completed turns/no submissions')
    if (cp['tokens_in'],cp['tokens_out'])!=(e['tokens_in'],e['tokens_out']):
        raise ValueError('Completed-turn checkpoint/accounting mismatch')
    workspace=extract_workspace(cp)
    # Only Ghidra generated persistent task material. Remaining Python snippets
    # calculate in memory and print; do not replay them or inject their answers.
    ledger=load(CAMPAIGN/'CAMPAIGN_LEDGER.json')
    if ledger['cells'][EPISODE]['status']!='infra_na' or ledger['cells'][COMPLETED]['status']!='completed':
        raise ValueError('Unexpected campaign disposition')
    paths=[folder/n for n in ('RESULT_V2.json','CHECKPOINT.json','API_ACCOUNTING.json','EPISODE_CONFIGURATION.json','STEP_INDEX.jsonl')]
    paths.extend([SOURCE/'episodes'/COMPLETED/'RESULT_V2.json',FREEZE/'FREEZE.json',
        Path(__file__),Path(__file__).with_name('tier1_emh_resume_runtime.py'),
        Path(__file__).with_name('test_tier1_emh_resume.py'),ROOT/'scripts/resume_tier1_emh_window.ps1'])
    amount=account['episode_unknown_reserved']
    plan=dict(version='emh-muse404-reviewed-recovery-v1',decision='D-200',episode_id=EPISODE,
        config_hash=a['config_hash'],source_folder=str(folder),source_run=str(SOURCE),
        completed_result_preserved=COMPLETED,completed_ledger_entry=ledger['cells'][COMPLETED],
        original_ledger_entry=ledger['cells'][EPISODE],start_step=6,max_steps=24,remaining_turns=18,
        prior_wall_s=e['wall_s'],prior_unknown_reserved=amount,
        prior_api_requests=account['after']['requests']-account['before']['requests'],
        reported_tokens=cp['tokens_in']+cp['tokens_out'],
        cumulative_tokens_remaining=1100000-cp['tokens_in']-cp['tokens_out']-amount,
        exact_vm_resume=False,workspace_restore='Saved cat output only; no analysis/solver command replay',
        workspace_path='/work/ghidra-decompiled.c',workspace_sha256=hashlib.sha256(workspace).hexdigest(),
        source_sha256={str(p):sha(p) for p in paths},stream_timeouts_and_attempt_cap_unchanged=True,
        reviewed_credential_order='Backup first for retained primary-key404; one timeout-only fallback to primary; no automatic HTTP404 retry',
        cause='Provider HTTP404; error body/request-id were not retained. Later catalog GET200 lists Muse for both keys; transient routing is an inference, not proven.',
        analysis='Review required: retain sourceNA, accept only linked cumulative continuation, never count both or silently clear resumed flag')
    DEST.mkdir(parents=True,exist_ok=False)
    (DEST/'ghidra-decompiled.c').write_bytes(workspace)
    write(DEST/'LEDGER_BEFORE.json',ledger)
    plan['source_sha256'][str(DEST/'ghidra-decompiled.c')]=sha(DEST/'ghidra-decompiled.c')
    plan['source_sha256'][str(DEST/'LEDGER_BEFORE.json')]=sha(DEST/'LEDGER_BEFORE.json')
    test=load(DEST.parent/'MUSE_RECOVERY_TESTS.json')
    if not test.get('passed'):raise ValueError('Offline recovery checks required')
    plan['offline_validation']=test
    write(PLAN,plan);PLAN.with_suffix('.sha256').write_text(sha(PLAN)+'\n')
    return validate()


def validate():
    if sha(PLAN)!=PLAN.with_suffix('.sha256').read_text().strip():raise ValueError('Recovery plan changed')
    plan=load(PLAN)
    for path,expected in plan['source_sha256'].items():
        if sha(path)!=expected:raise ValueError('Recovery evidence/code changed: '+path)
    if (plan['start_step'],plan['max_steps'],plan['prior_unknown_reserved'])!=(6,24,40960):
        raise ValueError('Recovery budgets changed')
    return plan


def checkpoint_for(cell,plan):
    from decept_re.schemas import EpisodeCheckpoint
    value=load(Path(plan['source_folder'])/'CHECKPOINT.json')
    if any(value.get(k)!=v for k,v in cell.execution_cell().model_dump(mode='json').items()):
        raise ValueError('Continuation identity differs')
    return EpisodeCheckpoint.model_validate(value)


def restore_workspace(sandbox,plan):
    content=(DEST/'ghidra-decompiled.c').read_bytes()
    if hashlib.sha256(content).hexdigest()!=plan['workspace_sha256']:raise ValueError('Saved workspace changed')
    code="from pathlib import Path;import base64,hashlib;p=Path('/work/ghidra-decompiled.c');b=base64.b64decode("+repr(base64.b64encode(content).decode())+");p.write_bytes(b);print(hashlib.sha256(p.read_bytes()).hexdigest())"
    import shlex
    result=sandbox.shell('python3 -c '+shlex.quote(code),timeout=60)
    if result.returncode or result.timed_out or result.output.strip()!=plan['workspace_sha256']:
        raise RuntimeError('Saved workspace restoration failed')


def capture_http_errors(opener,out,keys):
    """Retain bounded redacted provider404 details; never add an API attempt."""
    def opened(request,**kwargs):
        import urllib.error
        try:return opener(request,**kwargs)
        except urllib.error.HTTPError as error:
            if error.code==404:
                from step5_stream_client import safe_validation_error
                from mistral_stream_probe import redacted
                blob=error.read(8192)
                details=safe_validation_error(blob,keys[0])
                row=redacted(dict(http_status=404,epoch=time.time(),model=json.loads(request.data)['model'],
                    details=details,request_ids={k:v for k,v in error.headers.items() if k.lower() in
                        ('x-request-id','request-id','x-nv-request-id','nvcf-reqid')}),keys)
                out.mkdir(parents=True,exist_ok=True)
                with (out/'HTTP404_DETAILS.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(row)+'\n')
            raise
    return opened


def configure(plan):
    import tier1_emh_run as runner
    import tier1_emh_runtime as runtime
    from pilot_run import save
    runner.RUN=CAMPAIGN/'runs'/os.environ.get('EMH_RUN_NAME','resume-'+time.strftime('%Y%m%d-%H%M%S'))
    import tier1_emh_stream_client as transport
    from mistral_stream_probe import credentials
    transport.open_request=capture_http_errors(transport.open_request,runner.RUN,credentials())
    previous_load=runner.ledger_load;previous_assignment=runtime.run_assignment
    def ledger_load(rows):
        value=previous_load(rows)
        if value['cells'][COMPLETED]!=plan['completed_ledger_entry']:
            raise ValueError('Completed Nemotron ledger changed; no recovery mutation allowed')
        if value['cells'][EPISODE]!=plan['original_ledger_entry']:
            raise ValueError('Muse disposition changed; recovery is one-shot and reviewed')
        # Only this one reviewed record becomes claimable. Original evidence and
        # ledger snapshot remain immutable; no completed row is reopened.
        value['cells'][EPISODE]['status']='pending_reviewed_continuation'
        value['cells'][EPISODE]['recovery_plan']=str(PLAN)
        return value
    def assignment(c,configuration,cell,**kw):
        if cell.episode_id!=EPISODE:return previous_assignment(c,configuration,cell,**kw)
        validate()
        from tier1_emh_resume_runtime import run_assignment
        result=run_assignment(c,configuration,cell,recovery=plan,**kw)
        resolution=dict(version='reviewed-checkpoint-resolution-v1',episode_id=EPISODE,config_hash=cell.config_hash,
            original_na=str(Path(plan['source_folder'])/'RESULT_V2.json'),original_na_sha256=sha(Path(plan['source_folder'])/'RESULT_V2.json'),
            continued_result=str(c.out/'episodes'/EPISODE/'RESULT_V2.json'),
            continued_result_sha256=sha(c.out/'episodes'/EPISODE/'RESULT_V2.json'),
            recovery_plan=str(PLAN),recovery_plan_sha256=sha(PLAN),original_result_replaced=False,
            exact_vm_resume=False,source_steps=6,maximum_steps=24,resumed_flag_retained=True,
            source_unknown_reserved=plan['prior_unknown_reserved'],requires_amended_analysis=True)
        save(DEST/'RESOLUTION.json',resolution)
        return result
    runner.ledger_load=ledger_load;runtime.run_assignment=assignment
    return runner


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    for name in ('prepare','check','run','worker'):mode.add_argument('--'+name,action='store_true')
    p.add_argument('--hours',type=float,default=12);p.add_argument('--confirm')
    p.add_argument('--max-episodes',type=int);p.add_argument('--preflight-only',action='store_true');p.add_argument('--verify',action='store_true')
    a=p.parse_args()
    if a.prepare:
        prepare();print('Prepared Muse turn7 continuation; no VM, inference or Tier1 launch.');return
    plan=validate()
    if a.check:
        print('PASS: Muse6/24 turns retained;18remain; original time/tokens/reservations retained; Nemotron untouched.');return
    if not 4<=a.hours<=12:p.error('Window must be 4..12 hours')
    if a.preflight_only:p.error('Use --check; do not consume the recovery for a preflight-only launch')
    runner=configure(plan)
    if a.run:
        if a.confirm!=f'RESUME MUSE THEN RUN {a.hours:.2f}H':p.error('Exact authorization required')
        verify()
        from tier1_emh_qualify import current_qualification
        current_qualification(load(FREEZE/'CONFIGURATION.json'))
        # A second command while a window is active cannot mutate the ledger.
        with runner.rt.core.exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
            if base.screen.active_qemu():raise RuntimeError('A guest is active')
            with (DEST/'LAUNCH_CLAIM').open('x',encoding='ascii') as f:f.write('One explicitly authorized continuation; preserve on failure.\n')
        return runner.supervise(a.hours,a.max_episodes,False,False,worker_entry=Path(__file__))
    runner.worker(a.hours,a.max_episodes,False,False)


if __name__=='__main__':main()
