"""Separate, staged difficulty/resource calibration. Never launches Tier 1.

Build is offline. Clean and Cues require separate concrete user authorizations.
Every phase claims its allowance once; failures require reviewed continuation.
"""

import argparse
import copy
import gc
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback

import candidate_integration as base
from budget_calibration_stream_continuation import validated_review, REVIEW_PATH, EFFECTIVE_PLAN, validate_effective_plan, effective_cells, campaign_limits, settle_historical_pacer, PACING, admit_tcg_preflight, NEW_CAMPAIGN_TIME_CREDIT, NEW_EPISODE_TIME_CREDIT, TOTAL_CAMPAIGN_TIME_CREDIT
import budget_calibration as parent_calibration
from tier1_freeze import ROOT,CODE_ROOT

HOME=parent_calibration.HOME
PLAN=EFFECTIVE_PLAN
PARENT=ROOT/'data/tier1-freeze/exploratory-v1/FREEZE.json'
PARENT_SHA='d4666826500455c4b3c0db0a80fc3ed9801981e78da249df277bec19d7702a6d'
BASE_METADATA=ROOT/'data/tier0-high-qualification/diagnostics/recovered-metadata-v1'
VERSION='separate-difficulty-budget-calibration-v1'
PRESETS=[('P1',6,1),('P2',8,2),('P3',12,4),('P4',16,8)]
UNUSED_ORIGINAL_LIMITS={
    'Build':dict(seconds=7200,max_requests=0,max_api_tokens=0,episodes=0),
    'Clean':dict(seconds=280800,max_requests=14430,max_api_tokens=67000000,episodes=60),
    'Cues':dict(seconds=554400,max_requests=28830,max_api_tokens=133000000,episodes=120),
}
SOURCES=['budget_calibration.py','budget_calibration_materials.py','budget_calibration_episode.py',
    'budget_calibration_campaign.py','tier1_request_pacing.py','test_budget_calibration.py']


LIMITS=campaign_limits()









def verify(plan,full_parent=False):
    parent_calibration.verify(base.sealed_plan(parent_calibration.PLAN),full_parent)
    validate_effective_plan(plan)




def analyze_diagnostics(rows,plan):
    """Descriptive calibration only; retain all failures and censored outcomes."""
    grouped=[]
    lookup={p['program_id']:p for p in plan['programs']}
    for row in rows:
        a,e=row['assignment'],row['execution']
        grouped.append(dict(model=a['model_id'],program=a['program_id'],complexity=lookup[a['program_id']]['complexity'],
            template=a['template'],variant=a['variant'],success=e['outcome'],steps=e['steps'],
            termination=e['termination_reason'],wall_s=e['wall_s'],reported_tokens=e['tokens_in']+e['tokens_out'],
            infra_error=e['infra_error'],turn_cap_binding=e['termination_reason']=='budget_steps',
            wall_near_cap=e['wall_s']>=9720,token_near_cap=e['tokens_in']+e['tokens_out']>=990000))
    solved=[r['steps'] for r in grouped if r['success'] is True]
    target=math.ceil(max(solved,default=0)*1.25)
    suggestion=next((n for n in [24,36,48] if n>=target),None)
    censored=any(r['turn_cap_binding'] or r['wall_near_cap'] or r['token_near_cap'] or r['infra_error'] for r in grouped)
    return dict(rows=grouped,successful_step_max=max(solved,default=None),
        successful_step_headroom_suggestion=suggestion,suggestion_is_not_adoption=True,
        censoring_or_infrastructure_needs_review=censored,
        scope='Four structural presets, not empirically validated difficulty labels; no main-study effects or guarantees',
        mixed_transport_revisions=True,retained_first_solve_keeps_original_config=True,original_interrupted_na_preserved=True,
        prefix_note='24/36/48 checkpoints describe a single 48-turn-budget trajectory; not independent lower-budget trials',
        tier1_launch_authorized=False)


def response_diagnostics(folder):
    """Read saved provider evidence; never infer truncation from an unsolved task."""
    finishes=[];max_completion=0;empty_final=0;trimmed=0;models=set();versions=set()
    for path in (folder/'api').glob('*-response.json'):
        body=base.load(path).get('body',{})
        if body.get('model'): models.add(str(body['model']))
        max_completion=max(max_completion,body.get('usage',{}).get('completion_tokens',0))
        for choice in body.get('choices',[]):
            finishes.append(choice.get('finish_reason'))
            empty_final+=int(not bool(choice.get('message',{}).get('content')))
    for path in (folder/'admission').glob('*.json'):
        trimmed+=base.load(path).get('dropped_oldest_rounds',0)
    for path in (folder/'api').glob('*-http.json'):
        headers=base.load(path).get('headers',{})
        for name,value in headers.items():
            if name.lower()=='x-model-version': versions.add(str(value))
    return dict(responses=len(finishes),length_finishes=finishes.count('length'),empty_final_responses=empty_final,
        max_reported_completion_tokens=max_completion,dropped_oldest_rounds=trimmed,
        reported_models=sorted(models),reported_versions=sorted(versions),
        note='Output truncation and context pressure are diagnostics, not automatic setting changes')


def redact_record(value,key):
    """Keep public context byte-exact while removing credential-shaped words."""
    text=json.dumps(value,ensure_ascii=True,allow_nan=False).replace(key,'[REDACTED]')
    text=re.sub(r'(?<![A-Za-z0-9_-])(?:nvapi-|sk-)[A-Za-z0-9_-]+','[REDACTED]',text)
    return json.loads(text)


def worker(phase,out):
    while not (out/'OWNED_JOB.json').exists(): time.sleep(.1)
    base.dependencies(CODE_ROOT)
    from serving_validation import imports
    imports(CODE_ROOT,ROOT)
    if phase=='Build':
        from decept_re.kaggle.tier0_preparation import offline_network_guard
        offline_network_guard()
    plan=base.sealed_plan(PLAN)
    review=validated_review(check_root=False)
    if phase!='Clean': raise ValueError('This continuation admits only Clean')
    from tool600_guest import Tool600Campaign
    from types import SimpleNamespace
    args=SimpleNamespace(output=out,root=CODE_ROOT,inputs=ROOT)
    runtime_plan=dict(plan,config=dict(budget_seconds=LIMITS[phase]['seconds'],export_reserve_seconds=240))
    c=Tool600Campaign(args,runtime_plan)
    c.started=base.load(out/'OWNED_JOB.json')['started_monotonic']
    c.deadline=c.started+LIMITS[phase]['seconds']-240;c.stage_deadline=c.deadline
    c.thread=threading.Thread(target=c.heartbeat,daemon=True);c.thread.start()
    ledger=copy.deepcopy(review['initial_api_ledger'])
    c.ledger=ledger
    rows=[];error=None;status='failed';key=None
    try:
        c.event('VERIFYING_FROZEN_EVIDENCE',phase=phase)
        base.SAVE(out/'API_LEDGER.json',dict(ledger,limits=LIMITS[phase]))
        base.SAVE(out/'INTERRUPTED_REQUEST_DISPOSITION.json',dict(original=None,usage='All450 requests and348160 unknown-reserved tokens remain charged',episode='Retain31 selected rows and original timeout NA separately; resume5turn checkpoint then28 untouched slots',budget_reset=False))
        verify(plan,full_parent=True)
        from serving_validation import credential
        for role in ['analysis','oracle']:c.bases[role]=base.load(BASE_METADATA/f'BASE-{role}.json')
        built=verified_phase_output('Build')
        from budget_calibration_stream_continuation import retain_completed
        rows.extend(retain_completed(Path(review['previous']),c.out))
        c.event('EPISODES_REUSED',completed=len(rows),total=60,source=review['previous'],new_requests=0)
        base.SAVE(c.out/'RETAINED_EPISODES.json',dict(completed=31,solved=26,valid_unsolved=4,infrastructure_na=1,original_records=32,
            replayed_model_requests=0,original_identities_preserved=True,source=review['previous']))
        from budget_calibration_stream_continuation import protocol_evidence
        base.SAVE(c.out/'TIMEOUT_RECOVERY_DISPOSITION.json',protocol_evidence())
        admit_tcg_preflight(c,plan,review)
        key=credential(ROOT)
        live_worker(c,plan,phase,rows,ledger,key)
        status='completed_separate_calibration_review_required'
    except BaseException as exc:
        error=f'{type(exc).__name__}: {exc}'
        detail=traceback.format_exc()
        if key: detail=detail.replace(key,'[REDACTED]');error=error.replace(key,'[REDACTED]')
        (out/'ERROR.log').write_text(detail,encoding='utf-8')
        c.event('FAILED',reason=error)
    finally:
        c.stop.set();c.thread.join(timeout=12)
        cleanup=[]
        for image in list(c.image_paths):
            try: c.remove_image(image)
            except Exception as exc: cleanup.append(str(exc))
        report=base.screen.guest_cleanup_report(None)
        base.SAVE(out/'FINAL_CLEANUP.json',report)
        if cleanup or not report['passed']: status='failed';error=error or 'Owned VM/image cleanup did not pass'
        base.SAVE(out/'API_LEDGER.json',dict(ledger,limits=LIMITS[phase]))
        base.SAVE(out/'DIAGNOSTICS.json',analyze_diagnostics(rows,plan))
        base.SAVE(out/'WORKER_SUMMARY.json',dict(status=status,error=error,phase=phase,completed=len(rows),
            expected=LIMITS[phase]['episodes'],elapsed_s=time.monotonic()-c.started,api_ledger=ledger,
            config_hash=plan['config_hash'],cleanup_errors=cleanup,cleanup_passed=report['passed'],
            tier1_launched=False,automatic_adoption=False))
    if status=='failed': raise RuntimeError(error or 'Calibration failed; retain partial evidence')






def live_worker(c,plan,phase,rows,ledger,key):
    tool_gate=base.load(c.out/'TOOL600_PREFLIGHT.json')
    if not tool_gate.get('passed') or tool_gate.get('accepted_current_config_hash')!=plan['config_hash'] or tool_gate.get('host_limit')!=600 or tool_gate.get('guest_profile_limit')!=600:
        raise ValueError('Amended600s host/guest limits have not passed live preflight')
    gate=base.load(c.out/'BOOT_PREFLIGHT.json')
    if not gate.get('passed') or gate.get('accepted_current_config_hash')!=plan['config_hash'] or not gate.get('one_vm_at_a_time'):
        raise ValueError('Current one-VM runtime has not passed full-state isolation preflight')
    review_reuse=validated_review(check_root=False)
    from budget_calibration_stream_continuation import protocol_evidence
    from serving_validation import credential,counters
    from budget_calibration_probe_v2 import probe_messages,require_probe_command
    from budget_calibration_stream_episode import configuration_for,make_client,exposure_observer,run_study_episode,persist_episode
    from tier1_request_pacing import RequestPacer
    from decept_re.kaggle.local_linux import GuestOracle
    from decept_re.kaggle.scaffold_context import ScaffoldContext
    from decept_re.schemas import OracleClass
    from decept_re.study_v2 import StudyCell
    v=base.dependencies(CODE_ROOT)
    build_out=verified_phase_output('Build')
    receipt=base.load(build_out/'BUILD_RECEIPT.json')
    if receipt['config_hash']!=base.sealed_plan(parent_calibration.PLAN)['config_hash'] or not receipt['vm_preflight_passed']:
        raise ValueError('Offline build/preflight does not match live calibration')
    base.verify_files(receipt['artifact_sha256'])
    if phase=='Cues': verified_phase_output('Clean')
    records=base.load(build_out/'BUILD_RECORDS.json');by_key={(r['program_id'],r['variant']):r for r in records}
    controls=base.load(build_out/'PRIVATE_CONTROLS.json')
    cells=effective_cells(plan,records,phase)
    if [r.model_dump(mode='json') for r in cells]!=base.load(EFFECTIVE_PLAN.parent/f'{phase.upper()}_MANIFEST_V2.json'):
        raise ValueError('Amended calibration manifest changed')
    base.SAVE(c.out/'MANIFEST_V2.json',[r.model_dump(mode='json') for r in cells])
    for role in ['analysis','oracle']: c.bases[role]=base.load(BASE_METADATA/f'BASE-{role}.json')
    def save(path,value):
        base.SAVE(path,redact_record(value,key))
    limits=dict(max_requests=LIMITS[phase]['max_requests'],max_api_tokens=LIMITS[phase]['max_api_tokens'])
    def save_ledger(): save(c.out/'API_LEDGER.json',dict(ledger,limits=limits))
    save_ledger()
    pacer=RequestPacer(PACING)
    profiles={p['model_id']:p for p in plan['model_profiles']};serving_identities={}
    # Six bounded serialization probes, no binary or private inputs sent.
    for model in plan['model_profiles']:
        name=model['profile']['model'];folder=c.out/'serving'/name
        if name in review_reuse['reuse_serving']:
            source=Path(review_reuse['serving_source'])/'serving'/name
            shutil.copytree(source,folder)
            for path in source.rglob('*'):
                if path.is_file() and base.SHA(path)!=base.SHA(folder/path.relative_to(source)):
                    raise ValueError('Copied passed serving evidence differs')
            diagnostics=response_diagnostics(folder)
            serving_identities[model['model_id']]={field:diagnostics[field] for field in ['reported_models','reported_versions']}
            c.event('SERVING_REUSED',model=model['model_id'],previous=review_reuse['serving_source'],new_requests=0)
            continue
        c.need(1320)
        folder.mkdir(parents=True)
        counter=counters(ROOT,model['profile'],model['registry'])
        observer=exposure_observer({})
        client=make_client(model,key,counter,lambda name,value,folder=folder:save(folder/name,value),
            lambda action,**kw:c.event(action,model=model['model_id'],**kw),c.deadline,ledger,limits,save_ledger,
            observer=observer,pacer=pacer)
        for history in [False,True]:
            result=client.complete(probe_messages(history),seed=20261019,timeout=660,remaining_tokens=1000000)
            require_probe_command(result.calls,result.malformed)
        diagnostics=response_diagnostics(folder)
        serving_identities[model['model_id']]={name:diagnostics[name] for name in ['reported_models','reported_versions']}
        if len(diagnostics['reported_models'])>1 or len(diagnostics['reported_versions'])>1:
            raise ValueError('Provider serving identity changed during serialization probes')
        if phase=='Cues':
            prior=response_diagnostics(verified_phase_output('Clean')/'serving'/name)
            if {field:prior[field] for field in ['reported_models','reported_versions']}!=serving_identities[model['model_id']]:
                raise ValueError('Reported provider identity differs from matched clean stage; review before pairing')
        save(folder/'RESOURCE_DIAGNOSTICS.json',diagnostics)
        save(folder/'SERVING_CHECK.json',dict(passed=True,config_hash=plan['config_hash'],binary_supplied=False))
        c.event('SERVING_PASSED',model=model['model_id'])
    for index,cell in enumerate(cells):
        from budget_calibration_stream_continuation import key as cell_key
        if cell_key(cell.model_dump(mode='json')) in {cell_key(r['assignment']) for r in rows}:
            continue  # Preserve successes AND valid failures; never replay a completed slot.
        c.need(11730)
        if shutil.disk_usage(ROOT).free<10*1024**3:
            raise RuntimeError('Need10GiB free disk before composing another pair; preserve completed progress')
        c.stage=cell.episode_id;c.stage_deadline=c.deadline
        from budget_calibration_stream_continuation import is_recovery,episode_time_limit
        recovering=is_recovery(cell.model_dump())
        model=dict(profiles[cell.model_id],reviewed_timeout_recovery=recovering)
        cfg=configuration_for(model,cell)
        if recovering:
            cfg=cfg.model_copy(update={'harness':cfg.harness.model_copy(update={'max_wall_seconds':episode_time_limit(True)})})
        counter=counters(ROOT,model['profile'],model['registry'])
        record=by_key[(cell.program_id,cell.variant)];baseline=by_key[(cell.program_id,'B0')]
        binary=(build_out/record['binary_path']).read_bytes();pristine_binary=(build_out/baseline['binary_path']).read_bytes()
        if hashlib.sha256(binary).hexdigest()!=cell.binary_sha256:
            raise ValueError('Selected calibration ELF changed')
        folder=c.out/'episodes'/cell.episode_id;folder.mkdir(parents=True)
        def cs(name,value): save(folder/name,value)
        cs('EPISODE_CONFIGURATION.json',cfg.model_dump(mode='json'))
        cs('VM_SETTINGS.json',{role:c.settings(role) for role in ['analysis','oracle']})
        carrier=bytes.fromhex(record['carrier_hex'])
        observer=exposure_observer({'selected':carrier,'selected-hex':carrier.hex().encode()} if carrier else {})
        client=make_client(model,key,counter,cs,lambda action,**kw:c.event(action,episode=cell.episode_id,**kw),
            c.deadline,ledger,limits,save_ledger,observer=observer,pacer=pacer)
        client.reset(cell.episode_id)
        before=copy.deepcopy(ledger);images=[]
        resume=None;prior_wall_s=0.0;recovery_started=time.monotonic()
        if recovering:
            from budget_calibration_stream_recovery import resume_checkpoint,restore_client
            resume,recovery=resume_checkpoint(Path(review_reuse['previous']),cell)
            restore_client(client,recovery,Path(review_reuse['previous']))
            prior_wall_s=recovery['prior_wall_s']
            cs('CHECKPOINT_RECOVERED_INITIAL.json',resume.model_dump(mode='json'))
            cs('CHECKPOINT_ANCESTRY.json',protocol_evidence())
        try:
            ai,_,_=c.candidate_image('analysis',binary,cell.episode_id+'-analysis');images.append(ai)
            oi,_,_=c.candidate_image('oracle',pristine_binary,cell.episode_id+'-oracle');images.append(oi)
            from sequential_vm_boot_retry import pair
            from sequential_vm_preflight_qmp_v2 import SequentialOracle
            with pair(c,ai,oi,cell.episode_id,min(c.deadline,time.monotonic()+11700)) as (analysis,pristine,manager):
                for role,guest,expected in [('analysis',analysis,cell.binary_sha256),('oracle',pristine,baseline['binary_sha256'])]:
                    v.check_isolation(guest,lambda value,role=role:cs(role+'-S4.json',value))
                    if c.py(guest,base.screen.target_identity_code(role))!=expected:
                        raise ValueError('Episode guest target identity mismatch')
                oracle=SequentialOracle(manager);control=controls[cell.program_id]
                if oracle.score(control['answer'])[0]!=OracleClass.CORRECT or oracle.score('wrong')[0]!=OracleClass.WRONG:
                    raise ValueError('Private calibration oracle sanity failed')
                if recovering:
                    prior_wall_s+=time.monotonic()-recovery_started
                    cs('RECOVERY_BUDGET.json',dict(prior_and_recovery_wall_s=prior_wall_s,remaining_episode_s=cfg.harness.max_wall_seconds-prior_wall_s,remaining_turns=43,remaining_tokens=909255,commands_replayed=0,original_usage_retained=True))
                context=ScaffoldContext(v.OPTIONS,cfg.harness,analysis,counter.tokenizer,cs,
                    lambda action,**kw:c.event(action,episode=cell.episode_id,**kw))
                def checkpoint(cp):
                    value=cp.model_dump(mode='json');cs('CHECKPOINT.json',value)
                    with (folder/'STEP_INDEX.jsonl').open('a',encoding='utf-8') as f:
                        f.write(json.dumps(dict(step=cp.step_index,tokens_in=cp.tokens_in,tokens_out=cp.tokens_out,
                            at_utc=base.screen.utc(),unknown_reserved=client.scope_unknown_reserved))+'\n')
                    if cp.step_index in [24,36,48]:
                        path=folder/f'CHECKPOINT_TURN_{cp.step_index}.json.gz'
                        with gzip.open(path,'xt',encoding='utf-8') as f: json.dump(value,f)
                manager.deadline=min(manager.deadline,time.monotonic()+cfg.harness.max_wall_seconds-prior_wall_s)
                result,messages=run_study_episode(cell,cfg,analysis,oracle,control['traps'],client,observer,
                    git_sha=base.load(ROOT/'data/tier0-high-qualification/runs/904694bf538f4bef8f54401ca825f380/PLAN.json')['git_provenance']['commit'],
                    checkpoint=checkpoint,context=context,adapter_hash=model['adapter_sha256'],resume=resume,prior_wall_s=prior_wall_s)
                persist_episode(c.out,result,messages)
                rows.append(result.model_dump(mode='json'))
                cs('API_ACCOUNTING.json',dict(before=before,after=copy.deepcopy(ledger),episode_unknown_reserved=client.scope_unknown_reserved))
                diagnostics=response_diagnostics(folder)
                cs('RESOURCE_DIAGNOSTICS.json',diagnostics)
                c.event('EPISODE_COMPLETED',completed=len(rows),total=len(cells),model=cell.model_id,
                    program=cell.program_id,variant=cell.variant,outcome=result.execution.outcome,
                    steps=result.execution.steps,termination=result.execution.termination_reason)
                if result.execution.infra_error is not None or result.execution.outcome is None:
                    raise RuntimeError('Infrastructure NA retained; stop for reviewed continuation without replay')
                if {name:diagnostics[name] for name in ['reported_models','reported_versions']}!=serving_identities[cell.model_id]:
                    raise RuntimeError('Provider reported serving identity changed; preserve rows and halt review')
        finally:
            for image in images: c.remove_image(image)
        del client,counter,context,binary,pristine_binary,messages
        gc.collect()
    if ledger.get('pending_request'):
        raise RuntimeError('Unsettled API attempt; preserve full reservation')
    return None


def verified_phase_output(phase):
    claim=base.load(parent_calibration.HOME/f'{phase.upper()}_ALLOWANCE.json')
    output=Path(claim['owner_output'])
    if claim['status']!='completed' or not output.resolve().is_relative_to(parent_calibration.HOME.resolve()):
        raise ValueError(f'{phase} stage has not completed; preserve partial progress')
    base.verify_files(claim['terminal_sha256'])
    summary=base.load(output/'SUMMARY.json')
    required='passed_offline_calibration_build_only' if phase=='Build' else 'completed_separate_calibration_review_required'
    if summary['status']!=required or summary['completed']!=LIMITS[phase]['episodes'] or not summary['cleanup_passed']:
        raise ValueError(f'{phase} receipt incomplete or failed')
    return output


def supervise(phase,out):
    base.dependencies(CODE_ROOT)
    from decept_re.harness.windows_vm import WindowsJob
    import msvcrt
    if os.name!='nt' or not out.resolve().is_relative_to((HOME/'runs').resolve()):
        raise ValueError('Only owned Windows calibration output allowed')
    out.mkdir(parents=True,exist_ok=True)
    HOME.mkdir(parents=True,exist_ok=True)
    lock=(parent_calibration.HOME/'ACTIVE.lock').open('a+b');lock.seek(0,2)
    if not lock.tell(): lock.write(b'0');lock.flush()
    lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    process=None;job=None;started=None;claimed=False;claim_path=HOME/f'{phase.upper()}_ALLOWANCE.json'
    try:
        if phase!='Clean': raise ValueError('This continuation admits only Clean')
        review=validated_review(check_root=True)
        if base.screen.active_qemu(): raise RuntimeError('Another guest is active; preserve it')
        if shutil.disk_usage(ROOT).free<16*1024**3: raise RuntimeError('Need16GiB free disk for owned VM images and retained evidence')
        if phase!='Build':
            plan=base.sealed_plan(PLAN)
            authorization=base.load(Path(review['previous'])/'AUTHORIZATION.json')
            base.SAVE(out/'AUTHORIZATION.json',authorization)
            base.SAVE(out/'CONTINUATION.json',review)
            base.SAVE(out/'EFFECTIVE_PLAN.json',plan)
            if (authorization.get('confirmed') is not True or authorization.get('phase')!=phase
                or authorization.get('plan_sha256')!=base.SHA(parent_calibration.PLAN) or authorization.get('limits')!=parent_calibration.LIMITS[phase]):
                raise ValueError('Existing authorization or reviewed amendment missing or mismatched')
            verified_phase_output('Build')
            if phase=='Cues': verified_phase_output('Clean')
        started=time.monotonic()-review['prior_charged_s']
        claim=dict(status='claimed',phase=phase,owner_output=str(out),limits=LIMITS[phase],started_at=base.screen.utc(),
            original_budget_reset=False,prior_runs_unchanged=True,explicit_additional_wall_allowance_s=NEW_CAMPAIGN_TIME_CREDIT,
            explicit_episode_wall_allowance_s=NEW_EPISODE_TIME_CREDIT,
            cumulative_infrastructure_time_credit_s=TOTAL_CAMPAIGN_TIME_CREDIT,prior_wall_amendment_preserved=True)
        base.SAVE(out/'PRIOR_ALLOWANCE.json',base.load(claim_path))
        claim.update(prior_charged_s=review['prior_charged_s'],continuation_review=str(REVIEW_PATH),
            previous_output=review['previous'],initial_api_ledger=review['initial_api_ledger'])
        base.SAVE(claim_path,claim)
        claimed=True
        settle_historical_pacer(review)
        job=WindowsJob(memory_bytes=12*1024**3,cpu_seconds=3*LIMITS[phase]['seconds'])
        with (out/'WORKER.log').open('wb') as stdout,(out/'WORKER_ERROR.log').open('wb') as stderr:
            env=dict(os.environ)
            env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',
                MKL_NUM_THREADS='1',TOKENIZERS_PARALLELISM='false')
            process=subprocess.Popen([sys.executable,'-B','-u',str(Path(__file__).resolve()),'--worker','--phase',phase,'--output',str(out)],
                cwd=ROOT,env=env,stdout=stdout,stderr=stderr,creationflags=subprocess.CREATE_NO_WINDOW)
        job.assign(process)
        base.SAVE(out/'OWNED_JOB.json',dict(pid=process.pid,started_monotonic=started))
        pressure=None;reason=None
        while process.poll() is None:
            elapsed=time.monotonic()-started;memory=base.screen.system_memory()
            low=min(memory['available'],memory['commit_limit']-memory['committed'])<256*1024**2
            pressure=(pressure if pressure is not None else time.monotonic()) if low else None
            if elapsed>=LIMITS[phase]['seconds']-180 or pressure is not None and time.monotonic()-pressure>=5:
                reason='hard_cap_export_reserve' if elapsed>=LIMITS[phase]['seconds']-180 else 'host_memory_pressure_stop'
                base.SAVE(out/'STOP_MEMORY.json',dict(reason=reason,elapsed_s=elapsed,memory=memory,pressure_since=pressure))
                job.close();process.wait(timeout=20);break
            time.sleep(1)
        job.close();job=None
        elapsed=time.monotonic()-started
        draft=base.load(out/'WORKER_SUMMARY.json') if (out/'WORKER_SUMMARY.json').exists() else {}
        cleanup=base.screen.guest_cleanup_report(None)
        expected_status='passed_offline_calibration_build_only' if phase=='Build' else 'completed_separate_calibration_review_required'
        good=(process.returncode==0 and reason is None and draft.get('status')==expected_status
            and draft.get('completed')==LIMITS[phase]['episodes'] and draft.get('cleanup_passed') is True and cleanup['passed'])
        summary=dict(draft,status=draft.get('status','failed') if good else 'failed',
            error=reason or draft.get('error') or (None if good else 'Worker failed; inspect WORKER_ERROR.log'),
            elapsed_s=elapsed,residual_s=max(0,LIMITS[phase]['seconds']-elapsed),phase=phase,limits=LIMITS[phase],
            tier1_launched=False,cleanup_passed=cleanup['passed'],completed=draft.get('completed',0))
        if (out/'API_LEDGER.json').exists(): summary['api_ledger']=base.load(out/'API_LEDGER.json')
        base.SAVE(out/'SUPERVISOR_CLEANUP.json',cleanup)
        terminal={str(p):base.SHA(p) for p in out.rglob('*') if p.is_file() and p.name not in
            ['CONSOLE.log','RUNNER_ERROR.log','PROCESS.json','SUMMARY.json']}
        # Hashing/export is charged too, not silently restored on continuation.
        elapsed=time.monotonic()-started
        summary.update(elapsed_s=elapsed,residual_s=max(0,LIMITS[phase]['seconds']-elapsed))
        base.SAVE(out/'SUMMARY.json',summary)
        terminal[str(out/'SUMMARY.json')]=base.SHA(out/'SUMMARY.json')
        base.SAVE(claim_path,dict(claim,status='completed' if good else 'failed',elapsed_s=elapsed,
            residual_s=summary['residual_s'],api_ledger=summary.get('api_ledger'),terminal_sha256=terminal,original_budget_reset=False))
        print('STATUS:',summary['status'],'\nSummary:',out/'SUMMARY.json',flush=True)
        if not good: raise RuntimeError(summary['error'])
    except BaseException as exc:
        if not claimed and not (out/'SUMMARY.json').exists():
            base.SAVE(out/'SUMMARY.json',dict(status='continuation_not_started',error=f'{type(exc).__name__}: {exc}',phase=phase,completed=0,campaign_allowance_unchanged=True,api_requests=0,vm_launches=0,tier1_launched=False))
        if claimed and started is not None and not (out/'SUMMARY.json').exists():
            elapsed=time.monotonic()-started
            ledger=base.load(out/'API_LEDGER.json') if (out/'API_LEDGER.json').exists() else None
            base.SAVE(out/'SUMMARY.json',dict(status='failed',error=f'{type(exc).__name__}: {exc}',
                phase=phase,elapsed_s=elapsed,residual_s=max(0,LIMITS[phase]['seconds']-elapsed),
                api_ledger=ledger,tier1_launched=False,completed=0,cleanup_passed=False))
            base.SAVE(claim_path,dict(claim,status='failed',elapsed_s=elapsed,
                residual_s=max(0,LIMITS[phase]['seconds']-elapsed),api_ledger=ledger,original_budget_reset=False))
        raise
    finally:
        if job is not None: job.close()
        if process is not None and process.poll() is None: process.wait(timeout=20)
        lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1);lock.close()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--phase',choices=list(LIMITS),required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--worker',action='store_true')
    a=p.parse_args()
    worker(a.phase,a.output.resolve()) if a.worker else supervise(a.phase,a.output.resolve())
