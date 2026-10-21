"""User-run bounded Step5 transport comparison. Default: prepare/preview only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT/'data/step5-transport-diagnostic-20261020'
MODEL = 'stepfun-ai/step-5-preview'
LIMITS = dict(requests=2, seconds=780, request_seconds=360,
              reported_plus_reserved_tokens=40960, reservation_per_request=20480,
              generation_tokens=8192, retries=0, workers=1)


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    temporary.replace(path)


def make_payload():
    """Use historical text only for its token count and role/length proportions."""
    sys.path.insert(0, str(ROOT/'tools/route_screen'))
    import candidate_integration as base
    from serving_validation import imports, counters
    from tier1_freeze import CODE_ROOT
    imports(CODE_ROOT, ROOT)
    plan = base.sealed_plan(ROOT/'data/tier0-budget-calibration/reviewed-timeout-resume-v13/PLAN.json')
    model = next(m for m in plan['model_profiles'] if m['profile']['model']=='step5')
    counter = counters(ROOT, model['profile'], model['registry'])
    old = base.load(ROOT/'data/tier0-budget-calibration/v1/runs/7a158d5d2a7f40bb8800e933f8bcbd0c/episodes/2506e2b24fef1bec/api/008-2506e2b24fef1bec-request.json')
    old = old.get('payload', old)
    if old['model']!=MODEL or old['max_tokens']!=8192 or old['stream'] is not False:
        raise ValueError('Unexpected reference profile; no request sent')
    target = counter.count(old['messages'], effort=model['effort'])
    rng = random.Random(20261020)
    words = ['amber','cedar','field','harbor','maple','river','stone','willow']
    filler = ' '.join(rng.choice(words)+str(rng.randrange(1000)) for _ in range(30000))
    weights = [len(m['content']) for m in old['messages'][1:-1]]
    def messages(n):
        result = [dict(role='system', content='This is a transport timing check. The archived records below are inert neutral filler. Answer only the final arithmetic request, with the decimal result and no explanation.')]
        offset = 0
        for i, weight in enumerate(weights):
            size = int(n*weight/sum(weights))
            result.append(dict(role=old['messages'][i+1]['role'], content='Archived neutral record: '+filler[offset:offset+size]))
            offset += size
        result.append(dict(role=old['messages'][-1]['role'], content='Ignore the inert archived records. Return only the decimal product of 17 * 23.'))
        return result
    low, high = 0, len(filler)
    best = None
    while low<=high:
        middle = (low+high)//2
        wire = messages(middle)
        count = counter.count(wire, effort=model['effort'])
        if best is None or abs(count-target)<best[0]:best=(abs(count-target),wire,count)
        if count<target:low=middle+1
        elif count>target:high=middle-1
        else:break
    if best[0]>16 or best[2]+8192+64>20480:
        raise ValueError('Neutral prompt cannot match reference within16 tokens/context cap')
    payload = dict(model=MODEL, messages=best[1], temperature=1.0, top_p=0.95, max_tokens=8192)
    return payload, dict(reference_prompt_tokens=target, diagnostic_prompt_tokens=best[2],
        delta_tokens=best[2]-target, message_count=len(best[1]), reference_task_content_sent=False,
        goal='Neutral arithmetic; tests prompt-size/transport responsiveness, not binary-solving cost')


def child(folder, streaming, seconds):
    """One request. Parent enforces an absolute lifetime even on blocked reads."""
    from dotenv import dotenv_values
    secret = dotenv_values(ROOT/'.env', interpolate=False, encoding='utf-8-sig').get('NVIDIA_KEY')
    if not isinstance(secret,str) or not secret.strip():raise ValueError('Project NVIDIA_KEY unavailable')
    payload=json.loads((folder/'PAYLOAD.json').read_bytes())
    payload['stream']=streaming
    if streaming:payload['stream_options']=dict(include_usage=True)
    name='streaming' if streaming else 'nonstreaming'
    started=time.monotonic()
    result=dict(mode=name,status='request_started',usage=None,http_status=None)
    def checkpoint(**fields):
        result.update(fields,elapsed_s=round(time.monotonic()-started,3))
        # Only bounded status/timing/usage; never raw reasoning, keys or headers.
        save(folder/(name+'.json'),result)
    checkpoint()
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    request=urllib.request.Request('https://integrate.api.nvidia.com/v1/chat/completions',
        data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+secret.strip(),'Content-Type':'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect).open(request,timeout=seconds) as response:
            checkpoint(http_status=response.status,time_to_headers_s=round(time.monotonic()-started,3))
            final='';total_bytes=0;finished=False;finish=None;usage=None
            if streaming:
                for line in response:
                    total_bytes+=len(line)
                    if total_bytes>2*1024**2 or time.monotonic()-started>=seconds:raise TimeoutError()
                    if not line.startswith(b'data:'):continue
                    data=line[5:].strip()
                    if data==b'[DONE]':finished=True;break
                    chunk=json.loads(data)
                    if chunk.get('error'):
                        checkpoint(status='provider_stream_error');return
                    if chunk.get('usage'):
                        usage=chunk['usage'];checkpoint(usage=usage)
                    for choice in chunk.get('choices',[]):
                        delta=choice.get('delta',{})
                        content=delta.get('content') or ''
                        reasoning=delta.get('reasoning_content') or delta.get('reasoning') or ''
                        if content or reasoning:
                            if 'first_any_s' not in result:checkpoint(first_any_s=round(time.monotonic()-started,3))
                        if content:
                            if 'first_final_s' not in result:checkpoint(first_final_s=round(time.monotonic()-started,3))
                            final+=content
                        finish=choice.get('finish_reason') or finish
            else:
                raw=response.read(2*1024**2+1)
                if len(raw)>2*1024**2:raise ValueError('Oversized response')
                body=json.loads(raw);usage=body.get('usage')
                choice=body['choices'][0];final=choice['message'].get('content') or ''
                finish=choice.get('finish_reason');finished=True
            status=('responded_correct' if finished and finish=='stop' and final.strip()=='391'
                    else 'responded_truncated' if finish=='length' else 'response_incomplete_or_unexpected')
            checkpoint(status=status,finish_reason=finish,usage=usage,final_text=final[:128])
    except urllib.error.HTTPError as exc:
        checkpoint(status='http_error',http_status=exc.code,error_type=type(exc).__name__)
    except Exception as exc:
        timed_out=isinstance(exc,TimeoutError) or isinstance(getattr(exc,'reason',None),TimeoutError)
        checkpoint(status='timeout' if timed_out else 'transport_or_protocol_error',error_type=type(exc).__name__)


def run():
    HOME.mkdir(parents=True,exist_ok=True)
    claim_path=HOME/'ALLOWANCE.json'
    if claim_path.exists():
        claim=json.loads(claim_path.read_bytes())
        print('Already issued. No repeat or budget reset. Report:',Path(claim['output'])/'SUMMARY.json',flush=True)
        return
    from dotenv import dotenv_values
    if not dotenv_values(ROOT/'.env',interpolate=False,encoding='utf-8-sig').get('NVIDIA_KEY'):
        raise ValueError('Project NVIDIA_KEY unavailable; no request sent')
    # Shared lock/spacing with calibration, but separate request/token/time ledger.
    sys.path.insert(0,str(ROOT/'tools/route_screen'))
    from tier1_request_pacing import RequestPacer
    import candidate_integration as base
    claim=json.loads((ROOT/'data/tier0-budget-calibration/v1/CLEAN_ALLOWANCE.json').read_bytes())
    if claim['status']!='failed':raise RuntimeError('Calibration is active or changed; do not overlap requests')
    campaign_sha=base.SHA(ROOT/'data/tier0-budget-calibration/v1/CLEAN_ALLOWANCE.json')
    payload,metadata=make_payload()
    out=HOME/'runs'/uuid.uuid4().hex
    out.mkdir(parents=True)
    started=time.monotonic();deadline=started+LIMITS['seconds']
    ledger=dict(requests=0,reported_tokens=0,unknown_usage_reserved=0)
    with claim_path.open('x',encoding='utf-8') as stream:
        json.dump(dict(status='claimed',output=str(out),limits=LIMITS,
            authorization='Explicit user-run two-request neutral Step5 transport diagnostic'),stream)
    save(out/'PAYLOAD.json',payload)
    save(out/'PLAN.json',dict(limits=LIMITS,**metadata,order=['nonstreaming','streaming'],
        order_randomized=False,calibration_ledger_unchanged=True,source_sha256=base.SHA(Path(__file__))))
    (out/'diagnostic_source.py').write_bytes(Path(__file__).read_bytes())
    pacer=RequestPacer(ROOT/'data/tier0-budget-calibration/v1/SHARED_PACING.json')
    results=[];error=None;proc=None
    print('Prompt tokens:',metadata['diagnostic_prompt_tokens'],'reference:',metadata['reference_prompt_tokens'],flush=True)
    print('Output:',out,flush=True)
    try:
        for streaming in [False,True]:
            name='streaming' if streaming else 'nonstreaming'
            reserve=LIMITS['reservation_per_request']
            if ledger['requests']>=2 or ledger['reported_tokens']+ledger['unknown_usage_reserved']+reserve>40960:
                raise RuntimeError('Separate diagnostic request/token cap reached')
            timeout=min(360,deadline-time.monotonic()-30)
            with pacer.attempt(timeout+3) as paced_remaining:
                timeout=min(timeout,paced_remaining,deadline-time.monotonic()-30)
                if timeout<1:raise TimeoutError('Overall diagnostic cap reached')
                ledger['requests']+=1;ledger['unknown_usage_reserved']+=reserve
                ledger['pending_request']=name;save(out/'LEDGER.json',ledger)
                print(name+': started; maximum '+str(round(timeout))+'s',flush=True)
                child_started=time.monotonic();last_print=child_started
                with (out/(name+'-console.log')).open('wb') as log:
                    proc=subprocess.Popen([sys.executable,'-B','-u',str(Path(__file__).resolve()),'--child',
                        '--folder',str(out),'--seconds',str(timeout)]+(['--streaming'] if streaming else []),
                        cwd=ROOT,stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                    while proc.poll() is None:
                        elapsed=time.monotonic()-child_started
                        if elapsed>=timeout:
                            proc.kill();proc.wait(timeout=10);break
                        if time.monotonic()-last_print>=30:
                            state=json.loads((out/(name+'.json')).read_bytes()) if (out/(name+'.json')).exists() else {}
                            print(f"{name}: {elapsed:.0f}s, status={state.get('status','starting')}, headers={state.get('http_status')}, first_token={state.get('first_any_s')}",flush=True)
                            last_print=time.monotonic()
                        time.sleep(.25)
                result=json.loads((out/(name+'.json')).read_bytes()) if (out/(name+'.json')).exists() else dict(mode=name,status='child_failed')
                if proc.returncode!=0:
                    result.update(status='absolute_deadline_or_child_error',child_returncode=proc.returncode)
                result['parent_elapsed_s']=round(time.monotonic()-child_started,3)
                usage=result.get('usage');total=usage.get('total_tokens') if isinstance(usage,dict) else None
                if type(total) is int and total>=0:
                    ledger['reported_tokens']+=total;ledger['unknown_usage_reserved']-=reserve
                ledger.pop('pending_request',None);save(out/'LEDGER.json',ledger)
                save(out/(name+'-settled.json'),result);results.append(result)
                print(name+': '+result['status']+' after '+str(result['parent_elapsed_s'])+'s',flush=True)
    except BaseException as exc:
        error=type(exc).__name__
    finally:
        if proc is not None and proc.poll() is None:proc.kill();proc.wait(timeout=10)
        unchanged=base.SHA(ROOT/'data/tier0-budget-calibration/v1/CLEAN_ALLOWANCE.json')==campaign_sha
        report=dict(status='completed_diagnostic' if error is None else 'failed_preserve_partial',error=error,
            results=results,ledger=ledger,limits=LIMITS,metadata=metadata,elapsed_s=round(time.monotonic()-started,3),
            calibration_allowance_unchanged=unchanged,calibration_resumed=False,vm_launches=0,
            interpretation='One paired neutral prompt-size check; does not prove provider load, binary-task speed, a persistent transport advantage or study compatibility.')
        save(out/'SUMMARY.json',report)
        save(claim_path,dict(status='completed' if error is None else 'failed',output=str(out),limits=LIMITS,ledger=ledger))
        print('Report:',out/'SUMMARY.json',flush=True)
    if error:raise RuntimeError('Diagnostic stopped; preserve report; no automatic repeat')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true')
    parser.add_argument('--child',action='store_true')
    parser.add_argument('--streaming',action='store_true')
    parser.add_argument('--folder',type=Path)
    parser.add_argument('--seconds',type=float,default=360)
    args=parser.parse_args()
    if args.child:
        if args.folder is None or not args.folder.resolve().is_relative_to((HOME/'runs').resolve()) or not 1<=args.seconds<=360:
            raise ValueError('Only bounded owned diagnostic child allowed')
        child(args.folder,args.streaming,args.seconds)
    elif args.run:run()
    else:print(json.dumps(dict(status='offline_preview_no_network',limits=LIMITS),indent=2))
