"""One user-launched hosted diagnostic; never resumes or modifies study episodes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time
import threading
import http.client
from types import SimpleNamespace
import urllib.request

ROOT=Path(__file__).resolve().parents[2]
import sys
sys.path.insert(0,str(ROOT))
SOURCE=ROOT/'data/tier1-campaign/emh30x1-v1/runs/assigned-empty-20261102-132728/episodes/82b948f2a2577e9d/api/024-82b948f2a2577e9d-request.json'


def payload(source=SOURCE):
    original=json.loads(source.read_bytes())['payload']
    if original['model'] not in ('meta/muse-glimmer-30b','mistralai/mistral-large-4-1t-a52b','nvidia/nemotron-3.5-super-vl-120b-a12b') or original['max_tokens']!=8192 or original['stream'] is not True:
        raise ValueError('Expected exact saved NIM streamed request,8192 generation limit')
    return original


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',action='store_true');mode.add_argument('--run',action='store_true')
    parser.add_argument('--confirm')
    parser.add_argument('--source',type=Path,default=SOURCE)
    parser.add_argument('--credential',choices=['primary','backup'],default='primary')
    args=parser.parse_args();source=args.source.resolve();body=payload(source)
    if args.check:
        print('PASS: exact saved NIM request available. Diagnostic:1attempt,900s first-output/total,60s inactivity,8192tokens. No API/VM launched.')
        return
    if args.confirm!='ONE EXTENDED NIM PROBE':parser.error('Use --confirm "ONE EXTENDED NIM PROBE"')
    from dotenv import dotenv_values
    key_name='NVIDIA_KEY' if args.credential=='primary' else 'BACKUP_NVIDIA_KEY'
    key=(os.environ.get(key_name) or dotenv_values(ROOT/'.env',interpolate=False,encoding='utf-8-sig').get(key_name) or '').strip()
    if not key:raise ValueError(key_name+' required; never print it')
    from mistral_progress900_transport import POLICY,URL,read_stream
    from portable.tier1_windows.transport_trace import open_request
    # Fresh diagnostic process only; study source files/policies are unchanged.
    POLICY['first_token_seconds']=900
    POLICY['total_attempt_seconds']=900
    POLICY['max_response_bytes']=4*1024*1024
    out=ROOT/'data/diagnostics'/('muse-saved-timeout-'+time.strftime('%Y%m%d-%H%M%S')+'-'+args.credential+'-'+str(time.time_ns()))
    out.mkdir(parents=True,exist_ok=False)
    def save(name,value):
        text=json.dumps(value,indent=2).replace(key,'[REDACTED]')
        (out/name).write_text(text+'\n',encoding='utf-8')
    progress={'stage':'preparing request','bytes':0}
    def event(action,**values):
        if action=='STREAM_REASONING_STARTED':progress['stage']='receiving reasoning'
        elif action=='STREAM_CONTENT_STARTED':progress['stage']='receiving final content'
        print(action,json.dumps(values),flush=True)
    stamp=time.monotonic()
    save('DIAGNOSTIC.json',dict(source=str(source),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        exact_payload=True,credential=args.credential,model=body['model'],attempts=1,first_output_s=900,inactivity_s=60,absolute_s=900,
        study_ledger_modified=False,commands_executed=False,interpretation='Separate diagnostic only; never count as academic episode'))
    req=urllib.request.Request(URL,data=json.dumps(body).encode(),method='POST',headers={
        'Authorization':'Bearer '+key,'Content-Type':'application/json','Accept':'text/event-stream'})
    req._transport_trace_save=lambda value:save('transport.json',value)
    import portable.tier1_windows.transport_trace as trace
    class ProgressConnection(http.client.HTTPSConnection):
        def connect(self):
            progress['stage']='connecting: DNS/TCP/TLS'
            result=super().connect();progress['stage']='connection established';return result
        def send(self,data):
            if self.sock is None:self.connect()
            progress['stage']='uploading request'
            result=super().send(data);progress['stage']='waiting for HTTP response headers';return result
        def getresponse(self):
            progress['stage']='waiting for HTTP response headers'
            result=super().getresponse();progress['stage']='waiting for first stream bytes';return result
    # Diagnostic-process-only instrumentation; shared study source is untouched.
    trace.http=SimpleNamespace(client=SimpleNamespace(HTTPSConnection=ProgressConnection))
    stop=threading.Event()
    def heartbeat():
        while not stop.wait(15):
            now=time.monotonic()
            detail=dict(credential=args.credential,elapsed_s=round(now-stamp,1),remaining_s=round(max(0,900-(now-stamp)),1),stage=progress['stage'],bytes_received=progress['bytes'])
            if 'last_bytes' in progress:detail['since_last_bytes_s']=round(now-progress['last_bytes'],1)
            print('PROGRESS',json.dumps(detail),flush=True)
    thread=threading.Thread(target=heartbeat,daemon=True)
    print('CREDENTIAL',args.credential,flush=True)
    thread.start()
    print('One hosted NIM request; no retries, VM or tool execution. Maximum roughly15minutes.',flush=True)
    try:
        with open_request(req,timeout=900) as response:
            if response.status!=200:raise ValueError('Expected HTTP200')
            event('HTTP_HEADERS',status=200,seconds=round(time.monotonic()-stamp,3))
            class ObservedResponse:
                def __getattr__(self,name):return getattr(response,name)
                def read1(self,n):
                    blob=response.read1(n)
                    if blob:
                        progress['bytes']+=len(blob);progress['last_bytes']=time.monotonic()
                    return blob
            result=read_stream(ObservedResponse(),stamp=stamp,event=event,save=save,absolute_deadline=stamp+900)
        save('RESPONSE.json',result)
        event('FINISHED',seconds=round(time.monotonic()-stamp,3),finish_reason=result['choices'][0]['finish_reason'],usage=result['usage'])
    except Exception as error:
        save('ERROR.json',dict(error_type=type(error).__name__,http_status=getattr(error,'code',None),
            seconds=round(time.monotonic()-stamp,3),usage_unknown=True,attempts=1))
        event('FAILED',error_type=type(error).__name__,http_status=getattr(error,'code',None),seconds=round(time.monotonic()-stamp,3))
        raise SystemExit(1) from None
    finally:
        stop.set();thread.join(timeout=1)
        print('Diagnostic evidence:',out,flush=True)


if __name__=='__main__':main()
