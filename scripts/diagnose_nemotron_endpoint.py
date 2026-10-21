"""User-run endpoint check. Never imports or launches calibration."""
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / 'data/nemotron-endpoint-diagnostic-20261021'
MODEL = 'nvidia/nemotron-3-super-120b-a12b'
BASE = 'https://integrate.api.nvidia.com/v1'


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def child(mode):
    from dotenv import dotenv_values
    key = dotenv_values(ROOT / '.env', interpolate=False, encoding='utf-8-sig').get('NVIDIA_KEY')
    if not isinstance(key, str) or not key.strip():
        raise RuntimeError('NVIDIA_KEY unavailable; no request sent')
    key = key.strip()
    headers = {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}
    data = None
    url = BASE + '/models'
    if mode == 'completion':
        reference = ROOT / 'data/tier0-budget-calibration/v1/runs/c116d1d8768f4d478bc9386feeacc5d1/episodes/01243b6f63b3221c/api/001-01243b6f63b3221c-request.json'
        payload = json.loads(reference.read_text(encoding='utf-8-sig'))['payload']
        if payload['model'] != MODEL:
            raise RuntimeError('Unexpected reference model; no request sent')
        payload['messages'] = [{'role': 'user', 'content': 'Return one JSON object with command equal to echo 391 and reason equal to arithmetic check.'}]
        payload['max_tokens'] = 256
        data = json.dumps(payload).encode()
        url = BASE + '/chat/completions'
    result = {'mode': mode, 'url': url, 'model': MODEL}
    started = time.monotonic()
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    try:
        request = urllib.request.Request(url, data=data, headers=headers)
        with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
            result['http_status'] = response.status
            raw = response.read(2 * 1024 * 1024 + 1)
            if len(raw) > 2 * 1024 * 1024:
                raise ValueError('Response exceeded diagnostic limit')
            body = json.loads(raw)
            if mode == 'models':
                names = [r.get('id', '') for r in body.get('data', [])]
                result.update(model_listed=MODEL in names, related_models=[n for n in names if 'nemotron' in n.lower()][:40])
            else:
                result['response'] = body
            result['status'] = 'responded'
    except urllib.error.HTTPError as exc:
        result.update(status='http_error', http_status=exc.code,
                      error_body=exc.read(16384).decode('utf-8', errors='replace').replace(key, '[REDACTED]'))
        result['request_ids'] = {h: exc.headers.get(h) for h in ['x-request-id', 'request-id', 'x-nv-request-id'] if exc.headers.get(h)}
    except Exception as exc:
        result.update(status='transport_or_protocol_error', error_type=type(exc).__name__, error=str(exc).replace(key, '[REDACTED]')[:1000])
    result['elapsed_s'] = round(time.monotonic() - started, 3)
    save(HOME / (mode + '.json'), result)


def main():
    if HOME.exists():
        print('Existing diagnostic; no requests repeated. Results:', HOME, flush=True)
        if (HOME / 'SUMMARY.json').exists():
            print((HOME / 'SUMMARY.json').read_text(encoding='utf-8'), flush=True)
        return
    HOME.mkdir(parents=True)
    save(HOME / 'ALLOWANCE.json', {'separate_from_calibration': True, 'model_list_requests': 1, 'completion_requests': 1, 'generation_cap': 256, 'retries': 0, 'absolute_seconds_per_request': 45, 'exact_failed_request_replayed': False})
    results = []
    for mode in ['models', 'completion']:
        if results:
            time.sleep(3)
        print(mode + ': started; maximum 45 seconds', flush=True)
        with (HOME / (mode + '-console.log')).open('w', encoding='utf-8') as log:
            process = subprocess.Popen([sys.executable, '-B', '-u', __file__, '--child', mode], cwd=ROOT, stdout=log, stderr=log)
            start = time.monotonic()
            while process.poll() is None:
                elapsed = time.monotonic() - start
                if elapsed >= 45:
                    process.kill()
                    process.wait()
                    break
                print(f'{mode}: waiting {elapsed:.0f}s', flush=True)
                time.sleep(min(5, 45 - elapsed))
        path = HOME / (mode + '.json')
        result = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'mode': mode, 'status': 'deadline_or_child_error', 'console_log': str(HOME / (mode + '-console.log'))}
        results.append(result)
        print(json.dumps(result, indent=2), flush=True)
    completion = results[-1]
    summary = {'results': results, 'calibration_changed': False, 'calibration_restarted': False,
               'interpretation': ('Nemotron accepted and returned a response to the small probe. This does not prove the full failed request will succeed.' if completion.get('http_status') == 200 else 'Nemotron availability was not confirmed. Inspect the saved error body; do not restart calibration yet.'),
               'historical_404_cause': 'Original response body was not saved; a current probe cannot prove the historical cause.'}
    save(HOME / 'SUMMARY.json', summary)
    print(summary['interpretation'], flush=True)
    print('Report:', HOME / 'SUMMARY.json', flush=True)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--child':
        child(sys.argv[2])
    else:
        main()
