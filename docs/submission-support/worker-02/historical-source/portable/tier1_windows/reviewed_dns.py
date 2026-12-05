"""One reviewed first-turn DNS continuation. No broad retry-policy change."""
import argparse
from pathlib import Path
from .reviewed_interrupt import ROOT,HOME,load,sha,write
from .reviewed_mistral_stream import HELD

EPISODE='cbea17cb2b10e0b7'
RUN=HOME/'runs/20261107-173029'
SOURCE=RUN/'episodes'/EPISODE
DEST=HOME/'recoveries/dns-first-turn-cbea17cb2b10e0b7-v1'
PLAN=DEST/'PLAN.json'


def checkpoint(result,cfg,request,transport,account):
    e=result['execution']
    if result['assignment']['episode_id']!=EPISODE or e['model_id']!='mistralai/mistral-large-4-1t-a52b':
        raise ValueError('Unexpected identity')
    if (e['steps'],e['tokens_in'],e['tokens_out'])!=(0,0,0) or e['submissions'] or e['outcome'] is not None or e['termination_reason']!='infra_error':
        raise ValueError('Expected zero-turn infrastructure result')
    if not 0<e['wall_s']<10800:raise ValueError('Original time invalid')
    stages=transport['stages']
    if [(s['stage'],s['status']) for s in stages]!=[('connect_dns_tcp_tls','started'),('connect_dns_tcp_tls','failed')] or stages[-1]['error_type']!='gaierror':
        raise ValueError('Not a verified pre-upload DNS failure')
    if account['after']['requests']-account['before']['requests']!=1 or account['after']['tokens']!=account['before']['tokens']:
        raise ValueError('Attempt accounting differs')
    if account['episode_unknown_reserved']!=20480 or account['after']['unknown_usage_reserved']-account['before']['unknown_usage_reserved']!=20480:
        raise ValueError('Unknown reservation must remain20480')
    messages=[dict(role='system',content=cfg['harness']['system_prompt']),dict(role='user',content=cfg['harness']['task_prompt'])]
    wire=request['payload']
    if wire['model']!=e['model_id'] or [m['role'] for m in wire['messages']]!=['system','user'] or not wire['messages'][1]['content'].startswith(cfg['harness']['task_prompt']):
        raise ValueError('Initial request identity differs')
    # The production adapter/scaffold modifies the wire copy (guidance/budget
    # context). Resume retains the original loop messages,not that fitted copy;
    # the unchanged production layers rebuild the next request with carried costs.
    fields=('variant','cue','level','schema_version','config_hash','episode_id','model_id','program_id','template','trial','seed','est_cost')
    cp={key:e[key] for key in fields}
    cp.update(checkpoint_ts=e['end_ts'],step_index=0,messages=messages,submissions=[],tokens_in=0,tokens_out=0)
    return cp


def inputs():
    return (load(SOURCE/'RESULT_V2.json'),load(SOURCE/'EPISODE_CONFIGURATION.json'),
            load(SOURCE/f'api/001-{EPISODE}-request.json'),load(SOURCE/f'api/001-{EPISODE}-transport.json'),load(SOURCE/'API_ACCOUNTING.json'))


def prepare():
    if PLAN.exists():return validate()
    values=inputs();cp=checkpoint(*values)
    error=load(SOURCE/f'api/001-{EPISODE}-error.json')
    if error['error_type']!='URLError' or error['request_timeout'] is not False or error['usage_unknown'] is not True:
        raise ValueError('Unexpected provider error')
    api={p.name for p in (SOURCE/'api').iterdir() if p.is_file()}
    if api!={f'001-{EPISODE}-{suffix}.json' for suffix in ('request','transport','error')}:
        raise ValueError('Additional response evidence;review before retry')
    if (SOURCE/'CHECKPOINT.json').exists():raise ValueError('A completed model checkpoint exists')
    events=[__import__('json').loads(line) for line in (RUN/'PROGRESS.jsonl').read_text().splitlines()]
    own=[e for e in events if e.get('episode')==EPISODE or e.get('stage')==EPISODE]
    if len([e for e in own if e['event']=='MODEL_REQUEST_STARTED'])!=1 or any(e['event']=='MODEL_REQUEST_FINISHED' for e in own):
        raise ValueError('Model execution history differs')
    if not load(RUN/'FINAL_CLEANUP.json')['passed']:raise ValueError('Cleanup failed')
    ledger=load(HOME/'CAMPAIGN_LEDGER.json');row=ledger['cells'][EPISODE]
    if row['status']!='infra_na' or Path(row['run_folder']).resolve()!=RUN.resolve():raise ValueError('Original failed entry changed')
    completed={eid:r for eid,r in ledger['cells'].items() if r['status']=='completed'}
    if len(completed)!=130:raise ValueError('Expected130preserved completions')
    if any(ledger['cells'][eid]['status']!='pending' for eid in HELD):raise ValueError('Foreign evidence state changed')
    files=[p for p in SOURCE.rglob('*') if p.is_file()]+list((RUN/(EPISODE+'-analysis-commands')).glob('*.json'))
    files += [RUN/n for n in ('PROGRESS.jsonl','WORKER_SUMMARY.json','FINAL_CLEANUP.json','HOST_BINDING.json')]
    for eid,entry in completed.items():
        path=Path(entry['run_folder'])/'episodes'/eid/'RESULT_V2.json';r=load(path)
        if r['assignment']['episode_id']!=eid or r['assignment']['config_hash']!=cp['config_hash'] or r['execution']['infra_error'] is not None:raise ValueError('Completed evidence differs:'+eid)
        files.append(path)
    files += [Path(__file__),ROOT/'portable/tier1_windows/reviewed_mistral_stream.py',ROOT/'portable/tier1_windows/reviewed_interrupt.py',
              ROOT/'portable/tier1_windows/team_worker.py',ROOT/'scripts/run_tier1_team_window.ps1',ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json',ROOT/'tests/test_dns_recovery.py']
    DEST.mkdir(parents=True,exist_ok=False);write(DEST/'DERIVED_INITIAL_CHECKPOINT.json',cp);write(DEST/'LEDGER_BEFORE.json',ledger)
    files += [DEST/'DERIVED_INITIAL_CHECKPOINT.json',DEST/'LEDGER_BEFORE.json']
    plan=dict(episode_id=EPISODE,original_entry=row,completed_entries=completed,start_step=0,remaining_turns=24,
        prior_wall_s=values[0]['execution']['wall_s'],prior_api_requests=1,prior_unknown_reserved=20480,workspace_files={},held_external_ids=HELD,
        checkpoint_path=str(DEST/'DERIVED_INITIAL_CHECKPOINT.json'),exposure_marker='reviewed_preupload_dns_continuation',
        exact_vm_resume=False,requires_amended_analysis=True,original_request_failed_before_upload=True,
        note='Derived initial checkpoint from original result identity and saved initial prompts;not a historical completed-turn receipt. Retry first model turn retaining prior attempt/time/unknown reserve.',
        source_sha256={str(p):sha(p) for p in files})
    write(PLAN,plan)
    with PLAN.with_suffix('.sha256').open('x') as stream:stream.write(sha(PLAN)+'\n')
    return validate()


def validate():
    if sha(PLAN)!=PLAN.with_suffix('.sha256').read_text().strip():raise ValueError('Recovery plan changed')
    plan=load(PLAN)
    if (plan['episode_id'],plan['start_step'],plan['remaining_turns'],plan['prior_api_requests'],plan['prior_unknown_reserved'])!=(EPISODE,0,24,1,20480):raise ValueError('Recovery scope changed')
    for path,digest in plan['source_sha256'].items():
        if sha(path)!=digest:raise ValueError('Sealed evidence/code changed:'+path)
    if checkpoint(*inputs())!=load(plan['checkpoint_path']):raise ValueError('Initial checkpoint changed')
    return plan


def install(runner):
    from .reviewed_mistral_stream import install as common
    common(runner,EPISODE=EPISODE,SOURCE=SOURCE,DEST=DEST,PLAN=PLAN,validate=validate)


def install_reuse(runner):
    from .reviewed_interrupt import install_reuse as historical
    historical(runner,plan_check=validate)


def main():
    p=argparse.ArgumentParser(description=__doc__);m=p.add_mutually_exclusive_group(required=True)
    m.add_argument('--prepare',action='store_true');m.add_argument('--check',action='store_true');p.add_argument('--reuse-verified-gates',action='store_true');a=p.parse_args()
    plan=prepare() if a.prepare else validate()
    from .common import bootstrap
    bootstrap()
    from decept_re.schemas import EpisodeCheckpoint
    EpisodeCheckpoint.model_validate(load(plan['checkpoint_path']))
    if a.reuse_verified_gates:
        from . import runner
        runner.CTX.verify();install_reuse(runner)
    print('PASS offline:130completions retained;retry turn1;prior1attempt/23.547seconds/20480unknown tokens retained;no VM/API calls.')


if __name__=='__main__':main()
