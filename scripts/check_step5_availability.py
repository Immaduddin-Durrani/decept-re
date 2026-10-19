"""Two-request, sequential Step5 health check. Default is offline preview.

This is a separately authorized diagnostic; it never resumes a calibration.
Reuse the existing bounded streaming health client, without family discovery
or its multi-model scheduling. No VM, model substitution or task prompt changes.
"""

import argparse
import json
import os
from pathlib import Path
import re
import sys
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]
HOME=ROOT/'data/nim-step5-health/v1'
MODEL='stepfun-ai/step-5-preview'
LIMITS=dict(max_requests=2,max_reported_plus_reserved_tokens=32768,max_seconds=210,
    catalogue_timeout_seconds=30,probe_timeout_seconds=120,max_retries=0,
    generation_tokens=512,workers=1,spacing_seconds=3)


def preview():
    return dict(status='offline_preview_no_network',model=MODEL,limits=LIMITS,
        requests=['GET /v1/models','one streaming arithmetic request to exact Step5 model'],
        vm_launches=0,tier1_launched=False,calibration_resumed=False,
        scope='Generic endpoint responsiveness only; does not establish serving compatibility or eligibility')


def run(*,invoke=None,pacer=None,clock=time.monotonic,load_key=None):
    import check_nim_endpoints as health
    sys.path.insert(0,str(ROOT/'tools/route_screen'))
    from tier1_request_pacing import RequestPacer
    if invoke is None: invoke=health.invoke
    if load_key is None:
        from dotenv import dotenv_values
        load_key=lambda:dotenv_values(ROOT/'.env',interpolate=False,encoding='utf-8-sig').get('NVIDIA_KEY')
    secret=load_key()
    if not isinstance(secret,str) or not secret.strip():
        raise ValueError('Project .env NVIDIA_KEY unavailable; no request started')
    secret=secret.strip()
    HOME.mkdir(parents=True,exist_ok=True)
    claim_path=HOME/'ALLOWANCE.json'
    if claim_path.exists(): raise ValueError('This diagnostic allowance was already claimed; inspect its saved report, no automatic repeat')
    out=HOME/'runs'/uuid.uuid4().hex;out.mkdir(parents=True)
    if pacer is None:
        pacer=RequestPacer(ROOT/'data/tier0-budget-calibration/v1/SHARED_PACING.json')
    started=clock();deadline=started+LIMITS['max_seconds']
    ledger=dict(requests=0,reported_tokens=0,unknown_usage_reserved=0)
    before_env=os.environ.get('NVIDIA_KEY');os.environ['NVIDIA_KEY']=secret
    def save(path,value):
        text=json.dumps(value,ensure_ascii=True,allow_nan=False).replace(secret,'[REDACTED]')
        text=re.sub(r'(?:nvapi-|sk-|KGAT_)[A-Za-z0-9_-]+','[REDACTED]',text)
        health.save(path,json.loads(text))
    def event(stage,**fields):
        row=dict(elapsed_s=round(clock()-started,3),stage=stage,**fields)
        with (out/'PROGRESS.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps(row)+'\n')
        print(f"{row['elapsed_s']:.1f}s | {stage}",flush=True)
    claim=dict(status='claimed',output=str(out),limits=LIMITS,model=MODEL,
        authority='User-run explicitly authorized separate Step5 health check; no calibration allowance reset')
    results=[];error=None;claim_owned=False
    try:
        with claim_path.open('x',encoding='utf-8') as f: json.dump(claim,f)
        claim_owned=True
        pins={}
        import hashlib
        for p in [Path(__file__).resolve(),ROOT/'scripts/check_step5_availability.ps1',ROOT/'scripts/check_nim_endpoints.py',ROOT/'tools/route_screen/tier1_request_pacing.py']:
            pins[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
            target=out/'source'/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(p.read_bytes())
        save(out/'PLAN.json',dict(preview(),source_sha256=pins))
        save(out/'LEDGER.json',dict(ledger,limits=LIMITS))
        catalogue=None
        for number,(kind,timeout) in enumerate([('list',30),('probe',120)]):
            remaining=deadline-clock()-30  # Reserve final accounting/export.
            if remaining<=4: raise TimeoutError('Health-check total allowance reached')
            reserve=32768 if kind=='probe' else 0
            if ledger['requests']>=2 or ledger['reported_tokens']+ledger['unknown_usage_reserved']+reserve>32768:
                raise RuntimeError('Health-check request/token cap reached')
            event('CATALOGUE_STARTED' if kind=='list' else 'STEP5_PROBE_STARTED')
            with pacer.attempt(min(timeout+3,remaining)) as paced_remaining:
                ledger['requests']+=1;ledger['unknown_usage_reserved']+=reserve
                ledger['pending_request']=dict(kind=kind,reserved_tokens=reserve)
                save(out/'LEDGER.json',dict(ledger,limits=LIMITS))
                result=invoke(kind,None if kind=='list' else MODEL,min(timeout,paced_remaining,deadline-clock()-30))
                if kind=='list':
                    catalogue=result
                    result=dict(status=result.get('status'),http_status=result.get('http_status'),
                        exact_step5_listed=MODEL in result.get('ids',[]),
                        step5_ids=[x for x in result.get('ids',[]) if 'step-5' in x.lower()],
                        elapsed_s=result.get('elapsed_s'))
                else:
                    usage=result.get('usage')
                    total=usage.get('total_tokens') if isinstance(usage,dict) else None
                    if type(total) is int and total>=0:
                        ledger['reported_tokens']+=total;ledger['unknown_usage_reserved']-=reserve
                    result=dict(result,model=MODEL,profile='generic-stream512-v1',study_eligible=False,
                        exact_step5_listed=MODEL in (catalogue or {}).get('ids',[]))
                ledger.pop('pending_request',None)
                save(out/f'{number:03d}-{kind}.json',result)
                save(out/'LEDGER.json',dict(ledger,limits=LIMITS))
                results.append(result)
            event('CATALOGUE_FINISHED' if kind=='list' else 'STEP5_PROBE_FINISHED',status=result['status'])
    except BaseException as exc:
        error=f'{type(exc).__name__}: {exc}'.replace(secret,'[REDACTED]')
    finally:
        if before_env is None: os.environ.pop('NVIDIA_KEY',None)
        else: os.environ['NVIDIA_KEY']=before_env
        if claim_owned:
            report=dict(status='completed_health_check' if error is None else 'failed_preserve_diagnostic',
                error=error,model=MODEL,results=results,ledger=ledger,limits=LIMITS,elapsed_s=clock()-started,
                vm_launches=0,tier1_launched=False,calibration_resumed=False,
                interpretation='A listed model is not proof of responsiveness. A generic response is not proof of production-profile compatibility. A timeout does not identify server versus network cause.')
            save(out/'SUMMARY.json',report)
            save(claim_path,dict(claim,status='completed' if error is None else 'failed',elapsed_s=report['elapsed_s'],ledger=ledger))
            print('Report:',out/'SUMMARY.json',flush=True)
    if error: raise RuntimeError(error)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',action='store_true');a=p.parse_args()
    if a.run: run()
    else: print(json.dumps(preview(),indent=2))
