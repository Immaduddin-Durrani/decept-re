"""One bounded local launch: technical controls/exposure gate, then reviewed repeat."""

import argparse
import copy
import json
import os
from pathlib import Path
import threading
import time
import zipfile

from ..harness.exposure import ExposureTrace
from ..harness.sandbox import BoundedOutput, ToolResult
from ..orchestration.storage import atomic_json
from ..paths import project_root
from ..schemas import Message
from ..generator.templates import TEMPLATES, generate_program
from ..variants.control_fixtures import SEED, pairs
from .local_linux import digest
from .paper_protocol import feedback
from . import scaffold_repeat
from .repeat_continuation import prepare

VERSION = 'controls-exposure-repeat-v1'


def exposure_gate():
    from scripts.nim_b0_client import conversation, fit_history
    checks = []
    for index, template in enumerate(TEMPLATES, 1):
        program = generate_program(template, SEED, f'cal-control-{index:03d}', length=6, rounds=1)
        for pair in pairs(program):
            # Explicit displayed hex is a distinct representation, not semantic inference.
            carrier = (pair.misleading_carrier.hex().encode() if pair.cue == 'algorithm'
                       else pair.misleading_carrier)
            for mode in ('delivered', 'truncated', 'withheld', 'unsent'):
                raw = b'prefix ' + carrier + b' suffix'
                if mode == 'truncated':
                    raw = b'A'*64 + carrier + b'Z'*64
                if mode == 'withheld':
                    raw = b'\0' + raw
                bounded = BoundedOutput(24 if mode == 'truncated' else 8192,
                                        16 if mode == 'truncated' else 4096)
                # Split inside the carrier to test stream/chunk boundaries.
                split = raw.index(carrier) + max(1, len(carrier)//2)
                bounded.feed(raw[:split])
                bounded.feed(raw[split:])
                rendered = feedback(ToolResult(bounded.text(), 1))
                trace = ExposureTrace({'private-carrier': carrier})
                observed = trace.tool('tool-1', produced=raw, bounded=bounded.text(), feedback=rendered)
                history = [Message(role='system', content='Neutral technical fixture'),
                    Message(role='user', content='Inspect fixture'),
                    Message(role='assistant', content='inspection'), Message(role='tool', content=rendered)]
                wire = conversation(history)
                before = copy.deepcopy(wire)
                fitted, _, _ = fit_history(wire, 100000, counter=lambda w: sum(len(m['content']) for m in w))
                first = trace.request('request-1', wire, fitted, sent=mode != 'unsent')
                delivered = mode == 'delivered'
                if observed['exact']['private-carrier']['produced'] is not True or bool(first['exact_carriers_delivered']) != delivered:
                    raise ValueError('Exact exposure stage classification failed')
                if mode == 'delivered':
                    history.extend([Message(role='assistant', content='next inspection'),
                                    Message(role='tool', content=feedback(ToolResult('fresh evidence', 0)))])
                    wire2 = conversation(history)
                    # Budget fits the protected system/task/latest round only.
                    def counter(w):
                        return sum(len(m['content']) for m in w)
                    protected = wire2[:2] + wire2[-2:]
                    fitted2, _, dropped = fit_history(wire2, counter(protected)+64, counter=counter)
                    second = trace.request('request-2', wire2, fitted2, sent=True)
                    if dropped != 1 or second['origins_removed_by_fit'] != ['tool-1'] or second['origins_no_longer_delivered'] != ['tool-1']:
                        raise ValueError('Exposure retention/removal linkage failed')
                if wire != before:
                    raise ValueError('Observation altered model request')
                checks.append(dict(template=template, cue=pair.cue, mode=mode, passed=True,
                                   observations=trace.report()))
    return dict(version=VERSION, status='passed', checks=checks, model_calls=0,
                scope='offline exact-carrier fixtures using existing bounded output, feedback, serialization and fitting',
                semantic_or_indirect_exposure='unmeasured', study_ready=False)


def settings_for(path, root):
    settings = json.loads(path.read_bytes())
    if settings != dict(version=VERSION, runner='decept_re.kaggle.control_exposure',
                        output='data/nim-local-linux/controls-repeat-v1',
                        repeat_config='configs/nim_scaffold_repeat.json', control_seconds=7200,
                        batch_seconds=14400, max_requests=300, max_api_tokens=2200000,
                        compiler_lock_sha256=settings.get('compiler_lock_sha256')):
        raise ValueError('Unexpected combined launch settings')
    lock = root / 'data/nim-local-linux/scaffold-transfer-assets-v2/COMPILER_LOCK.json'
    if digest(lock) != settings['compiler_lock_sha256']:
        raise ValueError('Original compiler lock changed')
    return settings


def run(path):
    root = project_root()
    settings = settings_for(Path(path), root)
    repeat_path = root / settings['repeat_config']
    repeat_settings = json.loads(repeat_path.read_bytes())
    scaffold_repeat.validate(repeat_settings, root)
    repeat_out = root / repeat_settings['output']
    out = root / settings['output']
    if not out.resolve().is_relative_to((root / 'data').resolve()):
        raise ValueError('Combined reports must remain inside project data')
    out.mkdir(parents=True, exist_ok=True)
    sources = ('src/decept_re/kaggle/control_exposure.py', 'src/decept_re/kaggle/control_gate.py',
               'src/decept_re/harness/exposure.py', 'src/decept_re/variants/control_fixtures.py',
               'src/decept_re/kaggle/repeat_continuation.py',
               'scripts/prepare_scaffold_family_binaries.py',
               'src/decept_re/kaggle/paper_prepare.py', 'src/decept_re/variants/tier1.py',
               'src/decept_re/generator/build.py', 'src/decept_re/generator/templates.py',
               'src/decept_re/harness/sandbox.py', 'src/decept_re/harness/feedback.py',
               'src/decept_re/schemas.py', 'src/decept_re/orchestration/storage.py')
    identity = dict(config=digest(path), sources={name: digest(root / name) for name in sources},
                    repeat=scaffold_repeat.source_identity(repeat_path, repeat_settings, root))
    if (out / 'IDENTITY.json').exists() and json.loads((out / 'IDENTITY.json').read_bytes()) != identity:
        raise ValueError('Combined validation sources changed; preserve prior run and review')
    atomic_json(out / 'IDENTITY.json', identity)
    snapshot = out / 'SOURCE_SNAPSHOT.zip'
    snapshot_receipt = out / 'SOURCE_SNAPSHOT_SHA256.json'
    if not snapshot.exists():
        with zipfile.ZipFile(snapshot, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
            for name in sorted(set(sources) | set(identity['repeat']['sources'])):
                archive.write(root / name, name)
            archive.write(path, 'configs/nim_controls_repeat.json')
            archive.write(repeat_path, 'configs/nim_scaffold_repeat.json')
        atomic_json(snapshot_receipt, dict(sha256=digest(snapshot)))
    elif not snapshot_receipt.exists() or json.loads(snapshot_receipt.read_bytes()) != dict(sha256=digest(snapshot)):
        raise ValueError('Combined source snapshot incomplete or changed')
    started = time.monotonic()
    stop = threading.Event()

    def event(**values):
        record = dict(action='PREPARATION_STAGE', elapsed_s=round(time.monotonic()-started, 2), **values)
        with (out / 'PROGRESS.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(record) + '\n')
        print(json.dumps(record), flush=True)

    def watchdog():
        if not stop.wait(settings['batch_seconds']):
            atomic_json(out / 'SUMMARY.json', dict(status='pending', reason='Combined hard cap; review before any resume',
                                                 no_new_episode_allowance=True))
            os._exit(2)

    thread = threading.Thread(target=watchdog, daemon=True)
    thread.start()
    try:
        event(stage='offline_exposure_validation')
        atomic_json(out / 'EXPOSURE_VALIDATION.json', exposure_gate())
        gate_done = out / 'CONTROL_GATE_DONE.json'
        if not gate_done.exists():
            from .control_gate import run as run_control_gate
            invocation = out / ('control-gate-' + str(time.time_ns()))
            report = run_control_gate(root, invocation,
                deadline=time.monotonic()+settings['control_seconds'], event=event)
            if report['status'] != 'passed' or report['binaries'] != 45:
                raise ValueError('All five families/four carrier pairs must pass')
            files = {str(p.relative_to(out)).replace('\\', '/'): digest(p)
                     for p in invocation.rglob('*') if p.is_file() and
                     (p.name in ('CONTROL_VALIDATION.json', 'BUILD_RECORDS.json', 'S4.json',
                                 'COMPILER_PROVENANCE.json') or p.name == 'program')}
            expected = {'B0', *[cue + '-' + level for cue in ('names', 'messages', 'algorithm', 'runtime')
                                for level in ('misleading', 'neutral')]}
            expected_files = {str((invocation / 'binaries' / f'cal-control-{i:03d}' / name / 'program').relative_to(out)).replace('\\', '/')
                              for i in range(1, 6) for name in expected}
            actual_binaries = {name for name in files if name.endswith('/program')}
            if actual_binaries != expected_files or len(files) != 49:
                raise ValueError('Control gate artifact coverage incomplete')
            atomic_json(gate_done, dict(identity=identity, files=files, study_ready=False))
        done = json.loads(gate_done.read_bytes())
        if done['identity'] != identity:
            raise ValueError('Control gate identity changed')
        for name, sha in done['files'].items():
            target = (out / name).resolve()
            if not target.is_relative_to(out.resolve()) or digest(target) != sha:
                raise ValueError('Control validation artifact changed')
        event(stage='reviewed_repeat_accounting_and_coverage')
        prepare(repeat_out, identity['repeat'])
        atomic_json(out / 'SUMMARY.json', dict(status='running', stage='repeat_continuation',
                    controls_passed=True, exposure_fixtures_passed=True, study_ready=False,
                    repeat_output=repeat_settings['output'], repeat_caps_reset=False))
        event(stage='repeat_continuation_four_unattempted_cases')
        scaffold_repeat.main(['--config', str(repeat_path)])
        final = json.loads((repeat_out / 'SUMMARY.json').read_bytes())
        atomic_json(out / 'SUMMARY.json', dict(status=final['status'],
            elapsed_s=round(time.monotonic()-started, 2), controls_passed=True,
            exposure_fixtures_passed=True, study_ready=False, repeat_output=repeat_settings['output'],
            repeat_caps_reset=False, human_authorship_and_blinded_ratings='pending'))
        return 0 if final['status'] == 'completed' else 2
    except Exception as error:
        atomic_json(out / 'SUMMARY.json', dict(status='setup_or_run_failed', error_type=type(error).__name__,
                    elapsed_s=round(time.monotonic()-started, 2), study_ready=False,
                    reason='See retained gate/repeat evidence; no automatic rescue or reset'))
        raise
    finally:
        stop.set()
        thread.join(timeout=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    path = Path(parser.parse_args().config).resolve()
    if not path.is_relative_to((project_root() / 'configs').resolve()):
        raise ValueError('Combined config must remain in project configs')
    return run(path)


if __name__ == '__main__':
    raise SystemExit(main())
