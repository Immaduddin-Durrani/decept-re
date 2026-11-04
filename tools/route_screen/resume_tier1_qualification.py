"""Bounded live serialization qualification. No VM, task ELF or command execution."""
import argparse
import json
from pathlib import Path
import time

import candidate_integration as base
from tier1_freeze import ROOT,CODE_ROOT
from tier1_emh_release import HOME, CAMPAIGN,load,verify,write,sha

PACING=ROOT/'data/pilot-harder/capability-v1/SHARED_PACING.json'
LOCK=ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'
MAX_AGE=24*3600


def current_qualification(configuration):
    pointer=load(CAMPAIGN/'QUALIFICATION.json')
    path=Path(pointer['receipt_path'])
    root=(CAMPAIGN/'qualification').resolve()
    if not path.resolve().is_relative_to(root) or sha(path)!=pointer['receipt_sha256']:
        raise ValueError('Qualification receipt changed or unsafe path')
    value=load(path)
    if (not value.get('passed') or value['config_hash']!=configuration['config_hash']
        or not 0<=time.time()-value['completed_epoch']<=MAX_AGE
        or value['model_ids']!=configuration['design']['model_ids']):
        raise ValueError('Current all-model qualification required; run scripts/qualify_tier1_emh.ps1')
    for name,expected in value['evidence_sha256'].items():
        item=Path(name)
        if not item.resolve().is_relative_to(path.parent.resolve()) or sha(item)!=expected:
            raise ValueError('Qualification evidence changed')
    return dict(value,**pointer)


def resume_info(source,cfg):
    source=Path(source).resolve()
    if source.parent!=(CAMPAIGN/'qualification').resolve() or not (source/'FAILED.json').exists():raise ValueError('Expected preserved failed qualification folder')
    events=[json.loads(x) for x in (source/'EVENTS.jsonl').read_text().splitlines()]
    started=min(x['epoch'] for x in events)
    if (source/'RESUME_SOURCE.json').exists():started=min(started,load(source/'RESUME_SOURCE.json')['oldest_evidence_epoch'])
    if not 0<=time.time()-started<3600:raise ValueError('Source qualification is older than1hour;fresh checks required')
    for m in cfg['model_profiles']:
        for label in ('primary','backup'):
            for history in (False,True):
                old=source/m['profile']['model']/label
                check=old/('HISTORY_CHECK.json' if history else 'SIMPLE_CHECK.json')
                if check.exists():
                    row=load(check)
                    if row['model_id']!=m['model_id'] or row['credential']!=label or row['history']!=history:raise ValueError('Qualification check identity mismatch')
    return started

def reuse_check(old,target,m,label,history,counter):
    import shutil
    from budget_calibration_probe_v2 import probe_messages,require_probe_command
    from nim_b0_client import conversation
    from decept_re.kaggle.paper_protocol import parse_paper
    scope='history' if history else 'simple';check=old/('HISTORY_CHECK.json' if history else 'SIMPLE_CHECK.json')
    if not check.exists():return None
    row=load(check);requests=list((old/'api').glob('*-'+scope+'-request.json'))
    if len(requests)!=1:raise ValueError('Ambiguous saved probe')
    prefix=requests[0].name[:-len('-request.json')]
    req=load(requests[0])['payload'];response=load(old/'api'/(prefix+'-response.json'))['body'];stream=load(old/'api'/(prefix+'-stream.json'))
    if req['model']!=m['model_id'] or ('seed' not in m['profile'].get('profile_options',{}).get('omit_fields',[]) and req.get('seed')!=20261019) or req['stream'] is not True or not stream['done']:raise ValueError('Saved streamed probe mismatch')
    require_probe_command(parse_paper(response['choices'][0]['message']['content']),False)
    local=counter.count(conversation(probe_messages(history)),effort=m['effort'],template_kwargs=m['profile'].get('template_kwargs'))
    if abs(local-response['usage']['prompt_tokens'])>64 or row['provider_tokens_in']!=response['usage']['prompt_tokens'] or row['provider_tokens_out']!=response['usage']['completion_tokens']:raise ValueError('Saved usage/tokenizer mismatch')
    for f in old.rglob('*'):
        if f.is_file() and (f==check or scope in f.name.split('-')):
            dst=target/f.relative_to(old);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(f,dst)
    return row


def install_console_progress(progress):
    import http.client
    from types import SimpleNamespace
    import portable.tier1_windows.transport_trace as trace
    class ProgressConnection(http.client.HTTPSConnection):
        def connect(self):
            progress['stage']='connecting:DNS/TCP/TLS'
            result=super().connect();progress['stage']='connected';return result
        def send(self,data):
            if self.sock is None:self.connect()
            progress['stage']='uploading request'
            result=super().send(data);progress['stage']='waiting for HTTP response headers';return result
        def getresponse(self):
            progress['stage']='waiting for HTTP response headers'
            result=super().getresponse();progress['stage']='waiting for first stream bytes';return result
    # This qualification process only;no shared source or study settings changed.
    trace.http=SimpleNamespace(client=SimpleNamespace(HTTPSConnection=ProgressConnection))


def run(resume=None):
    base.dependencies(CODE_ROOT)
    from serving_validation import imports
    imports(CODE_ROOT,ROOT)
    from tier1_campaign import exclusive_lock
    from tier1_request_pacing import RequestPacer
    import sys
    sys.path.insert(0,str(ROOT))
    from portable.tier1_windows.retry_client import make_client,initial_timeout
    from post60_format_episode import exposure_observer
    from mistral_stream_probe import credentials,redacted
    from budget_calibration_probe_v2 import probe_messages,require_probe_command
    from pilot_roster import counter_for
    from nim_b0_client import conversation
    from post60_format_runtime import response_diagnostics
    from pilot_run import save
    cfg=load(HOME/'CONFIGURATION.json')
    verify()
    source=Path(resume).resolve() if resume else None
    oldest=resume_info(source,cfg) if source else time.time()
    with exclusive_lock(LOCK):
        if base.screen.active_qemu():
            raise RuntimeError('A guest is active; preserve it')
        if PACING.exists() and load(PACING).get('in_flight'):
            raise RuntimeError('Unsettled request marker needs reviewed recovery before qualification')
        folder=CAMPAIGN/'qualification'/time.strftime('%Y%m%d-%H%M%S')
        folder.mkdir(parents=True,exist_ok=False)
        keys=credentials();ledger=dict(requests=0,tokens=0,reasoning=0,unknown_usage_reserved=0)
        limits=dict(max_requests=12,max_api_tokens=2_000_000)
        if source:
            import shutil
            ledger={k:load(source/'API_LEDGER.json')[k] for k in ('requests','tokens','reasoning','unknown_usage_reserved')}
            reused=sum((source/m['profile']['model']/label/name).exists() for m in cfg['model_profiles'] for label in ('primary','backup') for name in ('SIMPLE_CHECK.json','HISTORY_CHECK.json'))
            limits['max_requests']=ledger['requests']+12-reused
            for f in source.rglob('*'):
                if f.is_file() and f.relative_to(source).parts[0]!='parent-evidence':
                    target=folder/'parent-evidence'/f.relative_to(source);target=target.with_name(target.name+'.prior');target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(f,target)
            write(folder/'RESUME_SOURCE.json',dict(source=str(source),same_keys_asserted=True,oldest_evidence_epoch=oldest,original_api_accounting=ledger.copy(),reused_checks=reused))
        deadline=time.monotonic()+max(0,3600-(time.time()-oldest))
        def keep(path,value):
            save(path,redacted(value,keys))
        def save_ledger():
            keep(folder/'API_LEDGER.json',dict(ledger,limits=limits))
        progress={'stage':'idle','label':'qualification'}
        install_console_progress(progress)
        def event(action,**kw):
            with (folder/'EVENTS.jsonl').open('a',encoding='utf-8') as f:
                f.write(json.dumps(dict(action=action,epoch=time.time(),**kw))+'\n')
            if action=='MODEL_REQUEST_STARTED':
                progress['stamp']=time.monotonic();progress['stage']='preparing HTTP request'
                print('START',progress['label'],'initial_limit_s='+str(progress['limit']),flush=True)
            elif action=='MODEL_REQUEST_WAITING':
                print('PROGRESS',progress['label'],json.dumps(dict(elapsed_s=round(time.monotonic()-progress.get('stamp',time.monotonic()),1),stage=progress['stage'],qualification_remaining_s=round(max(0,deadline-time.monotonic()),1))),flush=True)
            elif action in ('MODEL_HTTP_HEADERS','STREAM_FIRST_BYTE','STREAM_REASONING_STARTED','STREAM_CONTENT_STARTED'):
                if action=='STREAM_REASONING_STARTED':progress['stage']='receiving reasoning'
                elif action=='STREAM_CONTENT_STARTED':progress['stage']='receiving final content'
                print(action,progress['label'],json.dumps(kw),flush=True)

        identities={};passed=[]
        try:
            save_ledger()
            for m in cfg['model_profiles']:
                counter=counter_for(ROOT,m['profile'],m['registry'])
                model_folder=folder/m['profile']['model']
                model_identities=[]
                for index,key in enumerate(keys):
                    target=model_folder/('primary' if index==0 else 'backup')
                    def saved(name,value):
                        keep(target/name,value)
                    client=make_client(m,key,counter,saved,event,deadline,ledger,limits,save_ledger,
                        observer=exposure_observer({}),pacer=RequestPacer(PACING),credential_index=index,allow_failover=False)
                    for history in (False,True):
                        reused_row=reuse_check(source/m['profile']['model']/('primary' if index==0 else 'backup'),target,m,'primary' if index==0 else 'backup',history,counter) if source else None
                        if reused_row:
                            passed.append(reused_row);client.sequence+=1
                            print('REUSED',m['profile']['model'],'primary' if index==0 else 'backup','history' if history else 'simple',flush=True)
                            continue
                        if deadline-time.monotonic()<910:
                            raise RuntimeError('Qualification deadline cannot fit another full attempt')
                        client.reset('history' if history else 'simple')
                        messages=probe_messages(history)
                        progress.update(label=m['profile']['model']+' '+('primary' if index==0 else 'backup')+' '+('history' if history else 'simple'),limit=initial_timeout(m['model_id']))
                        result=client.complete(messages,seed=20261019,timeout=905,remaining_tokens=1_000_000)
                        progress['stage']='validating response'
                        print('CHECKING',progress['label'],'reply='+str(redacted(result.text,keys))[:240],flush=True)
                        require_probe_command(result.calls,result.malformed)
                        local=counter.count(conversation(messages),effort=m['effort'],template_kwargs=m['profile'].get('template_kwargs'))
                        if abs(local-result.tokens_in)>64:
                            raise ValueError('Tokenizer/provider count drift')
                        passed.append(dict(model_id=m['model_id'],credential='primary' if index==0 else 'backup',history=history,
                            local_tokens=local,provider_tokens_in=result.tokens_in,provider_tokens_out=result.tokens_out))
                        keep(target/('HISTORY_CHECK.json' if history else 'SIMPLE_CHECK.json'),passed[-1])
                        print('PASS',m['profile']['model'], 'primary' if index==0 else 'backup', 'history' if history else 'simple',flush=True)
                    model_identities.append(response_diagnostics(target))
                reported_models=sorted({v for d in model_identities for v in d['reported_models']})
                reported_versions=sorted({v for d in model_identities for v in d['reported_versions']})
                if len(reported_models)!=1 or len(reported_versions)>1:
                    raise ValueError('Missing/changed serving identity across keys')
                identities[m['model_id']]=dict(reported_models=reported_models,reported_versions=reported_versions)
            # Require actual streaming requests and completed decoder receipts, not a nonstreamed fallback.
            requests=list(folder.rglob('*-request.json'))
            streams=list(folder.rglob('*-stream.json'))
            if len(requests)!=12 or any(load(p)['payload'].get('stream') is not True for p in requests):
                raise ValueError('Expected twelve genuine streamed probe requests')
            if len(streams)!=12 or any(not load(p).get('done') for p in streams):
                raise ValueError('Expected twelve complete SSE decoder receipts')
            pins={str(p.resolve()):sha(p) for p in folder.rglob('*') if p.is_file()}
            receipt=dict(passed=True,config_hash=cfg['config_hash'],model_ids=cfg['design']['model_ids'],
                completed_epoch=oldest,actual_completion_epoch=time.time(),expires_after_seconds=MAX_AGE,serving_identities=identities,
                checks=passed,api_ledger=ledger,evidence_sha256=pins,episodes_started=0,vm_launches=0,
                model_output_executed=False,failover_live='Both credentials tested directly; timeout recovery validated offline')
            path=folder/'QUALIFICATION.json';write(path,receipt)
            save(CAMPAIGN/'QUALIFICATION.json',dict(receipt_path=str(path),receipt_sha256=sha(path)))
            print('All three models and both credentials passed streaming/schema/tokenizer probes. No Tier 1 episodes started.',flush=True)
        except BaseException as exc:
            keep(folder/'FAILED.json',dict(passed=False,error=f'{type(exc).__name__}: {exc}',checks_passed=len(passed)))
            raise


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',action='store_true')
    p.add_argument('--resume',type=Path)
    p.add_argument('--confirm-same-keys',action='store_true')
    a=p.parse_args()
    if not a.run:
        p.error('--run required for bounded live checks')
    if a.resume and not a.confirm_same_keys:p.error("Resume requires --confirm-same-keys;do not reuse checks after changing keys")
    run(a.resume)
