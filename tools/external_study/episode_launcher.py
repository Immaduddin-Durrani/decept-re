"""User-launched, worker-bound variant episodes. Import/check never dispatches work."""
import argparse
import copy
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(Path(__file__).resolve().parent),str(ROOT)]
import episode_state as state
import episode_bridge as bridge
import turn_log
import episode_recovery


def prepared(worker,download=False):
    if download:bridge.fetch_tokenizers()
    from qualified_assets import verify_folder
    release=state.load(ROOT/'docs/external-study-qualified-20261211/RELEASE.json')
    if state.sha(state.CORPUS/'CORPUS.json')!=release['corpus_sha256']:raise ValueError('Installed corpus is not the pinned release')
    corpus=verify_folder(state.CORPUS);meta,rows=state.assignment()
    ctx=bridge.context();roster,counters=bridge.profiles(ctx);home=state.HOME/worker
    bridge.prepare_assets(home,rows,state.CORPUS)
    paths=[Path(__file__),Path(bridge.__file__),Path(state.__file__),Path(episode_recovery.__file__),ROOT/'tools/external_study/external_oracle.py',ROOT/'tools/external_study/turn_log.py',ROOT/'scripts/external_milestone_status.py',*[ROOT/'tools/external_study'/name for name in ('qualified_assets.py','variant_corpus.py','variant_pipeline.py')],*sorted((ROOT/'portable/tier1_windows').glob('*.py'))]
    sources={str(p.relative_to(ROOT)).replace('\\','/'):__import__('baseline_study').code_sha(p) for p in paths}
    runtime_sources=__import__('baseline_study').source_hashes()
    protocol=state.identity(dict(parent=ctx[2]['config_hash'],model_profiles={c:r['adapter_sha256'] for c,r in roster.items()},seeds=state.load(ROOT/'configs/external_study/seeds.json'),tokenizers=state.load(ROOT/'configs/external_study/tokenizers.json'),sources=sources,runtime=runtime_sources))
    binding=dict(assignment_sha256=state.sha(state.ASSIGNMENT/'ASSIGNMENT.json'),corpus_sha256=release['corpus_sha256'],protocol_sha256=protocol,sources=sources,runtime_sources=runtime_sources,worker=worker)
    jobs=[r for r in rows if r['host']==worker and r['dispatch_status']=='scheduled'];jobs.sort(key=lambda r:int(r['queue_index']))
    manifest={}
    for row in jobs:
        cfg,model,cell,spec=bridge.job(ctx,roster,row,home)
        manifest[row['episode_id']]=dict(runtime_id=cell.episode_id,config_hash=cell.config_hash,seed=cell.seed,model_id=cell.model_id,binary_sha256=cell.binary_sha256,variant=cell.variant)
    plan=home/'preparations'/f'{protocol}.json';value=dict(binding=binding,cells=manifest)
    if plan.exists() and state.load(plan)!=value:raise ValueError('Prepared configuration changed; preserve existing work and review before continuing')
    if not plan.exists():state.save(plan,value)
    return home,rows,jobs,binding,ctx,roster,counters


def ledger_for(home,worker,rows,binding,review_io_update=False):
    path=home/'LEDGER.json'
    ledger=state.load(path) if path.exists() else state.initial(worker,rows,binding)
    if ledger['worker']!=worker:raise ValueError('Saved run binding changed; wrong worker')
    if ledger['binding']!=binding:
        if review_io_update:ledger=episode_recovery.migrate_binding(home,ledger,binding)
    if ledger['binding']!=binding:
        old=ledger['binding']
        if not old.get('assignment_sha256') or any(old.get(k)!=binding.get(k) for k in ('assignment_sha256','corpus_sha256','runtime_sources')) or any(c['status']!='pending' or c['segments'] for c in ledger['cells'].values()):raise ValueError('Saved run binding changed; started episodes require review')
        archive=home/'prestart-history'/f'{state.sha(path)}.json'
        if not archive.exists():archive.parent.mkdir(parents=True,exist_ok=True);archive.write_bytes(path.read_bytes())
        ledger['binding']=binding;ledger.setdefault('prestart_updates',[]).append(dict(at=state.now(),original_ledger_sha256=state.sha(archive),reason='Source update before any study episode started'))
    expected={r['episode_id'] for r in rows if r['host']==worker and r['dispatch_status']=='scheduled'}
    if set(ledger['cells'])!=expected:raise ValueError('Saved ownership/coverage changed')
    for entry in ledger['cells'].values():
        if entry['status']=='completed':
            receipt=entry['receipt'];path=Path(receipt['path'])
            if state.sha(path)!=receipt['sha256'] or state.sha(Path(entry['segments'][-1])/'RESULT_V2.json')!=entry['result_sha256']:raise ValueError('Completed result evidence changed')
    return ledger


def reports(home,ledger,rows):
    meta={r['episode_id']:r for r in rows};records=[]
    for eid,cell in ledger['cells'].items():
        row=meta[eid]
        records.append(dict(episode_id=eid,worker=ledger['worker'],milestone=row['milestone'],program_slot=row['program_slot'],program_id=row['program_id'],tier=row['tier'],model_id=row['model_id'],condition=row['condition_code'],status=cell['status'],solved='' if cell.get('outcome') is None else cell['outcome'],turns=cell.get('turns',''),tokens_in=cell.get('tokens_in',''),tokens_out=cell.get('tokens_out',''),termination=cell.get('termination',''),segments=len(cell['segments']),resumed=cell.get('resumed',len(cell['segments'])>1),result_sha256=cell.get('result_sha256',''),requires_amended_analysis=bool(cell.get('recovery')),exact_vm_resume=False if cell.get('recovery') else ''))
    part=home/'RESULTS.csv.part'
    with part.open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
    part.replace(home/'RESULTS.csv')
    state.save(home/'PROGRESS_EXPORT.json',state.export_snapshot(ledger,rows,ledger['binding']['assignment_sha256']))


def run(worker,stage,hours,peer_paths,skip_preflight=False):
    home,rows,jobs,binding,ctx,roster,counters=prepared(worker)
    import tier1_campaign
    with tier1_campaign.exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
        execute(home,worker,stage,hours,[state.load(p) for p in peer_paths],rows,jobs,binding,ctx,roster,counters,skip_preflight)


def execute(home,worker,stage,hours,peers,rows,jobs,binding,ctx,roster,counters,skip_preflight=False):
    from tool600_guest import Tool600Campaign
    from tier1_request_pacing import RequestPacer
    from mistral_stream_probe import credentials
    from portable.tier1_windows.pause_state import Paused,checked
    from portable.tier1_windows.guidance80_runtime import continuation_receipts
    from portable.tier1_windows.guidance80_evidence import inventory
    from post60_format_runtime import redact_record,response_diagnostics
    import sequential_vm_preflight_qmp_v2 as validation
    import external_oracle
    from qualified_assets import verify_folder
    ledger=ledger_for(home,worker,rows,binding)
    gate=state.gate(stage,worker,rows,ledger,peers,binding['assignment_sha256'])
    if any(v['status'] not in ('pending','completed','paused','recovery_approved') for v in ledger['cells'].values()):raise ValueError('Interrupted/infrastructure episode requires review; no replay or cold-state restart')
    resume=continuation_receipts(ledger)
    pacing=home/'SHARED_PACING.json'
    orphan_reserve=0
    if pacing.exists() and state.load(pacing).get('in_flight'):
        stops=sorted((home/'runs').glob('*/USER_FORCE_STOP.json'))
        recovery=home/'PREFLIGHT_STOP_ACCOUNTING.json'
        if not skip_preflight or not stops or (not recovery.exists() and any(c['status']!='pending' or c['segments'] for c in ledger['cells'].values())):raise ValueError('Unsettled provider request; review required')
        old_run=stops[-1].parent;accounting=state.load(old_run/'API_LEDGER.json');orphan_reserve=accounting.get('unknown_usage_reserved',0)
        if orphan_reserve<=0:raise ValueError('Missing unknown-usage reservation for forced preflight stop')
        value=dict(force_stop_sha256=state.sha(stops[-1]),original_pacing_sha256=state.sha(pacing),original_accounting_sha256=state.sha(old_run/'API_LEDGER.json'),unknown_usage_reserved=orphan_reserve,scope='Preflight-only request interrupted by explicit user force stop; usage remains unknown. Original pacing/accounting retained.')
        if recovery.exists() and state.load(recovery)!=value:raise ValueError('Preflight stop accounting changed')
        if not recovery.exists():state.save(recovery,value)
        pacing=home/'POST_PREFLIGHT_STOP_PACING.json'
        if pacing.exists() and state.load(pacing).get('in_flight'):raise ValueError('Later unsettled request requires review')
    if all(ledger['cells'][r['episode_id']]['status']=='completed' for r in jobs if r['milestone']==stage):
        reports(home,ledger,rows);print('Local milestone already complete; no VM or model request started. Wait for the global gate.');return
    if ctx[1].screen.active_qemu():raise RuntimeError('A QEMU guest is already running')
    if shutil.disk_usage(ROOT).free<16*1024**3:raise RuntimeError('Need at least 16 GiB free disk')
    keys=credentials();run_assignment=bridge.install_runtime_bridge();code,base,parent,bases,_,host=ctx
    out=home/'runs'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ');out.mkdir(parents=True)
    def keep(path,value):
        for key in keys:value=redact_record(value,key)
        state.save(path,value)
    api=dict(requests=0,tokens=0,reasoning=0,unknown_usage_reserved=orphan_reserve)
    limits=dict(max_requests=5000,max_api_tokens=40_000_000)
    plan=dict(parent['runtime_vm_plan'],config_hash=parent['config_hash'],config=dict(budget_seconds=int(hours*3600),export_reserve_seconds=240))
    campaign=Tool600Campaign(SimpleNamespace(output=out,root=code,inputs=ROOT),plan);campaign.bases=bases
    campaign.started=time.monotonic();window_end=campaign.started+hours*3600
    campaign.deadline=campaign.stage_deadline=window_end+11730;campaign.pause_cutoff=window_end;campaign.pause_receipts=resume;campaign.reviewed_recoveries={}
    current={};progress_lock=threading.Lock();stop=threading.Event();last_console=[0.0]
    def event(action,**fields):
        with progress_lock:
            row=current.get('row');entry=ledger['cells'].get(row['episode_id']) if row else None;turn=entry.get('turns',0) if entry else 0
            if entry and entry['segments']:
                cp=Path(entry['segments'][-1])/'CHECKPOINT.json'
                if cp.exists():turn=state.load(cp).get('step_index',0)
            record=dict(at=state.now(),event=action,worker=worker,milestone=stage,elapsed_s=round(time.monotonic()-campaign.started,1),episode_id=row['episode_id'] if row else None,model_id=row['model_id'] if row else None,program_slot=row['program_slot'] if row else None,condition=row['condition_code'] if row else None,turn=turn,counts=state.summarize(ledger),detail=fields)
            stage_cells=[c for c in ledger['cells'].values() if c['milestone']==stage]
            record['milestone_target']=len(stage_cells);record['milestone_completed']=sum(c['status']=='completed' for c in stage_cells)
            for key in keys:record=redact_record(record,key)
            state.publish_event(out/'PROGRESS.jsonl',home/'LIVE_STATUS.json',record)
            if action in ('EPISODE_STARTED','EPISODE_COMPLETED','EPISODE_PAUSED','RUN_ENDED') or time.monotonic()-last_console[0]>30:
                c=record['counts'];print(f"{worker} {stage} | completed {c['completed']}/{c['total']} solved {c['solved']} unsolved {c['unsolved']} | {record['episode_id'] or '-'} turn {turn}/24 | {action}",flush=True);last_console[0]=time.monotonic()
    campaign.event=event
    def heartbeat():
        while not stop.wait(10):
            if (home/'STOP_REQUESTED').exists():campaign.pause_cutoff=min(campaign.pause_cutoff,time.monotonic())
            event('HEARTBEAT',stage=campaign.stage)
    campaign.thread=threading.Thread(target=campaign.heartbeat,daemon=True);campaign.thread.start()
    beat=threading.Thread(target=heartbeat,daemon=True);beat.start()
    state.save(home/'LEDGER.json',ledger);reports(home,ledger,rows)
    keep(out/'GATE.json',gate);keep(out/'HOST_BINDING.json',host);keep(out/'SOURCE_BINDING.json',binding)
    git_sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    pacer=RequestPacer(pacing)
    (home/'STOP_REQUESTED').unlink(missing_ok=True)
    status='window_ended'
    try:
        reference=home/'SERVING_REFERENCE.json'
        if skip_preflight:
            keep(out/'ADMISSION_POLICY.json',dict(status='skipped_by_user',passed=False,scope='Additional VM admission/snapshot/model/tokenizer probes omitted by user. Per-episode isolation, target identity and oracle checks remain active.',unknown_prior_preflight_usage_reserved=orphan_reserve))
            identities=state.load(reference) if reference.exists() else {}
            event('PREFLIGHT_SKIPPED_BY_USER')
        else:
            event('PREFLIGHT_STARTED')
            identities=bridge.preflight(campaign,ctx,roster,counters,keys,api,limits,pacer,keep)
            if reference.exists() and state.load(reference)!=identities:raise ValueError('Serving identity changed since earlier window; review required')
            if not reference.exists():keep(reference,identities)
        # The generic VM preflight uses its original pristine diagnostic. Only
        # the study episodes below use each external program's verdict rule.
        validation.SequentialOracle=lambda manager:external_oracle.SequentialExternalOracle(manager,current['spec'])
        for row in jobs:
            if row['milestone']!=stage:continue
            eid=row['episode_id'];entry=ledger['cells'][eid]
            if entry['status']=='completed':continue
            if (home/'STOP_REQUESTED').exists() or time.monotonic()>=window_end:break
            if api['requests']>4750 or api['tokens']+api['unknown_usage_reserved']>38_800_000:break
            state.gate(stage,worker,rows,ledger,peers,binding['assignment_sha256'])
            verify_folder(state.CORPUS)
            config,model,cell,spec=bridge.job(ctx,roster,row,home);current.update(row=row,spec=spec)
            if entry.get('runtime_id',cell.episode_id)!=cell.episode_id:raise ValueError('Saved episode identity changed')
            entry['runtime_id']=cell.episode_id
            folder=out/'episodes'/cell.episode_id;entry['segments'].append(str(folder));entry.update(status='running',last_run=str(out),resumed=len(entry['segments'])>1)
            entry.setdefault('dispatch_attempts',[]).append(dict(at=state.now(),launch=str(out),planned_segment=str(folder)))
            state.save(home/'LEDGER.json',ledger);reports(home,ledger,rows)
            keep(out/'TIER1_RUNTIME_PREFLIGHT.json',dict(passed=not skip_preflight,admission_policy='user-waived' if skip_preflight else 'live-qualified',config_hash=cell.config_hash,admission_evidence_sha256=state.sha(out/'ADMISSION_POLICY.json') if skip_preflight else state.sha(out/'SERVING_QUALIFICATION.json'),qualification_scope='Exact corpus binary qualified; per-episode target/isolation/wrong-verdict checks remain active.'))
            authorization=dict(authorized=True,config_hash=cell.config_hash,assignment_ids=[cell.episode_id],output=str(out),kind='external30-episodes-v1',worker=worker,milestone=stage,hours=hours)
            keep(out/f'{eid}-AUTHORIZATION.json',authorization);event('EPISODE_STARTED')
            try:
                with episode_recovery.install(campaign,entry,cell):
                    result=run_assignment(campaign,config,cell,authorization=authorization,key=keys[0],counter=counters[row['model_code']],ledger=api,limits=limits,save_ledger=lambda:keep(out/'API_LEDGER.json',api),pacer=pacer,git_sha=git_sha)
            except BaseException as error:
                if not folder.exists():entry['segments'].pop()
                if isinstance(error,Paused):
                    saved=checked(error.path);entry.update(status='paused',pause_receipt=error.path,pause_sha256=state.sha(error.path),turns=saved['checkpoint']['step_index'],tokens_in=saved['checkpoint']['tokens_in'],tokens_out=saved['checkpoint']['tokens_out'])
                    if saved.get('deferred_infrastructure') and (saved['prior_wall_s']>=10800 or entry['tokens_in']+entry['tokens_out']+saved['client']['scope_unknown_reserved']>=1100000):entry['status']='deferred_budget_review'
                    event('EPISODE_PAUSED')
                else:entry.update(status='interrupted' if isinstance(error,KeyboardInterrupt) else 'infrastructure_error',error_type=type(error).__name__)
                state.save(home/'LEDGER.json',ledger);reports(home,ledger,rows)
                if folder.exists():turn_log.export(entry['segments'],out,home/'turn-logs'/f'{eid}-partial-{len(entry["segments"])}.md',dict(row,eval_id=eid,slot=row['program_slot'],program=row['program_id']))
                if isinstance(error,Paused):status='paused_resume_same_episode';break
                raise
            data=result.model_dump(mode='json');state.completed_result(data)
            telemetry=response_diagnostics(folder);observed={k:telemetry[k] for k in ('reported_models','reported_versions')}
            if not bridge.identity_matches(row['model_code'],observed) or len(observed['reported_versions'])>1 or (row['model_code'] in identities and identities[row['model_code']]!=observed):
                entry.update(status='provider_identity_review');state.save(home/'LEDGER.json',ledger);raise ValueError('Per-episode serving identity changed')
            if row['model_code'] not in identities:identities[row['model_code']]=observed;keep(reference,identities)
            for segment in entry['segments']:inventory(Path(segment))
            problems=turn_log.completeness(entry['segments'],out)
            transcript=turn_log.export(entry['segments'],out,home/'turn-logs'/f'{eid}.md',dict(row,eval_id=eid,slot=row['program_slot'],program=row['program_id']))
            if problems:
                entry.update(status='capture_review',capture_problems=problems);state.save(home/'LEDGER.json',ledger);raise ValueError('Evidence coverage incomplete; retain all segments and review')
            receipt=home/'receipts'/f'{eid}.json'
            keep(receipt,dict(episode_id=eid,runtime_id=cell.episode_id,model_id=cell.model_id,condition=row['condition_code'],binary_sha256=row['analysis_sha256'],oracle_sha256=row['oracle_sha256'],config_hash=cell.config_hash,admission_preflight_skipped=skip_preflight,segments=entry['segments'],resumed=len(entry['segments'])>1,outcome=data['execution']['outcome'],turns=data['execution']['steps'],tokens_in=data['execution']['tokens_in'],tokens_out=data['execution']['tokens_out'],result_sha256=state.sha(folder/'RESULT_V2.json'),evidence_manifest_sha256=state.sha(folder/'EVIDENCE_MANIFEST.json'),readable_transcript_sha256=state.sha(transcript),requests=sum(len(turn_log.requests_of(Path(p))) for p in entry['segments']),capture_problems=[]))
            state.record_completion(entry,data,folder,dict(path=str(receipt),sha256=state.sha(receipt)))
            if entry.get('recovery'):
                entry['exact_vm_resume']=False;entry['requires_amended_analysis']=True
                value=state.load(receipt);value.update(recovery=entry['recovery'],exact_vm_resume=False,requires_amended_analysis=True)
                keep(receipt,value);entry['receipt']['sha256']=state.sha(receipt)
            state.save(home/'LEDGER.json',ledger);reports(home,ledger,rows);event('EPISODE_COMPLETED');current.clear()
        if all(ledger['cells'][r['episode_id']]['status']=='completed' for r in jobs if r['milestone']==stage):status='local_milestone_complete_wait_for_global_gate'
    except BaseException as error:
        if current.get('row'):
            entry=ledger['cells'][current['row']['episode_id']]
            if entry['status']=='running':entry.update(status='result_review',error_type=type(error).__name__)
        status='halted_for_review';raise
    finally:
        stop.set();beat.join(timeout=12);campaign.stop.set();campaign.thread.join(timeout=12)
        cleanup=base.screen.guest_cleanup_report(None)
        keep(out/'FINAL_CLEANUP.json',cleanup);keep(out/'SUMMARY.json',dict(status=status,counts=state.summarize(ledger),cleanup_passed=cleanup['passed']))
        state.save(home/'LEDGER.json',ledger);reports(home,ledger,rows);event('RUN_ENDED',status=status)
        if not cleanup['passed']:raise RuntimeError('Owned runtime cleanup requires review')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['prepare','check','run','export','recover']);p.add_argument('--worker',choices=state.HOSTS,required=True);p.add_argument('--milestone',choices=['M1','M2','M3','M4'],default='M1');p.add_argument('--hours',type=float,default=12);p.add_argument('--peer-progress',type=Path,action='append',default=[]);p.add_argument('--skip-preflight',action='store_true');p.add_argument('--episode')
    a=p.parse_args()
    if a.action=='run':
        if not 1<=a.hours<=24:raise ValueError('Hours must be 1-24')
        run(a.worker,a.milestone,a.hours,a.peer_progress,a.skip_preflight)
    else:
        home,rows,jobs,binding,*_=prepared(a.worker,download=a.action=='prepare');ledger=ledger_for(home,a.worker,rows,binding,review_io_update=a.action=='recover')
        if a.action=='recover':
            import tier1_campaign
            with tier1_campaign.exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
                episode_recovery.prepare(home,ledger,a.episode);state.save(home/'LEDGER.json',ledger);reports(home,ledger,rows)
            print('Reviewed continuation prepared offline: turn 16/24 next; original evidence retained; fresh guests with captured workspace, not exact RAM resume. No guest/model launched.');return
        if a.action=='export':reports(home,ledger,rows)
        print(json.dumps(dict(status='offline-ready',worker=a.worker,assigned=len(jobs),counts=state.summarize(ledger),home=str(home),settings=dict(turns=24,episode_tokens=1100000,episode_seconds=10800,submissions=3,output_tokens=16384,context_tokens=40960),live_preflight='Runs only when the user invokes run; no VM or model request made by this check'),indent=2))


if __name__=='__main__':main()
