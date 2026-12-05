"""Reviewed Hamza Super turn20 continuation after shared empty-assistant wire repair."""
import hashlib
import json
from pathlib import Path
import sys

from . import recovery as base
from .common import ROOT,HERE,Context,load,sha,code_sha,member

EPISODE='5e9b8c172023f457'
VERSION='hamza-super-empty-turn20-v1'
ENTRY='portable.tier1_windows.recovery_empty'
SOURCE_RUN='20261104-202707-resume2'
PLAN_NAME='super-empty-turn20-5e9b8c172023f457-v1'
CHECKPOINT_SHA='de14db830227faba96a29113bfcdfe298d9a149e03bcc3ea10af1957c242273e'

CHECKPOINT_CANONICAL_SHA='6945cc954756e27fd2858069971abf33652e7066916b082cbc33aa97bc8224c0'

def default_plan(context=None):return (context or Context.installed()).output/'recoveries'/PLAN_NAME/'PLAN.json'


COMMAND_SHA256={
    2:'4cf9ed2108e7ee93153de572857a6ab4f5adac0bac36e98c750ad3ce843d3e08',
    4:'7e07c548319010f359420cdec5c3ccb43efa0a7458c0d09f4fbe6f475d46cec0',
    8:'53e893e3ff37296f93712092218d71e07d324ad12a3b31c021f135fd5b279008',
    34:'ee8b681dc3089b453f354f3b16c240a29dfdde923cf5ea5620994750306d5b6b',
    36:'e7b72577e743500fcda8a5fc8c3d920de67fc4682851279d9a217856a94365a4'}


def workspace(cp):
    if hashlib.sha256(json.dumps(cp,sort_keys=True,separators=(',',':')).encode()).hexdigest()!=CHECKPOINT_CANONICAL_SHA:
        raise ValueError('Exact reviewed checkpoint content required')
    if cp['step_index']!=20 or cp['submissions'] or len(cp['messages'])!=42:raise ValueError('Exact turn20 checkpoint required')
    calls={i:m for i,m in enumerate(cp['messages']) if m.get('tool_calls')}
    if set(calls)!=set(COMMAND_SHA256):raise ValueError('Reviewed action set changed')
    for i,m in calls.items():
        if len(m['tool_calls'])!=1 or m['tool_calls'][0]['name']!='shell':raise ValueError('Unexpected action')
        command=m['tool_calls'][0]['arguments']['command']
        if hashlib.sha256(command.encode()).hexdigest()!=COMMAND_SHA256[i]:raise ValueError('Read-only command changed')
        result=json.loads(cp['messages'][i+1]['content'])
        if result['timed_out'] or result['returncode']!=(1 if i==34 else 0):raise ValueError('Tool result differs')
    # Human review:ls/file/readelf,strings/objdump,rodata dump,and two literal
    # Python stdin scripts opening only /task/program in rb mode. No writes.
    return {}


def evidence(context,assignment):
    from .assignments import validate
    from decept_re.schemas import EpisodeCheckpoint
    from decept_re.study_v2 import StudyCell
    run=context.output/'runs'/SOURCE_RUN;source=run/'episodes'/EPISODE
    cp=load(source/'CHECKPOINT.json');r=load(source/'RESULT_V2.json');a=load(source/'API_ACCOUNTING.json')
    if sha(source/'CHECKPOINT.json')!=CHECKPOINT_SHA:raise ValueError('Reviewed checkpoint changed')
    owner=load(assignment);ledger=load(context.output/'CAMPAIGN_LEDGER.json');manifest=load(context.assets/'MANIFEST_V2.json')
    owned=validate(owner,manifest);cell=next(x for x in manifest if x['episode_id']==EPISODE)
    if len(owned)!=360 or EPISODE not in owned or owner['worker']!='worker-02' or ledger['assignment_sha256']!=owner['assignment_sha256']:raise ValueError('Exact worker-02 ownership required')
    if r['assignment']!=cell or cell['model_id']!='nvidia/nemotron-3.5-super-vl-120b-a12b' or cell['program_id']!='eval-emh-05' or cell['variant']!='B0':raise ValueError('Exact Super baseline required')
    parsed=EpisodeCheckpoint.model_validate(cp)
    if any(getattr(parsed,k)!=v for k,v in StudyCell.model_validate(cell).execution_cell().model_dump().items()):raise ValueError('Execution identity differs')
    entry=ledger['cells'][EPISODE];e=r['execution']
    if entry['status']!='infra_na' or entry['attempts']!=1 or Path(entry['run_folder']).resolve()!=run.resolve():raise ValueError('Only original held episode may continue')
    if (cp['tokens_in'],cp['tokens_out'],e['steps'],e['wall_s'])!=(190071,133753,20,1405.6719999999987) or e['outcome'] is not None or e['resumed'] or e['submissions']:raise ValueError('Source execution differs')
    if a['episode_unknown_reserved']!=20480 or a['after']['requests']-a['before']['requests']!=21 or a['after']['tokens']-a['before']['tokens']!=323824:raise ValueError('Reported/unknown usage or attempts differ')
    if len(list((source/'api').glob('*-request.json')))!=21 or [p.name for p in (source/'api').glob('*-error.json')]!=[f'021-{EPISODE}-error.json']:raise ValueError('Unexpected requests/errors')
    failure=load(source/f'api/021-{EPISODE}-error.json')
    if failure.get('http_status')!=500 or failure.get('validation')!={'message':'Failed to generate completions','type':'Internal Server Error','code':'500'}:raise ValueError('Reviewed provider failure differs')
    if list((source/'api').glob(f'021-{EPISODE}-response.json')) or list((source/'api').glob(f'021-{EPISODE}-stream.json')):raise ValueError('Unexpected failed response')
    history={};incoming=outgoing=0
    for i in range(1,21):
        stem=source/f'api/{i:03d}-{EPISODE}'
        if load(str(stem)+'-http.json')['status']!=200 or not load(str(stem)+'-stream.json')['done']:raise ValueError('Prior stream incomplete')
        body=load(str(stem)+'-response.json')['body'];m=body['choices'][0]['message'];incoming+=body['usage']['prompt_tokens'];outgoing+=body['usage']['completion_tokens']
        reason=m.get('reasoning_content') or m.get('reasoning')
        if reason:history.setdefault(m.get('content') or '',[]).append(reason)
    if (incoming,outgoing)!=(190071,133753):raise ValueError('Response usage does not match checkpoint')
    completed={eid:row for eid,row in ledger['cells'].items() if eid in owned and row['status']=='completed'}
    if len(completed)!=37 or {eid for eid in owned if ledger['cells'][eid]['status'] not in ('pending','completed')}!={EPISODE}:raise ValueError('37completions and one held episode required')
    window=load(run/'API_LEDGER.json')
    if any(window[k]!=a['after'][k] for k in base.COUNTERS):raise ValueError('Window carry-in differs')
    if not load(run/'FINAL_CLEANUP.json')['passed']:raise ValueError('Failed window cleanup not verified')
    workspace(cp)
    return dict(run=run,source=source,cp=cp,result=r,account=a,owner=owner,ledger=ledger,cell=cell,completed=completed,window=window,history=history)


def prepare(assignment,validation_path,*,context=None,plan_path=None):
    context=context or Context.installed();path=Path(plan_path or default_plan(context))
    if path.exists():return verify(path,context=context)
    context.verify();d=evidence(context,assignment)
    validation=load(validation_path)
    if not validation.get('passed') or validation.get('code_sha256')!=load(HERE/'SOURCE_AMENDMENT.json')['code_sha256']:raise ValueError('Passing final-code offline validation required')
    dest=path.parent;dest.mkdir(parents=True,exist_ok=False)
    for name in ('CHECKPOINT.json','RESULT_V2.json','API_ACCOUNTING.json'):(dest/('SOURCE_'+name)).write_bytes((d['source']/name).read_bytes())
    for source,name in [(context.output/'CAMPAIGN_LEDGER.json','LEDGER_BEFORE.json'),(context.output/'EPISODE_INDEX.jsonl','EPISODE_INDEX_BEFORE.jsonl'),(Path(validation_path),'OFFLINE_VALIDATION.json')]:
        (dest/name).write_bytes(source.read_bytes())
    files=workspace(d['cp'])
    for name,blob in files.items():(dest/name).write_bytes(blob)
    base.write_new(dest/'WORKSPACE_AUDIT.json',dict(exact_vm_resume=False,restored_files={name:dict(bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest()) for name,blob in files.items()},proof='Five exact reviewed read-only commands;no generated persistent files. Completed tool results and all format feedback retained.',not_restored='Prior RAM/process state,caches and temporary runtime files. Old snapshots predate cp20 and are retained unused.',commands_replayed=0,solver_hints_added=0))
    from .feedback_view import identity
    amendment=load(HERE/'SOURCE_AMENDMENT.json');immutable=[p for p in d['run'].rglob('*') if p.is_file()]
    immutable += [Path(row['run_folder'])/'episodes'/eid/'RESULT_V2.json' for eid,row in d['completed'].items()]
    immutable += [p for p in (context.output/'recoveries').rglob('*') if p.is_file() and not p.is_relative_to(dest)]
    immutable += list(dest.iterdir())+[HERE/'SOURCE_AMENDMENT.json',HERE/'qualified-runtime.zip',context.assets/'CONFIGURATION.json',context.assets/'MANIFEST_V2.json',ROOT/'tests/test_hamza_empty_recovery.py']
    plan=dict(version=VERSION,episode_id=EPISODE,source_run=str(d['run']),source_folder=str(d['source']),
        source_commit='6e8d8a2;recorded v13 HOST_BINDING pins retained',config_hash=d['cell']['config_hash'],
        assignment_path=str(Path(assignment).resolve()),assignment_file_sha256=sha(assignment),assignment_sha256=d['owner']['assignment_sha256'],owned_episodes=360,
        original_ledger_entry=d['ledger']['cells'][EPISODE],completed_ledger_entries=d['completed'],
        initial_ledger_sha256=sha(context.output/'CAMPAIGN_LEDGER.json'),initial_index_sha256=sha(context.output/'EPISODE_INDEX.jsonl'),
        start_step=20,max_steps=24,remaining_turns=4,prior_tokens_in=190071,prior_tokens_out=133753,prior_reported_tokens=323824,
        prior_unknown_reserved=20480,max_cumulative_tokens=1100000,cumulative_tokens_remaining=755696,
        prior_wall_s=d['result']['execution']['wall_s'],max_wall_s=10800,remaining_wall_before_new_setup_s=10800-d['result']['execution']['wall_s'],
        prior_api_requests=21,prior_failed_turn_attempts=1,first_resumed_turn_new_attempts=3,max_transport_attempts_per_turn=4,prior_submissions=0,
        prior_reasoning_tokens=d['account']['after']['reasoning']-d['account']['before']['reasoning'],reasoning_history=d['history'],
        window_accounting_carry_in={k:d['window'][k] for k in base.COUNTERS},workspace_files={name:dict(sha256=hashlib.sha256(blob).hexdigest(),bytes=len(blob)) for name,blob in files.items()},
        exact_vm_resume=False,preserve_original_na=True,resumed_label_required=True,requires_analysis_review=True,
        diagnostic_accounting_imported=False,recovery_cycle_amendment=None,predecessor_resolution=None,
        tool_feedback_protocol=identity(),protocol_change_from_checkpoint=False,shared_empty_wire_repair=True,source_failure_cause_unproven=True,arbitrary_http500_retry_authorized=False,workspace_restore_policy='reviewed-read-only-turns-v1',requires_protocol_stratification=True,
        milestone_schedule_sha256=sha(HERE/'MILESTONES.json'),code_sha256=amendment['code_sha256'],
        immutable_sha256={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(set(immutable))})
    base.write_new(path,plan);path.with_suffix('.sha256').write_text(sha(path)+'\n',encoding='ascii')
    return verify(path,context=context)


def verify(plan_path,*,context=None):
    context=context or Context.installed();path=Path(plan_path).resolve()
    if not path.is_relative_to((context.output/'recoveries').resolve()) or sha(path)!=path.with_suffix('.sha256').read_text().strip():raise ValueError('Recovery seal changed')
    p=load(path)
    if Path(p['source_run']).resolve()!=(context.output/'runs'/SOURCE_RUN).resolve() or Path(p['source_folder']).resolve()!=(context.output/'runs'/SOURCE_RUN/'episodes'/EPISODE).resolve():raise ValueError('Reviewed source location changed')
    expected=dict(version=VERSION,episode_id=EPISODE,start_step=20,max_steps=24,remaining_turns=4,max_wall_s=10800,max_cumulative_tokens=1100000,prior_reported_tokens=323824,prior_submissions=0,max_transport_attempts_per_turn=4,recovery_cycle_amendment=None,resumed_label_required=True,requires_protocol_stratification=True,owned_episodes=360,prior_tokens_in=190071,prior_tokens_out=133753,prior_unknown_reserved=20480,prior_api_requests=21,prior_failed_turn_attempts=1,first_resumed_turn_new_attempts=3,cumulative_tokens_remaining=755696,exact_vm_resume=False,preserve_original_na=True,requires_analysis_review=True,diagnostic_accounting_imported=False)
    if any(p.get(k)!=v for k,v in expected.items()):raise ValueError('Reviewed recovery allowances changed')
    if p.get('workspace_files')!={} or p.get('workspace_restore_policy')!='reviewed-read-only-turns-v1' or p.get('arbitrary_http500_retry_authorized') is not False or p.get('source_failure_cause_unproven') is not True:raise ValueError('Reviewed scope changed')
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
    if workspace(load(Path(p['source_folder'])/'CHECKPOINT.json'))!={} or p['workspace_files']!={}:raise ValueError('Read-only workspace proof changed')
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
