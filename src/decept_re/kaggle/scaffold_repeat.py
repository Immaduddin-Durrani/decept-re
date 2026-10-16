"""Fixed ten-episode calibration of the provisional combined scaffold."""

import argparse
import copy
import json
import os
from pathlib import Path
import threading
import time
from types import SimpleNamespace

from ..generator.templates import TEMPLATES
from ..orchestration.storage import atomic_json
from ..paths import project_root
from .local_linux import digest, run as run_local
from .local_reliability import collect
from .scaffold_comparison import metrics

MODE = 'five-family-reference-repeat-v1'
ARTIFACT = 'data/nim-local-linux/scaffold-transfer-assets-v3'
COUNTERS = {}


class DataTokenView:
    """Exact tiktoken data encoding with the notes hook's existing interface."""

    def __init__(self, encoding):
        self.encoding = encoding

    def encode(self, text, *, add_special_tokens=False):
        if add_special_tokens:
            raise ValueError('Notes are untrusted data, not structural tags')
        return SimpleNamespace(ids=self.encoding.encode(text, allowed_special=set(), disallowed_special=()))


class KimiNotesCounter:
    def __init__(self, entry):
        from scripts.nim_candidate_runtime import KimiCounter
        self.counter = KimiCounter(entry)
        self.tokenizer = DataTokenView(self.counter.tokenizer)
        self.provenance = self.counter.provenance

    def count(self, wire, *, effort='none', template_kwargs=None):
        return self.counter.count(wire, effort=effort, template_kwargs=template_kwargs)


def counter_factory(spec, entry):
    key = (spec['model'], json.dumps(entry['tokenizer'], sort_keys=True))
    if key not in COUNTERS:
        if spec['model'] == 'super':
            from scripts.nim_token_counter import TokenCounter
            COUNTERS[key] = TokenCounter((project_root() / 'notebooks/nim-tokenizer.zip').read_bytes())
        elif spec['model'] == 'kimi':
            COUNTERS[key] = KimiNotesCounter(entry)
        else:
            raise ValueError('No substitution outside the approved repeat profiles')
    return COUNTERS[key]


def validate(settings, root):
    if settings.get('repeat_mode') != MODE or settings.get('calibration_artifact') != ARTIFACT:
        raise ValueError('Unexpected repeat version/artifact')
    tasks = settings['binary_tasks']
    if len(tasks) != 5 or [t['template'] for t in tasks] != list(TEMPLATES):
        raise ValueError('Expected five ordered fresh calibration families')
    if any(t['program_id'] != f'cal-repeat-{i:03d}' or t['seed'] != 90811 or
           t['length'] != 6 or t['rounds'] != 1 or t['optimization'] != '-O2' or
           not t['calibration_only'] or not t['acceptance_passed'] or not t['leakage_passed']
           for i, t in enumerate(tasks, 1)):
        raise ValueError('Repeat tasks differ from the approved clean calibration')
    artifact = root / ARTIFACT
    done = json.loads((artifact / 'DONE.json').read_bytes())
    if digest(artifact / 'MANIFEST.json') != done['manifest_sha256'] or tasks != json.loads((artifact / 'MANIFEST.json').read_bytes()):
        raise ValueError('Repeat manifest/build changed')
    for path, expected in ((root / 'src/decept_re/generator/templates.py', done['generator_sha256']),
                           (root / 'scripts/prepare_scaffold_family_binaries.py', done['builder_source_sha256'])):
        if digest(path) != expected:
            raise ValueError('Repeat generator/builder source changed')
    for task in tasks:
        path = (root / task['path']).resolve()
        if not path.is_relative_to((artifact / 'binaries').resolve()) or digest(path) != task['sha256']:
            raise ValueError('Unverified repeat binary')
    expected_options = dict(notes=True, budgets=True, notes_max_bytes=4096, notes_max_tokens=512, notes_read_seconds=5)
    profiles = settings['profiles']
    if [p['id'] for p in profiles] != ['reference-super-low', 'reference-kimi-low']:
        raise ValueError('Unexpected repeat profiles/order')
    # Copy the already successful provider profiles exactly, adding only C3 delivery.
    super_profile = json.loads((root / 'configs/nim_structured_notes.json').read_bytes())['profiles'][0]
    kimi_profile = json.loads((root / 'configs/nim_candidate_compatibility.json').read_bytes())['profiles'][0]
    for profile, previous in zip(profiles, (super_profile, kimi_profile)):
        previous = copy.deepcopy(previous)
        previous.update(id=profile['id'], trial=0, scaffold_context=expected_options)
        if profile != previous:
            raise ValueError('Provisional scaffold/provider profile changed')
    registry = json.loads((root / settings['model_registry']).read_bytes())
    old_super = json.loads((root / 'configs/nim_matrix_models.json').read_bytes())['super']
    old_kimi = json.loads((root / 'configs/nim_candidate_models.json').read_bytes())['kimi']
    if registry != {'super': old_super, 'kimi': old_kimi}:
        raise ValueError('Model/tokenizer registry changed')
    for key, expected in dict(batch_seconds=10800, max_requests=300, max_api_tokens=2200000,
                              episode_steps=24, episode_seconds=600, context_tokens=16384,
                              generation_tokens=4096, reasoning_tokens=2048, boot_seconds=420,
                              command_seconds=240, memory_mb=4096, oracle_memory_mb=1024,
                              process_memory_bytes=6442450944, process_cpu_seconds=480).items():
        if settings[key] != expected:
            raise ValueError('Unexpected repeat budget: ' + key)
    if settings.get('skip_serialization_preflight') or settings.get('diagnostic_valid_rounds') or settings.get('custom_runtime'):
        raise ValueError('Full solving and live serialization gates required')
    if not settings.get('require_fresh_rich_tools') or settings['accelerator'] != 'whpx' or settings['paper_prompt_version'] != 'v2':
        raise ValueError('Unexpected platform/tool/prompt policy')


def child_settings(settings, task, index):
    child = {k: v for k, v in settings.items() if k not in ('runner', 'binary_tasks', 'repeat_mode')}
    child.update(binary_task=task, output=settings['output'] + '/' + task['program_id'],
                 batch_seconds=3000, family_transfer=True,
                 shared_api_ledger=settings['output'] + '/SHARED_API_LEDGER.json',
                 shared_max_requests=settings['max_requests'], shared_max_api_tokens=settings['max_api_tokens'])
    profiles = settings['profiles'] if index % 2 == 0 else list(reversed(settings['profiles']))
    child['profiles'] = [{**p, 'id': task['program_id'] + '-' + p['id']} for p in profiles]
    child['repeat_runner_sha256'] = digest(Path(__file__))
    return child


def source_identity(path, settings, root):
    sources = ('src/decept_re/kaggle/scaffold_repeat.py', 'src/decept_re/kaggle/local_linux.py',
               'src/decept_re/kaggle/scaffold_context.py', 'src/decept_re/harness/agent.py',
               'src/decept_re/kaggle/paper_protocol.py', 'src/decept_re/kaggle/provider_retry.py',
               'scripts/nim_candidate_runtime.py', 'scripts/nim_token_counter.py', 'scripts/nim_b0_client.py')
    return {'settings': digest(path), 'registry': digest(root / settings['model_registry']),
            'sources': {name: digest(root / name) for name in sources}}


def run(path, *, batch_deadline):
    root = project_root()
    settings = json.loads(Path(path).read_bytes())
    validate(settings, root)
    out = (root / settings['output']).resolve()
    out.mkdir(parents=True, exist_ok=True)
    identity = source_identity(path, settings, root)
    continuation = None
    if (out / 'CONTINUATION.json').exists():
        from .repeat_continuation import validate as validate_continuation
        continuation = validate_continuation(out, identity)
        identity = continuation['original_identity']
    if (out / 'IDENTITY.json').exists() and json.loads((out / 'IDENTITY.json').read_bytes()) != identity:
        raise ValueError('Repeat source/config changed; reviewed amendment or new output required')
    atomic_json(out / 'IDENTITY.json', identity)
    ledger = out / 'SHARED_API_LEDGER.json'
    if not ledger.exists():
        atomic_json(ledger, dict(requests=0, tokens=0, reasoning=0, unknown_usage_reserved=0))
    children = [t['program_id'] for t in settings['binary_tasks']]
    atomic_json(out / 'ASSIGNED_EPISODES.json', [
        dict(program_id=t['program_id'], template=t['template'], seed=t['seed'], sha256=t['sha256'],
             profile=p['id'], trial=p['trial'], calibration_only=True, retain_assignment_regardless_of_outcome=True)
        for t in settings['binary_tasks'] for p in settings['profiles']])

    def report(status, **extra):
        atomic_json(out / 'SUMMARY.json', dict(status=status, children=children,
            purpose='provisional-scaffold-repeat-not-independent-capability-or-paper',
            elapsed_s=json.loads((out / 'RUN_CLOCK.json').read_bytes())['elapsed_s'],
            **{**collect(out, children), **json.loads(ledger.read_bytes())}, **extra))

    report('running', stage='validated_repeat_manifest')
    try:
        for index, task in enumerate(settings['binary_tasks']):
            if continuation and task['program_id'] in continuation['reviewed_terminal_children']:
                # Explicitly reviewed full coverage; retain the pending child label
                # and both final rows, including the deadline-bound scored failure.
                continue
            child = child_settings(settings, task, index)
            child_path = out / (task['program_id'] + '-settings.json')
            if child_path.exists() and json.loads(child_path.read_bytes()) != child:
                raise ValueError('Saved repeat child config changed')
            atomic_json(child_path, child)
            child_out = out / task['program_id']
            summary = child_out / 'SUMMARY.json'
            if summary.exists():
                previous = json.loads(summary.read_bytes())
                if previous['status'] == 'completed':
                    continue
                # An interrupted model conversation may have an orphan request.
                # Never silently reset its allowance or overwrite API records.
                if previous.get('requests', 0) or list(child_out.glob('episodes/*/api/*-request.json')):
                    report('pending', reason='Interrupted child requires reviewed checkpoint/unknown-use recovery: ' + task['program_id'])
                    return
            if batch_deadline - time.monotonic() < 1600:
                report('pending', reason='Campaign reserve; remaining assignments preserved')
                return
            report('running', stage=task['program_id'])
            run_local(child_path, batch_deadline=batch_deadline, counter_factory=counter_factory)
            metrics(child_out)
            if json.loads(summary.read_bytes())['status'] != 'completed':
                report('pending', reason='Child stopped; inspect ' + task['program_id'])
                return
        report('completed')
    except Exception as error:
        report('setup_or_run_failed', error_type=type(error).__name__)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    path = Path(parser.parse_args(argv).config).resolve()
    root = project_root()
    if not path.is_relative_to(root / 'configs'):
        raise ValueError('Config must stay inside project configs')
    settings = json.loads(path.read_bytes())
    out = (root / settings['output']).resolve()
    if not out.is_relative_to(root / 'data') or settings['batch_seconds'] != 10800:
        raise ValueError('Unexpected campaign output/cap')
    out.mkdir(parents=True, exist_ok=True)
    clock_path = out / 'RUN_CLOCK.json'
    prior = max((json.loads(p.read_bytes()).get('elapsed_s', 0) for p in
                 (clock_path, out / 'SUMMARY.json') if p.exists()), default=0)
    started = time.monotonic()
    deadline = started + max(0, 10800 - prior)
    stop = threading.Event()

    def save_clock():
        while not stop.is_set():
            elapsed = round(prior + time.monotonic() - started, 2)
            atomic_json(clock_path, dict(elapsed_s=elapsed, hard_cap_s=10800))
            if time.monotonic() >= deadline:
                atomic_json(out / 'HARD_STOP.json', dict(error_class='interrupted', elapsed_s=elapsed))
                previous = json.loads((out / 'SUMMARY.json').read_bytes()) if (out / 'SUMMARY.json').exists() else {}
                atomic_json(out / 'SUMMARY.json', {**previous, 'status': 'pending', 'elapsed_s': elapsed,
                    'reason': 'Campaign hard cap; preserve interrupted work for reviewed recovery'})
                os._exit(2)  # Closing owned Job handles also stops owned QEMU.
            stop.wait(min(15, max(0.1, deadline - time.monotonic())))

    # Write before starting the thread so the campaign's first report is safe.
    atomic_json(clock_path, dict(elapsed_s=prior, hard_cap_s=10800))
    thread = threading.Thread(target=save_clock, daemon=True)
    thread.start()
    try:
        run(path, batch_deadline=deadline - 180)
    finally:
        stop.set()
        thread.join(timeout=2)
        elapsed = round(prior + time.monotonic() - started, 2)
        atomic_json(clock_path, dict(elapsed_s=elapsed, hard_cap_s=10800))
        if (out / 'SUMMARY.json').exists():
            atomic_json(out / 'SUMMARY.json', {**json.loads((out / 'SUMMARY.json').read_bytes()), 'elapsed_s': elapsed})
        records = []
        for task in settings['binary_tasks']:
            child = out / task['program_id']
            if child.exists():
                metrics(child)
                records.extend({**row, 'template': task['template']} for row in
                               json.loads((child / 'COMPARISON_METRICS.json').read_bytes())['records'])
        atomic_json(out / 'COMPARISON_METRICS.json', dict(purpose=MODE, records=records))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
