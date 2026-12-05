"""One sealed Super turn8 continuation under the Hamza-only feedback-view amendment."""
import hashlib
import json
from pathlib import Path
import sys

from . import recovery as base
from .common import ROOT,HERE,Context,load,sha,code_sha,member

EPISODE='511b80b294596460'
VERSION='hamza-super-feedback-turn8-v1'
ENTRY='portable.tier1_windows.recovery_feedback'
SOURCE_RUN='20261104-065411-resume15'
PLAN_NAME='super-feedback-turn8-511b80b294596460-v1'
CHECKPOINT_SHA='9e00a6c83234f93cd11592c9db72d595d52614a080db430cc9a0e54dbc6ab16e'

CHECKPOINT_CANONICAL_SHA='dd051c228aed2cc74fcb26bc716849fdef233e575e7710abb616360945bc296c'

def default_plan(context=None):return (context or Context.installed()).output/'recoveries'/PLAN_NAME/'PLAN.json'


def workspace(cp):
    # Offline human review:turns1..4 read immutable target;5/6 have no executable
    # calls;7 writes solve.py and fails;8 overwrites it completely and succeeds.
    if hashlib.sha256(json.dumps(cp,sort_keys=True,separators=(',',':')).encode()).hexdigest()!=CHECKPOINT_CANONICAL_SHA:raise ValueError('Reviewed checkpoint content changed')
    if cp['step_index']!=8 or cp['submissions'] or len(cp['messages'])!=18:
        raise ValueError('Exact eight-turn checkpoint required')
    messages=cp['messages']
    for i in (10,12):
        if messages[i]['role']!='assistant' or messages[i]['tool_calls']:
            raise ValueError('Repair text must never be replayed as a command')
    command=json.loads(messages[16]['content'])['command']
    if messages[16]['tool_calls'][0]['arguments']!={'command':command}:
        raise ValueError('Completed command differs from checkpoint call')
    prefix="cat > /work/solve.py <<'PY'\n";suffix="PY\npython3 /work/solve.py"
    if not command.startswith(prefix) or not command.endswith(suffix):raise ValueError('Literal complete saved heredoc required')
    result=json.loads(messages[17]['content'])
    if result['returncode']!=0 or result['timed_out']:raise ValueError('Last completed file write not verified')
    script=command[len(prefix):-len(suffix)].encode()
    if not script.endswith(b'\n'):raise ValueError('Retained literal file bytes incomplete')
    compile(script,'retained-solve.py','exec') # Syntax only;never execute saved analysis.
    return {'solve.py':script}


def evidence(context,assignment):
    from .assignments import validate
    run=context.output/'runs'/SOURCE_RUN;source=run/'episodes'/EPISODE
    cp=load(source/'CHECKPOINT.json');r=load(source/'RESULT_V2.json');a=load(source/'API_ACCOUNTING.json')
    if sha(source/'CHECKPOINT.json')!=CHECKPOINT_SHA:raise ValueError('Reviewed checkpoint changed')
    owner=load(assignment);ledger=load(context.output/'CAMPAIGN_LEDGER.json');manifest=load(context.assets/'MANIFEST_V2.json')
    owned=validate(owner,manifest);cell=next(x for x in manifest if x['episode_id']==EPISODE)
    if len(owned)!=360 or EPISODE not in owned or owner['worker']!='worker-02' or ledger['assignment_sha256']!=owner['assignment_sha256']:
        raise ValueError('Exact worker-02 ownership required')
    if r['assignment']!=cell or cell['model_id']!='nvidia/nemotron-3.5-super-vl-120b-a12b' or cell['program_id']!='eval-emh-05' or cell['variant']!='B-runtime-neutral':
        raise ValueError('Exact Super assignment required')
    entry=ledger['cells'][EPISODE];e=r['execution']
    if entry['status']!='infra_na' or entry['attempts']!=1 or Path(entry['run_folder']).resolve()!=run.resolve():raise ValueError('Only original held episode can be reviewed')
    if (cp['tokens_in'],cp['tokens_out'],e['steps'],e['wall_s'])!=(58645,36535,8,318.42199999999866) or e['outcome'] is not None or e['resumed'] or e['submissions']:
        raise ValueError('Original result/accounting changed')
    if a['episode_unknown_reserved']!=0 or a['after']['requests']-a['before']['requests']!=8 or a['after']['tokens']-a['before']['tokens']!=95180:
        raise ValueError('Exactly eight completed API requests and no episode unknown usage required')
    if len(list((source/'api').glob('*-request.json')))!=8 or list((source/'api').glob('*-error.json')):raise ValueError('Unexpected failed or additional API request')
    history={}
    for i in range(1,9):
        stem=source/f'api/{i:03d}-{EPISODE}'
        if load(str(stem)+'-http.json')['status']!=200 or not load(str(stem)+'-stream.json')['done']:raise ValueError('All prior streams must be complete')
        body=load(str(stem)+'-response.json')['body'];message=body['choices'][0]['message']
        if message.get('content') and (message.get('reasoning_content') or message.get('reasoning')):
            history.setdefault(message['content'],[]).append(message.get('reasoning_content') or message['reasoning'])
    diag=load(source/f'budget-diagnostics/{EPISODE}.json')
    if diag['reason']!='conservative_admission_guard' or diag['actual_next_prompt_tokens'] is not None:raise ValueError('Reviewed local admission stop required')
    completed={eid:row for eid,row in ledger['cells'].items() if eid in owned and row['status']=='completed'}
    if len(completed)!=34 or {eid for eid in owned if ledger['cells'][eid]['status'] not in ('pending','completed')}!={EPISODE}:raise ValueError('34completions and exactly one held cell required')
    window=load(run/'API_LEDGER.json')
    if any(window[k]!=a['after'][k] for k in base.COUNTERS):raise ValueError('Source window accounting changed')
    workspace(cp)
    return dict(run=run,source=source,cp=cp,result=r,account=a,owner=owner,ledger=ledger,cell=cell,completed=completed,window=window,history=history)


def prepare(assignment,validation_path,*,context=None,plan_path=None):
    context=context or Context.installed();path=Path(plan_path or default_plan(context))
    if path.exists():return verify(path,context=context)
    context.verify();d=evidence(context,assignment);dest=path.parent;dest.mkdir(parents=True,exist_ok=False)
    if not load(validation_path).get('passed'):raise ValueError('Passing offline validation required')
    for name in ('CHECKPOINT.json','RESULT_V2.json','API_ACCOUNTING.json'):(dest/('SOURCE_'+name)).write_bytes((d['source']/name).read_bytes())
    for source,name in [(context.output/'CAMPAIGN_LEDGER.json','LEDGER_BEFORE.json'),(context.output/'EPISODE_INDEX.jsonl','EPISODE_INDEX_BEFORE.jsonl'),(Path(validation_path),'OFFLINE_VALIDATION.json')]:
        (dest/name).write_bytes(source.read_bytes())
    files=workspace(d['cp'])
    for name,blob in files.items():(dest/name).write_bytes(blob)
    base.write_new(dest/'WORKSPACE_AUDIT.json',dict(exact_vm_resume=False,restored_files={name:dict(bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest()) for name,blob in files.items()},proof='Exact literal successful turn8 heredoc;supersedes failed turn7 write. Earlier turns read immutable target;format repairs did not execute.',not_restored='Prior RAM/process state,caches and temporary runtime files. Old snapshots predate cp8 and are retained unused.',commands_replayed=0,solver_hints_added=0))
    from .feedback_view import identity
    amendment=load(HERE/'SOURCE_AMENDMENT.json');immutable=[p for p in d['run'].rglob('*') if p.is_file()]
    immutable += [Path(row['run_folder'])/'episodes'/eid/'RESULT_V2.json' for eid,row in d['completed'].items()]
    immutable += [p for p in (context.output/'recoveries').rglob('*') if p.is_file() and not p.is_relative_to(dest)]
    immutable += list(dest.iterdir())+[HERE/'SOURCE_AMENDMENT.json',HERE/'qualified-runtime.zip',context.assets/'CONFIGURATION.json',context.assets/'MANIFEST_V2.json']
    plan=dict(version=VERSION,episode_id=EPISODE,source_run=str(d['run']),source_folder=str(d['source']),
        source_commit='23ad95a88f53cdf8890dffdf6f946abfa6d4dc8f',config_hash=d['cell']['config_hash'],
        assignment_path=str(Path(assignment).resolve()),assignment_file_sha256=sha(assignment),assignment_sha256=d['owner']['assignment_sha256'],owned_episodes=360,
        original_ledger_entry=d['ledger']['cells'][EPISODE],completed_ledger_entries=d['completed'],
        initial_ledger_sha256=sha(context.output/'CAMPAIGN_LEDGER.json'),initial_index_sha256=sha(context.output/'EPISODE_INDEX.jsonl'),
        start_step=8,max_steps=24,remaining_turns=16,prior_tokens_in=58645,prior_tokens_out=36535,prior_reported_tokens=95180,
        prior_unknown_reserved=0,max_cumulative_tokens=1100000,cumulative_tokens_remaining=1004820,
        prior_wall_s=d['result']['execution']['wall_s'],max_wall_s=10800,remaining_wall_before_new_setup_s=10800-d['result']['execution']['wall_s'],
        prior_api_requests=8,prior_failed_turn_attempts=0,first_resumed_turn_new_attempts=4,max_transport_attempts_per_turn=4,prior_submissions=0,
        prior_reasoning_tokens=d['account']['after']['reasoning']-d['account']['before']['reasoning'],reasoning_history=d['history'],
        window_accounting_carry_in={k:d['window'][k] for k in base.COUNTERS},workspace_files={name:dict(sha256=hashlib.sha256(blob).hexdigest(),bytes=len(blob)) for name,blob in files.items()},
        exact_vm_resume=False,preserve_original_na=True,resumed_label_required=True,requires_analysis_review=True,
        diagnostic_accounting_imported=False,recovery_cycle_amendment=None,predecessor_resolution=None,
        tool_feedback_protocol=identity(),protocol_change_from_checkpoint=True,requires_protocol_stratification=True,
        milestone_schedule_sha256=sha(HERE/'MILESTONES.json'),code_sha256=amendment['code_sha256'],
        immutable_sha256={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(set(immutable))})
    base.write_new(path,plan);path.with_suffix('.sha256').write_text(sha(path)+'\n',encoding='ascii')
    return verify(path,context=context)


def verify(plan_path,*,context=None):
    context=context or Context.installed();path=Path(plan_path).resolve()
    if not path.is_relative_to((context.output/'recoveries').resolve()) or sha(path)!=path.with_suffix('.sha256').read_text().strip():raise ValueError('Recovery seal changed')
    p=load(path)
    if Path(p['source_run']).resolve()!=(context.output/'runs'/SOURCE_RUN).resolve() or Path(p['source_folder']).resolve()!=(context.output/'runs'/SOURCE_RUN/'episodes'/EPISODE).resolve():raise ValueError('Reviewed source location changed')
    expected=dict(version=VERSION,episode_id=EPISODE,start_step=8,max_steps=24,remaining_turns=16,max_wall_s=10800,max_cumulative_tokens=1100000,prior_reported_tokens=95180,prior_submissions=0,max_transport_attempts_per_turn=4,recovery_cycle_amendment=None,resumed_label_required=True,requires_protocol_stratification=True,owned_episodes=360,prior_tokens_in=58645,prior_tokens_out=36535,prior_unknown_reserved=0,prior_api_requests=8,prior_failed_turn_attempts=0,first_resumed_turn_new_attempts=4,cumulative_tokens_remaining=1004820,exact_vm_resume=False,preserve_original_na=True,requires_analysis_review=True,diagnostic_accounting_imported=False)
    if any(p.get(k)!=v for k,v in expected.items()):raise ValueError('Reviewed recovery allowances changed')
    from .feedback_view import require_identity
    require_identity(p)
    if p['code_sha256']!=load(HERE/'SOURCE_AMENDMENT.json')['code_sha256']:raise ValueError('Review source binding changed')
    for n,h in p['code_sha256'].items():
        if code_sha(member(ROOT,n))!=h:raise ValueError('Recovery source changed: '+n)
    for n,h in p['immutable_sha256'].items():
        if sha(member(ROOT,n))!=h:raise ValueError('Recovery evidence changed: '+n)
    if sha(p['assignment_path'])!=p['assignment_file_sha256'] or sha(HERE/'MILESTONES.json')!=p['milestone_schedule_sha256']:raise ValueError('Assignment or order changed')
    e=load(Path(p['source_folder'])/'RESULT_V2.json')['execution']
    if p['prior_wall_s']!=e['wall_s'] or p['remaining_wall_before_new_setup_s']!=10800-e['wall_s']:raise ValueError('Consumed time changed')
    if any(p['window_accounting_carry_in'][k]!=load(Path(p['source_run'])/'API_LEDGER.json')[k] for k in base.COUNTERS):raise ValueError('Source API accounting changed')
    if sha(Path(p['source_folder'])/'CHECKPOINT.json')!=CHECKPOINT_SHA:raise ValueError('Checkpoint changed')
    blob=workspace(load(Path(p['source_folder'])/'CHECKPOINT.json'))['solve.py']
    if blob!=(path.parent/'solve.py').read_bytes() or p['workspace_files']!={'solve.py':dict(sha256=hashlib.sha256(blob).hexdigest(),bytes=len(blob))}:raise ValueError('Workspace proof changed')
    account=load(Path(p['source_folder'])/'API_ACCOUNTING.json')
    if p['prior_reasoning_tokens']!=account['after']['reasoning']-account['before']['reasoning']:raise ValueError('Reasoning usage changed')
    return p


def configure(plan_path):
    plan=verify(plan_path);plan['_plan_path']=str(Path(plan_path).resolve())
    from . import runner
    import tier1_emh_runtime
    previous_load,previous_assignment=runner.ledger_load,tier1_emh_runtime.run_assignment
    runner.ledger_load=lambda rows:base.reviewed_ledger(previous_load(rows),plan)
    def assignment(c,configuration,cell,**kwargs):
        if cell.episode_id!=EPISODE:return previous_assignment(c,configuration,cell,**kwargs)
        verify(plan_path)
        from .recovery_runtime import run_assignment
        return run_assignment(c,configuration,cell,recovery=plan,**kwargs)
    tier1_emh_runtime.run_assignment=assignment
    return runner,plan


if __name__=='__main__':base.main(review=sys.modules[__name__])
