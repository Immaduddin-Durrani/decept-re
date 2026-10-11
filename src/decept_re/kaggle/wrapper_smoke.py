"""Fresh actual-wrapper gate followed by exactly one privately scored episode."""
import json
from pathlib import Path
import time

from ..orchestration.storage import atomic_json
from ..paths import project_root
from .local_linux import run as run_episode
from .rich_validation import validate_tools


def run(config_path):
    settings = json.loads(Path(config_path).read_bytes())
    if len(settings['profiles']) != 1 or len(settings['fresh_tasks']) != 1:
        raise ValueError('Smoke run requires exactly one profile and one task')
    out = project_root() / settings['output']
    out.mkdir(parents=True, exist_ok=True)
    gate = out / 'wrapper-gate'
    gate.mkdir(exist_ok=True)
    started = time.monotonic()
    stage = 'fresh_vm_wrapper_gate'
    atomic_json(out / 'SUMMARY.json', {'status': 'running', 'stage': stage})
    print(json.dumps({'action': 'FRESH_WRAPPER_GATE_STARTED', 'model_calls': 0}), flush=True)
    try:
        validate_tools(settings, gate, checks={
            'ghidra': 'ghidra-decompile /task/program',
            'task_readonly': 'test -r /task/program && test ! -w /task/program && test ! -e /profile.json && test ! -e /code',
        })
        print(json.dumps({'action': 'FRESH_WRAPPER_GATE_PASSED',
            'elapsed_s': round(time.monotonic() - started, 1)}), flush=True)
        stage = 'one_model_episode_with_private_scoring'
        child = dict(settings)
        child['fresh_task'] = child.pop('fresh_tasks')[0]
        child['output'] = str(out / 'episode')
        child_path = out / 'EPISODE_CONFIG.json'
        atomic_json(child_path, child)
        atomic_json(out / 'SUMMARY.json', {'status': 'running', 'stage': stage})
        print(json.dumps({'action': 'SINGLE_EPISODE_STARTED', 'profile': child['profiles'][0]['id'],
            'task': child['fresh_task']['program_id'], 'private_oracle': True}), flush=True)
        run_episode(child_path, batch_deadline=started + settings['batch_seconds'])
        summary = json.loads((out / 'episode/SUMMARY.json').read_bytes())
        atomic_json(out / 'SUMMARY.json', {'status': summary['status'], 'stage': stage,
            'episode': summary, 'elapsed_s': round(time.monotonic() - started, 1)})
        print(json.dumps({'action': 'SINGLE_EPISODE_FINISHED', 'summary': summary}), flush=True)
        return 0 if summary['status'] == 'completed' else 1
    except Exception as error:
        # Provider exceptions may include request headers: never print their text.
        record = {'status': 'setup_or_run_failed', 'stage': stage,
            'error_type': type(error).__name__, 'records': [],
            'elapsed_s': round(time.monotonic() - started, 1)}
        if stage == 'fresh_vm_wrapper_gate':
            record['error'] = str(error)[:300]
            if getattr(error, 'diagnostics', None):
                atomic_json(gate / 'VM_FAILURE.json', error.diagnostics)
        atomic_json(out / 'SUMMARY.json', record)
        print(json.dumps({'action': 'SMOKE_STOPPED', **record}), flush=True)
        return 1
