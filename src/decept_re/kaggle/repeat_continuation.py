"""Reviewed six-final/four-unattempted continuation; no failed episode rescue."""

import json
from pathlib import Path

from ..orchestration.storage import atomic_json, read_results
from .local_linux import digest

VERSION = 'reference-repeat-continuation-v1'
CHANGED_SOURCES = {'src/decept_re/kaggle/provider_retry.py',
                   'src/decept_re/kaggle/scaffold_repeat.py'}
ERROR = 'cal-repeat-003/episodes/cal-repeat-003-reference-kimi-low/api/004-c842ea838ebb77cf-error.json'


def inventory(out):
    """Freeze final results plus the original request/checkpoint/source evidence."""
    paths = [out / 'ASSIGNED_EPISODES.json', out / 'SOURCE_SNAPSHOT.zip']
    for child in ('cal-repeat-001', 'cal-repeat-002', 'cal-repeat-003'):
        folder = out / child
        paths.extend(folder / name for name in ('results.jsonl', 'MANIFEST.json', 'IDENTITY.json', 'SETTINGS.json'))
        paths.extend(path for path in folder.rglob('*') if path.is_file() and (
            '/api/' in path.as_posix() or '/checkpoints/' in path.as_posix() or
            '/transcripts/' in path.as_posix()))
    return {str(path.relative_to(out)).replace('\\', '/'): digest(path) for path in sorted(set(paths))}


def coverage(out):
    assignments = json.loads((out / 'ASSIGNED_EPISODES.json').read_bytes())
    expected = {(f'cal-repeat-{i:03d}', p) for i in range(1, 6)
                for p in ('reference-super-low', 'reference-kimi-low')}
    if len(assignments) != 10 or {(r['program_id'], r['profile']) for r in assignments} != expected:
        raise ValueError('Continuation must retain all ten original assignments')
    rows = []
    for i in range(1, 4):
        folder = out / f'cal-repeat-{i:03d}'
        results = read_results(folder / 'results.jsonl')
        manifest = json.loads((folder / 'MANIFEST.json').read_bytes())
        if len(results) != 2 or {r.episode_id for r in results} != {r['episode_id'] for r in manifest}:
            raise ValueError('Recorded child does not cover both original episodes')
        if any(r.resumed or r.termination_reason == 'infra_error' for r in results):
            raise ValueError('This reviewed continuation requires six final recorded attempts')
        rows.extend(results)
    if sum(r.outcome is True for r in rows) != 4 or not any(
        r.episode_id == 'c842ea838ebb77cf' and r.termination_reason == 'budget_time' for r in rows):
        raise ValueError('Saved results differ from the reviewed partial repeat')
    for i in (4, 5):
        folder = out / f'cal-repeat-{i:03d}'
        if folder.exists():
            raise ValueError('Unattempted child already exists; review before continuation')
    error = json.loads((out / ERROR).read_bytes())
    if error.get('stop_class') != 'budget_time' or error.get('usage_unknown') is not True:
        raise ValueError('Final unknown request evidence does not match review')
    return rows


def prepare(out, active_identity):
    """Journal two ledger writes with roll-forward recovery, never invent actual usage."""
    plan_path = out / 'CONTINUATION.json'
    if plan_path.exists():
        return validate(out, active_identity, before_launch=True)
    rows = coverage(out)
    original = json.loads((out / 'IDENTITY.json').read_bytes())
    if any(active_identity[k] != original[k] for k in ('settings', 'registry')):
        raise ValueError('Repeat settings/model pins changed')
    changed = {key for key in original['sources'] if original['sources'][key] != active_identity['sources'].get(key)}
    if not changed or not changed <= CHANGED_SOURCES or set(active_identity['sources']) != set(original['sources']):
        raise ValueError('Only reviewed retry/supervisor source corrections are allowed')
    ledger_paths = ('SHARED_API_LEDGER.json', 'cal-repeat-003/API_LEDGER.json')
    journal_path = out / 'DEADLINE_ACCOUNTING.json'
    if journal_path.exists():
        journal = json.loads(journal_path.read_bytes())
    else:
        ledgers = {}
        for name in ledger_paths:
            before = json.loads((out / name).read_bytes())
            if before.get('unknown_usage_reserved') != 32768:
                raise ValueError('Unexpected prior unknown reserve; no automatic adjustment')
            after = {**before, 'unknown_usage_reserved': 49152}
            ledgers[name] = dict(before=before, after=after)
        if ledgers['SHARED_API_LEDGER.json']['before']['requests'] != 80 or ledgers['SHARED_API_LEDGER.json']['before']['tokens'] != 396037:
            raise ValueError('Repeat spending differs from saved review')
        journal = dict(version=VERSION, evidence=ERROR, evidence_sha256=digest(out / ERROR),
                       additional_unknown_tokens=16384, actual_usage='unknown; reported tokens unchanged',
                       ledgers=ledgers, status='prepared')
        atomic_json(journal_path, journal)
    if (journal['version'] != VERSION or journal['evidence_sha256'] != digest(out / ERROR) or
            set(journal['ledgers']) != set(ledger_paths) or journal['additional_unknown_tokens'] != 16384):
        raise ValueError('Accounting journal identity mismatch')
    for name in ledger_paths:
        values = journal['ledgers'][name]
        if values['after'] != {**values['before'], 'unknown_usage_reserved': values['before']['unknown_usage_reserved'] + 16384}:
            raise ValueError('Accounting journal would change actual usage')
        current = json.loads((out / name).read_bytes())
        if current not in (values['before'], values['after']):
            raise ValueError('Ledger changed during reviewed accounting correction')
        atomic_json(out / name, values['after'])
    atomic_json(journal_path, {**journal, 'status': 'applied'})
    plan = dict(version=VERSION, original_identity=original, active_identity=active_identity,
                continuation_source_sha256=digest(Path(__file__)),
                frozen_evidence=inventory(out), final_episode_ids=[r.episode_id for r in rows],
                reviewed_terminal_children=['cal-repeat-001', 'cal-repeat-002', 'cal-repeat-003'],
                unattempted_children=['cal-repeat-004', 'cal-repeat-005'],
                completed_results_rewritten=False, original_caps_retained=True,
                before_clock=json.loads((out / 'RUN_CLOCK.json').read_bytes()),
                journal_sha256=digest(journal_path))
    atomic_json(plan_path, plan)
    return validate(out, active_identity, before_launch=True)


def validate(out, active_identity, *, before_launch=False):
    plan = json.loads((out / 'CONTINUATION.json').read_bytes())
    if (plan['version'] != VERSION or plan['active_identity'] != active_identity or
            plan['continuation_source_sha256'] != digest(Path(__file__)) or
            plan['original_identity'] != json.loads((out / 'IDENTITY.json').read_bytes()) or
            plan['journal_sha256'] != digest(out / 'DEADLINE_ACCOUNTING.json')):
        raise ValueError('Reviewed continuation source/config/journal changed')
    for name, expected in plan['frozen_evidence'].items():
        path = (out / name).resolve()
        if not path.is_relative_to(out.resolve()) or digest(path) != expected:
            raise ValueError('Final recorded evidence changed')
    if before_launch:
        for name in plan['unattempted_children']:
            if (out / name).exists():
                raise ValueError('Continuation already attempted; review before restarting')
        journal = json.loads((out / 'DEADLINE_ACCOUNTING.json').read_bytes())
        for name, values in journal['ledgers'].items():
            if json.loads((out / name).read_bytes()) != values['after']:
                raise ValueError('Spending changed since reviewed correction')
    return plan
