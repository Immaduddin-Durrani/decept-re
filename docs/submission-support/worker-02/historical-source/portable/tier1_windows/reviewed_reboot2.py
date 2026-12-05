"""Reviewed partial-workspace cold continuation after the 19:10 host bugcheck."""
import argparse
import copy
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
from .reviewed_interrupt import ROOT, HOME, load, sha, write, body
from .reviewed_mistral_stream import HELD

EPISODE='4c870595a406f919'
RUN=HOME/'runs/20261106-180638'
SOURCE=RUN/'episodes'/EPISODE
DEST=HOME/'recoveries/reboot-1910-turn13-v1'
PLAN=DEST/'PLAN.json'
BOOT=ROOT/'data/restart-evidence-20261106-1910.json'
CP_SHA='a57b3aae1248ef7c43ca839dfe54f0388bc5539e5dd76253efb70c99c208bebf'
RESPONSE_SHA='7c5fd201457f968e84bc743c7b70eade67cbf15c60ab60fbaae52eb3b6b6738d'
UNKNOWN=('HOST BUGCHECK RECOVERY: this tool call was interrupted. Completion and '
         'output were not saved and remain UNKNOWN;do not assume candidate.txt was '
         'created. The solver command has NOT been replayed. This is a fresh guest. '
         'Only original solve.c and mtmm.py source bytes are restored. Live processes, '
         'RAM and generated /work/mtmm search-bucket files were lost and are NOT '
         'reconstructed. All13model requests,turns,tokens and prior time remain charged. '
         'Continue within the remaining original allowance;this is not exact VM resume.')


def derived(cp,responses):
    if (cp['step_index'],cp['tokens_in'],cp['tokens_out'])!=(12,81715,36435) or cp['submissions'] or len(responses)!=13:
        raise ValueError('Expected original turn12checkpoint')
    if (sum(r['usage']['prompt_tokens'] for r in responses[:12]),sum(r['usage']['completion_tokens'] for r in responses[:12]))!=(81715,36435):
        raise ValueError('Prior usage does not reconcile')
    last=responses[-1]
    if last['choices'][0]['finish_reason']!='stop' or (last['usage']['prompt_tokens'],last['usage']['completion_tokens'])!=(10406,2691):
        raise ValueError('Expected complete request13')
    text=last['choices'][0]['message']['content'];action=json.loads(text)
    if set(action)!={'command','reason'} or not isinstance(action['command'],str):raise ValueError('Unexpected pending response')
    value=copy.deepcopy(cp);value.update(step_index=13,tokens_in=92121,tokens_out=39126)
    value['messages'].extend([dict(role='assistant',content=text,tool_calls=[dict(id='0',name='shell',arguments=dict(command=action['command']))]),
                              dict(role='tool',content=UNKNOWN,tool_call_id='0',tool_calls=[])])
    return value


def workspace(cp):
    files={}
    for index,message in enumerate(cp['messages']):
        for call in message.get('tool_calls',[]):
            command=call['arguments'].get('command','')
            match=re.match(r"cat > /work/(solve\.c|mtmm\.py) <<'(CE|PY)'\n(.*?)\n\2(?:\n|$)",command,re.S)
            if match:
                if index+1>=len(cp['messages']) or cp['messages'][index+1]['role']!='tool':raise ValueError('Heredoc has no saved tool receipt')
                result=json.loads(cp['messages'][index+1]['content'])
                # Shell reached gcc/solver after writing the heredoc. No compile
                # or solver step is replayed;bucket files have no saved bytes.
                if match[1]=='solve.c' and result['returncode']!=127:raise ValueError('Compiler-failure evidence changed')
                if match[1]=='mtmm.py' and result['timed_out'] is not True:raise ValueError('Bucket-generator timeout evidence changed')
                files[match[1]]=(match[3]+'\n').encode()
    if set(files)!={'solve.c','mtmm.py'}:raise ValueError('Source workspace incomplete')
    return files


def prepare():
    if PLAN.exists():return validate()
    if sha(SOURCE/'CHECKPOINT.json')!=CP_SHA or sha(SOURCE/f'api/013-{EPISODE}-response.json')!=RESPONSE_SHA:
        raise ValueError('Reviewed original evidence changed')
    cp=load(SOURCE/'CHECKPOINT.json');responses=sorted((SOURCE/'api').glob('*-response.json'))
    if len(list((SOURCE/'api').glob('*-request.json')))!=13 or len(list((SOURCE/'api').glob('*-stream.json')))!=13:
        raise ValueError('Request history differs')
    if not all(load(p)['done'] for p in (SOURCE/'api').glob('*-stream.json')):raise ValueError('Incomplete model response found')
    checkpoint=derived(cp,[body(p) for p in responses]);content=workspace(cp)
    if len(list((RUN/(EPISODE+'-analysis-commands')).glob('*.json')))!=37:raise ValueError('Pending command evidence changed')
    ledger=load(HOME/'CAMPAIGN_LEDGER.json');row=ledger['cells'][EPISODE]
    if row['status']!='claimed' or Path(row['run_folder']).resolve()!=RUN.resolve():raise ValueError('Interrupted entry changed')
    completed={eid:r for eid,r in ledger['cells'].items() if r['status']=='completed'}
    if len(completed)!=54:raise ValueError('Expected54completions')
    for eid,entry in completed.items():
        result=load(Path(entry['run_folder'])/'episodes'/eid/'RESULT_V2.json')
        if result['assignment']['episode_id']!=eid or result['assignment']['config_hash']!=cp['config_hash'] or result['execution']['infra_error'] is not None:
            raise ValueError('Completed evidence needs review: '+eid)
    if any(ledger['cells'][eid]['status']!='pending' for eid in HELD):raise ValueError('External reconciliation state changed')
    events=[json.loads(line) for line in (RUN/'PROGRESS.jsonl').read_text().splitlines()]
    first=next(e for e in events if e['event']=='SCAFFOLD_CONTEXT' and e.get('episode')==EPISODE)
    boot=load(BOOT)
    if boot['bugcheck_code']!='0x0000001a':raise ValueError('Unexpected restart evidence')
    launch=datetime.fromisoformat(load(RUN/'PROCESS.json')['launch_started']).timestamp()
    upper=datetime.fromisoformat(boot['last_boot_up_time']).timestamp()
    prior=math.ceil(upper-launch-first['elapsed_s']+10800-first['budget']['active_seconds_remaining']+1)
    if not 0<prior<10800:raise ValueError('No valid original episode time')
    files=[p for p in SOURCE.rglob('*') if p.is_file()]+list((RUN/(EPISODE+'-analysis-commands')).glob('*.json'))
    files += [RUN/n for n in ('PROGRESS.jsonl','PROCESS.json','RUN_CLOCK.json','HOST_BINDING.json')]
    files += [Path(r['run_folder'])/'episodes'/eid/'RESULT_V2.json' for eid,r in completed.items()]
    files += [BOOT,Path(__file__),ROOT/'portable/tier1_windows/reviewed_mistral_stream.py',ROOT/'portable/tier1_windows/reviewed_interrupt.py',
              ROOT/'portable/tier1_windows/team_worker.py',ROOT/'scripts/run_tier1_team_window.ps1',ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json',
              ROOT/'tests/test_reboot2_recovery.py']
    DEST.mkdir(parents=True,exist_ok=False)
    for name,data in content.items():
        with (DEST/name).open('xb') as stream:stream.write(data)
        files.append(DEST/name)
    write(DEST/'DERIVED_CHECKPOINT.json',checkpoint);write(DEST/'LEDGER_BEFORE.json',ledger)
    files += [DEST/'DERIVED_CHECKPOINT.json',DEST/'LEDGER_BEFORE.json']
    plan=dict(episode_id=EPISODE,original_entry=row,completed_entries=completed,start_step=13,remaining_turns=11,
        prior_wall_s=prior,prior_wall_method='Conservative upper bound through recorded Windows boot;original damaged clock retained',
        prior_unknown_reserved=0,prior_api_requests=13,workspace_files={n:hashlib.sha256(b).hexdigest() for n,b in content.items()},
        held_external_ids=HELD,checkpoint_path=str(DEST/'DERIVED_CHECKPOINT.json'),exposure_marker='reviewed_second_bugcheck_partial_workspace',
        exact_vm_resume=False,requires_amended_analysis=True,workspace_incomplete=True,
        lost_workspace=['generated /work/mtmm bucket data','live RAM/process state','unverified request13 candidate.txt'],
        source_sha256={str(p):sha(p) for p in files})
    write(PLAN,plan)
    with PLAN.with_suffix('.sha256').open('x') as stream:stream.write(sha(PLAN)+'\n')
    return validate()


def validate():
    if sha(PLAN)!=PLAN.with_suffix('.sha256').read_text().strip():raise ValueError('Plan changed')
    plan=load(PLAN)
    if (plan['episode_id'],plan['start_step'],plan['remaining_turns'],plan['prior_api_requests'],plan['prior_unknown_reserved'])!=(EPISODE,13,11,13,0):
        raise ValueError('Recovery scope changed')
    for path,digest in plan['source_sha256'].items():
        if sha(path)!=digest:raise ValueError('Recovery evidence/code changed: '+path)
    expected=derived(load(SOURCE/'CHECKPOINT.json'),[body(p) for p in sorted((SOURCE/'api').glob('*-response.json'))])
    if expected!=load(plan['checkpoint_path']):raise ValueError('Derived checkpoint changed')
    if plan['workspace_files']!={n:hashlib.sha256(b).hexdigest() for n,b in workspace(load(SOURCE/'CHECKPOINT.json')).items()}:
        raise ValueError('Restored source bytes differ')
    return plan


def install(runner):
    from .reviewed_mistral_stream import install as common
    common(runner,EPISODE=EPISODE,SOURCE=SOURCE,DEST=DEST,PLAN=PLAN,validate=validate)


def install_reuse(runner):
    from .reviewed_interrupt import install_reuse as historical
    historical(runner,plan_check=validate)


def main():
    p=argparse.ArgumentParser(description=__doc__);m=p.add_mutually_exclusive_group(required=True)
    m.add_argument('--prepare',action='store_true');m.add_argument('--check',action='store_true')
    p.add_argument('--reuse-verified-gates',action='store_true');a=p.parse_args()
    plan=prepare() if a.prepare else validate()
    from .common import bootstrap
    bootstrap()
    from decept_re.schemas import EpisodeCheckpoint
    EpisodeCheckpoint.model_validate(load(plan['checkpoint_path']))
    if a.reuse_verified_gates:
        from . import runner
        runner.CTX.verify();install_reuse(runner)
    print(f'PASS offline:54completions preserved;turn14 next;13requests/131247tokens;{plan["prior_wall_s"]}prior seconds;'
          '2source files only;bucket data lost/disclosed;no solver replay or VM/API calls.')


if __name__=='__main__':main()
