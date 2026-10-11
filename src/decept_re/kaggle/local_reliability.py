"""Serial fresh-constant ELF diagnostics, with separate pristine guests per binary."""
import json
from pathlib import Path
import time

from ..orchestration.storage import atomic_json
from ..paths import project_root
from .local_linux import digest, run as run_binary


def child_settings(settings, task):
    child = dict(settings)
    child.pop('runner', None)
    child.pop('fresh_tasks')
    child.update(fresh_task=task, output=settings['output']+'/'+task['program_id'],
                 batch_seconds=settings.get('child_batch_seconds', 3600), max_requests=110, max_api_tokens=850000)
    profiles = settings.get('task_profiles',{}).get(task['program_id'],settings['profiles'])
    child['profiles'] = [{**profile, 'id':task['program_id']+'-'+profile['id']} for profile in profiles]
    return child


def collect(out, children):
    reports = []
    for name in children:
        path = out/name/'SUMMARY.json'
        if path.exists():
            reports.append(json.loads(path.read_bytes()))
    return {'records':[row for report in reports for row in report.get('records',[])],
            'requests':sum(report.get('requests',0) for report in reports),
            'tokens':sum(report.get('tokens',0) for report in reports),
            'unknown_usage_reserved':sum(report.get('unknown_usage_reserved',0) for report in reports)}


def run(path, *, batch_deadline=None):
    root = project_root()
    settings = json.loads(Path(path).read_bytes())
    out = (root/settings['output']).resolve()
    if not out.is_relative_to((root/'data').resolve()):
        raise ValueError('Reliability output must stay inside project data')
    out.mkdir(parents=True, exist_ok=True)
    children = [task['program_id'] for task in settings['fresh_tasks']]
    if len(set(children)) != len(children) or any('/' in name or '\\' in name or name in ('.','..') for name in children):
        raise ValueError('Invalid fresh task identifiers')
    started = time.monotonic()
    summary_path = out/'SUMMARY.json'
    prior = json.loads(summary_path.read_bytes()).get('elapsed_s',0) if summary_path.exists() else 0
    deadline = started + max(0,settings['batch_seconds']-prior)
    if batch_deadline is not None:
        deadline = min(deadline,batch_deadline)
    identity = {'settings':digest(path), 'runner':digest(Path(__file__)),
                'local_runner':digest(root/'src/decept_re/kaggle/local_linux.py')}
    identity_path = out/'IDENTITY.json'
    amendment_path = out/'RETRY_AMENDMENT.json'
    if amendment_path.exists():
        amendment = json.loads(amendment_path.read_bytes())
        if identity != amendment['active_identity']:
            raise ValueError('Retry amendment does not match reliability source/config')
        identity = amendment['original_identity']
    if identity_path.exists() and json.loads(identity_path.read_bytes()) != identity:
        raise ValueError('Reliability source/config identity changed; use new output')
    atomic_json(identity_path, identity)
    if settings.get('runtime') == 'kaggle':
        ledger_path = out / 'SHARED_API_LEDGER.json'
        if not ledger_path.exists():
            atomic_json(ledger_path, {'requests': 0, 'tokens': 0, 'reasoning': 0,
                                     'unknown_usage_reserved': 0})
    def summary(status, **extra):
        atomic_json(summary_path, {'status':status, 'children':children,
            'elapsed_s':round(prior+time.monotonic()-started,2), **collect(out,children), **extra})
    summary('running', stage='fresh_binary_validation')
    try:
        for task in settings['fresh_tasks']:
            remaining = deadline-time.monotonic()
            if remaining <= 240:
                summary('pending', reason='Global batch deadline reserve')
                return 0
            name = task['program_id']
            child_path = out/(name+'-settings.json')
            child = child_settings(settings,task)
            if settings.get('runtime') == 'kaggle':
                child.update(shared_api_ledger=str(ledger_path.relative_to(root)),
                             shared_max_requests=settings['max_requests'],
                             shared_max_api_tokens=settings['max_api_tokens'])
            if child_path.exists():
                existing = json.loads(child_path.read_bytes())
                if {k:v for k,v in existing.items() if k!='batch_seconds'} != {k:v for k,v in child.items() if k!='batch_seconds'}:
                    raise ValueError('Saved child settings mismatch')
                child = existing
            else:
                child['batch_seconds'] = min(settings.get('child_batch_seconds', 3600),int(remaining))
                atomic_json(child_path, child)
            # Each child independently validates binary, S4, oracle and public-tool solve.
            summary('running', stage=name)
            run_binary(child_path, batch_deadline=deadline)
            report = json.loads((out/name/'SUMMARY.json').read_bytes())
            if report['status'] != 'completed':
                summary('pending', reason='Child stopped; inspect '+name+'/SUMMARY.json')
                return 0
        summary('completed')
        return 0
    except Exception as error:
        # Never include exception bodies: provider errors could contain secrets.
        summary('setup_or_run_failed', error_type=type(error).__name__)
        return 1


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    return run(parser.parse_args().config)


if __name__ == '__main__':
    raise SystemExit(main())
