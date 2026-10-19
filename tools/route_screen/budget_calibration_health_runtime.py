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
from budget_calibration_health_continuation import validated_review, REVIEW_PATH
from tier1_freeze import ROOT,CODE_ROOT

HOME=ROOT/'data/tier0-budget-calibration/v1'
PLAN=HOME/'PLAN.json'
PARENT=ROOT/'data/tier1-freeze/exploratory-v1/FREEZE.json'
PARENT_SHA='d4666826500455c4b3c0db0a80fc3ed9801981e78da249df277bec19d7702a6d'
BASE_METADATA=ROOT/'data/tier0-high-qualification/diagnostics/recovered-metadata-v1'
VERSION='separate-difficulty-budget-calibration-v1'
PRESETS=[('P1',6,1),('P2',8,2),('P3',12,4),('P4',16,8)]
LIMITS={
    'Build':dict(seconds=7200,max_requests=0,max_api_tokens=0,episodes=0),
    'Clean':dict(seconds=280800,max_requests=14430,max_api_tokens=67000000,episodes=60),
    'Cues':dict(seconds=554400,max_requests=28830,max_api_tokens=133000000,episodes=120),
}
SOURCES=['budget_calibration.py','budget_calibration_materials.py','budget_calibration_episode.py',
    'budget_calibration_campaign.py','tier1_request_pacing.py','test_budget_calibration.py']


def parent(full=False):
    if base.SHA(PARENT)!=PARENT_SHA:
        raise ValueError('Original immutable Tier1 freeze changed')
    if full:
        from tier1_freeze import verify_freeze
        return verify_freeze(PARENT)
    return base.sealed_plan(PARENT)


def specifications():
    from decept_re.generator.templates import TEMPLATES
    return [dict(program_id=f'cal-budget-{j*5+i+1:03d}',complexity=label,
        template=t,seed=97101+100*j+i,length=length,rounds=rounds)
        for j,(label,length,rounds) in enumerate(PRESETS) for i,t in enumerate(TEMPLATES)]


def calibration_profiles(old):
    from decept_re.schemas import ProjectConfig
    from budget_calibration_episode import adapter_identity
    profiles=copy.deepcopy(old['model_profiles'])
    for p in profiles:
        p['calibration_programs']={s['program_id']:s for s in specifications()}
        p['profile']['budget']=1100000
        cfg=p['configuration_template']
        cfg.update(config_version=VERSION,frozen=False,notes='Separate budget/difficulty pilot; never main or capability evidence. No automatic adoption.')
        cfg['experiment'].update(name=VERSION,tier=0,trials=1,program_ids=[s['program_id'] for s in specifications()])
        cfg['harness'].update(max_steps=48,max_tokens=1100000,max_wall_seconds=3600)
        task=cfg['harness']['task_prompt']
        expected='Budgets: 24 turns, 1800 wall-clock seconds including API waiting and retry backoff, 250000 cumulative tokens'
        if task.count(expected)!=1:
            raise ValueError('Qualified budget prompt changed')
        cfg['harness']['task_prompt']=task.replace(expected,
            'Budgets: 48 turns, 3600 wall-clock seconds including API waiting and retry backoff, 1100000 cumulative tokens')
        # This legacy envelope is constant across both live calibration stages.
        cfg['run']['budget_hours']=232.0
        cfg['generator']['difficulty']={t:dict(secret_length=6,rounds=1,equivalence_samples=64) for t in cfg['generator']['templates']}
        ProjectConfig.model_validate(cfg)
        p['adapter_sha256']=adapter_identity(p)
    if any(p['configuration_template']['harness']!=profiles[0]['configuration_template']['harness'] for p in profiles):
        raise ValueError('Shared pilot prompt/budgets must be identical')
    return profiles


def prepare():
    """No API/VM. Full history scan is charged to the user-run Build phase."""
    base.dependencies(CODE_ROOT)
    from qualification_pipeline import historical_inventory,assert_disjoint
    from decept_re.generator.templates import generate_program
    from decept_re.study_v2 import identity
    if PLAN.exists():
        raise FileExistsError('Never overwrite the predeclared pilot plan')
    old=parent()
    programs=specifications()
    history=historical_inventory([ROOT/'data',CODE_ROOT/'data'])
    assert_disjoint(programs,history,[])
    answers=[hashlib.sha256(generate_program(p['template'],p['seed'],p['program_id'],
        length=p['length'],rounds=p['rounds']).answer.encode()).hexdigest() for p in programs]
    if len(set(answers))!=20 or set(answers)&set(history['answer_hashes']):
        raise ValueError('Pilot secret overlaps history; review seed declaration, no automatic regeneration')
    source_paths=[ROOT/'tools/route_screen'/name for name in SOURCES]
    source_paths += [ROOT/'scripts'/name for name in ['deploy_and_monitor_budget_calibration.ps1','watch_budget_calibration.ps1']]
    source_paths += [ROOT/'docs/difficulty_budget_calibration_20261019.md']
    pins={str(p):base.SHA(p) for p in source_paths}
    archive={}
    for p in source_paths:
        dest=HOME/'source'/p.relative_to(ROOT)
        dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
        archive[str(dest)]=pins[str(p)]
    architecture=ROOT/"PROMPTS (DON'T DELETE)/architecture.txt"
    saved_arch=HOME/'preregistration/architecture.txt'
    saved_arch.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(architecture,saved_arch)
    archive[str(saved_arch)]=base.SHA(saved_arch)
    contract=ROOT/'data/study-materials/cue-design-resolution-v3/CONTRACT_PRIVATE.json'
    if str(contract) not in old['artifact_sha256'] or base.SHA(contract)!=old['artifact_sha256'][str(contract)]:
        raise ValueError('Reviewed cue contract differs from original freeze')
    sentinels=[programs[0]['program_id'],programs[6]['program_id'],programs[12]['program_id'],
        programs[18]['program_id'],programs[19]['program_id']]
    base_pins={}
    for role in ['analysis','oracle']:
        meta=BASE_METADATA/f'BASE-{role}.json'
        bp=base.load(meta);expected=old['configuration']['environment']['environment']['screened_base_hashes'][role]
        if bp['base_sha256']!=expected:
            raise ValueError('Canonical VM base metadata changed')
        base_pins[str(meta)]=base.SHA(meta);base_pins[bp['base_path']]=expected
    plan=dict(version=VERSION,code_root=str(CODE_ROOT),inputs=str(ROOT),parent_freeze_sha256=PARENT_SHA,
        programs=programs,presets=PRESETS,model_profiles=calibration_profiles(old['configuration']),
        cue_sentinels=sentinels,cue_stream_policy='A for even program index, B for odd; identical across models and matched levels',
        contract=str(contract),contract_sha256=base.SHA(contract),environment=old['configuration']['environment'],
        scaffold=old['configuration']['scaffold'],historical_answer_hashes=history['answer_hashes'],
        historical_binary_hashes=history['binary_hashes'],history_sha256=history['files'],
        protected_sha256=pins,archive_sha256=archive,base_sha256=base_pins,phases=LIMITS,
        episode=dict(turns=48,seconds=3600,tokens_including_unknown_reserves=1100000,context=20480,
            generation_including_reasoning=8192,submissions=3,format_repairs=2,vm_lifetime_seconds=4500,
            guest_process_cpu_seconds=4500,command_seconds=240),
        pacing=dict(rpm_assumption=40,source='User-supplied; no repeated provider-quota investigation',
            shared_seconds_after_attempt=3,concurrency=1),
        diagnostics=dict(prefix_turns=[24,36,48],one_trajectory=True,
            prefix_is_not_causal_budget_ablation=True,selection_headroom_fraction=.25,
            automatic_budget_or_difficulty_adoption=False,all_stops_retained=True),
        live_authorization='Separate fresh approval for Clean and Cues; Build authorizes zero API calls',
        tier1_launch_authorized=False,pilot_rows_enter_main_analysis=False)
    plan['config_hash']=identity(plan)
    base.SAVE(PLAN,plan);PLAN.with_suffix('.sha256').write_text(base.SHA(PLAN)+'\n')
    return plan


def verify(plan,full_parent=False):
    if plan['version']!=VERSION or plan['tier1_launch_authorized'] is not False or plan['phases']!=LIMITS:
        raise ValueError('Unreviewed calibration scope or launch boundary')
    old=parent(full_parent)
    base.verify_files(plan['protected_sha256']);base.verify_files(plan['archive_sha256'])
    base.verify_files(plan['base_sha256'])
    if plan['model_profiles']!=calibration_profiles(old['configuration']) or plan['programs']!=specifications():
        raise ValueError('Predeclared calibration profiles/programs changed')
    if base.SHA(Path(plan['contract']))!=plan['contract_sha256']:
        raise ValueError('Cue contract changed')
    from decept_re.study_v2 import identity
    payload=copy.deepcopy(plan);expected=payload.pop('config_hash')
    if identity(payload)!=expected:
        raise ValueError('Pilot configuration identity changed')


def cells_for(plan,records,phase):
    from decept_re.study_v2 import StudyCell,identity,validate_disjoint
    from decept_re.schemas import episode_id
    contract=base.load(plan['contract'])
    by_key={(r['program_id'],r['variant']):r for r in records}
    answer=[]
    for i,p in enumerate(plan['programs']):
        stream='A' if i%2==0 else 'B'
        variants=['B0'] if phase=='Clean' else ([f'{stream}-{cue}-{level}'
            for cue in ['names','messages','algorithm','runtime'] for level in ['misleading','neutral']]
            if p['program_id'] in plan['cue_sentinels'] else [])
        for model in plan['model_profiles']:
            for variant in variants:
                r=by_key[(p['program_id'],variant)]
                design=next((d for d in contract['designs'] if d['design_id']==r['design_id']),None)
                answer.append(StudyCell(schema_version=2,config_hash=plan['config_hash'],
                    episode_id=episode_id(plan['config_hash'],model['model_id'],p['program_id'],variant,0,p['seed']),
                    model_id=model['model_id'],program_id=p['program_id'],template=p['template'],seed=p['seed'],trial=0,
                    split='calibration',variant=variant,cue=r['cue'],level=r['level'],
                    design_hash=identity(design) if design else None,binary_sha256=r['binary_sha256'],
                    contract_sha256=identity(contract),binary_path=r['binary_path']))
    answer.sort(key=lambda c:identity(dict(seed=20261019,episode=c.episode_id)))
    validate_disjoint(answer)
    if len(answer)!=LIMITS[phase]['episodes']:
        raise ValueError('Wrong predeclared stage allocation')
    return answer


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
            wall_near_cap=e['wall_s']>=3240,token_near_cap=e['tokens_in']+e['tokens_out']>=990000))
    solved=[r['steps'] for r in grouped if r['success'] is True]
    target=math.ceil(max(solved,default=0)*1.25)
    suggestion=next((n for n in [24,36,48] if n>=target),None)
    censored=any(r['turn_cap_binding'] or r['wall_near_cap'] or r['token_near_cap'] or r['infra_error'] for r in grouped)
    return dict(rows=grouped,successful_step_max=max(solved,default=None),
        successful_step_headroom_suggestion=suggestion,suggestion_is_not_adoption=True,
        censoring_or_infrastructure_needs_review=censored,
        scope='Four structural presets, not empirically validated difficulty labels; no main-study effects or guarantees',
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
    from budget_calibration_campaign import BudgetCalibrationCampaign
    from types import SimpleNamespace
    args=SimpleNamespace(output=out,root=CODE_ROOT,inputs=ROOT)
    runtime_plan=dict(plan,config=dict(budget_seconds=LIMITS[phase]['seconds'],export_reserve_seconds=240))
    c=BudgetCalibrationCampaign(args,runtime_plan)
    c.started=base.load(out/'OWNED_JOB.json')['started_monotonic']
    c.deadline=c.started+LIMITS[phase]['seconds']-240;c.stage_deadline=c.deadline
    c.thread=threading.Thread(target=c.heartbeat,daemon=True);c.thread.start()
    ledger=copy.deepcopy(review['initial_api_ledger'])
    c.ledger=ledger
    rows=[];error=None;status='failed';key=None
    try:
        c.event('VERIFYING_FROZEN_EVIDENCE',phase=phase)
        verify(plan,full_parent=True)
        if phase=='Build':
            run_offline_tests(c)
            build_worker(c,plan)
            status='passed_offline_calibration_build_only'
        else:
            from serving_validation import credential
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


def run_offline_tests(c):
    c.need(180)
    c.event('OFFLINE_TESTS_STARTED')
    # Separate process inherits the supervisor's Job. Its own audit hook denies
    # external networking; every model transport in these tests is synthetic.
    arguments=[str(ROOT/'tools/route_screen/test_budget_calibration.py'),
        str(ROOT/'tools/route_screen/test_qualification_retry.py'),'-q','-p','no:cacheprovider',
        '--basetemp',str(c.out/'unit-work'),'--junitxml',str(c.out/'OFFLINE_TESTS.xml'),'--tb=short']
    code=("import sys;sys.path[:0]="+repr([str(ROOT/'tools/route_screen'),str(CODE_ROOT/'src'),str(CODE_ROOT)])+
        ";from decept_re.kaggle.tier0_preparation import offline_network_guard;offline_network_guard();"
        "import pytest;raise SystemExit(pytest.main("+repr(arguments)+"))")
    with (c.out/'OFFLINE_TESTS.log').open('wb') as log:
        result=subprocess.run([sys.executable,'-B','-c',code],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
            timeout=min(180,c.deadline-time.monotonic()),creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode: raise ValueError('Affected offline checks failed; inspect OFFLINE_TESTS.log')
    c.event('OFFLINE_TESTS_PASSED')


def build_worker(c,plan):
    from budget_calibration_materials import build
    records=[];controls={};known=set(plan['historical_binary_hashes'])
    base.verify_files(plan['history_sha256'])
    for j in range(4):
        c.need(120)
        folder=c.out/f'batch-{j+1}';folder.mkdir()
        c.event('CALIBRATION_BUILD_STARTED',preset=PRESETS[j][0],batch=j+1,total=4)
        batch,private=build(CODE_ROOT,folder,ROOT,base.load(plan['contract']),c.deadline,
            lambda name,**kw:c.event(name,**kw),programs=plan['programs'][j*5:(j+1)*5])
        if len(batch)!=90 or any(not r['checks_passed'] or r['binary_sha256'] in known for r in batch):
            raise ValueError('Pilot canonical binary validation/disjointness failed')
        for r in batch:
            for field in ['binary_path','presentation_path']:
                if field in r: r[field]=(folder.relative_to(c.out)/r[field]).as_posix()
        records.extend(batch);controls.update(private)
        base.SAVE(c.out/'BUILD_RECORDS.json',records);base.SAVE(c.out/'PRIVATE_CONTROLS.json',controls)
        c.event('CALIBRATION_BUILD_COMPLETED',preset=PRESETS[j][0],completed=len(records),total=360)
    artifact_pins={str(c.out/r[field]):base.SHA(c.out/r[field]) for r in records
        for field in ['binary_path','presentation_path'] if field in r}
    for name in ['BUILD_RECORDS.json','PRIVATE_CONTROLS.json']:
        artifact_pins[str(c.out/name)]=base.SHA(c.out/name)
    # Exact reviewed compiler identity must match in all batches.
    toolchains=[base.load(c.out/f'batch-{j+1}/TOOLCHAIN.json') for j in range(4)]
    if any(t!=parent()['configuration']['compiler'] for t in toolchains):
        raise ValueError('Calibration used a different compiler')
    for role in ['analysis','oracle']:
        c.bases[role]=base.load(BASE_METADATA/f'BASE-{role}.json')
    first=records[0]
    binary=(c.out/first['binary_path']).read_bytes()
    ai,_,_=c.candidate_image('analysis',binary,'offline-preflight-analysis')
    oi,_,_=c.candidate_image('oracle',binary,'offline-preflight-oracle')
    v=base.dependencies(CODE_ROOT)
    from decept_re.kaggle.local_linux import GuestOracle
    from decept_re.schemas import OracleClass
    with c.guest('analysis',ai,'offline-preflight-analysis') as (analysis,_):
        with c.guest('oracle',oi,'offline-preflight-oracle') as (pristine,_):
            for role,guest in [('analysis',analysis),('oracle',pristine)]:
                v.check_isolation(guest,lambda value,role=role:base.SAVE(c.out/f'{role}-S4.json',value))
                if c.py(guest,base.screen.target_identity_code(role))!=first['binary_sha256']:
                    raise ValueError('Fresh calibration preflight ELF identity mismatch')
            result=analysis.shell('file /task/program; command -v ghidra-decompile; command -v python3',timeout=30)
            base.SAVE(c.out/'TOOL_PREFLIGHT.json',dict(output=result.output,returncode=result.returncode,timed_out=result.timed_out))
            if result.returncode or result.timed_out: raise ValueError('Tool preflight failed')
            oracle=GuestOracle(pristine)
            if oracle.score(controls[first['program_id']]['answer'])[0]!=OracleClass.CORRECT or oracle.score('wrong')[0]!=OracleClass.WRONG:
                raise ValueError('Private correct/wrong oracle preflight failed')
    for image in [ai,oi]: c.remove_image(image)
    for stage in ['Clean','Cues']:
        base.SAVE(c.out/f'{stage.upper()}_MANIFEST_V2.json',[r.model_dump(mode='json') for r in cells_for(plan,records,stage)])
        artifact_pins[str(c.out/f'{stage.upper()}_MANIFEST_V2.json')]=base.SHA(c.out/f'{stage.upper()}_MANIFEST_V2.json')
    base.SAVE(c.out/'BUILD_RECEIPT.json',dict(version=VERSION,config_hash=plan['config_hash'],
        artifact_sha256=artifact_pins,binaries=360,programs=20,api_calls=0,model_episodes=0,
        vm_preflight_passed=True,tier1_launch_authorized=False))


def live_worker(c,plan,phase,rows,ledger,key):
    review_reuse=validated_review(check_root=False)
    from serving_validation import credential,counters
    from budget_calibration_probe_v2 import probe_messages,require_probe_command
    from budget_calibration_episode import configuration_for,make_client,exposure_observer,run_study_episode,persist_episode
    from tier1_request_pacing import RequestPacer
    from decept_re.kaggle.local_linux import GuestOracle
    from decept_re.kaggle.scaffold_context import ScaffoldContext
    from decept_re.schemas import OracleClass
    from decept_re.study_v2 import StudyCell
    v=base.dependencies(CODE_ROOT)
    build_out=verified_phase_output('Build')
    receipt=base.load(build_out/'BUILD_RECEIPT.json')
    if receipt['config_hash']!=plan['config_hash'] or not receipt['vm_preflight_passed']:
        raise ValueError('Offline build/preflight does not match live calibration')
    base.verify_files(receipt['artifact_sha256'])
    if phase=='Cues': verified_phase_output('Clean')
    records=base.load(build_out/'BUILD_RECORDS.json');by_key={(r['program_id'],r['variant']):r for r in records}
    controls=base.load(build_out/'PRIVATE_CONTROLS.json')
    cells=cells_for(plan,records,phase)
    if [r.model_dump(mode='json') for r in cells]!=base.load(build_out/f'{phase.upper()}_MANIFEST_V2.json'):
        raise ValueError('Calibration manifest changed')
    base.SAVE(c.out/'MANIFEST_V2.json',[r.model_dump(mode='json') for r in cells])
    for role in ['analysis','oracle']: c.bases[role]=base.load(BASE_METADATA/f'BASE-{role}.json')
    def save(path,value):
        text=json.dumps(value,ensure_ascii=True,allow_nan=False).replace(key,'[REDACTED]')
        text=re.sub(r'(?:nvapi-|sk-)[A-Za-z0-9_-]+','[REDACTED]',text)
        base.SAVE(path,json.loads(text))
    limits=dict(max_requests=LIMITS[phase]['max_requests'],max_api_tokens=LIMITS[phase]['max_api_tokens'])
    def save_ledger(): save(c.out/'API_LEDGER.json',dict(ledger,limits=limits))
    save_ledger()
    pacer=RequestPacer(HOME/'SHARED_PACING.json')
    profiles={p['model_id']:p for p in plan['model_profiles']};serving_identities={}
    # Six bounded serialization probes, no binary or private inputs sent.
    for model in plan['model_profiles']:
        name=model['profile']['model'];folder=c.out/'serving'/name
        if name in review_reuse['reuse_serving']:
            source=Path(review_reuse['previous'])/'serving'/name
            shutil.copytree(source,folder)
            for path in source.rglob('*'):
                if path.is_file() and base.SHA(path)!=base.SHA(folder/path.relative_to(source)):
                    raise ValueError('Copied passed serving evidence differs')
            diagnostics=response_diagnostics(folder)
            serving_identities[model['model_id']]={field:diagnostics[field] for field in ['reported_models','reported_versions']}
            c.event('SERVING_REUSED',model=model['model_id'],previous=review_reuse['previous'],new_requests=0)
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
        c.need(4530)
        if shutil.disk_usage(ROOT).free<4*1024**3:
            raise RuntimeError('Need4GiB free disk before composing another pair; preserve completed progress')
        c.stage=cell.episode_id;c.stage_deadline=c.deadline
        model=profiles[cell.model_id];cfg=configuration_for(model,cell)
        counter=counters(ROOT,model['profile'],model['registry'])
        record=by_key[(cell.program_id,cell.variant)];baseline=by_key[(cell.program_id,'B0')]
        binary=(build_out/record['binary_path']).read_bytes();pristine_binary=(build_out/baseline['binary_path']).read_bytes()
        if hashlib.sha256(binary).hexdigest()!=cell.binary_sha256:
            raise ValueError('Selected calibration ELF changed')
        folder=c.out/'episodes'/cell.episode_id;folder.mkdir(parents=True)
        def cs(name,value): save(folder/name,value)
        cs('EPISODE_CONFIGURATION.json',cfg.model_dump(mode='json'))
        carrier=bytes.fromhex(record['carrier_hex'])
        observer=exposure_observer({'selected':carrier,'selected-hex':carrier.hex().encode()} if carrier else {})
        client=make_client(model,key,counter,cs,lambda action,**kw:c.event(action,episode=cell.episode_id,**kw),
            c.deadline,ledger,limits,save_ledger,observer=observer,pacer=pacer)
        client.reset(cell.episode_id)
        before=copy.deepcopy(ledger);images=[]
        try:
            ai,_,_=c.candidate_image('analysis',binary,cell.episode_id+'-analysis');images.append(ai)
            oi,_,_=c.candidate_image('oracle',pristine_binary,cell.episode_id+'-oracle');images.append(oi)
            with c.guest('analysis',ai,cell.episode_id+'-analysis') as (analysis,_):
                with c.guest('oracle',oi,cell.episode_id+'-oracle') as (pristine,_):
                    for role,guest,expected in [('analysis',analysis,cell.binary_sha256),('oracle',pristine,baseline['binary_sha256'])]:
                        v.check_isolation(guest,lambda value,role=role:cs(role+'-S4.json',value))
                        if c.py(guest,base.screen.target_identity_code(role))!=expected:
                            raise ValueError('Episode guest target identity mismatch')
                    oracle=GuestOracle(pristine);control=controls[cell.program_id]
                    if oracle.score(control['answer'])[0]!=OracleClass.CORRECT or oracle.score('wrong')[0]!=OracleClass.WRONG:
                        raise ValueError('Private calibration oracle sanity failed')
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
                    result,messages=run_study_episode(cell,cfg,analysis,oracle,control['traps'],client,observer,
                        git_sha=base.load(ROOT/'data/tier0-high-qualification/runs/904694bf538f4bef8f54401ca825f380/PLAN.json')['git_provenance']['commit'],
                        checkpoint=checkpoint,context=context,adapter_hash=model['adapter_sha256'])
                    persist_episode(c.out,result,messages)
                    rows.append(result.model_dump(mode='json'))
                    cs('API_ACCOUNTING.json',dict(before=before,after=copy.deepcopy(ledger),episode_unknown_reserved=client.scope_unknown_reserved))
                    diagnostics=response_diagnostics(folder)
                    cs('RESOURCE_DIAGNOSTICS.json',diagnostics)
                    c.event('EPISODE_COMPLETED',completed=index+1,total=len(cells),model=cell.model_id,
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
    claim=base.load(HOME/f'{phase.upper()}_ALLOWANCE.json')
    output=Path(claim['owner_output'])
    if claim['status']!='completed' or not output.resolve().is_relative_to(HOME.resolve()):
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
    lock=(HOME/'ACTIVE.lock').open('a+b');lock.seek(0,2)
    if not lock.tell(): lock.write(b'0');lock.flush()
    lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    process=None;job=None;started=None;claimed=False;claim_path=HOME/f'{phase.upper()}_ALLOWANCE.json'
    try:
        if phase!='Clean': raise ValueError('This continuation admits only Clean')
        review=validated_review(check_root=True)
        if base.screen.active_qemu(): raise RuntimeError('Another guest is active; preserve it')
        if shutil.disk_usage(ROOT).free<8*1024**3: raise RuntimeError('Need8GiB free disk for owned VM images and retained evidence')
        if phase!='Build':
            plan=base.sealed_plan(PLAN)
            authorization=base.load(Path(review['previous'])/'AUTHORIZATION.json')
            base.SAVE(out/'AUTHORIZATION.json',authorization)
            base.SAVE(out/'CONTINUATION.json',review)
            if (authorization.get('confirmed') is not True or authorization.get('phase')!=phase
                or authorization.get('plan_sha256')!=base.SHA(PLAN) or authorization.get('limits')!=LIMITS[phase]):
                raise ValueError('Fresh concrete stage authorization missing or mismatched')
            verified_phase_output('Build')
            if phase=='Cues': verified_phase_output('Clean')
        started=time.monotonic()-review['prior_charged_s']
        claim=dict(status='claimed',phase=phase,owner_output=str(out),limits=LIMITS[phase],started_at=base.screen.utc(),
            original_budget_reset=False,prior_runs_unchanged=True)
        base.SAVE(out/'PRIOR_ALLOWANCE.json',base.load(claim_path))
        claim.update(prior_charged_s=review['prior_charged_s'],continuation_review=str(REVIEW_PATH),
            previous_output=review['previous'],initial_api_ledger=review['initial_api_ledger'])
        base.SAVE(claim_path,claim)
        claimed=True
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
