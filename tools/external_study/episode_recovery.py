"""Offline, evidence-bound reviewed continuation; never starts a guest or model."""
import contextlib
import copy
import hashlib
import json
from pathlib import Path
import re

import episode_state as state


def migrate_binding(home,ledger,binding):
    """Allow only the reviewed I/O patch, with identical prepared study cells."""
    policy=state.load(state.ROOT/'configs/external_study/continuation_io_fix.json')
    old=ledger['binding']
    if (old['sources'] not in policy['previous_sources'] or binding['sources']!=policy['new_sources']
        or any(old.get(k)!=binding.get(k) for k in ('worker','assignment_sha256','corpus_sha256','runtime_sources'))):
        raise ValueError('Source change is outside the reviewed I/O continuation patch')
    before=state.load(home/'preparations'/f"{old['protocol_sha256']}.json")
    after=state.load(home/'preparations'/f"{binding['protocol_sha256']}.json")
    if before['cells']!=after['cells']:raise ValueError('Prepared episode configuration changed')
    path=home/'LEDGER.json';digest=state.sha(path)
    archive=home/'recovery-history'/f'{digest}.json';archive.parent.mkdir(parents=True,exist_ok=True)
    if archive.exists():
        if state.sha(archive)!=digest:raise ValueError('Historical ledger changed')
    else:
        with archive.open('xb') as f:f.write(path.read_bytes())
    ledger=copy.deepcopy(ledger)
    ledger['binding']=binding
    ledger.setdefault('source_reviews',[]).append(dict(at=state.now(),original_ledger_sha256=digest,
        previous_protocol_sha256=old['protocol_sha256'],policy_sha256=state.sha(state.ROOT/'configs/external_study/continuation_io_fix.json'),
        reason='Reviewed telemetry/atomic-write and infrastructure-state retention patch; exact prepared cells unchanged'))
    return ledger


def workspace(checkpoint):
    """Extract complete captured bytes, never execute an old model command."""
    messages=checkpoint['messages'];contents={}
    for index,m in enumerate(messages):
        for call in m.get('tool_calls') or []:
            command=call.get('arguments',{}).get('command','')
            if command.startswith("cat > /work/solve.py <<'PY'\n"):
                match=re.fullmatch(r"cat > /work/solve\.py <<'PY'\n(.*?)\nPY\npython3 /work/solve\.py",command,re.S)
                if not match:raise ValueError('Solver heredoc is not completely captured')
                contents['solve.py']=(match[1]+'\n').encode()
            elif command=='wc -l /work/ghidra-decompiled.c && cat /work/ghidra-decompiled.c':
                result=json.loads(messages[index+1]['content']);output=result['output']
                header,text=output.split('\n',1)
                if result['returncode'] or result['timed_out'] or header!='317 /work/ghidra-decompiled.c' or text.count('\n')!=317 or not text.startswith('/* GHIDRA_DECOMPILE_BEGIN */') or not text.rstrip().endswith('/* GHIDRA_DECOMPILE_COMPLETE functions=15 */'):
                    raise ValueError('Decompiler file is not completely captured')
                contents['ghidra-decompiled.c']=text.encode()
    if set(contents)!={'solve.py','ghidra-decompiled.c'}:raise ValueError('Expected captured workspace unavailable')
    return contents


def prepare(home,ledger,eid):
    if eid!='H03-SUP-C06' or ledger['worker']!='immad':raise ValueError('Only the audited local failure is approved')
    entry=ledger['cells'][eid]
    if entry['status']=='recovery_approved':return validate(entry['recovery'])
    if entry['status']!='infrastructure_error' or len(entry['segments'])!=1:raise ValueError('Failure disposition changed')
    folder=Path(entry['segments'][-1]);run=folder.parent.parent
    result=state.load(folder/'RESULT_V2.json');cp=state.load(folder/'CHECKPOINT.json');accounting=state.load(folder/'API_ACCOUNTING.json')
    execution=result['execution'];requests=sorted((folder/'api').glob('*-request.json'));replies=sorted((folder/'api').glob('*-response.json'))
    error=state.load(folder/'api'/f'016-{entry["runtime_id"]}-error.json')
    stream=state.load(folder/'api'/f'016-{entry["runtime_id"]}-stream.json')
    if (execution['infra_error'] is None or execution['outcome'] is not None or execution['steps']!=15
        or cp['step_index']!=15 or len(requests)!=16 or len(replies)!=15 or cp['submissions']
        or error.get('error_type')!='PermissionError' or not error.get('usage_unknown') or stream['done'] or stream['usage'] is not None
        or accounting['episode_unknown_reserved']!=40960 or not state.load(run/'FINAL_CLEANUP.json')['passed']):
        raise ValueError('Audited failure evidence differs')
    bodies=[state.load(p)['body'] for p in replies]
    if (sum(b['usage']['prompt_tokens'] for b in bodies),sum(b['usage']['completion_tokens'] for b in bodies))!=(cp['tokens_in'],cp['tokens_out']):raise ValueError('Checkpoint usage differs from completed responses')
    if any(execution[k]!=cp[k] for k in ('tokens_in','tokens_out')):raise ValueError('Result/checkpoint usage differs')
    contents=workspace(cp);destination=home/'recoveries'/f'{eid}-1'
    if destination.exists():raise ValueError('Recovery destination already exists; review retained plan')
    destination.mkdir(parents=True)
    for name,blob in contents.items():
        with (destination/name).open('xb') as f:f.write(blob)
    history={};reasoning=0
    for body in bodies:
        reasoning+=body['usage'].get('completion_tokens_details',{}).get('reasoning_tokens',0) or 0
        for choice in body['choices']:
            message=choice['message'];text=message.get('content');thought=message.get('reasoning_content') or message.get('reasoning')
            if thought and isinstance(text,str):history.setdefault(text,[]).append(thought)
    paths=[p for p in folder.rglob('*') if p.is_file()]+[run/n for n in ('FINAL_CLEANUP.json','API_LEDGER.json','PROGRESS.jsonl')]
    hashes={str(p.resolve()):state.sha(p) for p in paths}
    plan=dict(episode_id=eid,original_entry=copy.deepcopy(entry),checkpoint=cp,cell=result['assignment'],
        configuration=state.load(folder/'EPISODE_CONFIGURATION.json'),api_requests=16,prior_wall_s=execution['wall_s'],
        client=dict(scope_unknown_reserved=40960,reasoning_history=history,previous_wire=None,previous_tokens=None,
                    reasoning_observed=bool(history),reasoning_tokens=reasoning,total_tokens=cp['tokens_in']+cp['tokens_out'],reviewed_prior_turn_attempts=1),
        exposure=dict(previous=result['exposure'],exact_vm_resume=False,requires_amended_analysis=True),
        workspace_files={n:hashlib.sha256(b).hexdigest() for n,b in contents.items()},source_sha256=hashes,
        exact_vm_resume=False,requires_amended_analysis=True,
        limitation='Original baseline-style reviewed continuation: fresh isolated guests, captured workspace bytes restored; RAM/process state unavailable. Original evidence and unknown request usage retained; partial response never executed.')
    path=destination/'PLAN.json';state.save(path,plan)
    entry.update(status='recovery_approved',recovery=dict(path=str(path),sha256=state.sha(path),exact_vm_resume=False,requires_amended_analysis=True),turns=15,tokens_in=cp['tokens_in'],tokens_out=cp['tokens_out'])
    return validate(entry['recovery'])


def validate(receipt):
    path=Path(receipt['path'])
    if state.sha(path)!=receipt['sha256']:raise ValueError('Recovery plan changed')
    plan=state.load(path)
    for name,digest in plan['source_sha256'].items():
        if state.sha(name)!=digest:raise ValueError('Original recovery evidence changed')
    for name,digest in plan['workspace_files'].items():
        if Path(name).name!=name or state.sha(path.parent/name)!=digest:raise ValueError('Captured workspace changed')
    return plan


@contextlib.contextmanager
def install(campaign,entry,cell):
    if not entry.get('recovery') or cell.episode_id in campaign.pause_receipts:
        yield;return
    plan=validate(entry['recovery'])
    from portable.tier1_windows import pause_state
    original=pause_state.restore_pair
    marker=dict(exact_vm_resume=False,requires_amended_analysis=True,recovery_plan_sha256=entry['recovery']['sha256'])
    campaign.reviewed_recoveries[cell.episode_id]=dict(plan,binding=pause_state.binding(),
        vm_identity={role:dict(settings=campaign.settings(role),qemu_sha256=state.sha(campaign.settings(role)['qemu'])) for role in ('analysis','oracle')})
    @contextlib.contextmanager
    def pair(*args,**kwargs):
        with original(*args,**kwargs) as value:
            from portable.tier1_windows.workspace_transfer import restore_files
            root=Path(entry['recovery']['path']).parent
            restore_files(value[2].activate('analysis'),{n:(root/n).read_bytes() for n in plan['workspace_files']},plan['workspace_files'],value[2].deadline)
            state.save(campaign.out/'REVIEWED_CONTINUATION.json',marker)
            yield value
    pause_state.restore_pair=pair
    try:yield
    finally:
        pause_state.restore_pair=original;campaign.reviewed_recoveries.pop(cell.episode_id,None)
