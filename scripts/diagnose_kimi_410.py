"""At most three short non-solving Kimi requests, charged to the original repeat."""

import argparse
import json
from pathlib import Path
import threading
import time
import urllib.error
import urllib.request

from decept_re.env import load_secret
from decept_re.kaggle.local_linux import digest
from decept_re.kaggle import scaffold_repeat
from decept_re.kaggle.repeat_continuation import validate
from decept_re.orchestration.storage import atomic_json
if __package__:
    from scripts.nim_b0_client import safe_validation_error
else:
    from nim_b0_client import safe_validation_error

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/nim-local-linux/reference-repeat-v1'
ENDPOINT = 'https://integrate.api.nvidia.com/v1/chat/completions'
CATALOG = 'https://integrate.api.nvidia.com/v1/models'
CONTEXT = 16384


def apply_journal(path, changes):
    journal = json.loads(path.read_bytes()) if path.exists() else dict(changes=changes, status='prepared')
    if journal['changes'] != changes:
        raise ValueError('Existing diagnostic journal differs; review before retry')
    if not path.exists():
        atomic_json(path, journal)
    for relative, values in changes.items():
        target = (OUT / relative).resolve()
        if not target.is_relative_to(OUT.resolve()):
            raise ValueError('Accounting target outside repeat')
        current = json.loads(target.read_bytes())
        if current not in (values['before'], values['after']):
            raise ValueError('Concurrent or unexpected ledger change')
        atomic_json(target, values['after'])
    atomic_json(path, {**journal, 'status': 'applied'})


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def body(response, deadline, limit):
    data = b''
    while len(data) <= limit:
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError('Bounded diagnostic response deadline')
        response.fp.raw._sock.settimeout(left)
        block = response.read1(min(4096, limit + 1 - len(data)))
        if not block:
            break
        data += block
    if len(data) > limit:
        raise ValueError('Diagnostic response exceeds byte bound')
    return data


def run():
    folder = OUT / 'diagnostics/kimi-410-v1'
    folder.mkdir(parents=True, exist_ok=True)
    lock = OUT / 'KIMI_DIAGNOSTIC.lock'
    with lock.open('x') as stream:
        stream.write('User-authorized bounded diagnostic; review stale lock after interruption')
    started = time.monotonic()
    clock_before = None
    timer = None
    try:
        if (folder / 'SUMMARY.json').exists() or list(folder.glob('POST-*-journal.json')):
            raise ValueError('Diagnostic already attempted; preserve results, no automatic repetition')
        settings_path = ROOT / 'configs/nim_scaffold_repeat.json'
        settings = json.loads(settings_path.read_bytes())
        scaffold_repeat.validate(settings, ROOT)
        validate(OUT, scaffold_repeat.source_identity(settings_path, settings, ROOT))
        child = OUT / 'cal-repeat-004'
        if (child / 'results.jsonl').exists() or list(child.glob('checkpoints/*.json')) or (OUT / 'cal-repeat-005').exists():
            raise ValueError('Expected four unattempted cases; review changed coverage')
        errors = list(child.glob('episodes/*/api/*-error.json'))
        requests = list(child.glob('episodes/*/api/*-request.json'))
        if len(errors) != 1 or len(requests) != 1 or json.loads(errors[0].read_bytes()).get('http_status') != 410:
            raise ValueError('Expected exactly the reviewed startup rejection')
        shared = json.loads((OUT / 'SHARED_API_LEDGER.json').read_bytes())
        ledger = json.loads((child / 'API_LEDGER.json').read_bytes())
        if (shared['requests'], shared['tokens'], shared['unknown_usage_reserved']) != (81, 396037, 49152) or ledger['requests'] != 1 or ledger['tokens'] != 0:
            raise ValueError('Saved spending differs from reviewed failure')
        changes = {
            'SHARED_API_LEDGER.json': dict(before=shared, after={**shared, 'unknown_usage_reserved': 65536}),
            'cal-repeat-004/API_LEDGER.json': dict(before=ledger, after={**ledger, 'unknown_usage_reserved': CONTEXT}),
        }
        atomic_json(folder / 'EVIDENCE.json', dict(error=str(errors[0].relative_to(OUT)),
            error_sha256=digest(errors[0]), request_sha256=digest(requests[0]),
            original_results_rewritten=False, source_sha256=digest(__file__), max_model_requests=3,
            total_seconds_cap=90, per_request_seconds=25, models=['moonshotai/kimi-k3']))
        clock_before = json.loads((OUT / 'RUN_CLOCK.json').read_bytes())
        if clock_before['elapsed_s'] + 90 + 180 >= 10800:
            raise ValueError('Diagnostic cannot fit original campaign reserve')
        # Reserve the entire bounded diagnostic duration before any network call.
        atomic_json(folder / 'CLOCK.json', dict(before=clock_before, conservative_seconds=90, status='reserved'))
        atomic_json(OUT / 'RUN_CLOCK.json', {**clock_before, 'elapsed_s': round(clock_before['elapsed_s'] + 90, 2)})
        apply_journal(folder / 'PRIOR_410-journal.json', changes)
        import os
        timer = threading.Timer(90, lambda: os._exit(2))
        timer.daemon = True
        timer.start()
        key = load_secret('NVIDIA_KEY', 'local')
        opener = urllib.request.build_opener(NoRedirect())
        records = []

        def send(label, payload=None):
            index = len([row for row in records if row['method'] == 'POST']) + 1
            shared_before = None
            if payload is not None:
                shared_before = json.loads((OUT / 'SHARED_API_LEDGER.json').read_bytes())
                if shared_before['requests'] >= 300 or shared_before['tokens'] + shared_before['unknown_usage_reserved'] + CONTEXT > 2200000:
                    raise ValueError('Original request/token cap cannot admit diagnostic')
                after = {**shared_before, 'requests': shared_before['requests'] + 1,
                         'unknown_usage_reserved': shared_before['unknown_usage_reserved'] + CONTEXT}
                apply_journal(folder / f'POST-{index}-journal.json', {'SHARED_API_LEDGER.json': dict(before=shared_before, after=after)})
                atomic_json(folder / (label + '-request.json'), payload)
            request = urllib.request.Request(CATALOG if payload is None else ENDPOINT,
                data=None if payload is None else json.dumps(payload).encode(),
                headers={'Authorization': 'Bearer ' + key, 'Accept': 'application/json',
                         'Content-Type': 'application/json'})
            record = dict(label=label, method='GET' if payload is None else 'POST', usage_reported=False)
            stamp = time.monotonic()
            try:
                with opener.open(request, timeout=25) as response:
                    blob = body(response, stamp + 25, 262144 if payload is None else 131072)
                    value = json.loads(blob)
                    record['http_status'] = response.status
                    if payload is None:
                        ids = [row.get('id') for row in value.get('data', [])]
                        record.update(catalog_count=len(ids), kimi_listed='moonshotai/kimi-k3' in ids,
                                      super_listed='nvidia/nemotron-3-super-120b-a12b' in ids)
                    else:
                        usage = value.get('usage')
                        atomic_json(folder / (label + '-response.json'), json.loads(json.dumps(value).replace(key, '[REDACTED]')))
                        if isinstance(usage, dict) and all(type(usage.get(k)) is int and usage[k] >= 0 for k in ('prompt_tokens', 'completion_tokens')):
                            actual = usage['prompt_tokens'] + usage['completion_tokens']
                            if actual > CONTEXT:
                                raise ValueError('Diagnostic usage exceeds reserved context')
                            now = json.loads((OUT / 'SHARED_API_LEDGER.json').read_bytes())
                            settled = {**now, 'tokens': now['tokens'] + actual,
                                       'unknown_usage_reserved': now['unknown_usage_reserved'] - CONTEXT}
                            apply_journal(folder / f'POST-{index}-settlement.json', {'SHARED_API_LEDGER.json': dict(before=now, after=settled)})
                            record.update(usage_reported=True, actual_tokens=actual, usage=usage)
            except urllib.error.HTTPError as error:
                record.update(http_status=error.code,
                    validation=safe_validation_error(error.read(16384), key))
            except (OSError, ValueError, AttributeError) as error:
                record.update(error_type=type(error).__name__)
            record['elapsed_s'] = round(time.monotonic()-stamp, 3)
            records.append(record)
            atomic_json(folder / (label + '.json'), record)
            print(json.dumps(record), flush=True)
            return record

        send('catalog')
        minimal = dict(model='moonshotai/kimi-k3', messages=[dict(role='user', content='Reply OK.')],
                       max_tokens=32, temperature=1.0, reasoning_effort='low', stream=False)
        first = send('minimal', minimal)
        if first.get('http_status') not in (401, 403, 429):
            # Fixed synthetic text only: no saved payload, project/task content,
            # binary evidence, source, answers or filesystem paths leave the host.
            protocol = dict(model='moonshotai/kimi-k3', messages=[
                dict(role='system', content='This is a technical JSON protocol check.'),
                dict(role='user', content='Return exactly {"command":"printf probe","reason":"probe"}.')],
                max_tokens=64, temperature=1.0, reasoning_effort='low', stream=False)
            second = send('synthetic-json-output64', protocol)
            # Third request is useful only when the two payloads disagree.
            if first.get('http_status') == 200 and second.get('http_status') != 200:
                protocol['max_tokens'] = 128
                send('synthetic-json-output128', protocol)
        atomic_json(folder / 'SUMMARY.json', dict(status='completed', records=records,
            no_solving_episodes=True, ledger=json.loads((OUT / 'SHARED_API_LEDGER.json').read_bytes()),
            elapsed_s=round(time.monotonic()-started, 3), original_caps_retained=True))
    finally:
        if timer:
            timer.cancel()
        if clock_before is not None:
            elapsed = min(90, time.monotonic()-started)
            atomic_json(OUT / 'RUN_CLOCK.json', {**clock_before, 'elapsed_s': round(clock_before['elapsed_s']+elapsed, 2)})
            atomic_json(folder / 'CLOCK.json', dict(before=clock_before, elapsed_s=round(elapsed, 3), status='measured'))
        lock.unlink()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', required=True)
    parser.parse_args()
    run()
