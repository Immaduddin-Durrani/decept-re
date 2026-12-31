"""Standalone provider-only check for the R2 adapter. Never authorizes episodes."""
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import ccplus_runner as runner, ccplus_live as live
else:
    import ccplus_runner as runner, ccplus_live as live


def verify_bundle(rows, root):
    payload = json.loads((root/'data/ccplus-r2/private/controls.json').read_bytes())
    seeds = json.loads((root/'configs/ccplus_r2_seeds.json').read_bytes())
    if payload['schedule_sha256'] != runner.PIN or set(payload['programs']) != {r['program_id'] for r in rows}:
        raise ValueError('Control roster differs from schedule')
    if set(seeds)!={r['program_slot'] for r in rows} or len(set(seeds.values()))!=85:
        raise ValueError('Invalid seed mapping')
    for r in rows:
        e = payload['programs'][r['program_id']]
        if e['seed']!=seeds[r['program_slot']] or e['answer']==e['rejected_input']:
            raise ValueError('Invalid control')
        if not 200000 <= e['seed'] <= 299999 or r['condition_code'] not in e['carriers']:
            raise ValueError('Invalid seed or missing carrier')
    return payload


def record(out, models, host_digest, probe, matches):
    # No prior serving receipt is required. Publish only after all checks pass.
    observations = {}
    for code in sorted(models):
        results = probe(code)
        if not results or any(x!=results[0] for x in results):
            raise ValueError('Missing or inconsistent credential observations')
        seen = results[0]
        if not seen['reported_models'] or not matches(code,seen) or len(seen['reported_versions'])>1:
            raise ValueError('Unexpected serving identity')
        observations[code] = seen
    if set(observations)!={'MMX','LAG','SUP'}:
        raise ValueError('Incomplete model roster')
    return runner.ccplus_worker.publish(out/'provider-observations.json',dict(
        schedule_sha256=runner.PIN,host_binding_sha256=host_digest,serving=observations,
        observed_utc=datetime.now(timezone.utc).isoformat(),scope='provider only'))


def provider_check(home, rows):
    sys.path[:0] = [str(runner.ROOT),str(runner.ROOT/'tools/external_study')]
    import episode_bridge as bridge
    import episode_state as state
    ctx = bridge.context()
    roster,counters = bridge.profiles(ctx)
    if any(roster[r['model_code']]['model_id']!=r['model_id'] for r in rows):
        raise ValueError('Profile mismatch')
    from portable.tier1_windows import retry_client
    from tier1_request_pacing import RequestPacer
    from mistral_stream_probe import credentials
    from post60_format_episode import exposure_observer
    from post60_format_runtime import response_diagnostics, redact_record
    from budget_calibration_probe_v2 import probe_messages, require_probe_command
    from nim_b0_client import conversation

    keys = credentials()
    if len(keys) not in (1,2):
        raise ValueError('Expected one or two configured credentials')
    out = home/'provider'/datetime.now(timezone.utc).strftime('check-%Y%m%dT%H%M%S%fZ')
    out.mkdir(parents=True)
    pacing = home/'provider/PACING.json'
    if pacing.exists() and state.load(pacing).get('in_flight'):
        raise ValueError('Review unresolved request before checking again')
    pacer = live.SharedPacer(RequestPacer(pacing),home/'provider/queue')
    ledger = dict(requests=0,tokens=0,reasoning=0,unknown_usage_reserved=0)
    limits = dict(max_requests=6*len(keys), max_api_tokens=1_000_000)
    deadline = time.monotonic()+3600
    def save(path,value):
        for key in keys:
            value = redact_record(value,key)
        state.save(path,value)

    def probe(code):
        observed = []
        for idx,key in enumerate(keys):
            folder = out/code/f'credential-{idx}'
            profile = roster[code]
            client = retry_client.make_client(profile,key,counters[code],
                lambda n,v:save(folder/n,v),lambda *a,**kw:None,deadline,ledger,limits,
                lambda:save(out/'API_LEDGER.json',ledger),observer=exposure_observer({}),
                pacer=pacer,credential_index=idx,allow_failover=False)
            for history in (False,True):
                client.reset('history' if history else 'simple')
                messages = probe_messages(history)
                reply = client.complete(messages,seed=20261019,timeout=905,remaining_tokens=1_000_000)
                require_probe_command(reply.calls,reply.malformed)
                local = counters[code].count(conversation(messages),effort=profile['effort'],
                    template_kwargs=profile['profile'].get('template_kwargs'))
                if abs(local-reply.tokens_in)>64:
                    raise ValueError('Tokenizer mismatch')
            streams = list(folder.rglob('*-stream.json'))
            if (len(streams)!=2 or len(list(folder.rglob('*-request.json')))!=2
                    or not all(state.load(p).get('done') for p in streams)):
                raise ValueError('Incomplete check evidence')
            diag = response_diagnostics(folder)
            observed.append({k:diag[k] for k in ('reported_models','reported_versions')})
        return observed

    with patch.object(retry_client,'MODELS',tuple(bridge.MODELS.values())):
        digest = record(out,roster,state.identity(ctx[5]),probe,bridge.identity_matches)
    print('Provider observations saved',out,digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-provider',action='store_true',help='Send two diagnostic requests per model per credential')
    args = parser.parse_args()
    rows = runner.schedule()
    verify_bundle(rows,runner.ROOT)
    print('Validated private control and seed coverage offline')
    if args.check_provider:
        home = runner.RUNTIME_HOME/'supervisor'
        with runner.owner(home):
            provider_check(home,rows)


if __name__=='__main__':
    main()
