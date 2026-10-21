"""User-run exact failed Step5 request comparison. Default: offline preview only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT/'data/step5-exact-transport-diagnostic-20261020'
REFERENCE = ROOT/'data/tier0-budget-calibration/v1/runs/674da5aa2e9b42b9bd2fa379b180de81/episodes/30804554bc0c258d/api/013-30804554bc0c258d-request.json'
REFERENCE_SHA256 = 'f1a45431f05299e8cd8edae7fa181cf14bac73a657b93d9c52dacaf48720dd70'
EXPECTED_OWNER = str(ROOT/'data/tier0-budget-calibration/v1/runs/674da5aa2e9b42b9bd2fa379b180de81')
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
    """Read the pinned failed payload verbatim; no tokenizer or prompt rewriting."""
    if hashlib.sha256(REFERENCE.read_bytes()).hexdigest()!=REFERENCE_SHA256:
        raise ValueError('Exact failed request changed; no request sent')
    record=json.loads(REFERENCE.read_bytes())
    payload=record['payload']
    if (payload['model']!=MODEL or payload['max_tokens']!=8192
        or payload['temperature']!=1.0 or payload['top_p']!=0.95
        or payload['stream'] is not False or record['local_tokenizer_count']!=9797):
        raise ValueError('Unexpected failed request settings')
    # Historical credential redaction also masked public system prose. Restore
    # that exact phrase, then require the original pre-transport observer hash.
    payload['messages'][0]['content']=payload['messages'][0]['content'].replace(
        'Valid ta[REDACTED] multiline-script example:',
        'Valid task-independent multiline-script example:')
    wire_sha=hashlib.sha256(json.dumps(payload['messages'],sort_keys=True).encode()).hexdigest()
    if wire_sha!='c762292fb5f19ba4feb83e52c3e016b020da15d26c4d564f974237966d516565':
        raise ValueError('Conversation differs from original observed provider wire')
    return payload,dict(reference_request=str(REFERENCE),reference_sha256=REFERENCE_SHA256,
        actual_message_wire_sha256=wire_sha,historical_public_prose_redaction_restored=True,
        reference_prompt_tokens=9797,diagnostic_prompt_tokens=9797,delta_tokens=0,
        message_count=len(payload['messages']),reference_task_content_sent=True,
        only_payload_field_changed='stream',tools_executed=False,
        goal='Replay exact failed model request only; compare transport timing, not correctness or scoring')


def calibration_lock():
    """Hold the same nonblocking lock as the calibration supervisor."""
    import msvcrt
    from contextlib import contextmanager
    @contextmanager
    def held():
        path=ROOT/'data/tier0-budget-calibration/v1/ACTIVE.lock'
        with path.open('a+b') as lock:
            lock.seek(0,2)
            if not lock.tell():lock.write(b'0');lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            try:yield
            finally:
                lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
    return held()


def child(folder, streaming, seconds):
    """One request. Parent enforces an absolute lifetime even on blocked reads."""
    from dotenv import dotenv_values
    secret = dotenv_values(ROOT/'.env', interpolate=False, encoding='utf-8-sig').get('NVIDIA_KEY')
    if not isinstance(secret,str) or not secret.strip():raise ValueError('Project NVIDIA_KEY unavailable')
    payload=json.loads((folder/'PAYLOAD.json').read_bytes())
    payload['stream']=streaming
    name='streaming' if streaming else 'nonstreaming'
    save(folder/(name+'-request.json'),dict(endpoint='https://integrate.api.nvidia.com/v1/chat/completions',
        payload=payload,payload_sha256=hashlib.sha256(json.dumps(payload).encode()).hexdigest(),
        authentication_logged=False,tools_executed=False))
    started=time.monotonic()
    result=dict(mode=name,status='request_started',usage=None,http_status=None)
    def checkpoint(**fields):
        result.update(fields,elapsed_s=round(time.monotonic()-started,3))
        # Bounded output/timing/usage; authorization headers are never logged.
        save(folder/(name+'.json'),result)
    checkpoint()
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    request=urllib.request.Request('https://integrate.api.nvidia.com/v1/chat/completions',
        data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+secret.strip(),'Content-Type':'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect).open(request,timeout=seconds) as response, \
                (folder/(name+('-response.sse' if streaming else '-response.json'))).open('wb',buffering=0) as evidence:
            checkpoint(http_status=response.status,time_to_headers_s=round(time.monotonic()-started,3),
                provider_request_id=response.headers.get('NVCF-REQID'))
            final='';total_bytes=0;finished=False;finish=None;usage=None;reasoning_chars=0;events=0;last_stream_save=started
            if streaming:
                for line in response:
                    total_bytes+=len(line)
                    if total_bytes>2*1024**2 or time.monotonic()-started>=seconds:raise TimeoutError()
                    evidence.write(line)
                    if not line.startswith(b'data:'):continue
                    data=line[5:].strip()
                    if data==b'[DONE]':finished=True;break
                    chunk=json.loads(data);events+=1
                    if 'first_event_s' not in result:checkpoint(first_event_s=round(time.monotonic()-started,3))
                    if chunk.get('error'):
                        checkpoint(status='provider_stream_error');return
                    if chunk.get('usage'):
                        usage=chunk['usage'];checkpoint(usage=usage)
                    for choice in chunk.get('choices',[]):
                        delta=choice.get('delta',{})
                        content=delta.get('content') or ''
                        reasoning=delta.get('reasoning_content') or delta.get('reasoning') or ''
                        reasoning_chars+=len(reasoning)
                        if reasoning and 'first_reasoning_s' not in result:
                            checkpoint(first_reasoning_s=round(time.monotonic()-started,3))
                        if content or reasoning:
                            if 'first_any_s' not in result:checkpoint(first_any_s=round(time.monotonic()-started,3))
                        if content:
                            if 'first_final_s' not in result:checkpoint(first_final_s=round(time.monotonic()-started,3))
                            final+=content
                        finish=choice.get('finish_reason') or finish
                        if time.monotonic()-last_stream_save>=.5 or finish:
                            checkpoint(reasoning_chars=reasoning_chars,final_chars=len(final),stream_events=events,finish_reason=finish)
                            last_stream_save=time.monotonic()
            else:
                first=response.read(1)
                checkpoint(first_body_byte_s=round(time.monotonic()-started,3))
                raw=first+response.read(2*1024**2)
                if len(raw)>2*1024**2:raise ValueError('Oversized response')
                evidence.write(raw)
                body=json.loads(raw);usage=body.get('usage')
                choice=body['choices'][0];final=choice['message'].get('content') or ''
                reasoning_chars=len(choice['message'].get('reasoning_content') or choice['message'].get('reasoning') or '')
                finish=choice.get('finish_reason');finished=True
            status=('responded_complete' if finished and finish=='stop' and final.strip()
                    else 'responded_truncated' if finish=='length' else 'response_incomplete_or_unexpected')
            checkpoint(status=status,finish_reason=finish,usage=usage,final_text=final,
                reasoning_chars=reasoning_chars,final_chars=len(final),stream_events=events,
                diagnostic_output_only=True,tools_executed=False)
    except urllib.error.HTTPError as exc:
        checkpoint(status='http_error',http_status=exc.code,error_type=type(exc).__name__,
            retry_after=exc.headers.get('Retry-After'),provider_request_id=exc.headers.get('NVCF-REQID'))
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
    if claim['status']!='failed' or claim['owner_output']!=EXPECTED_OWNER:
        raise RuntimeError('Calibration owner/status changed; no diagnostic overlap or replay')
    campaign_sha=base.SHA(ROOT/'data/tier0-budget-calibration/v1/CLEAN_ALLOWANCE.json')
    ledger_path=ROOT/'data/tier0-budget-calibration/v1/runs/674da5aa2e9b42b9bd2fa379b180de81/API_LEDGER.json'
    calibration_ledger_sha=base.SHA(ledger_path)
    payload,metadata=make_payload()
    out=HOME/'runs'/uuid.uuid4().hex
    out.mkdir(parents=True)
    started=time.monotonic();deadline=started+LIMITS['seconds']
    ledger=dict(requests=0,reported_tokens=0,unknown_usage_reserved=0)
    with claim_path.open('x',encoding='utf-8') as stream:
        json.dump(dict(status='claimed',output=str(out),limits=LIMITS,
            authorization='Explicit user-run two-request exact failed Step5 transport diagnostic'),stream)
    save(out/'PAYLOAD.json',payload)
    (out/'REFERENCE_REQUEST.json').write_bytes(REFERENCE.read_bytes())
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
            calibration_allowance_unchanged=unchanged,calibration_ledger_unchanged=base.SHA(ledger_path)==calibration_ledger_sha,
            calibration_resumed=False,vm_launches=0,tools_executed=False,
            interpretation='One fixed-order exact-request pair. Reasoning chunks without completion suggest slow generation; no headers leaves queue/network unresolved. No automatic study change or proof of persistent transport advantage.')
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
    elif args.run:
        with calibration_lock():run()
    else:print(json.dumps(dict(status='offline_preview_no_network',limits=LIMITS),indent=2))
