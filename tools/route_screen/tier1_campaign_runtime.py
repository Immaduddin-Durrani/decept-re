"""User-launched, supervised Tier1 slice runner. It never starts itself.

Modes (all started by the user's PowerShell scripts, never by an assistant):
  --authorize / --review-interruption / --status : light, no VM, no provider call
  --run [--preflight-only]                        : supervisor + worker for ONE authorized slice
Reuses the Tier0-proven pieces unchanged: single-assignment runner, one-active-VM
parking, restore retry, 540 s paced provider attempts, unknown-usage reservations,
critical-memory stop, hash verification once per launch with an early heartbeat.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import traceback

import candidate_integration as base
import tier1_campaign as core
from tier1_freeze import ROOT,CODE_ROOT

HOME=ROOT/'data/tier1-campaign/calibrated-v3'
FREEZE_DIR=ROOT/'data/tier1-freeze/calibrated-v3'
PACING=HOME/'SHARED_PACING.json'
BASE_METADATA=ROOT/'data/tier0-high-qualification/diagnostics/recovered-metadata-v1'
GIT_SOURCE=ROOT/'data/tier0-high-qualification/runs/904694bf538f4bef8f54401ca825f380/PLAN.json'
MIN_DISK=16*1024**3
PRESTART_FAULTS=('ValueError: Do not overwrite existing VM state',)   # raised before any model call; safe to retry


def slice_dir(n):return HOME/'runs'/f'slice-{n:03d}'
def auth_path(n):return HOME/'authorizations'/f'slice-{n:03d}.json'


def light_campaign():
    # A brand-new ledger starts with Step5 last (operational order); an existing ledger keeps the order it has.
    order=None if (HOME/'CAMPAIGN_LEDGER.json').exists() else core.ORDER_STEP5_LAST
    return core.Campaign(HOME,core.load(FREEZE_DIR/'CONFIGURATION.json'),core.load(FREEZE_DIR/'MANIFEST_V2.json'),order=order)


def migrate_order(a):
    """Reviewed, typed switch of the OPERATIONAL execution order ('Step5 last' or back to the original manifest order)."""
    targets={'REORDER STEP5 LAST':core.ORDER_STEP5_LAST,'RESTORE ORIGINAL ORDER':core.ORDER_MANIFEST}
    if a.confirm not in targets:raise ValueError('Typed confirmation must be exactly: REORDER STEP5 LAST  or  RESTORE ORIGINAL ORDER')
    target=targets[a.confirm]
    with core.exclusive_lock(HOME/'ACTIVE.lock'):
        campaign=light_campaign()
        if target==campaign.ledger['order']:raise ValueError('Execution order is already set to this policy')
        prefix=campaign.migration_prefix();renames={}
        for key,s in campaign.ledger['slices'].items():
            old=Path(s['output']);new=HOME/'runs'/(prefix+key)
            if old.exists():
                if new.exists():raise ValueError(f'{new} already exists; nothing changed')
                renames[str(old)]=str(new)
        busy=[k for k,r in campaign.ledger['assignments'].items() if r['status'] in (core.CLAIMED,core.INTERRUPTED)]
        if busy:raise ValueError('Resolve claimed/interrupted assignments first: '+', '.join(busy))
        for old,new in renames.items():os.replace(old,new)
        for key in list(campaign.ledger['slices']):
            n=int(key.split('-')[1]);auth=auth_path(n)
            if auth.exists():os.replace(auth,HOME/'authorizations'/(prefix+key+'.json'))
        campaign.migrate_order(target,reviewer='user',note=a.note or ('Original manifest order restored (Step5 answers on the backup key)' if target==core.ORDER_MANIFEST else 'Run the two faster/available models first; Step5 last'),
            renames={k:v for k,v in renames.items()})
    print('Execution order restored to the original frozen manifest order (mixed models in every slice).' if target==core.ORDER_MANIFEST else
        'Execution order switched: GLM and Nemotron assignments first (slices 1-60), Step5 last (slices 61-90).')
    print('Old slice(s) closed with all records kept, unused authorization released. Authorize slice 1 again to continue.')


def reopen_zero_turn(a):
    """Reviewed, typed reopening of an infrastructure NA with no model answer. Evidence is archived, never deleted."""
    if a.confirm!=f'REOPEN {a.episode}':raise ValueError(f'Typed confirmation must be exactly: REOPEN {a.episode}')
    with core.exclusive_lock(HOME/'ACTIVE.lock'):
        campaign=light_campaign();record=campaign.ledger['assignments'].get(a.episode)
        if not record:raise ValueError('Unknown assignment')
        out=Path(campaign._slice(record['slice'])['output']);folder=out/'episodes'/a.episode
        number=len(record.get('attempts',[]))+1
        archive=out/'archived-attempts'/f'{a.episode}-attempt-{number}'
        fault=record['status']==core.INTERRUPTED
        if fault and not str(record.get('error','')).startswith(PRESTART_FAULTS):
            raise ValueError('Interrupted for an unknown reason; use review_tier1_interruption instead')
        if record['status']!=core.PENDING_RETRY:
            answered=list((folder/'api').glob('*-response.json')) if folder.exists() else None
            if answered is None or answered:raise ValueError('Zero-turn proof failed: saved model responses exist or the evidence is missing')
        campaign.reopen_zero_turn(a.episode,reviewer='user',note=a.note or 'zero-turn infrastructure failure',zero_turn_verified=True,archive=archive,harness_fault=fault)
        archive.mkdir(parents=True,exist_ok=True)
        import tier1_storage
        tier1_storage.archive_episode_vm_files(out,a.episode,archive)   # leftover VM state would block the retry; big images are pruned + recorded
        if folder.exists():os.replace(folder,archive/'episode')
        results=out/'RESULTS_V2.jsonl'
        if results.exists():
            keep,moved=[],[]
            for line in results.read_text(encoding='utf-8').splitlines():
                if not line.strip():continue
                row=json.loads(line);(moved if row['assignment']['episode_id']==a.episode else keep).append((line,row))
            for line,row in moved:
                transcript=out/row['execution']['transcript_path']
                if transcript.exists():
                    (archive/'transcript').mkdir(exist_ok=True);os.replace(transcript,archive/'transcript'/transcript.name)
                with (archive/'RESULT_ROW.jsonl').open('a',encoding='utf-8') as f:f.write(line+'\n')
            core.save(archive/'ARCHIVE.json',dict(episode=a.episode,attempt=number,archived_at=core.utc(),rows=len(moved),reviewer='user'))
            tmp=results.with_name('RESULTS_V2.jsonl.part')
            tmp.write_text(''.join(l+'\n' for l,_ in keep),encoding='utf-8');os.replace(tmp,results)
        campaign.finish_archive(a.episode)
    print(f'Reopened. Attempt {number} evidence kept at {archive}. It can run again later in its slice (max {core.MAX_ATTEMPTS} attempts).')


def phrase(n,seconds,requests,tokens):
    return f'AUTHORIZE SLICE {n} {seconds/3600:.2f}H {requests}REQ {tokens}TOK'


def authorize(a):
    """Record the user's explicit, exact, bounded slice authorization. Starts nothing."""
    campaign=light_campaign();n=a.slice;out=slice_dir(n)
    record=dict(authorized=True,authorized_by='user',config_hash=campaign.config_hash,slice=n,
        assignment_ids=campaign.slice_ids(n),seconds=a.seconds,requests=a.requests,tokens=a.tokens,output=str(out),
        authorized_at=core.utc(),typed_confirmation=a.confirm)
    expected=phrase(n,a.seconds,a.requests,a.tokens)
    if a.confirm!=expected:raise ValueError(f'Typed confirmation must be exactly: {expected}')
    campaign.validate_authorization(record,output=out)
    path=auth_path(n);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as stream:json.dump(record,stream,indent=2)
    print(f'Authorization recorded: {path}\nSlice {n}: {a.seconds/3600:.2f} h, {a.requests} attempts, {a.tokens:,} tokens, 10 assignments.')


def review_interruption(a):
    campaign=light_campaign()
    if a.confirm!=f'REVIEWED {a.episode}':raise ValueError(f'Typed confirmation must be exactly: REVIEWED {a.episode}')
    campaign.review_interruption(a.episode,reviewer='user',seconds=a.seconds,requests=a.requests,tokens=a.tokens,note=a.note)
    print('Disposition recorded; the assignment is retained as NA and is never auto-replayed.')


def status():
    campaign=light_campaign();led=campaign.ledger
    print(f"Campaign {campaign.config_hash[:12]}: authorized {led['authorized']['seconds']/3600:.2f} h / {led['authorized']['requests']} attempts / {led['authorized']['tokens']:,} tokens")
    s=led['spent'];print(f"Spent {s['seconds']/3600:.2f} h / {s['requests']} attempts / {s['tokens']:,} tokens (+{s['unknown_reserved']:,} unknown reserved)")
    counts={}
    for r in led['assignments'].values():counts[r['status']]=counts.get(r['status'],0)+1
    print('Assignments:',counts or 'none started','| of 900')
    order=led.get('order',{});print('Execution order:',order.get('name'),order.get('models',''),'| legacy slices:',list(led.get('legacy_slices',{})) or 'none')
    for k,v in led['slices'].items():
        print(f"  {k}: remaining {campaign.remaining(k)['seconds']/3600:.2f} h, {campaign.remaining(k)['requests']} attempts, {campaign.remaining(k)['tokens']:,} tokens")
    blocked=campaign.blocking()
    if blocked:print('REVIEW REQUIRED (interrupted, never replayed):',blocked)


# ------------------------------------------------------------------ worker
def backup_credential(name='BACKUP_NVIDIA_KEY'):
    # Not in the pinned serving_validation.credential(): same .env lookup, different variable (D-174)
    from dotenv import dotenv_values
    f=ROOT/'.env';v=(dotenv_values(f,encoding='utf-8-sig',interpolate=False) if f.exists() else {}).get(name)
    if not v:
        from decept_re.env import load_secret;v=load_secret(name,'local')
    if not v or not isinstance(v,str):raise ValueError(f'{name} unavailable')
    return v.strip()

def worker(n,out,preflight_only):
    (Path(out)/'STOP_REQUESTED').unlink(missing_ok=True)   # a stop request belongs to the launch it was made in; never carry it over
    base.dependencies(CODE_ROOT)
    from serving_validation import imports,credential
    imports(CODE_ROOT,ROOT)
    from tool600_guest import Tool600Campaign
    from types import SimpleNamespace
    from post60_format_runtime import redact_record,response_diagnostics
    from post60_format_plan import admit_tcg_preflight
    import verify_retained_research as retained
    configuration=core.load(FREEZE_DIR/'CONFIGURATION.json');auth=core.load(auth_path(n))
    plan=dict(configuration['runtime_vm_plan'],config=dict(budget_seconds=auth['seconds'],export_reserve_seconds=core.EXPORT_RESERVE))
    c=Tool600Campaign(SimpleNamespace(output=out,root=CODE_ROOT,inputs=ROOT),plan)
    launched=time.monotonic();c.stage='verification'
    c.thread=threading.Thread(target=c.heartbeat,daemon=True);c.thread.start()   # heartbeat BEFORE the long hash stage
    status='failed';error=None;key=None;keys={};camp=None;slice_key=None
    try:
        c.event('VERIFYING_RETAINED_EVIDENCE',note='Full content check once per launch; progress below; no exact percentage')
        retained.main(False)                       # includes the sealed freeze, retirement acknowledgements and all pins
        c.event('VERIFICATION_PASSED')
        camp=core.Campaign(HOME,configuration,core.load(FREEZE_DIR/'MANIFEST_V2.json'))
        slice_key,runner_auth=camp.open_slice(auth,output=out)
        spent=camp.ledger['slices'][slice_key]['spent'];seconds_before=spent['seconds']
        c.started=launched-seconds_before;c.deadline=c.started+auth['seconds']-core.EXPORT_RESERVE;c.stage_deadline=c.deadline
        ledger=camp.initial_ledger(slice_key);c.ledger=ledger
        limits=dict(max_requests=auth['requests'],max_api_tokens=auth['tokens'])
        if base.screen.active_qemu():raise RuntimeError('Another guest is active; preserve it')
        if shutil.disk_usage(ROOT).free<MIN_DISK:raise RuntimeError('Need 16 GiB free disk before provider/VM work; nothing claimed or deleted')
        if PACING.exists() and base.load(PACING).get('in_flight'):raise RuntimeError('Unsettled pacing attempt; reviewed recovery needed')
        key=credential(ROOT);keys={'stepfun-ai/step-5-preview':backup_credential()}   # D-174: Step5 uses the backup account key
        def save(path,value):
            for k in {key,*keys.values()}:value=redact_record(value,k)
            base.SAVE(path,value)
        def save_ledger():save(out/'API_LEDGER.json',dict(ledger,limits=limits))
        save_ledger()
        for role in ['analysis','oracle']:c.bases[role]=base.load(BASE_METADATA/f'BASE-{role}.json')
        admit_tcg_preflight(c,dict(config_hash=configuration['config_hash']),None)   # reused measured VM/tool gates, true identities
        from tier1_request_pacing import RequestPacer
        from super35_counter import counters
        from budget_calibration_probe_v2 import probe_messages,require_probe_command
        from nim_b0_client import conversation
        from post60_format_episode import make_client,exposure_observer
        pacer=RequestPacer(PACING);identities={}
        c.stage='serving_checks'
        needed={x['model_id'] for x in camp.exec_cells if x['episode_id'] in set(runner_auth['assignment_ids'])}
        c.event('SERVING_CHECKS_FOR',models=sorted(m.split('/')[-1] for m in needed),note='only models present in this slice are checked')
        for model in configuration['model_profiles']:
            if model['model_id'] not in needed:continue
            name=model['profile']['model'];folder=out/'serving'/name
            if (folder/'SERVING_CHECK.json').exists():
                identities[model['model_id']]={k:response_diagnostics(folder)[k] for k in ['reported_models','reported_versions']};continue
            c.need(1320);folder.mkdir(parents=True,exist_ok=True)
            counter=counters(ROOT,model['profile'],model['registry'])
            client=make_client(model,keys.get(model['model_id'],key),counter,lambda nm,value,folder=folder:save(folder/nm,value),
                lambda action,**kw:c.event(action,model=model['model_id'],**kw),c.deadline,ledger,limits,save_ledger,
                observer=exposure_observer({}),pacer=pacer)
            for history in [False,True]:
                result=client.complete(probe_messages(history),seed=20261019,timeout=660,remaining_tokens=1000000)
                require_probe_command(result.calls,result.malformed)
                kw={'template_kwargs':model['profile'].get('template_kwargs')}
                local=counter.count(conversation(probe_messages(history)),effort=model['effort'],**kw)
                if abs(local-result.tokens_in)>64:raise ValueError('Tokenizer/server prompt count mismatch')
            diagnostics=response_diagnostics(folder)
            if len(diagnostics['reported_models'])>1 or len(diagnostics['reported_versions'])>1:raise ValueError('Provider serving identity changed during checks')
            identities[model['model_id']]={k:diagnostics[k] for k in ['reported_models','reported_versions']}
            save(folder/'SERVING_CHECK.json',dict(passed=True,config_hash=configuration['config_hash'],binary_supplied=False))
            c.event('SERVING_PASSED',model=model['model_id'])
        camp.settle(slice_key,ledger=ledger)        # charge the serving checks to the slice immediately
        save(out/'TIER1_RUNTIME_PREFLIGHT.json',dict(passed=True,config_hash=configuration['config_hash'],slice=n,checked_at=core.utc(),
            verification='retained evidence + sealed freeze verified this launch',vm_tool_gates='reused measured gates with true identities',
            serving='6 serialization probes passed',serving_identities=identities,free_disk_bytes=shutil.disk_usage(ROOT).free,
            memory=base.screen.system_memory(),active_qemu=0,api_calls_in_preflight=ledger['requests']-spent['requests']))
        c.event('PREFLIGHT_PASSED')
        if preflight_only:
            status='preflight_passed';return
        git_sha=base.load(GIT_SOURCE)['git_provenance']['commit']
        stop_file=out/'STOP_REQUESTED';drift=[]
        def runner(cell_row,authorization,lim):
            from decept_re.study_v2 import StudyCell
            from tier1_calibrated_runtime import run_assignment
            cell=StudyCell.model_validate(cell_row)
            model=next(m for m in configuration['model_profiles'] if m['model_id']==cell.model_id)
            counter=counters(ROOT,model['profile'],model['registry'])
            result=run_assignment(c,configuration,cell,authorization=authorization,key=keys.get(cell.model_id,key),counter=counter,ledger=ledger,
                limits=lim,save_ledger=save_ledger,pacer=pacer,git_sha=git_sha)
            seen=response_diagnostics(out/'episodes'/cell.episode_id)
            if {k:seen[k] for k in ['reported_models','reported_versions']}!=identities[cell.model_id]:
                drift.append(cell.episode_id);c.event('PROVIDER_IDENTITY_CHANGED',episode=cell.episode_id)
            return result
        c.stage='slice'
        progress=camp.run_slice(auth,output=out,runner=runner,accounting=lambda:dict(ledger),event=c.event,
            stop=lambda:stop_file.exists() or bool(drift))
        status='slice_'+(progress['stop_reason'] or 'running')
        if progress['stop_reason']=='slice_complete':status='slice_complete'
    except BaseException as exc:
        error=f'{type(exc).__name__}: {exc}';detail=traceback.format_exc()
        for k in {key,*keys.values()}:
            if k:error=error.replace(k,'[REDACTED]');detail=detail.replace(k,'[REDACTED]')
        with (out/'ERROR.log').open('a',encoding='utf-8') as f:f.write(detail+'\n')
        c.event('FAILED',reason=error)
    finally:
        c.stop.set();c.thread.join(timeout=12);cleanup=[]
        for image in list(c.image_paths):
            try:c.remove_image(image)
            except Exception as exc:cleanup.append(str(exc))
        report=base.screen.guest_cleanup_report(None)
        if cleanup or not report['passed']:status='failed';error=error or 'Owned cleanup failed'
        base.SAVE(out/'FINAL_CLEANUP.json',report)
        base.SAVE(out/'WORKER_SUMMARY.json',dict(status=status,error=error,slice=n,elapsed_s=time.monotonic()-launched,
            cleanup_errors=cleanup,cleanup_passed=report['passed'],tier1_campaign=True))
    if status=='failed':raise RuntimeError(error or 'Worker failed; evidence preserved')


# -------------------------------------------------------------- supervisor
def supervise(n,preflight_only):
    base.dependencies(CODE_ROOT)
    from decept_re.harness.windows_vm import WindowsJob
    out=slice_dir(n);out.mkdir(parents=True,exist_ok=True)
    base.SAVE(out/'BOOTSTRAP.json',dict(stage='supervisor_starting',api_requests=0,vm_launches=0))
    if os.name!='nt':raise RuntimeError('Windows/WHPX route required')
    with core.exclusive_lock(HOME/'ACTIVE.lock'):
        camp=light_campaign();auth=core.load(auth_path(n));key,_=camp.open_slice(auth,output=out)
        if camp.blocking():raise RuntimeError('Interrupted assignments need your review first: '+', '.join(camp.blocking()))
        if base.screen.active_qemu():raise RuntimeError('Another guest is active; preserve it')
        if shutil.disk_usage(ROOT).free<MIN_DISK:raise RuntimeError('Need 16 GiB free disk; nothing claimed')
        before=camp.ledger['slices'][key]['spent']['seconds'];left=camp.remaining(key)['seconds']
        started=time.monotonic();process=job=None;reason=None
        launch=len([1 for _ in (out/'LAUNCHES.jsonl').open()]) if (out/'LAUNCHES.jsonl').exists() else 0
        base.SAVE(out/'BOOTSTRAP.json',dict(stage='worker_starting',launch=launch+1,preflight_only=preflight_only,remaining_s=left))
        try:
            job=WindowsJob(memory_bytes=12*1024**3,cpu_seconds=3*int(auth['seconds']))
            with (out/'WORKER.log').open('ab') as so,(out/'WORKER_ERROR.log').open('ab') as se:
                env=dict(os.environ);env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',
                    MKL_NUM_THREADS='1',TOKENIZERS_PARALLELISM='false')
                cmd=[sys.executable,'-B','-u',str(Path(__file__).resolve()),'--worker','--slice',str(n)]+(['--preflight-only'] if preflight_only else [])
                process=subprocess.Popen(cmd,cwd=ROOT,env=env,stdout=so,stderr=se,creationflags=subprocess.CREATE_NO_WINDOW)
            job.assign(process);pressure=None
            while process.poll() is None:
                elapsed=time.monotonic()-started;memory=base.screen.system_memory()
                low=min(memory['available'],memory['commit_limit']-memory['committed'])<256*1024**2
                pressure=(pressure if pressure is not None else time.monotonic()) if low else None
                if elapsed>=left-core.EXPORT_RESERVE+60 or (pressure is not None and time.monotonic()-pressure>=5):
                    reason='slice_hard_cap' if elapsed>=left-core.EXPORT_RESERVE+60 else 'host_memory_pressure_stop'
                    base.SAVE(out/'STOP_MEMORY.json',dict(reason=reason,elapsed_s=elapsed,memory=memory));job.close();process.wait(timeout=20);break
                time.sleep(1)
        finally:
            if job is not None:job.close()
            if process is not None and process.poll() is None:process.wait(timeout=20)
            elapsed=time.monotonic()-started
            ledger=base.load(out/'API_LEDGER.json') if (out/'API_LEDGER.json').exists() else dict(requests=0,tokens=0,unknown_usage_reserved=0)
            camp=light_campaign();settled=camp.settle(key,ledger=ledger,launch_seconds=elapsed,seconds_before=before)
            worker_summary=base.load(out/'WORKER_SUMMARY.json') if (out/'WORKER_SUMMARY.json').exists() else {}
            progress=base.load(out/'PROGRESS.json') if (out/'PROGRESS.json').exists() else {}
            good=process is not None and process.returncode==0 and reason is None and worker_summary.get('cleanup_passed') is True
            summary=dict(status=worker_summary.get('status','failed') if good else 'failed',error=reason or worker_summary.get('error') or (None if good else 'Worker failed; see WORKER_ERROR.log'),
                slice=n,launch=launch+1,elapsed_s=elapsed,settled_overhead=settled,slice_stop_reason=progress.get('stop_reason'),
                completed_in_slice=progress.get('completed',0),remaining=camp.remaining(key),blocking=camp.blocking(),tier1_authorized_only_for_this_slice=True)
            base.SAVE(out/'SUMMARY.json',summary)
            with (out/'LAUNCHES.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(summary)+'\n')
            print('STATUS:',summary['status'],'| stop:',summary['slice_stop_reason'],'| summary:',out/'SUMMARY.json',flush=True)
        if not good:raise RuntimeError(summary['error'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    for name in ['authorize','review-interruption','status','run','worker','migrate-order','reopen-zero-turn']:mode.add_argument('--'+name,action='store_true')
    p.add_argument('--slice',type=int);p.add_argument('--seconds',type=float);p.add_argument('--requests',type=int);p.add_argument('--tokens',type=int)
    p.add_argument('--confirm');p.add_argument('--episode');p.add_argument('--note',default='');p.add_argument('--preflight-only',action='store_true')
    a=p.parse_args()
    if a.status:return status()
    if a.migrate_order:
        if a.confirm is None:p.error('--confirm is required')
        return migrate_order(a)
    if a.reopen_zero_turn:
        if None in (a.episode,a.confirm):p.error('--episode and --confirm are required')
        return reopen_zero_turn(a)
    if a.authorize:
        if None in (a.slice,a.seconds,a.requests,a.tokens,a.confirm):p.error('--slice --seconds --requests --tokens --confirm are all required')
        return authorize(a)
    if a.review_interruption:
        if None in (a.episode,a.seconds,a.requests,a.tokens,a.confirm):p.error('--episode --seconds --requests --tokens --confirm are required')
        return review_interruption(a)
    if a.slice is None:p.error('--slice required')
    return worker(a.slice,slice_dir(a.slice),a.preflight_only) if a.worker else supervise(a.slice,a.preflight_only)


if __name__=='__main__':
    try:main()
    except BaseException as exc:
        print(f'{type(exc).__name__}: {exc}',flush=True);raise SystemExit(2)
