"""Explicit user-run per-PC VM and provider qualification, separate from outcomes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from .common import ROOT,Context,bootstrap,load,save,sha,member

QUALIFICATION_RETRY_ATTEMPTS=4


def validate_probe_evidence(out,checks,models,key_count):
    """All six strict successes per key plus every counted failed attempt retained."""
    out=Path(out)
    expected={(m,i,history) for m in models for i in range(key_count) for history in (False,True)}
    observed={(c['model_id'],c['credential'],c['history']) for c in checks}
    if len(checks)!=len(expected) or observed!=expected:raise ValueError('Every model/key simple and history pass is required')
    requests=set();successful_streams=set()
    for c in checks:
        first,last=c['first_request_sequence'],c['last_request_sequence']
        if type(first) is not int or type(last) is not int or first<1 or not 1<=last-first+1<=QUALIFICATION_RETRY_ATTEMPTS or c['attempts']!=last-first+1:
            raise ValueError('Qualification retry allowance differs')
        credential='primary' if c['credential']==0 else 'backup'
        folder=f"{models[c['model_id']]}/{credential}"
        scope='history' if c['history'] else 'simple'
        for n in range(first,last+1):
            request=member(out,f'{folder}/api/{n:03d}-{scope}-request.json')
            if request in requests:raise ValueError('Qualification attempt counted twice')
            payload=load(request)['payload']
            if payload.get('stream') is not True or payload.get('model')!=c['model_id']:raise ValueError('Qualification request model/stream differs')
            if n!=last and not request.with_name(request.name.replace('-request.json','-error.json')).is_file():
                raise ValueError('Failed qualification attempt diagnostics missing')
            requests.add(request)
        stream=member(out,f'{folder}/api/{last:03d}-{scope}-stream.json')
        response=member(out,f'{folder}/api/{last:03d}-{scope}-response.json')
        if not load(stream).get('done') or not response.is_file():raise ValueError('Successful probe needs its complete stream and response')
        successful_streams.add(stream)
    if requests!=set(out.rglob('*-request.json')) or len(successful_streams)!=len(expected):
        raise ValueError('Missing/unaccounted qualification attempts')
    for stream in out.rglob('*-stream.json'):
        if stream.with_name(stream.name.replace('-stream.json','-request.json')) not in requests:
            raise ValueError('Unaccounted qualification stream')
    return dict(successful_probes=len(expected),actual_attempts=len(requests),failed_attempts=len(requests)-len(expected))


def binding_id(context,scope=None):
    value=context.binding()
    from .model_scope import identity
    value=dict(value,qualified_model_scope=identity(context,scope))
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def require_gates(context):
    vm=load(context.output/'VM_GATE.json');pointer=load(context.output/'QUALIFICATION.json')
    path=Path(pointer['receipt_path']).resolve()
    if not path.is_relative_to((context.output/'qualification').resolve()) or sha(path)!=pointer['receipt_sha256']:
        raise ValueError('Qualification receipt changed')
    q=load(path);identity=binding_id(context)
    from .model_scope import identity as scope_identity
    expected_scope=scope_identity(context)
    if q.get('model_scope')!=expected_scope or vm.get('model_scope')!=expected_scope:
        raise ValueError('Qualification/VM scope differs from exact enabled models;no implicit partial/full pass')
    if q.get('full_three_model_pass') is not expected_scope['full_three_model_pass']:
        raise ValueError('Qualification coverage label differs from actual enabled models')
    if set(q['serving_identities'])!=set(expected_scope['enabled_model_ids']):raise ValueError('Serving identity coverage differs from enabled models')
    from .feedback_view import require_identity
    require_identity(q)
    vm_report=Path(vm['report_path']).resolve()
    if (not vm_report.is_relative_to((context.output/'qualification').resolve())
        or sha(vm_report)!=vm['report_sha256']
        or not load(vm_report.parent/'FINAL_CLEANUP.json').get('passed')):
        raise ValueError('Per-PC VM evidence or cleanup differs')
    if (vm.get('passed') is not True or vm['binding_id']!=identity or q.get('passed') is not True
        or q['binding_id']!=identity or not 0<=time.time()-q['completed_epoch']<=86400):
        raise ValueError('Run VM and streaming qualification on this PC; hosted checks expire after24h')
    for name,digest in q['evidence_sha256'].items():
        p=Path(name).resolve()
        if not p.is_relative_to(path.parent) or sha(p)!=digest:raise ValueError('Qualification evidence differs')
    return dict(q,**pointer)


def vm_worker(context):
    runtime=bootstrap();context.verify()
    from tool600_guest import Tool600Campaign
    import candidate_integration as base
    import sequential_vm_preflight_qmp_v2 as validation
    from portable.tier1_windows.pause_state import qualifying_pair as pair
    validation.pair=pair
    config=context.configuration()
    out=context.output/'qualification'/('vm-'+time.strftime('%Y%m%d-%H%M%S'));out.mkdir(parents=True,exist_ok=False)
    plan=dict(config['runtime_vm_plan'],config_hash=config['config_hash'],config=dict(budget_seconds=7200,export_reserve_seconds=240))
    c=Tool600Campaign(SimpleNamespace(output=out,root=runtime,inputs=ROOT),plan)
    c.bases={r:context.base(r) for r in ('analysis','oracle')}
    c.thread=threading.Thread(target=c.heartbeat,daemon=True);c.thread.start()
    try:
        # No model calls or benchmark outcomes: real isolation, immutable ELF,
        # pristine correct/wrong scoring, process exit, full-state park/restore.
        validation.preflight(c,context.assets/'tasks',load(context.assets/'tasks/BUILD_RECORDS.json'),load(context.assets/'PRIVATE_CONTROLS.json'))
        report=load(out/'SINGLE_VM_PREFLIGHT.json')
    finally:
        c.stop.set();c.thread.join(timeout=12)
        for image in list(c.image_paths):c.remove_image(image)
        cleanup=base.screen.guest_cleanup_report(None)
        save(out/'FINAL_CLEANUP.json',cleanup)
        if not cleanup['passed']:raise RuntimeError('VM cleanup failed; no qualification granted')
    save(context.output/'VM_GATE.json',dict(passed=report['passed'],config_hash=config['config_hash'],
        model_scope=__import__('portable.tier1_windows.model_scope',fromlist=['identity']).identity(context),
        binding_id=binding_id(context),report_path=str(out/'SINGLE_VM_PREFLIGHT.json'),
        report_sha256=sha(out/'SINGLE_VM_PREFLIGHT.json'),model_calls=0,episodes_started=0))
    print('PASS: this PC boot/isolation/oracle/state-restore gate; no model calls or study episodes.',flush=True)


def streaming(context):
    bootstrap();context.verify()
    from portable.tier1_windows.retry_client import make_client
    from post60_format_episode import exposure_observer
    from mistral_stream_probe import credentials,redacted
    from tier1_request_pacing import RequestPacer
    from budget_calibration_probe_v2 import probe_messages,require_probe_command
    from nim_b0_client import conversation
    from post60_format_runtime import response_diagnostics
    cfg=context.configuration();keys=credentials()
    from .model_scope import identity as scope_identity,profiles
    scope=scope_identity(context);models=profiles(context)
    out=context.output/'qualification'/('stream-'+time.strftime('%Y%m%d-%H%M%S'));out.mkdir(parents=True,exist_ok=False)
    ledger=dict(requests=0,tokens=0,reasoning=0,unknown_usage_reserved=0)
    limits=dict(max_requests=2*len(models)*len(keys)*QUALIFICATION_RETRY_ATTEMPTS,max_api_tokens=2_000_000);deadline=time.monotonic()+3600
    def keep(path,value):save(path,redacted(value,keys))
    def save_ledger():keep(out/'API_LEDGER.json',dict(ledger,limits=limits))
    def event(action,**kw):
        with (out/'EVENTS.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(dict(action=action,epoch=time.time(),**kw))+'\n')
    identities={};checks=[]
    try:
        save_ledger()
        for model in models:
            counter=context.counter(model);seen=[]
            for index,key in enumerate(keys):
                folder=out/model['profile']['model']/('primary' if index==0 else 'backup')
                probe_event=lambda action,_model=model['model_id'],_index=index,**kw:event(action,qualification_model=_model,qualification_credential=_index,**kw)
                client=make_client(model,key,counter,lambda n,v:keep(folder/n,v),probe_event,deadline,ledger,limits,save_ledger,
                    observer=exposure_observer({}),pacer=RequestPacer(ROOT/'data/pilot-harder/capability-v1/SHARED_PACING.json'),
                    credential_index=index,allow_failover=False,hamza_feedback=True,retry_same_credential=True)
                for history in (False,True):
                    if deadline-time.monotonic()<910:raise RuntimeError('Probe allowance exhausted; preserve partial evidence')
                    client.reset('history' if history else 'simple');messages=probe_messages(history)
                    before_sequence=client.sequence
                    result=client.complete(messages,seed=20261019,timeout=905,remaining_tokens=1_000_000)
                    require_probe_command(result.calls,result.malformed)
                    local=counter.count(conversation(messages),effort=model['effort'],template_kwargs=model['profile'].get('template_kwargs'))
                    if abs(local-result.tokens_in)>64:raise ValueError('Tokenizer/server drift')
                    checks.append(dict(model_id=model['model_id'],credential=index,history=history,tokens_in=result.tokens_in,tokens_out=result.tokens_out,
                        attempts=client.sequence-before_sequence,first_request_sequence=before_sequence+1,last_request_sequence=client.sequence))
                    print('PASS',model['profile']['model'],index,'history' if history else 'simple',flush=True)
                seen.append(response_diagnostics(folder))
            ids={v for s in seen for v in s['reported_models']};versions={v for s in seen for v in s['reported_versions']}
            if len(ids)!=1 or len(versions)>1:raise ValueError('Serving identity missing or changed')
            identities[model['model_id']]=dict(reported_models=sorted(ids),reported_versions=sorted(versions))
        attempts=validate_probe_evidence(out,checks,{m['model_id']:m['profile']['model'] for m in models},len(keys))
        receipt=dict(passed=True,config_hash=cfg['config_hash'],binding_id=binding_id(context),
            model_scope=scope,full_three_model_pass=scope['full_three_model_pass'],
            tool_feedback_protocol=__import__('portable.tier1_windows.feedback_view',fromlist=['identity']).identity(),
            completed_epoch=time.time(),serving_identities=identities,checks=checks,
            qualification_retry_policy=dict(version='qualification-same-key-transient4-v1',max_attempts_per_probe=4,
                same_credential_only=True,backoff_seconds=[60,60,120],probe_timeout_seconds=905,overall_seconds=3600,
                strict_acceptance_unchanged=True,failed_evidence_retained=True,**attempts),
            evidence_sha256={str(p.resolve()):sha(p) for p in out.rglob('*') if p.is_file()},
            episodes_started=0,vm_launches=0,model_output_executed=False)
        path=out/'QUALIFICATION.json';keep(path,receipt)
        save(context.output/'QUALIFICATION.json',dict(receipt_path=str(path),receipt_sha256=sha(path)))
    except BaseException as e:
        keep(out/'FAILED.json',dict(error_type=type(e).__name__,checks_passed=len(checks)));raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=('vm','streaming','vm-worker'),required=True)
    parser.add_argument('--scope',choices=('all','worker02-nonmuse-v1','worker02-muse-v1'),default=None)
    parser.add_argument('--confirm');a=parser.parse_args()
    if a.scope is not None:os.environ['TIER1_WINDOWS_MODEL_SCOPE']=a.scope
    context=Context.installed();bootstrap();context.verify()
    import candidate_integration as base
    from tier1_campaign import exclusive_lock
    if a.mode=='vm-worker':return vm_worker(context)
    if a.confirm!='QUALIFY THIS PC':parser.error('Explicit per-PC qualification required')
    with exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
        if base.screen.active_qemu():raise RuntimeError('Another guest is active; preserve it')
        if a.mode=='streaming':return streaming(context)
        from decept_re.harness.windows_vm import WindowsJob
        job=WindowsJob(memory_bytes=12*1024**3,cpu_seconds=21600)
        try:
            from .model_scope import scope_id
            process=subprocess.Popen([sys.executable,'-B','-u','-m','portable.tier1_windows.qualify','--mode','vm-worker','--scope',scope_id()],cwd=ROOT,
                creationflags=subprocess.CREATE_NO_WINDOW)
            job.assign(process)
            try:
                if process.wait(timeout=7200):raise RuntimeError('VM qualification failed; preserve evidence')
            except subprocess.TimeoutExpired:
                job.close();process.wait(timeout=20);raise RuntimeError('VM qualification reached hard cap')
        finally:job.close()


if __name__=='__main__':main()
