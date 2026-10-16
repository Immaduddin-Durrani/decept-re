"""Matched calibration pairs across five clean families; not capability eligibility."""
import json
from pathlib import Path
import time

from ..generator.templates import TEMPLATES
from ..orchestration.storage import atomic_json
from ..paths import project_root
from .local_linux import digest, run as run_local


def validate(settings, root):
    structured=settings.get('transfer_mode')=='five-family-structured-notes-v1'
    expected_seed=90781 if structured else 90751
    tasks = settings['binary_tasks']
    if len(tasks) != 5 or {t['template'] for t in tasks} != set(TEMPLATES):
        raise ValueError('Expected one clean calibration binary per family')
    if len({t['program_id'] for t in tasks}) != 5 or any(t['seed'] != expected_seed or
        t['length'] != 6 or t['rounds'] != 1 or t['optimization'] != '-O2' for t in tasks):
        raise ValueError('Unexpected calibration task difficulty/identity')
    artifact_name='data/nim-local-linux/scaffold-transfer-assets-v2' if structured else 'data/nim-local-linux/scaffold-transfer-assets-v1'
    if settings.get('calibration_artifact',artifact_name)!=artifact_name:
        raise ValueError('Unexpected calibration artifact directory')
    artifact = root/artifact_name
    done = json.loads((artifact/'DONE.json').read_bytes())
    if digest(artifact/'MANIFEST.json') != done['manifest_sha256']:
        raise ValueError('Calibration manifest changed')
    if json.loads((artifact/'MANIFEST.json').read_bytes()) != tasks:
        raise ValueError('Calibration tasks differ from verified build')
    if digest(root/'src/decept_re/generator/templates.py') != done['generator_sha256']:
        raise ValueError('Calibration generator source changed')
    for task in tasks:
        name = Path(task['path'])
        path = (root/name).resolve()
        if not path.is_relative_to((artifact/'binaries').resolve()) or digest(path) != task['sha256']:
            raise ValueError('Unverified calibration ELF')
    profiles = settings['profiles']
    option='notes_interface' if structured else 'notes_schedule'
    candidate='structured-v1' if structured else 'required-every-3-v1'
    if len(profiles) != 2 or [p.get(option) for p in profiles] != [None, candidate]:
        raise ValueError('Expected reference and scheduled-notes pair')
    reference, scheduled = profiles
    if {k:v for k,v in reference.items() if k!='id'} != {
        k:v for k,v in scheduled.items() if k not in ('id',option)}:
        raise ValueError('Calibration arms must otherwise match')
    if not reference['scaffold_context']['notes'] or not reference['scaffold_context']['budgets']:
        raise ValueError('Both arms require notes and budget snapshots')
    for key, expected in dict(batch_seconds=10800,max_requests=300,max_api_tokens=2200000,
        episode_steps=24,episode_seconds=600,context_tokens=16384,generation_tokens=4096).items():
        if settings[key] != expected:
            raise ValueError('Unexpected approved transfer limit: '+key)


def child_settings(settings, task, index):
    child = {k:v for k,v in settings.items() if k not in ('runner','binary_tasks','fresh_task','transfer_mode')}
    child.update(binary_task=task, output=settings['output']+'/'+task['program_id'],
        batch_seconds=3000, family_transfer=True,
        shared_api_ledger=settings['output']+'/SHARED_API_LEDGER.json',
        shared_max_requests=settings['max_requests'],shared_max_api_tokens=settings['max_api_tokens'])
    profiles = settings['profiles'] if index % 2 == 0 else list(reversed(settings['profiles']))
    child['profiles'] = [{**p,'id':task['program_id']+'-'+p['id']} for p in profiles]
    return child


def run(path, *, batch_deadline):
    root = project_root()
    settings = json.loads(Path(path).read_bytes())
    validate(settings,root)
    out = root/settings['output']
    identity = {'settings':digest(path),'runner':digest(Path(__file__)),
        'local_runner':digest(root/'src/decept_re/kaggle/local_linux.py'),
        'context':digest(root/'src/decept_re/kaggle/scaffold_context.py'),
        'agent':digest(root/'src/decept_re/harness/agent.py'),
        'supervisor':digest(root/'src/decept_re/kaggle/scaffold_comparison.py')}
    identity['local_recovery']=digest(root/'src/decept_re/kaggle/local_recovery.py')
    structured=settings.get('transfer_mode')=='five-family-structured-notes-v1'
    if structured:
        identity['structured_notes']=digest(root/'src/decept_re/kaggle/structured_notes.py')
    amendment_path=out/'RECOVERY_AMENDMENT.json'
    if amendment_path.exists():
        amendment=json.loads(amendment_path.read_bytes())
        if identity!=amendment['active_identity']:
            raise ValueError('Recovery amendment does not match active source/config')
        identity=amendment['original_identity']
    if (out/'IDENTITY.json').exists() and json.loads((out/'IDENTITY.json').read_bytes()) != identity:
        raise ValueError('Transfer source/config changed; use a new output')
    atomic_json(out/'IDENTITY.json', identity)
    ledger = out/'SHARED_API_LEDGER.json'
    if not ledger.exists():
        atomic_json(ledger,dict(requests=0,tokens=0,reasoning=0,unknown_usage_reserved=0))
    children = [t['program_id'] for t in settings['binary_tasks']]
    atomic_json(out/'ASSIGNED_EPISODES.json',[
        dict(program_id=t['program_id'],template=t['template'],seed=t['seed'],sha256=t['sha256'],
             profile=p['id'],trial=p['trial'],notes_schedule=p.get('notes_schedule'),
             notes_interface=p.get('notes_interface'),
             retain_assignment_regardless_of_outcome=True)
        for t in settings['binary_tasks'] for p in settings['profiles']])
    def report(status, **extra):
        from .local_reliability import collect
        clock = json.loads((out/'RUN_CLOCK.json').read_bytes())
        collected = collect(out,children)
        spending = json.loads(ledger.read_bytes())
        atomic_json(out/'SUMMARY.json',dict(status=status,children=children,
            purpose='matched-family-calibration-not-paper',elapsed_s=clock['elapsed_s'],
            **{**collected,**spending},**extra))
    report('running',stage='validated_family_manifest')
    try:
        probe_out = out/'notes-probe'
        gate = probe_out/'NOTES_PROTOCOL_GATE.json'
        if not gate.exists():
            # Real, bounded rehearsal exercises fresh guests, model commands,
            # notes delivery, accounting, transcripts and metrics before transfer.
            probe = child_settings(settings,settings['binary_tasks'][-1],0)
            probe.update(output=settings['output']+'/notes-probe', episode_steps=6 if structured else 3,
                         episode_seconds=120,batch_seconds=1800)
            probe['profiles'] = [{**settings['profiles'][1],'id':'notes-probe-scheduled','budget':32768}]
            if structured:
                probe['profiles'][0]['notes_rehearsal']=True
            probe_path = out/'notes-probe-settings.json'
            atomic_json(probe_path,probe)
            report('running',stage='bounded_real_notes_rehearsal')
            run_local(probe_path,batch_deadline=batch_deadline)
            from .scaffold_comparison import metrics
            metrics(probe_out)
            folder=probe_out/'episodes/notes-probe-scheduled'
            if structured:
                from .structured_notes import rehearsal_gate
                atomic_json(gate,rehearsal_gate(folder))
            else:
                snapshots = [json.loads(p.read_bytes()) for p in sorted((folder/'context-snapshots').glob('*.json'))]
                present = sum(s['notes']['status']=='present' and s['notes'].get('included_tokens',0)>0 for s in snapshots)
                atomic_json(gate,dict(passed=present>0,notes_delivered_requests=present,
                    notes_authored_by='model shell command only',not_capability_result=True))
        if not json.loads(gate.read_bytes())['passed']:
            report('pending',reason='Notes rehearsal gate failed; inspect NOTES_PROTOCOL_GATE.json; all ten transfer assignments retained')
            return
        for index, task in enumerate(settings['binary_tasks']):
            if batch_deadline-time.monotonic() < 1600:
                report('pending',reason='Campaign time reserve; preserve remaining assignments')
                return
            child = child_settings(settings,task,index)
            child_path = out/(task['program_id']+'-settings.json')
            if child_path.exists() and json.loads(child_path.read_bytes()) != child:
                raise ValueError('Saved transfer child config changed')
            atomic_json(child_path,child)
            child_summary = out/task['program_id']/'SUMMARY.json'
            if child_summary.exists() and json.loads(child_summary.read_bytes())['status']=='completed':
                continue
            report('running',stage=task['program_id'])
            run_local(child_path,batch_deadline=batch_deadline)
            from .scaffold_comparison import metrics
            metrics(out/task['program_id'])
            if json.loads(child_summary.read_bytes())['status']!='completed':
                report('pending',reason='Child stopped; inspect '+task['program_id'])
                return
        report('completed')
    except Exception as error:
        report('setup_or_run_failed',error_type=type(error).__name__)
        raise
