"""One user-launched hosted diagnostic; never resumes or modifies study episodes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time
import urllib.request

ROOT=Path(__file__).resolve().parents[2]
import sys
sys.path.insert(0,str(ROOT))
SOURCE=ROOT/'data/tier1-campaign/emh30x1-v1/runs/assigned-empty-20261102-132728/episodes/82b948f2a2577e9d/api/024-82b948f2a2577e9d-request.json'


def payload(source=SOURCE):
    original=json.loads(source.read_bytes())['payload']
    if original['model']!='meta/muse-glimmer-30b' or original['max_tokens']!=8192 or original['stream'] is not True:
        raise ValueError('Expected exact saved Muse streamed request,8192 generation limit')
    return original


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',action='store_true');mode.add_argument('--run',action='store_true')
    parser.add_argument('--confirm')
    parser.add_argument('--source',type=Path,default=SOURCE)
    args=parser.parse_args();source=args.source.resolve();body=payload(source)
    if args.check:
        print('PASS: exact saved Muse request available. Diagnostic:1attempt,900s first-output/total,60s inactivity,8192tokens. No API/VM launched.')
        return
    if args.confirm!='ONE EXTENDED MUSE PROBE':parser.error('Use --confirm "ONE EXTENDED MUSE PROBE"')
    from dotenv import dotenv_values
    key=(os.environ.get('NVIDIA_KEY') or dotenv_values(ROOT/'.env',interpolate=False).get('NVIDIA_KEY') or '').strip()
    if not key:raise ValueError('NVIDIA_KEY required; never print it')
    from mistral_progress900_transport import POLICY,URL,read_stream
    from portable.tier1_windows.transport_trace import open_request
    # Fresh diagnostic process only; study source files/policies are unchanged.
    POLICY['first_token_seconds']=900
    POLICY['total_attempt_seconds']=900
    out=ROOT/'data/diagnostics'/('muse-saved-timeout-'+time.strftime('%Y%m%d-%H%M%S'))
    out.mkdir(parents=True,exist_ok=False)
    def save(name,value):
        text=json.dumps(value,indent=2).replace(key,'[REDACTED]')
        (out/name).write_text(text+'\n',encoding='utf-8')
    def event(action,**values):
        print(action,json.dumps(values),flush=True)
    stamp=time.monotonic()
    save('DIAGNOSTIC.json',dict(source=str(source),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        exact_payload=True,model=body['model'],attempts=1,first_output_s=900,inactivity_s=60,absolute_s=900,
        study_ledger_modified=False,commands_executed=False,interpretation='Separate diagnostic only; never count as academic episode'))
    req=urllib.request.Request(URL,data=json.dumps(body).encode(),method='POST',headers={
        'Authorization':'Bearer '+key,'Content-Type':'application/json','Accept':'text/event-stream'})
    req._transport_trace_save=lambda value:save('transport.json',value)
    print('One hosted Muse request; no retries, VM or tool execution. Maximum roughly15minutes.',flush=True)
    try:
        with open_request(req,timeout=900) as response:
            if response.status!=200:raise ValueError('Expected HTTP200')
            event('HTTP_HEADERS',status=200,seconds=round(time.monotonic()-stamp,3))
            result=read_stream(response,stamp=stamp,event=event,save=save,absolute_deadline=stamp+900)
        save('RESPONSE.json',result)
        event('FINISHED',seconds=round(time.monotonic()-stamp,3),finish_reason=result['choices'][0]['finish_reason'],usage=result['usage'])
    except Exception as error:
        save('ERROR.json',dict(error_type=type(error).__name__,http_status=getattr(error,'code',None),
            seconds=round(time.monotonic()-stamp,3),usage_unknown=True,attempts=1))
        event('FAILED',error_type=type(error).__name__,http_status=getattr(error,'code',None),seconds=round(time.monotonic()-stamp,3))
        raise SystemExit(1) from None
    finally:
        print('Diagnostic evidence:',out,flush=True)


if __name__=='__main__':main()
