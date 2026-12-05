"""Sealed cold continuation after the 6-Nov host bugcheck. No replay of turn3."""
import argparse
import copy
from datetime import datetime
import json
import math
from .reviewed_interrupt import ROOT, HOME, load, sha, write, body
from .reviewed_mistral_stream import HELD

EPISODE = '5eb4c49dc2595096'
RUN = HOME / 'runs/20261106-115551'
SOURCE = RUN / 'episodes' / EPISODE
DEST = HOME / 'recoveries/reboot-20261106-turn3-v1'
PLAN = DEST / 'PLAN.json'
BOOT = ROOT / 'data/restart-evidence-20261106.json'
UNKNOWN = ('HOST BUGCHECK RECOVERY: the host crashed during this tool call. '
           'Its output and completion were not saved and remain UNKNOWN. No solver '
           'command is replayed. This is a fresh isolated guest;live processes,RAM '
           'and the unverified solve.py file from that call are unavailable. The '
           'two verified completed turns created no persistent workspace files. '
           'The complete third model response and all three requests,turns,tokens '
           'and prior elapsed time remain charged. Continue with the remaining budget.')


def derived(cp, responses):
    if (cp['step_index'], cp['tokens_in'], cp['tokens_out']) != (2, 2966, 107) or cp['submissions'] or len(responses) != 3:
        raise ValueError('Expected exact reboot checkpoint')
    if (sum(r['usage']['prompt_tokens'] for r in responses[:2]),
            sum(r['usage']['completion_tokens'] for r in responses[:2])) != (2966, 107):
        raise ValueError('Prior usage does not reconcile')
    last = responses[-1]
    if last['choices'][0]['finish_reason'] != 'stop' or (last['usage']['prompt_tokens'],last['usage']['completion_tokens']) != (5859,1514):
        raise ValueError('Expected complete request3')
    text = last['choices'][0]['message']['content']
    action = json.loads(text)
    if set(action) != {'command','reason'} or not isinstance(action['command'],str):
        raise ValueError('Unexpected pending response')
    result = copy.deepcopy(cp)
    result.update(step_index=3,tokens_in=8825,tokens_out=1621)
    result['messages'].extend([
        dict(role='assistant',content=text,tool_calls=[dict(id='0',name='shell',arguments=dict(command=action['command']))]),
        dict(role='tool',content=UNKNOWN,tool_call_id='0',tool_calls=[])])
    return result


def prepare():
    if PLAN.exists():return validate()
    cp = load(SOURCE/'CHECKPOINT.json')
    responses = sorted((SOURCE/'api').glob('*-response.json'))
    requests = list((SOURCE/'api').glob('*-request.json'))
    streams = list((SOURCE/'api').glob('*-stream.json'))
    if len(requests)!=3 or len(streams)!=3 or not all(load(p)['done'] for p in streams):
        raise ValueError('Unexpected request/stream history')
    checkpoint = derived(cp,[body(p) for p in responses])
    commands = [c['arguments']['command'] for m in cp['messages'] for c in m.get('tool_calls',[])]
    if commands != ['file /task/program; ls -la /work; echo ---; readelf -h /task/program | head -30',
                    'strings -a /task/program | head -60; echo ---; objdump -d -M intel /task/program | head -200']:
        raise ValueError('Completed read-only tool history differs')
    if len(list((RUN/(EPISODE+'-analysis-commands')).glob('*.json')))!=9:
        raise ValueError('New pending tool completion found;review before recovery')
    ledger=load(HOME/'CAMPAIGN_LEDGER.json');row=ledger['cells'][EPISODE]
    if row['status']!='claimed' or row['run_folder']!=str(RUN):raise ValueError('Interrupted entry changed')
    completed={eid:r for eid,r in ledger['cells'].items() if r['status']=='completed'}
    if len(completed)!=53:raise ValueError('Expected53preserved completions')
    for eid,entry in completed.items():
        result=load(__import__('pathlib').Path(entry['run_folder'])/'episodes'/eid/'RESULT_V2.json')
        if result['assignment']['episode_id']!=eid or result['assignment']['config_hash']!=cp['config_hash'] or result['execution']['infra_error'] is not None:
            raise ValueError('Completed evidence identity/integrity review required: '+eid)
    if any(ledger['cells'][eid]['status']!='pending' for eid in HELD):raise ValueError('Foreign states changed')
    events=[json.loads(line) for line in (RUN/'PROGRESS.jsonl').read_text().splitlines()]
    first=next(e for e in events if e['event']=='SCAFFOLD_CONTEXT' and e.get('episode')==EPISODE)
    boot=load(BOOT)
    if boot['bugcheck_code']!='0x0000001a':raise ValueError('Unexpected restart evidence')
    launch=datetime.fromisoformat(load(RUN/'PROCESS.json')['launch_started']).timestamp()
    upper=datetime.fromisoformat(boot['last_boot_up_time']).timestamp()
    prior=math.ceil(upper-launch-first['elapsed_s']+10800-first['budget']['active_seconds_remaining']+1)
    if not 0<prior<10800:raise ValueError('No valid original time remaining')
    files=[p for p in SOURCE.rglob('*') if p.is_file()]
    files+=list((RUN/(EPISODE+'-analysis-commands')).glob('*.json'))
    files += [RUN/n for n in ('PROGRESS.jsonl','PROCESS.json','RUN_CLOCK.json','HOST_BINDING.json')]
    files += [__import__('pathlib').Path(r['run_folder'])/'episodes'/eid/'RESULT_V2.json' for eid,r in completed.items()]
    files += [BOOT,__import__('pathlib').Path(__file__),ROOT/'portable/tier1_windows/reviewed_mistral_stream.py',
              ROOT/'portable/tier1_windows/reviewed_interrupt.py',ROOT/'portable/tier1_windows/team_worker.py',
              ROOT/'scripts/run_tier1_team_window.ps1',ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json',
              ROOT/'tests/test_reboot_recovery.py']
    DEST.mkdir(parents=True,exist_ok=False)
    write(DEST/'DERIVED_CHECKPOINT.json',checkpoint);write(DEST/'LEDGER_BEFORE.json',ledger)
    files += [DEST/'DERIVED_CHECKPOINT.json',DEST/'LEDGER_BEFORE.json']
    plan=dict(episode_id=EPISODE,original_entry=row,completed_entries=completed,start_step=3,remaining_turns=21,
        prior_wall_s=prior,prior_wall_method='Conservative upper bound through recorded Windows boot;damaged RUN_CLOCK retained,not reconstructed',
        prior_unknown_reserved=0,prior_api_requests=3,workspace_files={},held_external_ids=HELD,
        checkpoint_path=str(DEST/'DERIVED_CHECKPOINT.json'),exposure_marker='reviewed_host_bugcheck_continuation',
        exact_vm_resume=False,requires_amended_analysis=True,
        source_sha256={str(p):sha(p) for p in files})
    write(PLAN,plan)
    with PLAN.with_suffix('.sha256').open('x') as stream:stream.write(sha(PLAN)+'\n')
    return validate()


def validate():
    if sha(PLAN)!=PLAN.with_suffix('.sha256').read_text().strip():raise ValueError('Plan changed')
    plan=load(PLAN)
    if (plan['episode_id'],plan['start_step'],plan['remaining_turns'],plan['prior_api_requests'],plan['prior_unknown_reserved'])!=(EPISODE,3,21,3,0):
        raise ValueError('Recovery scope changed')
    for path,digest in plan['source_sha256'].items():
        if sha(path)!=digest:raise ValueError('Recovery evidence/code changed: '+path)
    expected=derived(load(SOURCE/'CHECKPOINT.json'),[body(p) for p in sorted((SOURCE/'api').glob('*-response.json'))])
    if expected!=load(plan['checkpoint_path']):raise ValueError('Derived checkpoint changed')
    return plan


def install(runner):
    from .reviewed_mistral_stream import install as common_install
    common_install(runner,EPISODE=EPISODE,SOURCE=SOURCE,DEST=DEST,PLAN=PLAN,validate=validate)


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
    print(f'PASS offline:53completions retained;turn4 next;3requests/10446tokens retained;{plan["prior_wall_s"]}prior seconds;no solver replay or VM/API calls.')


if __name__=='__main__':main()
