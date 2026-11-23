"""Diagnostic only: one simple/history request per key, no tools executed."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import FunctionType
import urllib.error
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
MODEL='meta/muse-glimmer-30b'


def log(text):
    print(datetime.now().strftime('%H:%M:%S')+' | '+text,flush=True)


def fixtures(worker):
    from portable.tier1_windows.guidance96 import load
    home=ROOT/'data/studies/runtime-guidance96-v1'/worker
    receipt=Path(load(home/'HOST_QUALIFICATION.json')['qualification_path'])
    result={}
    for kind,filename in [('simple','001-simple-request.json'),('history','002-history-request.json')]:
        source=receipt.parent/'qualification/credential-0/api'/filename
        payload=load(source)['payload']
        if payload.get('model')!=MODEL or payload.get('stream') is not True:
            raise ValueError('Unexpected qualification fixture')
        result[kind]=(payload,hashlib.sha256(source.read_bytes()).hexdigest())
    return result


def request_worker(args):
    from portable.tier1_windows.common import bootstrap
    bootstrap()
    import mistral_progress900_transport as transport
    from portable.tier1_windows.transport_trace import open_request
    from portable.tier1_windows.guidance96 import save
    from mistral_stream_probe import credentials
    from decept_re.kaggle.paper_protocol import parse_paper
    keys=credentials()
    index=0 if args.credential=='primary' else 1
    if index>=len(keys):raise ValueError('Requested credential missing')
    key=keys[index];payload,pin=fixtures(args.worker)[args.kind]
    def keep(name,value):
        value=json.loads(json.dumps(value).replace(key,'[REDACTED]'))
        save(args.output/name,value)
    started=time.monotonic()
    def event(name,**fields):
        with (args.output/'EVENTS.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(dict(event=name,elapsed_s=round(time.monotonic()-started,3),**fields))+'\n')
    policy=dict(transport.POLICY,first_token_seconds=args.timeout,inactivity_seconds=args.timeout,
                total_attempt_seconds=args.timeout,max_response_bytes=4*1024*1024)
    original=transport.read_stream
    reader=FunctionType(original.__code__,dict(original.__globals__,POLICY=policy),
                        original.__name__,original.__defaults__,original.__closure__)
    reader.__kwdefaults__=dict(original.__kwdefaults__ or {})
    req=urllib.request.Request(transport.URL,data=json.dumps(payload).encode(),method='POST',
        headers={'Authorization':'Bearer '+key,'Content-Type':'application/json','Accept':'text/event-stream'})
    req._transport_trace_save=lambda value:keep('TRANSPORT.json',value)
    report=dict(credential=args.credential,kind=args.kind,model=MODEL,attempts=1,
                timeout_s=args.timeout,fixture_sha256=pin,complete_stream=False,protocol_valid=False,
                model_output_executed=False)
    keep('PAYLOAD.json',payload);event('CONNECTING')
    try:
        with open_request(req,timeout=args.timeout) as response:
            report['http_status']=response.status;event('HTTP_HEADERS',status=response.status)
            body=reader(response,stamp=started,event=event,save=keep,absolute_deadline=started+args.timeout)
        keep('RESPONSE.json',body)
        report.update(complete_stream=True,usage=body.get('usage'),finish_reason=body['choices'][0].get('finish_reason'),
                      reported_model=body.get('model'))
        calls=parse_paper(body['choices'][0]['message']['content'])
        report['protocol_valid']=len(calls)==1 and calls[0].name=='shell' and calls[0].arguments.get('command')=='printf probe'
    except Exception as error:
        report['error_type']=type(error).__name__
        if isinstance(error,urllib.error.HTTPError):
            report['http_status']=error.code
            try:keep('HTTP_ERROR.json',json.loads(error.read(8192)))
            except Exception:pass
    report.update(elapsed_s=round(time.monotonic()-started,3),usage_unknown=not report['complete_stream'])
    keep('SUMMARY.json',report)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--timeout',type=int,default=900)
    p.add_argument('--worker',choices=['worker-01','worker-02','worker-03'],default='worker-03')
    p.add_argument('--dry-run',action='store_true')
    p.add_argument('--request-worker',action='store_true',help=argparse.SUPPRESS)
    p.add_argument('--credential',choices=['primary','backup'],help=argparse.SUPPRESS)
    p.add_argument('--kind',choices=['simple','history'],help=argparse.SUPPRESS)
    p.add_argument('--output',type=Path,help=argparse.SUPPRESS)
    args=p.parse_args()
    if not 900<=args.timeout<=1800:p.error('Diagnostic timeout must be 900–1800 seconds')
    if args.request_worker:return request_worker(args)
    source=fixtures(args.worker)
    if args.dry_run:
        for kind,(payload,pin) in source.items():
            log(f'OFFLINE {kind}: model={payload["model"]}, messages={len(payload["messages"])}, source={pin}')
        return
    from portable.tier1_windows.common import bootstrap
    bootstrap()
    from tier1_campaign import exclusive_lock
    from portable.tier1_windows.guidance96 import load,save
    from mistral_stream_probe import credentials
    if len(credentials())!=2:raise ValueError('Two distinct configured keys required')
    with exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
        out=ROOT/'data/portable-windows/diagnostics'/datetime.now(timezone.utc).strftime('muse-simple-history900-%Y%m%dT%H%M%SZ')
        out.mkdir(parents=True,exist_ok=False)
        log(f'{MODEL} | backup then primary | one request at a time | 4 requests total')
        log('Qualification fixtures only; history includes saved synthetic tool feedback, not the failed episode prompt.')
        log(f'Initial/idle/absolute request limits: {args.timeout}s. No retries. Evidence: {out}')
        reports=[]
        for label in ['backup','primary']:
            for kind in ['simple','history']:
                folder=out/(label+'-'+kind);folder.mkdir();start=time.monotonic();next_ping=start+60;seen=0;phase='connecting / waiting for headers'
                log(f'START {len(reports)+1}/4 | {label.upper()} {kind} | limit={args.timeout}s')
                command=[sys.executable,'-B','-u',str(Path(__file__).resolve()),'--request-worker','--worker',args.worker,
                         '--credential',label,'--kind',kind,'--timeout',str(args.timeout),'--output',str(folder)]
                with (folder/'WORKER.log').open('wb') as output:
                    process=subprocess.Popen(command,cwd=ROOT,stdout=output,stderr=output)
                    try:
                        while True:
                            events=folder/'EVENTS.jsonl'
                            lines=events.read_text(encoding='utf-8').splitlines() if events.exists() else []
                            for line in lines[seen:]:
                                try:event=json.loads(line)
                                except ValueError:continue
                                if event['event'] in ['HTTP_HEADERS','STREAM_FIRST_BYTE','STREAM_REASONING_STARTED','STREAM_CONTENT_STARTED']:
                                    phase=event['event'];log(f'{label} {kind} | {event["elapsed_s"]:.1f}s | {phase} HTTP={event.get("status","-")}')
                            seen=len(lines)
                            if process.poll() is not None:break
                            now=time.monotonic()
                            if now-start>args.timeout+30:
                                process.kill();process.wait();break
                            if now>=next_ping:
                                log(f'{label} {kind} | {now-start:.0f}s elapsed | {phase} | {max(0,args.timeout-(now-start)):.0f}s remaining')
                                next_ping=now+60
                            time.sleep(.5)
                    finally:
                        if process.poll() is None:process.kill();process.wait()
                report=load(folder/'SUMMARY.json') if (folder/'SUMMARY.json').exists() else dict(error_type='WorkerFailureOrAbsoluteDeadline',elapsed_s=round(time.monotonic()-start,1))
                reports.append(dict(credential=label,kind=kind,**{k:v for k,v in report.items() if k not in ['credential','kind']}))
                log(f'DONE {len(reports)}/4 | {label} {kind} | {report["elapsed_s"]}s | HTTP={report.get("http_status","-")} complete={report.get("complete_stream",False)} protocol={report.get("protocol_valid",False)} error={report.get("error_type","none")}')
                save(out/'SUMMARY.json',dict(reports=reports,diagnostic_only=True,production_policy_changed=False))
                if len(reports)<4:time.sleep(3)
        log('Finished. Diagnostic availability does not establish recovery for the paused episode payload.')


if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:log('Stopped by user; diagnostic evidence retained.')
