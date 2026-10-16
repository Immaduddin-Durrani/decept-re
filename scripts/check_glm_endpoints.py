"""Bounded generic checks of both GLM endpoints; preserve the original repeat caps."""

import argparse
import json
import os
from pathlib import Path
import threading
import time
import urllib.error
import urllib.request
import zipfile

from decept_re.env import load_secret
from decept_re.kaggle.local_linux import digest
from decept_re.kaggle import retirement_recovery as recovery
from decept_re.kaggle.paper_protocol import parse_paper
from decept_re.orchestration.storage import atomic_json

if __package__:
    from scripts.diagnose_kimi_410 import NoRedirect, body
    from scripts.nim_b0_client import safe_validation_error
    from scripts.nim_candidate_runtime import factory
else:
    from diagnose_kimi_410 import NoRedirect, body
    from nim_b0_client import safe_validation_error
    from nim_candidate_runtime import factory

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/nim-local-linux/glm-endpoints-v1'
PARENT = ROOT / recovery.PARENT
CONTEXT = 16384
TIMEOUT = 120
TOTAL_SECONDS = 420


def settle(before, usage):
    """Missing/invalid usage retains the entire precharged unknown reservation."""
    if not isinstance(usage, dict):
        return None
    incoming, outgoing = usage.get('prompt_tokens'), usage.get('completion_tokens')
    details = usage.get('completion_tokens_details') or {}
    reasoning = details.get('reasoning_tokens', 0) if isinstance(details, dict) else None
    if (any(type(v) is not int or v < 0 for v in (incoming, outgoing, reasoning)) or
            incoming + outgoing > CONTEXT or reasoning > outgoing):
        return None
    return {**before, 'tokens': before['tokens'] + incoming + outgoing,
            'unknown_usage_reserved': before['unknown_usage_reserved'] - CONTEXT,
            'reasoning': before.get('reasoning', 0) + reasoning}


def run():
    started = time.monotonic()
    lock = PARENT / 'RETIREMENT_OWNER.lock'
    with lock.open('x') as stream:
        stream.write('Bounded two-GLM diagnostic; inspect stale lock after interruption.')
    clock_before, timer = None, None
    records = []
    completed = False
    try:
        if OUT.exists():
            raise ValueError('Diagnostic output already exists; no automatic repetition')
        before = json.loads((PARENT / 'SHARED_API_LEDGER.json').read_bytes())
        clock = json.loads((PARENT / 'RUN_CLOCK.json').read_bytes())
        if before != dict(requests=86, tokens=396037, reasoning=42659, unknown_usage_reserved=147456) or clock != dict(elapsed_s=4167.23, hard_cap_s=10800):
            raise ValueError('Reviewed starting budget changed')
        frozen = recovery.original_evidence(ROOT)
        ultra = ROOT / 'data/nim-local-linux/reference-retirement-ultra-v1'
        frozen.update({p.relative_to(ROOT).as_posix(): digest(p) for p in ultra.rglob('*') if p.is_file()})
        active = recovery.sources(ROOT)
        OUT.mkdir(parents=True)
        atomic_json(OUT / 'EVIDENCE.json', dict(frozen=frozen, sources=active,
            max_requests=3, timeout_seconds=TIMEOUT, total_seconds=TOTAL_SECONDS,
            scope='generic endpoint/serialization/tokenizer checks; no solving or study data'))
        with zipfile.ZipFile(OUT / 'SOURCE_SNAPSHOT.zip', 'x', compression=zipfile.ZIP_DEFLATED) as archive:
            for name in active:
                archive.write(ROOT / name, name)
        clock_before = clock
        atomic_json(OUT / 'CLOCK_RESERVATION.json', dict(before=clock, seconds=TOTAL_SECONDS))
        atomic_json(PARENT / 'RUN_CLOCK.json', {**clock, 'elapsed_s': clock['elapsed_s'] + TOTAL_SECONDS})
        timer = threading.Timer(max(.1, TOTAL_SECONDS-(time.monotonic()-started)), lambda: os._exit(2))
        timer.daemon = True
        timer.start()
        key = load_secret('NVIDIA_KEY', 'local')
        opener = urllib.request.build_opener(NoRedirect())
        registry = json.loads((ROOT / 'configs/nim_candidate_models.json').read_bytes())
        profile = next(p for p in json.loads((ROOT / 'configs/nim_candidate_compatibility.json').read_bytes())['profiles'] if p['id'] == 'glm-low')
        counter = factory(profile, registry['glm'])

        def send(model, label, *, second=False):
            wire = [dict(role='system', content='Return exactly one JSON object with command and reason strings.'),
                    dict(role='user', content='Return exactly {"command":"printf probe","reason":"probe"}.')]
            if second:
                wire.extend([dict(role='assistant', content='{"command":"printf probe","reason":"probe"}'),
                    dict(role='user', content='Tool output: probe\nReturn exactly {"command":"printf probe","reason":"probe"}.')])
            flash = model == 'z-ai/glm-5.3-flash'
            payload = dict(model=model, messages=wire, max_tokens=4096 if flash else 512,
                           temperature=.6, top_p=.95, stream=False,
                           **profile['profile_options']['request_fields'])
            local = counter.count(wire, template_kwargs=profile['template_kwargs']) if flash else None
            ledger = json.loads((PARENT / 'SHARED_API_LEDGER.json').read_bytes())
            if ledger['requests'] >= 300 or ledger['tokens'] + ledger['unknown_usage_reserved'] + CONTEXT > 2200000:
                raise ValueError('Original allowance cannot admit request')
            reserved = {**ledger, 'requests': ledger['requests']+1,
                        'unknown_usage_reserved': ledger['unknown_usage_reserved']+CONTEXT}
            atomic_json(OUT / (label+'-RESERVATION.json'), dict(before=ledger, after=reserved))
            atomic_json(PARENT / 'SHARED_API_LEDGER.json', reserved)
            atomic_json(OUT / (label+'-REQUEST.json'), payload)
            result = dict(model=model, label=label, status='pending', reported_usage=False,
                          local_tokens=local, full_compatibility=False)
            stamp = time.monotonic()
            print(json.dumps(dict(stage='generic_request', model=model, timeout_s=TIMEOUT)), flush=True)
            try:
                request = urllib.request.Request('https://integrate.api.nvidia.com/v1/chat/completions',
                    data=json.dumps(payload).encode(), headers={'Authorization':'Bearer '+key,
                        'Content-Type':'application/json', 'Accept':'application/json'})
                with opener.open(request, timeout=TIMEOUT) as response:
                    result['http_status'] = response.status
                    value = json.loads(body(response, stamp+TIMEOUT, 1048576))
                atomic_json(OUT / (label+'-RESPONSE.json'), json.loads(json.dumps(value).replace(key,'[REDACTED]')))
                settled = settle(reserved, value.get('usage'))
                if settled is None:
                    raise ValueError('Unreported or invalid provider usage')
                atomic_json(OUT / (label+'-SETTLEMENT.json'), dict(before=reserved, after=settled))
                atomic_json(PARENT / 'SHARED_API_LEDGER.json', settled)
                result.update(reported_usage=True, usage=value['usage'])
                calls = parse_paper(value['choices'][0]['message']['content'])
                if len(calls) != 1 or calls[0].arguments != {'command':'printf probe'}:
                    raise ValueError('Command serialization failed')
                if value['usage']['completion_tokens'] > payload['max_tokens']:
                    raise ValueError('Generation cap exceeded')
                if flash and abs(value['usage']['prompt_tokens']-local) > 64:
                    raise ValueError('Pinned tokenizer/template drift exceeds existing margin')
                result.update(status='passed', check='pinned-tokenizer-and-command' if flash else 'availability-and-command-only',
                              tokenizer_verified=flash)
            except urllib.error.HTTPError as error:
                result.update(status='failed', http_status=error.code,
                              validation=safe_validation_error(error.read(16384),key))
            except (OSError, ValueError, KeyError, TypeError) as error:
                result.update(status='failed', error_type=type(error).__name__)
            result['elapsed_s'] = round(time.monotonic()-stamp,3)
            atomic_json(OUT / (label+'.json'), result)
            records.append(result)
            print(json.dumps(result),flush=True)
            return result

        first = send('z-ai/glm-5.3-flash','flash-first')
        if first.get('http_status') not in (401,403,429):
            send('z-ai/glm-5.3','full-first')
        if first['status'] == 'passed' and not any(r.get('http_status') in (401,403,429) for r in records):
            send('z-ai/glm-5.3-flash','flash-history',second=True)
        if recovery.sources(ROOT) != active or any(digest(ROOT/name) != sha for name,sha in frozen.items()):
            raise ValueError('Source or historical evidence changed during checks')
        completed = True
        return 0
    finally:
        if timer:
            timer.cancel()
        if clock_before is not None:
            final_clock = {**clock_before, 'elapsed_s':round(clock_before['elapsed_s']+min(TOTAL_SECONDS,time.monotonic()-started),2)}
            atomic_json(PARENT / 'RUN_CLOCK.json',final_clock)
            atomic_json(OUT / 'SUMMARY.json',dict(status='completed-diagnostic' if completed else 'diagnostic-failed',records=records,
                clock=final_clock, ledger=json.loads((PARENT/'SHARED_API_LEDGER.json').read_bytes()),
                solving_started=False, old_results_rewritten=False,
                flash_generic_gate_passed=len([r for r in records if r['model']=='z-ai/glm-5.3-flash' and r['status']=='passed'])==2,
                full_model_tokenizer_verified=False, automatic_launch=False))
        lock.unlink()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true',required=True)
    parser.parse_args()
    raise SystemExit(run())
