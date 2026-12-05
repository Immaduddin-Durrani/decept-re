"""One sealed, user-launched continuation of Hamza's turn18 Muse checkpoint."""
import argparse
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time

from .common import ROOT, HERE, Context, bootstrap, code_sha, load, member, sha

EPISODE = '88557eb7fb33571c'
VERSION = 'hamza-muse-turn18-milestones18-reviewed-v4'
SOURCE_RUN = '20261102-191136'
PLAN_NAME = 'muse-turn18-milestones18-88557eb7-v4'
REVIEW = ROOT / 'data/portable-windows/reviews/milestones18-turn18-88557eb7-v4'
PREDECESSOR_SHA = 'ff0083f04e625ced43ad5dfc758d0678c624d3ca41ea911c99df3cd38ac3a788'
PREPARED_PREDECESSOR = 'muse-turn18-88557eb7-v3'
PREPARED_PREDECESSOR_SHA = 'a5ac09ecdda5dfc5bca614bf3df97cd6b16749364cd89771c7c4b8cc16ee28d8'
CODE_FILES = ('portable/tier1_windows/recovery.py',
              'portable/tier1_windows/recovery_runtime.py',
              'portable/tier1_windows/runner.py',
              'portable/tier1_windows/retry_client.py',
              'portable/tier1_windows/common.py',
              'portable/tier1_windows/vm_handoff.py',
              'portable/tier1_windows/console.py',
              'portable/tier1_windows/milestones.py',
              'portable/tier1_windows/MILESTONES.json',
              'portable/tier1_windows/transport_trace.py',
              'scripts/resume_tier1_windows_reviewed.ps1')
COUNTERS = ('requests', 'tokens', 'reasoning', 'unknown_usage_reserved')


def default_plan(context=None):
    return (context or Context.installed()).output / 'recoveries' / PLAN_NAME / 'PLAN.json'


def write_new(path, value):
    with Path(path).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())


def windows_process_identity(pid):
    """Bind a live process by PID, creation time and actual executable path."""
    import ctypes
    from ctypes import wintypes
    if os.name != 'nt':
        raise RuntimeError('Windows process authorization required')
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000 | 0x100000, False, pid)
    if not handle:
        raise ValueError('Authorized process is not accessible')
    try:
        if kernel.WaitForSingleObject(handle, 0) != 258:
            raise ValueError('Authorized process is no longer live')
        created, exited, system, user = (wintypes.FILETIME() for _ in range(4))
        name = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(name))
        if (not kernel.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(system), ctypes.byref(user))
                or not kernel.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size))):
            raise ValueError('Cannot verify authorized process identity')
        return dict(pid=pid, created_100ns=(created.dwHighDateTime << 32) | created.dwLowDateTime,
                    executable=str(Path(name.value).resolve()))
    finally:
        kernel.CloseHandle(handle)


def windows_parents():
    import ctypes
    from ctypes import wintypes
    class Entry(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('usage', wintypes.DWORD), ('pid', wintypes.DWORD),
                    ('heap', ctypes.c_size_t), ('module', wintypes.DWORD), ('threads', wintypes.DWORD),
                    ('parent', wintypes.DWORD), ('priority', ctypes.c_long), ('flags', wintypes.DWORD),
                    ('name', wintypes.WCHAR * 260)]
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.Process32NextW.argtypes = kernel.Process32FirstW.argtypes
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateToolhelp32Snapshot(2, 0)
    if handle == wintypes.HANDLE(-1).value:
        raise ValueError('Cannot inspect the worker process family')
    try:
        item = Entry(); item.size = ctypes.sizeof(item); parents = {}
        if not kernel.Process32FirstW(handle, ctypes.byref(item)):
            raise ValueError('Empty worker process family snapshot')
        while True:
            parents[item.pid] = item.parent
            if not kernel.Process32NextW(handle, ctypes.byref(item)):
                break
        return parents
    finally:
        kernel.CloseHandle(handle)


def authorize_worker(claim):
    """Allow direct child or exactly one verified Windows venv redirector."""
    supervisor = windows_process_identity(claim['supervisor_pid'])
    if supervisor != claim['supervisor_process']:
        raise ValueError('Recovery supervisor process identity changed')
    parents = windows_parents()
    pid, parent = os.getpid(), os.getppid()
    if parents.get(pid) != parent:
        raise ValueError('Recovery worker parent cannot be verified')
    redirector = None
    if parent != supervisor['pid']:
        redirector = windows_process_identity(parent)
        if (parents.get(parent) != supervisor['pid']
                or Path(redirector['executable']) != Path(sys.executable).resolve()
                or redirector['created_100ns'] < supervisor['created_100ns']):
            raise ValueError('Recovery worker is not a child of its exact supervisor/venv launcher')
    worker = windows_process_identity(pid)
    if (worker['executable'] != supervisor['executable']
            or worker['created_100ns'] < (redirector or supervisor)['created_100ns']):
        raise ValueError('Recovery worker executable or process order differs')
    return dict(supervisor=supervisor, redirector=redirector, worker=worker)


def reviewed_predecessor(context, *, require_unchanged_campaign=False):
    """Preserve v2's actual continuation and its original-NA resolution chain."""
    prepared = context.output / 'recoveries' / PREPARED_PREDECESSOR
    if (sha(prepared / 'PLAN.json') != PREPARED_PREDECESSOR_SHA
            or (prepared / 'PLAN.sha256').read_text().strip() != PREPARED_PREDECESSOR_SHA
            or any((prepared / n).exists() for n in ('LAUNCH_CLAIM.json','WORKER_CLAIM.json','RESOLUTION.json'))):
        raise ValueError('Prepared predecessor progressed or changed; review latest evidence before continuing')
    previous = context.output / 'recoveries/muse-partial-88557eb7-v2'
    plan = load(previous / 'PLAN.json')
    resolution = load(previous / 'RESOLUTION.json')
    source = context.output / 'runs' / SOURCE_RUN / 'episodes' / EPISODE
    if (sha(previous / 'PLAN.json') != PREDECESSOR_SHA
            or (previous / 'PLAN.sha256').read_text().strip() != PREDECESSOR_SHA
            or load(previous / 'LAUNCH_CLAIM.json')['plan_sha256'] != PREDECESSOR_SHA
            or load(previous / 'WORKER_CLAIM.json')['run_name'] != SOURCE_RUN
            or resolution['continued_result_sha256'] != sha(source / 'RESULT_V2.json')
            or resolution['recovery_plan_sha256'] != PREDECESSOR_SHA
            or resolution['resumed'] is not True or resolution['count_as_one_assignment'] is not True
            or resolution['original_na_replaced'] is not False
            or sha(resolution['original_na']) != resolution['original_na_sha256']):
        raise ValueError('Predecessor evidence or retained original-NA resolution changed')
    if require_unchanged_campaign:
        backup = Path(load(REVIEW / 'INVESTIGATION.json')['backup'])
        pins = load(backup / 'SNAPSHOT.json')['evidence_sha256']
        for name in ('CAMPAIGN_LEDGER.json', 'EPISODE_INDEX.jsonl'):
            actual = context.output / name
            key = 'data/portable-windows/worker/' + name
            if sha(actual) != pins[key]:
                raise ValueError('Campaign progressed since the latest checkpoint review')
    return plan


def workspace(checkpoint, raw_command=None):
    """Use exact saved decompilation and literal notes, without executing analysis."""
    review = load(REVIEW / 'WORKSPACE_REVIEW.json')
    messages = checkpoint['messages']
    commands = [json.loads(messages[2 * turn]['content'])['command'] for turn in range(1, 19)]
    if (checkpoint['step_index'] != 18
            or [m['role'] for m in messages] != ['system', 'user'] + ['assistant', 'tool'] * 18
            or [hashlib.sha256(c.encode()).hexdigest() for c in commands] != review['commands_sha256']):
        raise ValueError('Only the exact reviewed18 completed commands and tool results are supported')
    run = Context.installed().output / 'runs' / SOURCE_RUN
    records = {}
    for name, digest in review['raw_records_sha256'].items():
        path = run / (EPISODE + '-analysis-commands') / name
        if sha(path) != digest:
            raise ValueError('Saved workspace raw result changed')
        records[name] = load(path)
    for name, turn in [('00032.json', 13), ('00044.json', 17)]:
        record = records[name]
        result = json.loads(messages[turn * 2 + 1]['content'])
        if (shlex.split(record['arguments']['command']) != ['/bin/bash', '-lc', commands[turn - 1]]
                or any(record[k] != result[k] for k in ('output', 'returncode', 'timed_out'))
                or result['returncode'] != 0 or result['timed_out']):
            raise ValueError('Workspace write/export did not complete exactly as saved')
    text = records['00044.json']['output']
    if (commands[16] != 'ghidra-decompile /task/program'
            or not text.startswith('/* GHIDRA_DECOMPILE_BEGIN */\n')
            or not text.endswith('/* GHIDRA_DECOMPILE_COMPLETE functions=13 */\n')):
        raise ValueError('Complete successful saved Ghidra export required')
    prefix = "cat > /work/notes.txt <<'EOF'\n"
    if not commands[12].startswith(prefix) or not commands[12].endswith('EOF\n'):
        raise ValueError('Exact literal note write required; never invent missing files')
    notes = commands[12][len(prefix):-4]
    reader = records['00049.json']
    snapshot = load(run / 'episodes' / EPISODE / 'context-snapshots/016.json')['notes']
    if (reader['arguments'] != {'path': 'notes.txt'} or reader['returncode'] or reader['timed_out']
            or reader['output'] != notes or snapshot['bounded_reader_output'] != notes
            or not notes.startswith(snapshot['included'])
            or hashlib.sha256(snapshot['included'].encode()).hexdigest() != snapshot['sha256']):
        raise ValueError('Saved full notes reader and literal file bytes disagree')
    files = {'ghidra-decompiled.c': text.encode(), 'notes.txt': notes.encode()}
    for name, blob in files.items():
        expected = review['workspace_files'][name]
        if len(blob) != expected['bytes'] or hashlib.sha256(blob).hexdigest() != expected['sha256']:
            raise ValueError('Saved workspace bytes differ: ' + name)
    return files


def evidence(context, assignment):
    """Cross-check the latest NA and all18 saved turns; never reset its ledger."""
    from .assignments import validate as validate_assignment
    run = context.output / 'runs' / SOURCE_RUN
    source = run / 'episodes' / EPISODE
    cp, result, accounting = (load(source / name) for name in ('CHECKPOINT.json', 'RESULT_V2.json', 'API_ACCOUNTING.json'))
    review = load(REVIEW / 'INVESTIGATION.json')
    if sha(source / 'CHECKPOINT.json') != review['source_checkpoint_sha256'] or sha(source / 'RESULT_V2.json') != review['source_result_sha256']:
        raise ValueError('Latest reviewed checkpoint/result changed')
    ledger, owner = load(context.output / 'CAMPAIGN_LEDGER.json'), load(assignment)
    rows = load(context.assets / 'MANIFEST_V2.json')
    owned = validate_assignment(owner, rows)
    cfg = context.configuration()
    cell = next(r for r in rows if r['episode_id'] == EPISODE)
    program = next(p for p in cfg['programs'] if p['program_id'] == cell['program_id'])
    entry = ledger['cells'][EPISODE]
    if (owner.get('worker') != 'worker-02' or len(owned) != 360 or EPISODE not in owned
            or ledger['assignment_sha256'] != owner['assignment_sha256']
            or cell['model_id'] != 'meta/muse-glimmer-30b' or cell['program_id'] != 'eval-emh-13'
            or cell['variant'] != 'B-names-neutral' or str(program['tier']).lower() not in ('hard', 'h')
            or result['assignment'] != cell or Path(entry['run_folder']).resolve() != run.resolve()):
        raise ValueError('Exact latest Hamza worker-02 Muse assignment required')
    e = result['execution']
    if (entry['status'] != 'infra_na' or entry['attempts'] != 2 or cp['step_index'] != 18 or e['steps'] != 18
            or e['outcome'] is not None or e['termination_reason'] != 'infra_error' or not e['resumed']
            or cp['submissions'] or e['submissions'] or (cp['tokens_in'], cp['tokens_out']) != (107190, 5553)
            or (e['tokens_in'], e['tokens_out']) != (107190, 5553) or e['wall_s'] != 3200.828000000005
            or accounting['episode_unknown_reserved'] != 81920):
        raise ValueError('Latest checkpoint/NA/cumulative accounting differs')
    completed = {eid: value for eid, value in ledger['cells'].items() if eid in owned and value['status'] == 'completed'}
    held = {eid for eid in owned if ledger['cells'][eid]['status'] in ('infra_na', 'claimed', 'interrupted_unknown')}
    if len(completed) != 4 or held != {EPISODE} or sum(ledger['cells'][eid]['status'] == 'pending' for eid in owned) != 355:
        raise ValueError('Expected four unchanged completions, one held episode and355 pending')
    unfinished = [r['episode_id'] for r in rows if r['episode_id'] in owned and ledger['cells'][r['episode_id']]['status'] != 'completed']
    if unfinished[0] != EPISODE:
        raise ValueError('Continuation must remain first in original owned order')
    original = context.output / 'runs/20261102-151158/episodes' / EPISODE
    if cp['messages'][:8] != load(original / 'CHECKPOINT.json')['messages']:
        raise ValueError('Original three-turn conversation prefix changed')
    for turn, sequence in zip(range(4, 19), range(6, 21)):
        body = load(source / f'api/{sequence:03d}-{EPISODE}-response.json')['body']
        if cp['messages'][2 * turn]['content'] != body['choices'][0]['message']['content']:
            raise ValueError('Completed saved response differs from latest checkpoint')
    requests = []
    for sequence in (21, 22):
        prefix = source / f'api/{sequence:03d}-{EPISODE}'
        error = load(str(prefix) + '-error.json')
        if (error.get('error_type') != 'TimeoutError' or error.get('request_timeout') is not True
                or any(Path(str(prefix) + '-' + name + '.json').exists() for name in ('http', 'stream', 'response'))):
            raise ValueError('Expected two pre-header timeouts; do not assume unknown failure contents')
        requests.append(load(str(prefix) + '-request.json'))
    if requests[0]['payload_sha256'] != requests[1]['payload_sha256'] or requests[0]['message_wire_sha256'] != requests[1]['message_wire_sha256']:
        raise ValueError('The two failed requests differ')
    previous = reviewed_predecessor(context, require_unchanged_campaign=True)
    attempts = previous['prior_api_requests'] + accounting['after']['requests'] - accounting['before']['requests']
    if attempts != 22 or accounting['before']['unknown_usage_reserved'] != 20480:
        raise ValueError('Original and continued API attempts/reservations were not carried')
    window = load(run / 'API_LEDGER.json')
    if any(window[k] != accounting['after'][k] for k in COUNTERS):
        raise ValueError('Final source window accounting differs')
    from decept_re.kaggle.ghidra_diagnostics import WRAPPER
    metadata = load(context.assets / 'vm/analysis/BASE.json')
    if (hashlib.sha256(WRAPPER).hexdigest() != metadata['inventory']['runtime/usr/bin/ghidra-decompile']['sha256']
            or not WRAPPER.endswith(b'cat /work/ghidra-decompiled.c\n')):
        raise ValueError('Cannot prove saved export equals persistent file')
    files = workspace(cp)
    return dict(run=run, source=source, checkpoint=cp, result=result, accounting=accounting,
                ledger=ledger, owner=owner, completed=completed, content=files['ghidra-decompiled.c'],
                workspace_files=files, window_ledger=window, cell=cell)


def prepare(assignment, validation_path, *, context=None, plan_path=None):
    context = context or Context.installed()
    plan_path = Path(plan_path or default_plan(context))
    if plan_path.exists():
        return verify(plan_path, context=context)
    bootstrap()
    context.verify()
    data = evidence(context, assignment)
    reviewed_predecessor(context, require_unchanged_campaign=True)
    validation = load(validation_path)
    if (validation.get('passed') is not True or validation.get('failures') != 0
            or validation.get('errors') != 0 or validation.get('tests', 0) < 10
            or any(validation.get('code_sha256', {}).get(n) != code_sha(ROOT / n) for n in CODE_FILES)):
        raise ValueError('Current-code offline recovery validation required before sealing')
    dest = plan_path.parent
    dest.mkdir(parents=True, exist_ok=False)
    for source_name, saved_name in (
        ('CHECKPOINT.json', 'SOURCE_CHECKPOINT.json'), ('RESULT_V2.json', 'SOURCE_RESULT_V2.json'),
        ('API_ACCOUNTING.json', 'SOURCE_API_ACCOUNTING.json')):
        (dest / saved_name).write_bytes((data['source'] / source_name).read_bytes())
    (dest / 'LEDGER_BEFORE.json').write_bytes((context.output / 'CAMPAIGN_LEDGER.json').read_bytes())
    (dest / 'EPISODE_INDEX_BEFORE.jsonl').write_bytes((context.output / 'EPISODE_INDEX.jsonl').read_bytes())
    for name, blob in data['workspace_files'].items():
        (dest / name).write_bytes(blob)
    (dest / 'OFFLINE_VALIDATION.json').write_bytes(Path(validation_path).read_bytes())
    states = {}
    for role in ('analysis', 'oracle'):
        image = data['run'] / f'{EPISODE}-{role}-state.qcow2'
        info = json.loads(subprocess.run([str(context.qemu.with_name('qemu-img.exe')), 'info', '--output=json', str(image)],
                                        capture_output=True, text=True, timeout=30, check=True).stdout)
        parked = [v for v in info.get('snapshots', []) if v['name'] == 'parked']
        if len(parked) != 1:
            raise ValueError('Retained VM snapshot inventory changed; review before recovery')
        from datetime import datetime
        cp_epoch = datetime.fromisoformat(data['checkpoint']['checkpoint_ts'].replace('Z', '+00:00')).timestamp()
        if parked[0]['date-sec'] >= cp_epoch:
            raise ValueError('Unexpected newer snapshot: review checkpoint consistency rather than guessing')
        states[role] = dict(path=str(image), sha256=sha(image), parked_snapshot=parked[0],
                            checkpoint_epoch=cp_epoch, used_for_recovery=False,
                            reason='Snapshot predates completed turn18; exact checkpoint state cannot be claimed')
    audit = dict(exact_vm_resume=False, retained_states=states,
                 restored_files={'/work/' + name: dict(sha256=hashlib.sha256(blob).hexdigest(),bytes=len(blob))
                                 for name,blob in data['workspace_files'].items()},
                 proof='Complete successful saved exporter plus literal notes write and full saved reader; see WORKSPACE_REVIEW.json.',
                 absent_at_checkpoint=['/work/.paper-submission.json'],
                 not_restored='Unsaved Ghidra logs/project caches, temporary directories, process/RAM state. Fresh isolated guests; no analysis command replay.',
                 original_commands_replayed=0, new_solver_hints=0)
    write_new(dest / 'WORKSPACE_AUDIT.json', audit)
    immutable = [p for p in data['run'].rglob('*') if p.is_file() and p.suffix != '.qcow2']
    immutable += [p for p in dest.iterdir() if p.is_file()]
    immutable += [ROOT / n for n in load(HERE / 'SOURCE_AMENDMENT.json')['code_sha256']]
    immutable += [HERE / 'SOURCE_AMENDMENT.json', HERE / 'qualified-runtime.zip',
                  context.assets / 'CONFIGURATION.json', context.assets / 'MANIFEST_V2.json',
                  ROOT / 'tests/test_portable_reviewed_recovery.py', ROOT / 'tests/test_reviewed_retry_offsets.py',
                  ROOT / 'tests/test_milestones18_recovery.py']
    immutable += [REVIEW / 'INVESTIGATION.json', REVIEW / 'WORKSPACE_REVIEW.json']
    for previous in ('muse-partial-88557eb7-v1','muse-partial-88557eb7-v2',PREPARED_PREDECESSOR):
        immutable += [p for p in (context.output / 'recoveries' / previous).iterdir() if p.is_file()]
    immutable += [p for p in (context.output / 'runs/20261102-151158').rglob('*') if p.is_file() and p.suffix != '.qcow2']
    immutable += [p for p in (context.output / 'runs/20261102-184806').iterdir() if p.is_file()]
    backup = Path(load(REVIEW / 'INVESTIGATION.json')['backup'])
    immutable.append(backup / 'SNAPSHOT.json')
    plan = dict(version=VERSION, episode_id=EPISODE, source_commit='9d33ed54a2c6eea48ae3f0f3b92c7bdc12ed4ccb',
                source_run=str(data['run']), source_folder=str(data['source']), config_hash=data['cell']['config_hash'],
                assignment_path=str(Path(assignment).resolve()), assignment_file_sha256=sha(assignment),
                assignment_sha256=data['owner']['assignment_sha256'], owned_episodes=360,
                original_ledger_entry=data['ledger']['cells'][EPISODE], completed_ledger_entries=data['completed'],
                initial_ledger_sha256=sha(context.output / 'CAMPAIGN_LEDGER.json'),
                initial_index_sha256=sha(context.output / 'EPISODE_INDEX.jsonl'),
                start_step=18, max_steps=24, remaining_turns=6, prior_api_requests=22,
                prior_failed_turn_attempts=2, first_resumed_turn_new_attempts=2, max_transport_attempts_per_turn=4,
                prior_wall_s=data['result']['execution']['wall_s'], max_wall_s=10800,
                remaining_wall_before_new_setup_s=10800 - data['result']['execution']['wall_s'],
                prior_tokens_in=107190, prior_tokens_out=5553, prior_reported_tokens=112743,
                prior_unknown_reserved=81920, max_cumulative_tokens=1100000,
                cumulative_tokens_remaining=905337, prior_submissions=0,
                window_accounting_carry_in={k: data['window_ledger'][k] for k in COUNTERS},
                exact_vm_resume=False, workspace_file_sha256=hashlib.sha256(data['content']).hexdigest(),
                workspace_files={name:dict(sha256=hashlib.sha256(blob).hexdigest(),bytes=len(blob))
                                 for name,blob in data['workspace_files'].items()},
                requires_analysis_review=True, preserve_original_na=True, diagnostic_accounting_imported=False,
                resumed_label_required=True,
                prepared_predecessor_sha256=PREPARED_PREDECESSOR_SHA,
                milestone_schedule_sha256=sha(HERE / 'MILESTONES.json'),
                ordering='Finish only this already-started reviewed episode first; all remaining owned pending cells use committed stable milestone order.',
                recovery_cycle_amendment=None,
                predecessor_plan_sha256=PREDECESSOR_SHA, source_investigation_sha256=sha(REVIEW / 'INVESTIGATION.json'),
                code_sha256={n: code_sha(ROOT / n) for n in load(HERE / 'SOURCE_AMENDMENT.json')['code_sha256']},
                immutable_sha256={p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(set(immutable))})
    write_new(plan_path, plan)
    with plan_path.with_suffix('.sha256').open('x', encoding='ascii') as stream:
        stream.write(sha(plan_path) + '\n')
    return verify(plan_path, context=context)


def verify(plan_path, *, context=None):
    context = context or Context.installed()
    plan_path = Path(plan_path).resolve()
    if not plan_path.is_relative_to((context.output / 'recoveries').resolve()):
        raise ValueError('Recovery plan must stay in this worker recovery directory')
    if sha(plan_path) != plan_path.with_suffix('.sha256').read_text().strip():
        raise ValueError('Sealed recovery plan hash changed')
    plan = load(plan_path)
    if (plan['version'] != VERSION or plan['episode_id'] != EPISODE
            or (plan['start_step'], plan['max_steps'], plan['remaining_turns']) != (18, 24, 6)
            or (plan['prior_tokens_in'], plan['prior_tokens_out'], plan['prior_unknown_reserved']) != (107190, 5553, 81920)
            or plan['cumulative_tokens_remaining'] != 905337
            or plan['prior_api_requests'] != 22 or plan['prior_failed_turn_attempts'] != 2
            or plan['max_transport_attempts_per_turn'] != 4
            or plan['first_resumed_turn_new_attempts'] != 2 or plan['exact_vm_resume'] is not False
            or plan['recovery_cycle_amendment'] is not None
            or plan['prepared_predecessor_sha256'] != PREPARED_PREDECESSOR_SHA
            or plan['milestone_schedule_sha256'] != sha(HERE / 'MILESTONES.json')):
        raise ValueError('Reviewed recovery identity or original remaining budgets changed')
    amendment = load(HERE / 'SOURCE_AMENDMENT.json')
    if plan['code_sha256'] != amendment['code_sha256']:
        raise ValueError('Recovery is not sealed to the currently qualified source map')
    for name, digest in plan['code_sha256'].items():
        if code_sha(member(ROOT, name)) != digest:
            raise ValueError('Recovery code changed: ' + name)
    for name, digest in plan['immutable_sha256'].items():
        if sha(member(ROOT, name)) != digest:
            raise ValueError('Recovery source evidence changed: ' + name)
    if (plan['predecessor_plan_sha256'] != PREDECESSOR_SHA
            or plan['source_investigation_sha256'] != sha(REVIEW / 'INVESTIGATION.json')):
        raise ValueError('Latest continuation predecessor review differs')
    # Live ledger is checked before launch and by reviewed_ledger; after the
    # authorized claim it legitimately differs. Only predecessor evidence stays fixed.
    reviewed_predecessor(context)
    if sha(plan['assignment_path']) != plan['assignment_file_sha256']:
        raise ValueError('Original worker-02 assignment file changed')
    original = load(Path(plan['source_folder']) / 'RESULT_V2.json')['execution']
    if (plan['prior_wall_s'] != original['wall_s'] or plan['max_wall_s'] != 10800
            or plan['max_cumulative_tokens'] != 1100000
            or plan['remaining_wall_before_new_setup_s'] != 10800 - original['wall_s']
            or any(plan['window_accounting_carry_in'][k] != load(Path(plan['source_run']) / 'API_LEDGER.json')[k]
                   for k in COUNTERS)):
        raise ValueError('Original elapsed time or cumulative accounting changed')
    return plan


def reviewed_ledger(current, plan):
    episode_id = plan.get('episode_id', EPISODE)
    expected = load(Path(plan['_plan_path']).parent / 'LEDGER_BEFORE.json')
    if current != expected:
        raise ValueError('Campaign ledger changed since review; no automatic reset or re-review')
    if any(current['cells'][eid] != entry for eid, entry in plan['completed_ledger_entries'].items()):
        raise ValueError('Completed entries changed')
    if current['cells'][episode_id] != plan['original_ledger_entry']:
        raise ValueError('Only the exact reviewed infrastructure-NA entry can continue')
    value = copy.deepcopy(current)
    value['cells'][episode_id].update(status='pending_reviewed_continuation', recovery_plan=plan['_plan_path'])
    return value


def carry_ledger(plan):
    value = copy.deepcopy(plan['window_accounting_carry_in'])
    if any(type(value.get(k)) is not int or value[k] < 0 for k in COUNTERS):
        raise ValueError('Invalid cumulative study accounting')
    value['recovery_carry_in'] = dict(value, source_run=plan['source_run'], diagnostics_included=False)
    return value


def restore_workspace(sandbox, plan):
    if (plan.get('version') in ('hamza-muse-http404-turn2-v1','hamza-super-empty-turn20-v1','hamza-super053-crash-turn23-v1','hamza-muse-degraded-cda76-turn0-v1','hamza-super912f-memory-startup-v1')
            and plan.get('workspace_restore_policy') == 'reviewed-read-only-turns-v1'
            and plan['workspace_files'] == {}):
        return  # Both retained commands only read the immutable target; replay nothing.
    allowed=({'solve.py'} if plan.get('version')=='hamza-super-feedback-turn8-v1'
             else {'ghidra-decompiled.c'} if plan.get('version')=='hamza-muse-crash60-turn10-v1'
             else {'ghidra-decompiled.c','notes.txt'})
    if set(plan['workspace_files']) != allowed:
        raise ValueError('Only the two reviewed workspace files may be restored')
    for name, expected in plan['workspace_files'].items():
        content = (Path(plan['_plan_path']).parent / name).read_bytes()
        if len(content) != expected['bytes'] or hashlib.sha256(content).hexdigest() != expected['sha256']:
            raise ValueError('Saved workspace bytes changed')
        code = ("import base64,hashlib;from pathlib import Path;p=Path(" + repr('/work/' + name) + ");"
                "assert not p.exists() and not p.is_symlink();b=base64.b64decode(" + repr(base64.b64encode(content).decode()) +
                ");assert hashlib.sha256(b).hexdigest()==" + repr(expected['sha256']) +
                ";p.write_bytes(b);print(hashlib.sha256(p.read_bytes()).hexdigest())")
        result = sandbox.shell('python3 -c ' + shlex.quote(code), timeout=60)
        if result.returncode or result.timed_out or result.output.strip() != expected['sha256']:
            raise RuntimeError('Exact saved-file restoration failed; no model request permitted')


def configure(plan_path):
    plan = verify(plan_path)
    plan['_plan_path'] = str(Path(plan_path).resolve())
    from . import runner
    import tier1_emh_runtime
    previous_load, previous_assignment = runner.ledger_load, tier1_emh_runtime.run_assignment
    def ledger_load(rows):
        return reviewed_ledger(previous_load(rows), plan)
    def assignment(c, configuration, cell, **kwargs):
        if cell.episode_id != EPISODE:
            return previous_assignment(c, configuration, cell, **kwargs)
        verify(plan_path)
        from .recovery_runtime import run_assignment
        return run_assignment(c, configuration, cell, recovery=plan, **kwargs)
    runner.ledger_load = ledger_load
    tier1_emh_runtime.run_assignment = assignment
    return runner, plan


def write_resolution(plan, continued_result):
    value = load(continued_result)
    episode_id = plan.get('episode_id', EPISODE)
    if not value['execution']['resumed'] or value['assignment']['episode_id'] != episode_id:
        raise ValueError('Continued result must retain assignment and resumed label')
    if plan.get('version')=='hamza-super912f-memory-startup-v1':
        return write_new(Path(plan['_plan_path']).parent/'RESOLUTION.json',dict(version='reviewed-pre-model-startup-resolution-v1',
            episode_id=episode_id,source_result_existed=False,source_checkpoint_existed=False,source_interruption_preserved=True,
            source_memory_stop=plan['source_stop_path'],source_memory_stop_sha256=sha(plan['source_stop_path']),
            reviewed_initial_checkpoint=plan['checkpoint_path'],reviewed_initial_checkpoint_sha256=plan['source_checkpoint_sha256'],
            continued_result=str(continued_result),continued_result_sha256=sha(continued_result),
            recovery_plan=plan['_plan_path'],recovery_plan_sha256=sha(plan['_plan_path']),resumed=True,exact_vm_resume=False,
            requires_analysis_review=True,count_as_one_assignment=True,conservative_prior_wall_s=plan['prior_wall_s'],
            prior_wall_is_upper_bound_not_exact=True,carried_prior_api_requests=0,carried_unknown_reserved=0,
            source_completed_turns=0,maximum_total_turns=24,continued_outcome=value['execution']['outcome']))
    if plan.get('version') in ('hamza-muse-crash60-turn10-v1','hamza-super053-crash-turn23-v1'):
        # A host crash left no source result. Never fabricate an infrastructure
        # result or claim that a nonexistent source NA was replaced.
        return write_new(Path(plan['_plan_path']).parent/'RESOLUTION.json', dict(
            version='hamza-crash-checkpoint-resolution-v1',episode_id=episode_id,
            source_checkpoint=str(Path(plan['source_folder'])/'CHECKPOINT.json'),
            source_checkpoint_sha256=plan['source_checkpoint_sha256'],
            source_result_existed=False,source_interruption_preserved=True,
            continued_result=str(continued_result),continued_result_sha256=sha(continued_result),
            recovery_plan=plan['_plan_path'],recovery_plan_sha256=sha(plan['_plan_path']),
            resumed=True,exact_vm_resume=False,requires_analysis_review=True,
            count_as_one_assignment=True,source_completed_turns=plan['start_step'],maximum_total_turns=24,
            continued_outcome=value['execution']['outcome'],carried_unknown_reserved=20480,
            carried_prior_api_requests=plan['prior_api_requests'],conservative_prior_wall_s=plan['prior_wall_s'],
            original_exact_interrupted_wall_s=None,prior_failed_turn_attempts=1))
    write_new(Path(plan['_plan_path']).parent / 'RESOLUTION.json', dict(
        version='hamza-reviewed-continuation-resolution-v1', episode_id=episode_id,
        original_na=str(Path(plan['source_folder']) / 'RESULT_V2.json'),
        original_na_sha256=sha(Path(plan['source_folder']) / 'RESULT_V2.json'),
        continued_result=str(continued_result), continued_result_sha256=sha(continued_result),
        recovery_plan=plan['_plan_path'], recovery_plan_sha256=sha(plan['_plan_path']),
        resumed=True, original_na_replaced=False, exact_vm_resume=False, requires_analysis_review=True,
        count_as_one_assignment=True, continued_outcome=value['execution']['outcome'],
        source_completed_turns=plan.get('start_step', 18), maximum_total_turns=24,
        carried_unknown_reserved=plan.get('prior_unknown_reserved', 81920),
        carried_prior_api_requests=plan.get('prior_api_requests', 22),
        predecessor_resolution=plan.get('predecessor_resolution', str(Path(plan['_plan_path']).parent.parent / 'muse-partial-88557eb7-v2/RESOLUTION.json'))))


def main(review=None):
    # Share the proven Windows claims, gates and supervisor with separately sealed reviews.
    prepare_review = review.prepare if review else prepare
    verify_review = review.verify if review else verify
    configure_review = review.configure if review else configure
    default_review_plan = review.default_plan if review else default_plan
    reviewed_episode = review.EPISODE if review else EPISODE
    review_version = review.VERSION if review else VERSION
    worker_entry = review.ENTRY if review else 'portable.tier1_windows.recovery'
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ('prepare', 'check', 'run', 'worker'):
        mode.add_argument('--' + name, action='store_true')
    parser.add_argument('--plan', type=Path)
    parser.add_argument('--assignment', type=Path)
    parser.add_argument('--validation', type=Path)
    parser.add_argument('--require-qualified', action='store_true')
    parser.add_argument('--validate-startup', action='store_true', help='Offline actual worker startup through assignment/gates; never claim or execute an episode')
    parser.add_argument('--hours', type=float, default=18)
    parser.add_argument('--confirm')
    parser.add_argument('--max-episodes', type=int)
    args = parser.parse_args()
    bootstrap()
    context = Context.installed()
    context.verify()
    path = args.plan or Path(os.environ.get('TIER1_WINDOWS_RECOVERY_PLAN', str(default_review_plan(context))))
    if args.prepare:
        if not args.assignment or not args.validation:
            parser.error('--assignment and --validation required to prepare')
        plan = prepare_review(args.assignment.resolve(), args.validation, context=context, plan_path=path)
        print(f"SEALED: checkpoint{plan['start_step']} retained;{plan['remaining_turns']} turns remain; no workload launched.", flush=True)
        return
    plan = verify_review(path, context=context)
    if args.check:
        if args.require_qualified:
            from .qualify import require_gates
            require_gates(context)
        print(f"PASS: sealed reviewed recovery; {len(plan.get('completed_ledger_entries', {}))} completions preserved; qualification gates enforced at launch.", flush=True)
        return
    if not 4 <= args.hours <= 18:
        parser.error('Window must be4..18hours')
    assignment = (args.assignment or Path(os.environ.get('TIER1_WINDOWS_ASSIGNMENT', plan['assignment_path']))).resolve()
    if assignment != Path(plan['assignment_path']).resolve() or sha(assignment) != plan['assignment_file_sha256']:
        raise ValueError('Use the original sealed worker-02 assignment, never regenerate it')
    os.environ['TIER1_WINDOWS_ASSIGNMENT'] = str(assignment)
    os.environ['TIER1_WINDOWS_RECOVERY_PLAN'] = str(path.resolve())
    from .qualify import require_gates
    require_gates(context)
    from .pause_state import require_gate as require_pause_gate
    require_pause_gate()
    runner, plan = configure_review(path)
    if runner.ASSIGNMENT.resolve()!=assignment:
        raise ValueError('Runner captured another assignment before startup; no launch claim consumed')
    if args.validate_startup:
        projected=runner.ledger_load(load(context.assets/'MANIFEST_V2.json'))
        if projected['cells'][reviewed_episode]['status']!='pending_reviewed_continuation':
            raise ValueError('Reviewed target did not become exclusively claimable')
        if projected['assignment_sha256']!=plan['assignment_sha256']:
            raise ValueError('Actual worker startup assignment differs')
        print('PASS actual recovery startup: exact assignment, sealed evidence, gates and projected ledger; no claim/VM/API/study execution.',flush=True)
        return
    claim = path.parent / 'LAUNCH_CLAIM.json'
    if args.run:
        if args.confirm != f'RESUME REVIEWED PORTABLE WINDOW {args.hours:.2f}H':
            parser.error('Exact reviewed-window authorization required')
        with runner.rt.core.exclusive_lock(ROOT / 'data/pilot-harder/capability-v1/ACTIVE.lock'):
            if runner.base.screen.active_qemu():
                raise RuntimeError('A guest is active; preserve it')
            import shutil
            if shutil.disk_usage(ROOT).free < runner.MIN_DISK:
                raise RuntimeError('Need16GiB free before consuming the one-shot recovery')
            if (context.output / 'STOP_REQUESTED').exists():
                raise RuntimeError('Stop request retained; do not silently remove it')
            if runner.PACING.exists() and load(runner.PACING).get('in_flight'):
                raise RuntimeError('Unsettled shared request marker requires review')
            if sha(context.output / 'CAMPAIGN_LEDGER.json') != plan['initial_ledger_sha256']:
                raise ValueError('Original ledger changed before launch')
            if sha(context.output / 'EPISODE_INDEX.jsonl') != plan['initial_index_sha256']:
                raise ValueError('Completed result index changed before launch')
            write_new(claim, dict(version=review_version, plan_sha256=sha(path), supervisor_pid=os.getpid(),
                                  supervisor_process=windows_process_identity(os.getpid()),
                                  run_name=runner.RUN.name, hours=args.hours, assignment_sha256=plan['assignment_sha256']))
        return runner.supervise(args.hours, args.max_episodes, False, False,
                                worker_entry=worker_entry)
    value = load(claim)
    if (value['run_name'] != runner.RUN.name
            or value['hours'] != args.hours or value['plan_sha256'] != sha(path)
            or value['assignment_sha256'] != plan['assignment_sha256']):
        raise ValueError('Recovery worker requires its exact authorized one-shot supervisor')
    family = authorize_worker(value)
    write_new(path.parent / 'WORKER_CLAIM.json', dict(pid=os.getpid(), supervisor_pid=value['supervisor_pid'],
              run_name=runner.RUN.name, verified_process_family=family))
    runner.worker(args.hours, args.max_episodes, False, False, carry_in=carry_ledger(plan), reviewed_first=reviewed_episode)


if __name__ == '__main__':
    main()
