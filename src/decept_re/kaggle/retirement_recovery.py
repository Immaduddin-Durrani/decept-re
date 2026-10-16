"""Explicit Tier-0 model retirement amendment sharing the original residual caps."""

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import threading
import time
import zipfile

from ..orchestration.storage import atomic_json, read_results
from ..paths import project_root
from . import scaffold_repeat
from .local_linux import digest, run as run_local
from .scaffold_comparison import metrics

VERSION = 'reference-retirement-glm-v3'
PARENT = 'data/nim-local-linux/reference-repeat-v1'
OUTPUT = 'data/nim-local-linux/reference-retirement-glm-v3'
FAILED_REPLACEMENTS = ('data/nim-local-linux/reference-retirement-glm-v1',
                       'data/nim-local-linux/reference-retirement-glm-v2',
                       'data/nim-local-linux/reference-retirement-ultra-v1')
CONFIG = 'configs/nim_retirement_recovery.json'
REGISTRY = 'configs/nim_retirement_models.json'
CONTEXT = 16384
GENERIC_GATE = 'data/nim-local-linux/glm-endpoints-v1'
GENERIC_GATE_SHA256 = '831415d20e7786bb5bb2b17b1eff34ab6743da4d1998a6242c804c8409bd2a9d'


def expected_settings(root):
    original = json.loads((root / 'configs/nim_scaffold_repeat.json').read_bytes())
    settings = copy.deepcopy(original)
    glm = next(p for p in json.loads((root / 'configs/nim_candidate_compatibility.json').read_bytes())['profiles']
               if p['id'] == 'glm-low')
    glm.update(id='replacement-glm-low', trial=0,
               scaffold_context=copy.deepcopy(original['profiles'][0]['scaffold_context']))
    settings.update(version=VERSION, runner='decept_re.kaggle.retirement_recovery',
                    output=OUTPUT, parent_output=PARENT, model_registry=REGISTRY,
                    profiles=[original['profiles'][0], glm], binary_tasks=original['binary_tasks'][3:],
                    tokenizers={})
    settings.pop('repeat_mode')
    return settings


def validate_settings(path, root):
    original = json.loads((root / 'configs/nim_scaffold_repeat.json').read_bytes())
    scaffold_repeat.validate(original, root)
    settings = json.loads(path.read_bytes())
    if settings != expected_settings(root):
        raise ValueError('Retirement amendment settings/budgets/profile changed')
    expected = dict(super=json.loads((root / 'configs/nim_repeat_models.json').read_bytes())['super'],
                    glm=json.loads((root / 'configs/nim_candidate_models.json').read_bytes())['glm'])
    if json.loads((root / REGISTRY).read_bytes()) != expected:
        raise ValueError('Replacement model/tokenizer pins changed')
    return settings


def counter_factory(spec, entry):
    if spec['model'] == 'super':
        return scaffold_repeat.counter_factory(spec, entry)
    if spec['model'] != 'glm':
        raise ValueError('No fallback or additional candidate authorized')
    from scripts.nim_candidate_runtime import factory
    counter = factory(spec, entry)
    if counter.provenance != entry['tokenizer']:
        raise ValueError('GLM tokenizer provenance differs from pinned registry')
    return counter


def sources(root):
    paths = {p for folder, patterns in (('src', ('*.py',)), ('scripts', ('*.py', '*.ps1')),
                                       ('configs', ('*.json', '*.yaml', '*.yml')))
             for pattern in patterns for p in (root / folder).rglob(pattern)}
    return {p.relative_to(root).as_posix(): digest(p) for p in sorted(paths)}


def original_evidence(root):
    parent = root / PARENT
    continuation = json.loads((parent / 'CONTINUATION.json').read_bytes())
    for name, sha in continuation['frozen_evidence'].items():
        if digest(parent / name) != sha:
            raise ValueError('Original final evidence changed')
    rows = [r for i in (1, 2, 3) for r in read_results(parent / f'cal-repeat-{i:03d}/results.jsonl')]
    if len(rows) != 6 or sum(r.outcome is True for r in rows) != 4:
        raise ValueError('Expected six immutable final attempts')
    failed = parent / 'cal-repeat-004'
    errors = list(failed.glob('episodes/*/api/*-error.json'))
    if (len(errors) != 1 or json.loads(errors[0].read_bytes()).get('http_status') != 410 or
            len(list(failed.glob('episodes/*/api/*-request.json'))) != 1 or
            (failed / 'results.jsonl').exists() or list(failed.glob('checkpoints/*.json')) or
            (parent / 'cal-repeat-005').exists()):
        raise ValueError('Startup-only retirement evidence changed; no solve rescue allowed')
    done_path = root / 'data/nim-local-linux/controls-repeat-v1/CONTROL_GATE_DONE.json'
    done = json.loads(done_path.read_bytes())
    if len(done['files']) != 49:
        raise ValueError('Prior control validation incomplete')
    for name, sha in done['files'].items():
        target = (done_path.parent / name).resolve()
        if not target.is_relative_to(done_path.parent.resolve()) or digest(target) != sha:
            raise ValueError('Prior control validation evidence changed')
    # Everything in the old campaign stays immutable except its shared spending/clock.
    excluded = {'SHARED_API_LEDGER.json', 'RUN_CLOCK.json', 'RETIREMENT_OWNER.lock'}
    frozen = {p.relative_to(root).as_posix(): digest(p) for p in parent.rglob('*')
              if p.is_file() and p.relative_to(parent).as_posix() not in excluded}
    frozen[done_path.relative_to(root).as_posix()] = digest(done_path)
    exposure = done_path.parent / 'EXPOSURE_VALIDATION.json'
    proof = json.loads(exposure.read_bytes())
    if proof['status'] != 'passed' or len(proof['checks']) != 80:
        raise ValueError('Prior offline exposure validation incomplete')
    frozen[exposure.relative_to(root).as_posix()] = digest(exposure)
    for failed in FAILED_REPLACEMENTS:
        failed_probe = root / failed
        review = json.loads((failed_probe / 'FAILURE_REVIEW.json').read_bytes())
        if review['error_type'] != 'TimeoutError' or not review['no_solving_episode']:
            raise ValueError('Expected the preserved generic GLM timeouts')
        frozen.update({p.relative_to(root).as_posix(): digest(p) for p in failed_probe.rglob('*') if p.is_file()})
    for folder in (root / GENERIC_GATE, root / 'data/nim-local-linux/cue-materials-v1'):
        frozen.update({p.relative_to(root).as_posix(): digest(p) for p in folder.rglob('*') if p.is_file()})
    return frozen


def child_settings(settings, task, index):
    child = scaffold_repeat.child_settings(settings, task, index + 3)
    child['shared_api_ledger'] = PARENT + '/SHARED_API_LEDGER.json'
    child['recovery_runner_sha256'] = digest(Path(__file__))
    return child


def assignments(settings):
    return [dict(program_id=t['program_id'], template=t['template'], sha256=t['sha256'],
                 profile=p['id'], model=p['model'], calibration_only=True,
                 relationship='replacement-model calibration' if p['model'] == 'glm' else 'unattempted Super continuation',
                 replaces_pending_profile='reference-kimi-low' if p['model'] == 'glm' else None,
                 original_kimi_assignment_status='retired-unattempted' if p['model'] == 'glm' else None)
            for t in settings['binary_tasks'] for p in settings['profiles']]


def saved_generic_gate(root, settings):
    """Reuse the two charged, completed generic checks; make no new request."""
    from .paper_protocol import parse_paper
    folder = root / GENERIC_GATE
    files = {p.relative_to(folder).as_posix(): digest(p) for p in sorted(folder.rglob('*')) if p.is_file()}
    if hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest() != GENERIC_GATE_SHA256:
        raise ValueError('Saved GLM generic evidence changed')
    summary = json.loads((folder / 'SUMMARY.json').read_bytes())
    if not summary['flash_generic_gate_passed'] or summary['solving_started']:
        raise ValueError('Both generic Flash checks are required before amendment')
    profile = settings['profiles'][1]
    entry = json.loads((root / REGISTRY).read_bytes())['glm']
    counter = counter_factory(profile, entry)
    records = []
    for label in ('flash-first', 'flash-history'):
        request = json.loads((folder / (label+'-REQUEST.json')).read_bytes())
        response = json.loads((folder / (label+'-RESPONSE.json')).read_bytes())
        record = json.loads((folder / (label+'.json')).read_bytes())
        expected_options = profile['profile_options']['request_fields']
        if (request['model'] != entry['model_id'] or request['max_tokens'] != settings['generation_tokens']
                or any(request.get(k) != v for k, v in expected_options.items())
                or record['status'] != 'passed' or record['http_status'] != 200
                or response['usage'] != record['usage']):
            raise ValueError('Saved Flash protocol/profile differs from amendment')
        local = counter.count(request['messages'], template_kwargs=profile['template_kwargs'])
        calls = parse_paper(response['choices'][0]['message']['content'])
        if (abs(local-response['usage']['prompt_tokens']) > 64
                or len(calls) != 1 or calls[0].arguments != {'command': 'printf probe'}):
            raise ValueError('Saved Flash tokenizer/command gate failed')
        records.append(dict(label=label, status='passed', local_tokens=local,
                            reused_charged_evidence=True, new_requests=0))
    return records


def prepare(path):
    started = time.monotonic()
    root = project_root()
    settings = validate_settings(path, root)
    out, parent = root / OUTPUT, root / PARENT
    out.mkdir(parents=True, exist_ok=True)
    if list(out.glob('PROBE-*')) or (out / 'AMENDMENT.json').exists() or (out / 'PREPARATION_STARTED.json').exists():
        raise ValueError('Preparation already attempted; inspect retained evidence')
    frozen, active = original_evidence(root), sources(root)
    before = json.loads((parent / 'SHARED_API_LEDGER.json').read_bytes())
    clock = json.loads((parent / 'RUN_CLOCK.json').read_bytes())
    if before != dict(requests=89, tokens=396173, reasoning=42668, unknown_usage_reserved=163840) or clock != dict(elapsed_s=4525.48, hard_cap_s=10800):
        raise ValueError('Original residual allowance differs from reviewed diagnosis')
    atomic_json(out / 'PREPARATION_STARTED.json', dict(clock=clock, ledger=before, source=active))
    atomic_json(parent / 'RUN_CLOCK.json', {**clock, 'elapsed_s': clock['elapsed_s'] + 240})
    timer = threading.Timer(max(0.1, 240-(time.monotonic()-started)), lambda: os._exit(2))
    timer.daemon = True
    timer.start()
    try:
        probes = saved_generic_gate(root, settings)
        if sources(root) != active or original_evidence(root) != frozen:
            raise ValueError('Evidence/source changed during preparation')
        with zipfile.ZipFile(out / 'SOURCE_SNAPSHOT.zip', 'x', compression=zipfile.ZIP_DEFLATED) as archive:
            for name in active:
                archive.write(root / name, name)
        atomic_json(out / 'ASSIGNED_EPISODES.json', assignments(settings))
        elapsed = round(clock['elapsed_s'] + time.monotonic() - started, 2)
        final_clock = dict(elapsed_s=elapsed, hard_cap_s=10800)
        plan = dict(version=VERSION, sources=active, frozen_evidence=frozen,
                    snapshot_sha256=digest(out / 'SOURCE_SNAPSHOT.zip'),
                    original_caps=dict(seconds=10800, requests=300, tokens=2200000),
                    launch_ledger=json.loads((parent / 'SHARED_API_LEDGER.json').read_bytes()),
                    launch_clock=final_clock, probes=probes, study_ready=False,
                    pooling_with_kimi=False, original_results_rewritten=False)
        atomic_json(parent / 'RUN_CLOCK.json', final_clock)
        atomic_json(out / 'AMENDMENT.json', plan)
        print(json.dumps(dict(status='prepared', probes=probes, ledger=plan['launch_ledger'], clock=final_clock)), flush=True)
    finally:
        timer.cancel()
        # On interruption leave the conservative 240-second reservation in place.
        if not (out / 'AMENDMENT.json').exists():
            atomic_json(parent / 'RUN_CLOCK.json', dict(elapsed_s=round(clock['elapsed_s'] + min(240, time.monotonic()-started), 2), hard_cap_s=10800))


def validate_plan(root, settings):
    out, parent = root / OUTPUT, root / PARENT
    plan = json.loads((out / 'AMENDMENT.json').read_bytes())
    if plan['version'] != VERSION or plan['sources'] != sources(root) or plan['frozen_evidence'] != original_evidence(root):
        raise ValueError('Reviewed amendment source or original evidence changed')
    if digest(out / 'SOURCE_SNAPSHOT.zip') != plan['snapshot_sha256'] or json.loads((out / 'ASSIGNED_EPISODES.json').read_bytes()) != assignments(settings):
        raise ValueError('Replacement snapshot/assignments changed')
    if (out / 'RUN_STARTED.json').exists() or any((out / t['program_id']).exists() for t in settings['binary_tasks']):
        raise ValueError('Recovery already attempted; review checkpoints before any resume')
    if json.loads((parent / 'SHARED_API_LEDGER.json').read_bytes()) != plan['launch_ledger'] or json.loads((parent / 'RUN_CLOCK.json').read_bytes()) != plan['launch_clock']:
        raise ValueError('Original spending/clock changed since amendment')
    return plan


def run(path):
    started = time.monotonic()
    root = project_root()
    settings = validate_settings(path, root)
    plan = validate_plan(root, settings)
    out, parent = root / OUTPUT, root / PARENT
    prior = plan['launch_clock']['elapsed_s']
    deadline = started + max(0, 10800-prior)
    atomic_json(out / 'RUN_STARTED.json', dict(original_elapsed_s=prior, no_automatic_restart=True))
    stop = threading.Event()

    def report(status, **extra):
        atomic_json(out / 'SUMMARY.json', dict(status=status, purpose=VERSION, study_ready=False,
            original_six_results_preserved=True, original_kimi_pending=2, pooling_with_kimi=False,
            children=[t['program_id'] for t in settings['binary_tasks']],
            elapsed_s=round(prior+time.monotonic()-started, 2),
            **json.loads((parent / 'SHARED_API_LEDGER.json').read_bytes()), **extra))

    def clock():
        while not stop.is_set():
            elapsed = round(prior+time.monotonic()-started, 2)
            # Reserve the next heartbeat so a killed supervisor cannot lose its tail.
            atomic_json(parent / 'RUN_CLOCK.json', dict(elapsed_s=min(10800, elapsed+15), hard_cap_s=10800))
            if time.monotonic() >= deadline:
                report('pending', reason='Original campaign hard cap; preserve all work')
                os._exit(2)
            stop.wait(min(15, max(0.1, deadline-time.monotonic())))

    worker = threading.Thread(target=clock, daemon=True)
    worker.start()
    try:
        for index, task in enumerate(settings['binary_tasks']):
            if deadline-180-time.monotonic() < 1600:
                report('pending', reason='Original campaign reserve; assignments retained')
                return 2
            child = child_settings(settings, task, index)
            path = out / (task['program_id'] + '-settings.json')
            atomic_json(path, child)
            report('running', stage=task['program_id'])
            run_local(path, batch_deadline=deadline-180, counter_factory=counter_factory)
            metrics(out / task['program_id'])
            if json.loads((out / task['program_id'] / 'SUMMARY.json').read_bytes())['status'] != 'completed':
                report('pending', reason='Child stopped; no automatic retry/substitution')
                return 2
        if sources(root) != plan['sources'] or original_evidence(root) != plan['frozen_evidence']:
            raise ValueError('Source or preserved evidence changed during amended run')
        report('completed', reason='Four amended assignments complete; original Kimi pair remains retired')
        return 0
    except Exception as error:
        report('setup_or_run_failed', error_type=type(error).__name__)
        raise
    finally:
        stop.set()
        worker.join(timeout=2)
        try:
            records = []
            for task in settings['binary_tasks']:
                child = out / task['program_id']
                if child.exists():
                    metrics(child)
                    records.extend(json.loads((child / 'COMPARISON_METRICS.json').read_bytes())['records'])
            atomic_json(out / 'COMPARISON_METRICS.json', dict(purpose=VERSION, pooling_with_kimi=False, records=records))
        finally:
            # Include result export in the original campaign clock even on failure.
            elapsed = round(prior+time.monotonic()-started, 2)
            atomic_json(parent / 'RUN_CLOCK.json', dict(elapsed_s=elapsed, hard_cap_s=10800))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--prepare', action='store_true')
    args = parser.parse_args(argv)
    path = Path(args.config).resolve()
    if path != (project_root() / CONFIG).resolve():
        raise ValueError('Use the explicit retirement configuration')
    lock = project_root() / PARENT / 'RETIREMENT_OWNER.lock'
    with lock.open('x') as stream:
        stream.write('Exclusive amendment owner; inspect any stale lock before recovery.')
    try:
        if args.prepare:
            prepare(path)
            return 0
        return run(path)
    finally:
        lock.unlink()


if __name__ == '__main__':
    raise SystemExit(main())
