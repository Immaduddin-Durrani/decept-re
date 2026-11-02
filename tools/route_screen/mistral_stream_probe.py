"""User-run exact stalled-request test. No VM and no execution of model output."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import threading
import time

from mistral_stream_transport import MODEL, POLICY, with_backup

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT / 'data/pilot-harder/capability-v1'
SOURCE = HOME / 'run-mistral-hard-plus6/episodes/3cf42352fed2d5fa/api/002-3cf42352fed2d5fa-request.json'
OUT = HOME / 'mistral-stream-backup-probe-v1'
PLAN = OUT / 'PLAN.json'
PHRASE = 'AUTHORIZE MISTRAL STREAM TEST'


def read(path):
    return json.loads(Path(path).read_bytes())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def prepare():
    if PLAN.exists():
        return validate()
    from mistral_stream_transport import payload_for
    source = read(SOURCE)
    payload_for(source['payload'])
    files = [SOURCE, Path(__file__), ROOT / 'tools/route_screen/mistral_stream_transport.py',
             ROOT / 'scripts/test_mistral_stream_backup.ps1']
    plan = dict(version='mistral-stream-backup-probe-v1', policy=POLICY, source_request=str(SOURCE),
        source_sha256={str(p): sha(p) for p in files}, no_vm=True, execute_model_output=False,
        max_attempts=2, max_launch_seconds=1200,
        per_attempt_reservation=max(source['admission_token_estimate'], source['local_tokenizer_count']) + source['payload']['max_tokens'],
        original_results_preserved=True, transport_only=True)
    OUT.mkdir(parents=True, exist_ok=False)
    write(PLAN, plan)
    PLAN.with_suffix('.sha256').write_text(sha(PLAN) + '\n')
    return validate()


def validate():
    if sha(PLAN) != PLAN.with_suffix('.sha256').read_text().strip():
        raise ValueError('Probe plan changed')
    plan = read(PLAN)
    if plan['policy'] != POLICY or plan['max_attempts'] != 2 or plan['execute_model_output'] is not False:
        raise ValueError('Probe scope changed')
    for name, expected in plan['source_sha256'].items():
        if sha(name) != expected:
            raise ValueError('Probe source/evidence changed: ' + name)
    return plan


def credentials():
    from dotenv import dotenv_values
    values = dotenv_values(ROOT / '.env', interpolate=False, encoding='utf-8-sig')
    keys = [os.environ.get(name) or values.get(name) for name in ('NVIDIA_KEY', 'BACKUP_NVIDIA_KEY')]
    if not all(isinstance(k, str) and k.strip() for k in keys):
        raise ValueError('Primary and backup credential variables required')
    return [k.strip() for k in keys]


def redacted(value, keys):
    text = json.dumps(value)
    for key in keys:
        text = text.replace(key, '[REDACTED]')
    return json.loads(re.sub(r'(?:nvapi-|KGAT_|sk-)[A-Za-z0-9_-]+', '[REDACTED]', text))


def run(plan):
    import candidate_integration as base
    import tier1_campaign_runtime as rt
    from tier1_freeze import CODE_ROOT
    from tier1_request_pacing import RequestPacer
    base.dependencies(CODE_ROOT)
    from decept_re.kaggle.paper_protocol import parse_paper
    keys = credentials()
    ledger = dict(attempts=[], reported_tokens=0, unknown_reserved=0)
    started = time.monotonic()
    stop = threading.Event()

    def save(name, value):
        write(OUT / name, redacted(value, keys))

    def event(action, **fields):
        value = dict(elapsed_s=round(time.monotonic() - started, 2), action=action, **fields)
        with (OUT / 'EVENTS.jsonl').open('a', encoding='utf-8') as f:
            f.write(json.dumps(redacted(value, keys)) + '\n')
        print(f"{value['elapsed_s']:7.1f}s | {action} | {fields}", flush=True)

    def reserve(number, label):
        if time.monotonic() - started + POLICY['total_attempt_seconds'] > plan['max_launch_seconds']:
            raise TimeoutError('Probe launch allowance cannot fit another attempt')
        ledger['attempts'].append(dict(attempt=number, credential=label, usage_unknown=True,
                                       reservation=plan['per_attempt_reservation']))
        ledger['unknown_reserved'] += plan['per_attempt_reservation']
        save('API_LEDGER.json', ledger)

    from mistral_stream_transport import attempt
    pacer = RequestPacer(HOME / 'SHARED_PACING.json')

    def perform(payload, key, **callbacks):
        with pacer.attempt(POLICY['total_attempt_seconds'] + 5):
            return attempt(payload, key, **callbacks)

    def heartbeat():
        while not stop.wait(15):
            print(f'{time.monotonic() - started:7.1f}s | waiting for stream progress (no model command execution)', flush=True)

    with rt.core.exclusive_lock(HOME / 'ACTIVE.lock'):
        if base.screen.active_qemu():
            raise RuntimeError('A guest is active; preserve it and wait')
        with (OUT / 'LAUNCH_CLAIM').open('x') as f:
            f.write('One exact-request transport test; no automatic replay.\n')
        thread = threading.Thread(target=heartbeat, daemon=True)
        thread.start()
        summary = dict(status='failed', original_results_preserved=True, model_output_executed=False)
        try:
            original = read(SOURCE)
            save('ORIGINAL_REQUEST.json', original)
            data, used = with_backup(original['payload'], keys, event=event, save=save, reserve=reserve, perform=perform)
            usage = data['usage']
            current = ledger['attempts'][-1]
            current.update(usage_unknown=False, usage=usage)
            ledger['unknown_reserved'] -= current['reservation']
            ledger['reported_tokens'] += usage['prompt_tokens'] + usage['completion_tokens']
            save('API_LEDGER.json', ledger)
            incoming, outgoing = usage['prompt_tokens'], usage['completion_tokens']
            if abs(incoming - original['local_tokenizer_count']) > 64 or outgoing > original['payload']['max_tokens']:
                raise ValueError('Tokenizer margin or generation limit exceeded')
            if incoming + outgoing + 64 > 20480:
                raise ValueError('Context accounting limit exceeded')
            message = data['choices'][0]['message']
            calls = parse_paper(message['content'])
            if len(calls) != 1 or data.get('model') != MODEL:
                raise ValueError('Unexpected model identity or final structured output')
            save('VALIDATED_FINAL.json', dict(content=message['content'], executed=False))
            summary.update(status='passed_transport_probe', credential_used=used,
                           strict_final=True, provider_usage=usage)
        except Exception as error:
            summary.update(error_type=type(error).__name__, error='Transport or output validation failed; see attempt evidence')
        finally:
            stop.set()
            thread.join(timeout=2)
            validate()
            summary.update(elapsed_s=round(time.monotonic() - started, 2),
                           attempts=len(ledger['attempts']), api_ledger=ledger)
            save('SUMMARY.json', summary)
        print('STATUS:', summary['status'], '| attempts:', len(ledger['attempts']), '| no model commands executed', flush=True)
        return 0 if summary['status'] == 'passed_transport_probe' else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ('prepare', 'check', 'run'):
        mode.add_argument('--' + name, action='store_true')
    parser.add_argument('--confirm')
    args = parser.parse_args()
    if args.prepare:
        plan = prepare()
    else:
        plan = validate()
    if not args.run:
        print('Validated exact stalled request; max two sequential attempts, no VM/API calls during preparation.')
        print('Maximum reported/reserved test tokens:', 2 * plan['per_attempt_reservation'])
        return 0
    if args.confirm != PHRASE:
        parser.error('Exact typed confirmation required')
    return run(plan)


if __name__ == '__main__':
    raise SystemExit(main())
