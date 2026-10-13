"""Bounded request-setting diagnosis using the saved first rich-task request."""
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))


def main():
    import requests
    from decept_re.env import load_secret
    from decept_re.orchestration.storage import atomic_json
    source = ROOT / 'data/nim-local-linux/candidate-compatibility-v1'
    out = ROOT / 'data/nim-local-linux/deepseek-medium-request-diagnosis-v1'
    out.mkdir(parents=True, exist_ok=True)
    payloads = {}
    for mode in ('low', 'medium', 'high'):
        path = sorted((source / ('deepseek-' + mode) / 'episodes').glob('*/api/*-request.json'))[0]
        payloads[mode] = json.loads(path.read_bytes())['payload']
    stripped = [{k:v for k,v in payloads[mode].items() if k != 'reasoning_effort'}
                for mode in ('low','medium','high')]
    if not all(value == stripped[0] for value in stripped):
        raise ValueError('Control requests differ beyond effort; review before probing')
    atomic_json(out / 'COMPARISON.json', {'differing_field':'reasoning_effort',
        'low':payloads['low']['reasoning_effort'], 'medium':payloads['medium']['reasoning_effort'],
        'high':payloads['high']['reasoning_effort'], 'shared_payload_sha256':
        hashlib.sha256(json.dumps(stripped[0],sort_keys=True).encode()).hexdigest(),
        'diagnostic_only':True,'same_saved_rich_prompt':True,
        'tools_executed':False,'mode_semantics_not_proven_by_http_acceptance':True})
    secret = load_secret('NVIDIA_KEY', 'local')
    records = []
    started = time.monotonic()
    unknown = actual = 0
    with requests.Session() as session:
        session.trust_env = False
        # Each distinct setting is tested once; HTTP400 has no automatic retries.
        for label, effort in (('medium-recheck','medium'),('medium-numeric-62',62),('high-control','high')):
            if records and records[-1].get('http_status') == 200:
                break
            if time.monotonic()-started > 400 or actual+unknown+20480 > 61440:
                break
            payload = {**payloads['medium'], 'reasoning_effort':effort}
            atomic_json(out / (label+'-request.json'), {'payload':payload})
            print(json.dumps({'action':'REQUEST_STARTED','profile':label}),flush=True)
            record = {'profile':label,'effort':effort}
            call_started = time.monotonic()
            try:
                response = session.post('https://integrate.api.nvidia.com/v1/chat/completions',
                    headers={'Authorization':'Bearer '+secret,'Content-Type':'application/json'},
                    json=payload, timeout=(15,180), allow_redirects=False)
                record['http_status'] = response.status_code
                text = response.text.replace(secret,'[REDACTED]')
                if len(text.encode()) > 1048576:
                    raise ValueError('Oversized provider response')
                try:
                    body = json.loads(text)
                except ValueError:
                    body = {'unparsed_body':text[:2000]}
                atomic_json(out / (label+'-response.json'), {'http_status':response.status_code,'body':body})
                usage = body.get('usage',{})
                used = usage.get('total_tokens')
                if type(used) is int and used >= 0:
                    actual += used
                else:
                    unknown += 20480
                record['usage'] = usage
                if response.status_code == 200:
                    message = body.get('choices',[{}])[0].get('message',{})
                    record['content_present'] = bool(message.get('content'))
                    record['reasoning_present'] = bool(message.get('reasoning_content') or message.get('reasoning'))
                    try:
                        command = json.loads(message.get('content',''))
                        record['valid_command_json'] = set(command)=={'command','reason'}
                    except (ValueError,TypeError):
                        record['valid_command_json'] = False
                else:
                    record['error'] = body.get('error',body)
            except Exception as error:
                record['error_type'] = type(error).__name__
                unknown += 20480
            record['elapsed_s'] = round(time.monotonic()-call_started,2)
            records.append(record)
            atomic_json(out/'SUMMARY.json',{'diagnostic_only':True,'records':records,
                'requests':len(records),'actual_tokens':actual,'unknown_usage_reserved':unknown,
                'elapsed_s':round(time.monotonic()-started,2)})
            print(json.dumps(record),flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
