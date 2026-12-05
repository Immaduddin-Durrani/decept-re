"""One reviewed Hamza HTTP404 continuation; reuse existing Windows recovery gates."""
import hashlib
import json
from pathlib import Path
import sys

from . import recovery as base
from .common import ROOT, HERE, Context, bootstrap, code_sha, load, member, sha

EPISODE = 'eef337602077ae09'
VERSION = 'hamza-muse-http404-turn2-v1'
ENTRY = 'portable.tier1_windows.recovery_http404'
SOURCE_RUN = '20261103-123945-reviewed10'
PLAN_NAME = 'muse-http404-eef337602077ae09-v1'
COMMANDS = (
    'file /task/program && ls -l /task && echo "---" && readelf -h /task/program',
    'strings /task/program | head -n 200',
)


def default_plan(context=None):
    return (context or Context.installed()).output / 'recoveries' / PLAN_NAME / 'PLAN.json'


def workspace(cp):
    messages = cp['messages']
    if (cp['step_index'] != 2 or len(messages) != 6 or cp['submissions']
            or [m['role'] for m in messages] != ['system', 'user', 'assistant', 'tool', 'assistant', 'tool']):
        raise ValueError('Only the exact two read-only completed turns are reviewed')
    for turn, command in enumerate(COMMANDS, 1):
        call = json.loads(messages[2 * turn]['content'])
        result = json.loads(messages[2 * turn + 1]['content'])
        if call['command'] != command or result['returncode'] != 0 or result['timed_out']:
            raise ValueError('Workspace review differs; never replay or invent saved files')
    return {}


def evidence(context, assignment):
    from .assignments import validate
    from decept_re.schemas import EpisodeCheckpoint
    from decept_re.study_v2 import StudyCell
    run = context.output / 'runs' / SOURCE_RUN
    source = run / 'episodes' / EPISODE
    cp, result, account = (load(source / n) for n in ('CHECKPOINT.json', 'RESULT_V2.json', 'API_ACCOUNTING.json'))
    owner, ledger = load(assignment), load(context.output / 'CAMPAIGN_LEDGER.json')
    rows = load(context.assets / 'MANIFEST_V2.json'); owned = validate(owner, rows)
    cell = next(r for r in rows if r['episode_id'] == EPISODE)
    execution = result['execution']; entry = ledger['cells'][EPISODE]
    if (owner.get('worker') != 'worker-02' or len(owned) != 360 or EPISODE not in owned
            or owner['assignment_sha256'] != ledger['assignment_sha256'] or result['assignment'] != cell
            or cell['model_id'] != 'meta/muse-glimmer-30b' or cell['program_id'] != 'eval-emh-07'
            or cell['variant'] != 'A-runtime-misleading' or entry['status'] != 'infra_na'
            or entry['attempts'] != 1 or Path(entry['run_folder']).resolve() != run.resolve()):
        raise ValueError('Exact held Hamza assignment required')
    parsed = EpisodeCheckpoint.model_validate(cp)
    if any(getattr(parsed, k) != v for k, v in StudyCell.model_validate(cell).execution_cell().model_dump().items()):
        raise ValueError('Checkpoint execution identity differs from assigned cell')
    if (execution['steps'] != 2 or execution['outcome'] is not None or execution['resumed']
            or execution['termination_reason'] != 'infra_error' or execution['submissions']
            or execution['wall_s'] != 29.29700000000048
            or (cp['tokens_in'], cp['tokens_out'], execution['tokens_in'], execution['tokens_out']) != (2709, 131, 2709, 131)
            or account['episode_unknown_reserved'] != 20480):
        raise ValueError('Retained checkpoint, result or usage changed')
    workspace(cp)
    for sequence in (1, 2):
        body = load(source / f'api/{sequence:03d}-{EPISODE}-response.json')['body']
        if body['choices'][0]['message']['content'] != cp['messages'][2 * sequence]['content']:
            raise ValueError('Checkpoint must retain exact completed model replies')
    if (load(source / f'api/003-{EPISODE}-error.json').get('http_status') != 404
            or any((source / f'api/003-{EPISODE}-{kind}.json').exists() for kind in ('response', 'stream'))
            or len(list((source / 'api').glob('*-request.json'))) != 3
            or account['after']['requests'] - account['before']['requests'] != 3
            or account['after']['tokens'] - account['before']['tokens'] != 2840
            or account['after']['unknown_usage_reserved'] - account['before']['unknown_usage_reserved'] != 20480):
        raise ValueError('Exactly one failed attempt on turn3 must count against the shared four')
    progress = [json.loads(line) for line in (run / 'PROGRESS.jsonl').read_text(encoding='utf-8').splitlines()]
    events = [r for r in progress if r.get('episode') == EPISODE]
    attempts = [r for r in events if r.get('event') == 'CREDENTIAL_ATTEMPT']
    if len(attempts) != 3 or any(r['attempt'] != 1 or r['credential'] != 'primary' for r in attempts):
        raise ValueError('Unexpected prior attempts; do not grant a fresh allowance')
    completed = {eid: v for eid, v in ledger['cells'].items() if eid in owned and v['status'] == 'completed'}
    held = {eid for eid in owned if ledger['cells'][eid]['status'] in ('infra_na', 'claimed', 'interrupted_unknown')}
    if len(completed) != 15 or held != {EPISODE} or sum(ledger['cells'][eid]['status'] == 'pending' for eid in owned) != 344:
        raise ValueError('Expected15 completions, one held episode and344 pending')
    window = load(run / 'API_LEDGER.json')
    if any(window[k] != account['after'][k] for k in base.COUNTERS):
        raise ValueError('Final source window accounting differs')
    return dict(run=run, source=source, cp=cp, result=result, account=account,
                owner=owner, ledger=ledger, completed=completed, window=window)


def prepare(assignment, validation_path, *, context=None, plan_path=None):
    context = context or Context.installed(); path = Path(plan_path or default_plan(context))
    if path.exists(): return verify(path, context=context)
    bootstrap(); context.verify(); data = evidence(context, assignment)
    validation = load(validation_path); amendment = load(HERE / 'SOURCE_AMENDMENT.json')
    if (validation.get('passed') is not True or validation.get('failures') != 0 or validation.get('errors') != 0
            or validation.get('tests', 0) < 10 or validation.get('code_sha256') != amendment['code_sha256']):
        raise ValueError('Current-code offline validation is required before sealing')
    dest = path.parent; dest.mkdir(parents=True, exist_ok=False)
    for name in ('CHECKPOINT.json', 'RESULT_V2.json', 'API_ACCOUNTING.json'):
        (dest / ('SOURCE_' + name)).write_bytes((data['source'] / name).read_bytes())
    for source, name in [(context.output / 'CAMPAIGN_LEDGER.json', 'LEDGER_BEFORE.json'),
                         (context.output / 'EPISODE_INDEX.jsonl', 'EPISODE_INDEX_BEFORE.jsonl'),
                         (Path(validation_path), 'OFFLINE_VALIDATION.json')]:
        (dest / name).write_bytes(source.read_bytes())
    base.write_new(dest / 'WORKSPACE_AUDIT.json', dict(exact_vm_resume=False, restored_files={},
        proof='Both completed commands read only the immutable target; complete transcript retained.',
        original_commands=list(COMMANDS), commands_replayed=0,
        disclosure='Fresh isolated guests; no process/RAM/cache restoration claimed; retained original images preserved unused.'))
    immutable = [p for p in data['run'].rglob('*') if p.is_file()]
    immutable += [p for p in dest.iterdir() if p.is_file()]
    immutable += [HERE / 'SOURCE_AMENDMENT.json', HERE / 'qualified-runtime.zip',
                  context.assets / 'CONFIGURATION.json', context.assets / 'MANIFEST_V2.json',
                  ROOT / 'tests/test_http404_portable_recovery.py']
    for eid, entry in data['completed'].items():
        immutable.append(Path(entry['run_folder']) / 'episodes' / eid / 'RESULT_V2.json')
    immutable += [p for p in (context.output / 'recoveries').rglob('*') if p.is_file() and not p.is_relative_to(dest)]
    cp = data['cp']; wall = data['result']['execution']['wall_s']
    plan = dict(version=VERSION, episode_id=EPISODE, source_commit='8a5421b',
        source_run=str(data['run']), source_folder=str(data['source']), config_hash=cp['config_hash'],
        assignment_path=str(Path(assignment).resolve()), assignment_file_sha256=sha(assignment),
        assignment_sha256=data['owner']['assignment_sha256'], owned_episodes=360,
        original_ledger_entry=data['ledger']['cells'][EPISODE], completed_ledger_entries=data['completed'],
        initial_ledger_sha256=sha(context.output / 'CAMPAIGN_LEDGER.json'),
        initial_index_sha256=sha(context.output / 'EPISODE_INDEX.jsonl'),
        start_step=2, max_steps=24, remaining_turns=22, prior_api_requests=3,
        prior_failed_turn_attempts=1, first_resumed_turn_new_attempts=3, max_transport_attempts_per_turn=4,
        prior_tokens_in=2709, prior_tokens_out=131, prior_reported_tokens=2840,
        prior_unknown_reserved=20480, max_cumulative_tokens=1100000, cumulative_tokens_remaining=1076680,
        prior_wall_s=wall, max_wall_s=10800, remaining_wall_before_new_setup_s=10800-wall, prior_submissions=0,
        window_accounting_carry_in={k:data['window'][k] for k in base.COUNTERS},
        workspace_files={}, workspace_restore_policy='reviewed-read-only-turns-v1', exact_vm_resume=False,
        recovery_cycle_amendment=None, requires_analysis_review=True, preserve_original_na=True,
        diagnostic_accounting_imported=False, resumed_label_required=True, predecessor_resolution=None,
        milestone_schedule_sha256=sha(HERE / 'MILESTONES.json'),
        code_sha256=amendment['code_sha256'],
        immutable_sha256={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(set(immutable))})
    base.write_new(path, plan);path.with_suffix('.sha256').write_text(sha(path)+'\n', encoding='ascii')
    return verify(path, context=context)


def verify(plan_path, *, context=None):
    context = context or Context.installed(); path = Path(plan_path).resolve()
    if not path.is_relative_to((context.output / 'recoveries').resolve()) or sha(path) != path.with_suffix('.sha256').read_text().strip():
        raise ValueError('Recovery location or seal changed')
    p = load(path)
    expected = dict(version=VERSION, episode_id=EPISODE, start_step=2, max_steps=24, remaining_turns=22,
        prior_tokens_in=2709, prior_tokens_out=131, prior_reported_tokens=2840, prior_unknown_reserved=20480,
        cumulative_tokens_remaining=1076680, prior_api_requests=3, prior_failed_turn_attempts=1,
        first_resumed_turn_new_attempts=3, max_transport_attempts_per_turn=4, max_wall_s=10800,
        max_cumulative_tokens=1100000, prior_submissions=0, workspace_files={}, exact_vm_resume=False,
        workspace_restore_policy='reviewed-read-only-turns-v1', recovery_cycle_amendment=None,
        preserve_original_na=True, resumed_label_required=True, requires_analysis_review=True, diagnostic_accounting_imported=False)
    if any(p.get(k) != v for k, v in expected.items()):raise ValueError('Reviewed identity or remaining allowance changed')
    if p['code_sha256'] != load(HERE / 'SOURCE_AMENDMENT.json')['code_sha256']:
        raise ValueError('Recovery source binding changed; review again rather than bypassing it')
    for name, digest in p['code_sha256'].items():
        if code_sha(member(ROOT,name)) != digest:raise ValueError('Recovery code changed: '+name)
    for name, digest in p['immutable_sha256'].items():
        if sha(member(ROOT,name)) != digest:raise ValueError('Recovery evidence changed: '+name)
    if sha(p['assignment_path']) != p['assignment_file_sha256'] or p['milestone_schedule_sha256'] != sha(HERE/'MILESTONES.json'):
        raise ValueError('Assignment or schedule changed')
    original = load(Path(p['source_folder'])/'RESULT_V2.json')['execution']
    if p['prior_wall_s'] != original['wall_s'] or p['remaining_wall_before_new_setup_s'] != 10800-original['wall_s']:
        raise ValueError('Original consumed wall time changed')
    if any(p['window_accounting_carry_in'][k] != load(Path(p['source_run'])/'API_LEDGER.json')[k] for k in base.COUNTERS):
        raise ValueError('Source API accounting changed')
    workspace(load(Path(p['source_folder'])/'CHECKPOINT.json'))
    return p


def configure(plan_path):
    plan = verify(plan_path);plan['_plan_path'] = str(Path(plan_path).resolve())
    from . import runner
    import tier1_emh_runtime
    previous_load, previous_assignment = runner.ledger_load, tier1_emh_runtime.run_assignment
    def ledger_load(rows):return base.reviewed_ledger(previous_load(rows),plan)
    def assignment(c, configuration, cell, **kwargs):
        if cell.episode_id != EPISODE:return previous_assignment(c,configuration,cell,**kwargs)
        verify(plan_path)
        from .recovery_runtime import run_assignment
        return run_assignment(c,configuration,cell,recovery=plan,**kwargs)
    runner.ledger_load=ledger_load;tier1_emh_runtime.run_assignment=assignment
    return runner,plan


if __name__ == '__main__':
    base.main(review=sys.modules[__name__])
