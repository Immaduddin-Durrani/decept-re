"""Versioned Tier1 configuration freeze after completed calibration. No launch.

Full historical verification/sealing is an offline, user-run operation. Local
evidence remains external to Git; the portable recipe never embeds credentials.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import candidate_integration as base
from tier1_freeze import ROOT,CODE_ROOT

PRIOR=ROOT/'data/tier1-freeze/exploratory-v1/FREEZE.json'
PRIOR_SHA='d4666826500455c4b3c0db0a80fc3ed9801981e78da249df277bec19d7702a6d'
DIAG_HOME=ROOT/'data/post60-format-diagnostics/v1'
DIAG=DIAG_HOME/'runs/4e2cf80ba0f140bf853cc32f3e124c9c'
DIAG_PLAN=DIAG_HOME/'reviewed-v1/PLAN.json'
CAL_HOME=ROOT/'data/tier0-budget-calibration/v1'
CAL=CAL_HOME/'runs/c152f16fe6524e55bb74ab5382a95c85'
DEST=ROOT/'data/tier1-freeze/calibrated-v3'
OLD_MODEL='nvidia/nemotron-3-super-120b-a12b'
NEW_MODEL='nvidia/nemotron-3.5-super-vl-120b-a12b'
VERSION='tier1-calibrated-freeze-v3'
SOURCES=['tier1_calibrated_freeze.py','tier1_freeze_handoff.py','tier1_calibrated_runtime.py','tier1_episode_calibrated_v3.py',
    'tier1_analysis_calibrated_v3.py','test_tier1_calibrated_v3.py','test_post60_format.py','post60_format_episode.py',
    'post60_format_runtime.py','post60_format_plan.py','diagnostic_retry540.py','super35_counter.py',
    'step5_stream_client.py','sequential_vm_restore_retry.py','tool600_guest.py',
    'sequential_vm_qmp_v2.py','sequential_vm_preflight_qmp_v2.py','budget_calibration_tcg_campaign.py',
    'tier1_request_pacing.py','high_protocol.py','high_retry_runtime.py','high_telemetry.py',
    'missing_final_client.py','serving_validation.py','tier1_analysis.py']
DOCUMENTS=['docs/tier1_calibrated_freeze_20261022.md',"PROMPTS (DON'T DELETE)/architecture.txt"]
SCRIPTS=['scripts/freeze_and_monitor_tier1_calibrated.ps1','scripts/prepare_tier1_calibrated_freeze.py']


def evidence():
    if base.SHA(PRIOR)!=PRIOR_SHA:raise ValueError('Historical Tier1 freeze changed')
    old=base.sealed_plan(PRIOR)
    cal=base.load(CAL/'SUMMARY.json');diag=base.load(DIAG/'SUMMARY.json')
    if (cal['completed']!=60 or not cal['cleanup_passed'] or cal['error'] is not None
        or diag['completed']!=5 or not diag['cleanup_passed'] or diag['error'] is not None
        or diag['status']!='completed_separate_format_diagnostics_review_required'
        or cal['tier1_launched'] or diag['tier1_launched']):
        raise ValueError('Terminal calibration and diagnostics required')
    rows=[json.loads(s) for s in (DIAG/'RESULTS_V2.jsonl').read_text().splitlines()]
    if (len(rows)!=5 or sum(r['execution']['outcome'] is True for r in rows)!=4
        or any(r['execution']['infra_error'] is not None for r in rows)):
        raise ValueError('Reviewed diagnostic outcomes differ')
    failed=[r for r in rows if r['execution']['outcome'] is False]
    if len(failed)!=1 or failed[0]['execution']['termination_reason']!='budget_steps' or failed[0]['execution']['steps']!=48:
        raise ValueError('Remaining diagnostic failure differs')
    if base.load(DIAG/'API_LEDGER.json').get('pending_request'):raise ValueError('Pending provider accounting')
    if base.load(CAL_HOME/'CLEAN_ALLOWANCE.json')['owner_output']!=str(CAL):raise ValueError('Original owner changed')
    return old,base.sealed_plan(DIAG_PLAN)


def amended_configuration(old,measured):
    from tier1_episode_calibrated_v3 import adapter_identity
    c=copy.deepcopy(old);c.pop('config_hash',None)
    c.update(version='tier1-calibrated-configuration-v3',decision='D-165',
        authority='User authorized versioned update and freeze; no workload launch or spend authorization',
        analysis_entrypoint=str(ROOT/'tools/route_screen/tier1_analysis_calibrated_v3.py'),
        episode_entrypoint=str(ROOT/'tools/route_screen/tier1_calibrated_runtime.py'),
        frozen=True,tier1_authorized=False,freeze_pending=[])
    c['design']['model_ids']=[NEW_MODEL if m==OLD_MODEL else m for m in c['design']['model_ids']]
    c['episode'].update(max_steps=48,max_wall_seconds=10800,max_tokens_including_unknown_usage_reservations=1100000,
        max_format_repairs=48,format_policy='No independent cutoff within48totalturns; fixed schema feedback; all malformed turns charged',
        transport='540s perattempt; max3transient retries;15/30/60sbackoff;shared3s spacing;all attempts/reserves charged',
        max_simultaneous_guests=1,scope='Uniform across all models/conditions; post60 measured configuration; fixed output cap8192')
    from diagnostic_retry540 import POLICY
    c['retry_policy']=copy.deepcopy(POLICY)
    # Ninety fixed ten-assignment slices; caps are coherent upper bounds, not a
    # forecast or available quota. Six serving calls per slice, at most4attempts.
    c['aggregate_limits']=dict(episodes=900,slices=90,assignments_per_slice=10,
        max_reported_plus_reserved_tokens=90*(10*1100000+6*4*20480),
        max_transport_attempts=90*(10*48*4+6*4),max_total_wall_seconds=90*124200,
        wall_hours=3105,per_episode_transport_attempt_ceiling=192,
        slice_limits=dict(seconds=124200,max_api_tokens=10*1100000+6*4*20480,max_requests=10*48*4+6*4),
        episode_guest_lifetime_s=11700,
        explanation='Per slice10x(10800episode+900setup/parking+30cleanup)+6x660serving+1800verification+300export=123360s; rounded to124200s. No guarantee startup fits; stop/preserve if it does not.',
        authorized_seconds=0,authorized_requests=0,authorized_tokens=0,
        contingency_policy='Planning ceilings only; each slice needs fresh bounded authorization; no automatic extra episodes, refunds or terminal replay')
    c['budget_status']='3105h worst-case planning ceiling, not expected duration or authorized spend. Old600h bound superseded arithmetically, not extended as spending permission.'
    c['model_transition']=dict(old_model=OLD_MODEL,new_model=NEW_MODEL,
        observed='Old hosted generation route returned function-not-found404 for two accounts while still listed; new3.5 route generated successfully',
        retirement_confirmed=False,provider_deployment_outside_project_control=True,
        disposition='Practical prospective substitution; historic exact model IDs/results retained; no retroactive relabeling',
        performance_equivalence_assumed=False,performance_equivalence_established=False,
        prior_transfer_assumption='Previously user-accepted for planning; superseded here by direct3.5pilot evidence and no equivalence claim',
        limitation='Version drift limits cross-stage model comparisons; Tier1 uses3.5 consistently across conditions')
    c['calibration_basis']=dict(original_selected=60,original_solved=52,original_valid_failed=7,original_infra_na=1,
        targeted_diagnostics=5,diagnostic_solved=4,diagnostic_valid_failed=1,
        ever_solved_logical_combinations=56,ever_solved_is_not_single_configuration_success_rate=True,
        rationale='Successful Step5 required47turns; two-repair cutoff stopped valid trajectories;33truncated responses persisted in Super3.5failed48turnrerun; freeze known constraints rather than tune by outcome',
        direct_super35_original_cases=9,direct_super35_original_solved=8,
        inference='Feasibility/resource calibration only; no deception-effect, ranking or3/3.5equivalence claim',
        original_results_replaced=False,pilot_rows_enter_main=False)
    c['environment']=copy.deepcopy(measured['environment'])
    c['runtime_vm_plan']={k:copy.deepcopy(measured[k]) for k in ['environment','episode','single_vm_amendment','tcg_adoption','tool_cap_amendment','restore_handshake_amendment']}
    c['runtime_vm_plan']['episode']['format_repairs']=48
    c['runtime_memory_policy']='Same oneactiveVM parking, role resources, critical256MiB/5sstop and bounded pre-load restore retry as completed pilot; no new resident services'
    c['retention_policy']='D-164 future design; no historical snapshots deleted or silently unpinned by this freeze'
    c['qualification_disclosures']=dict(current='Completed60plus5calibration; exact settings/versions and selected-rerun limits disclosed',
        Super35='Direct9original3.5cases:8solved; targeted failed task remains48turnfailure. Old3cases remain historical evidence, not3.5measurements',
        Step5='Direct20originalcases and two targeted reruns; streaming adopted; no earlier waiver represented as current lack of all evidence',
        GLM='Direct20originalcases and two targeted reruns; exploratory calibration, not outcome-based main eligibility')
    profiles=[]
    for measured_model in measured['model_profiles']:
        m=copy.deepcopy(measured_model);m.pop('calibration_programs',None);m.pop('adapter_sha256')
        cfg=m['configuration_template'];legacy=old['model_profiles'][0]['configuration_template']
        cfg['generator']=copy.deepcopy(legacy['generator'])
        cfg['experiment']=copy.deepcopy(legacy['experiment']);cfg['experiment']['name']='tier1-calibrated-v3'
        cfg['config_version']='tier1-calibrated-execution-v3';cfg['run']['budget_hours']=3105.0
        cfg['run'].update(max_retries=3,backoff_base_s=15.0,backoff_max_s=60.0)
        cfg['analysis']['include_resumed']=False
        cfg['notes']='Evaluation-only900assignment study; use calibrated-v3 freeze, bridge and analysis. Calibration rows excluded. No launch authorization.'
        m['role_basis']='Resource pilot evidence only; uniform frozen conditions; not an eligibility or outcome filter'
        m['qualification']='Completed original60andpost60diagnostics, with version-specific outcomes retained'
        m['adapter_sha256']=adapter_identity(m);profiles.append(m)
    c['model_profiles']=profiles
    c['source_policy']='Historical v1 freeze remains immutable; new source archive and documents pinned separately'
    return c


def rebound_manifest(rows,config_hash):
    from decept_re.schemas import episode_id
    from decept_re.study_v2 import StudyCell,validate_disjoint
    result=copy.deepcopy(rows)
    for row in result:
        if row['model_id']==OLD_MODEL:row['model_id']=NEW_MODEL
        row['config_hash']=config_hash
        row['episode_id']=episode_id(config_hash,row['model_id'],row['program_id'],row['variant'],row['trial'],row['seed'])
    validate_disjoint([StudyCell.model_validate(r) for r in result])
    if len(result)!=900:raise ValueError('Exact900assignment order required')
    return result


def prepare(output=DEST):
    base.dependencies(CODE_ROOT)
    from decept_re.study_v2 import identity
    if output.exists():raise FileExistsError('Never overwrite freeze candidate')
    old,measured=evidence();configuration=amended_configuration(old['configuration'],measured)
    pins={str(ROOT/'tools/route_screen'/name):base.SHA(ROOT/'tools/route_screen'/name) for name in SOURCES}
    pins.update({str(ROOT/name):base.SHA(ROOT/name) for name in SCRIPTS})
    for p in [PRIOR,DIAG_PLAN,DIAG_HOME/'reviewed-v1/REVIEW.json',CAL_HOME/'CLEAN_ALLOWANCE.json',DIAG_HOME/'CLEAN_ALLOWANCE.json']:
        pins[str(p)]=base.SHA(p)
    # Compact evidence only; historical snapshot preservation remains unchanged.
    for source in [CAL,DIAG]:
        for p in source.rglob('*'):
            if p.is_file() and (p.suffix in ['.json','.jsonl'] or 'transcripts' in p.parts and p.suffix=='.gz'):
                pins[str(p)]=base.SHA(p)
    for p in [ROOT/'data/nemotron-super35-tokenizer/tokenizer.zip']:
        pins[str(p)]=base.SHA(p)
    for role in measured['tool_cap_amendment']['guest_overlays'].values():pins[role['path']]=role['payload_sha256']
    docs={name:(ROOT/name).read_bytes() for name in DOCUMENTS}
    payload=dict(configuration=configuration,parent_freeze_sha256=PRIOR_SHA,source_and_evidence_sha256=pins,
        document_sha256={name:hashlib.sha256(blob).hexdigest() for name,blob in docs.items()})
    value=identity(payload);configuration=copy.deepcopy(configuration);configuration['config_hash']=value
    manifest=rebound_manifest(base.load(PRIOR.parent/'MANIFEST_V2.json'),value)
    output.mkdir(parents=True);archive={}
    for name,digest in pins.items():
        p=Path(name)
        if p.is_relative_to(ROOT/'tools/route_screen') or name in {str(ROOT/s) for s in SCRIPTS}:
            target=output/'source'/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(p,target);archive[str(target)]=digest
    for name,blob in docs.items():
        target=output/'preregistration'/Path(name).name;target.parent.mkdir(exist_ok=True)
        target.write_bytes(blob);archive[str(target)]=hashlib.sha256(blob).hexdigest()
    base.SAVE(output/'CONFIGURATION.json',configuration);base.SAVE(output/'MANIFEST_V2.json',manifest)
    plan=dict(version=VERSION,status='candidate_not_frozen',config_hash=value,configuration=configuration,
        identity_payload=payload,source_and_evidence_sha256=pins,archive_sha256=archive,
        parent_freeze=str(PRIOR),parent_freeze_sha256=PRIOR_SHA,code_root=str(CODE_ROOT),tier1_launch_authorized=False,
        remaining_launch_gates=['fresh explicit bounded slice spending authorization','current serving/isolation/resource preflight',
            'bounded campaign supervisor admission/continuation review; no automatic terminal replay'])
    target=output/'FREEZE_CANDIDATE.json';base.SAVE(target,plan);target.with_suffix('.sha256').write_text(base.SHA(target)+'\n')
    return plan


def verify_release(path=DEST/'FREEZE.json',*,full_parent=False):
    base.dependencies(CODE_ROOT)
    from decept_re.study_v2 import identity
    path=Path(path);plan=base.sealed_plan(path);old,measured=evidence()
    if plan['version']!=VERSION or plan['tier1_launch_authorized'] or plan['status'] not in ['candidate_not_frozen','frozen_not_authorized_to_launch']:
        raise ValueError('Invalid freeze scope')
    if full_parent:
        from tier1_freeze import verify_freeze
        verify_freeze(PRIOR)
    base.verify_files(plan['source_and_evidence_sha256']);base.verify_files(plan['archive_sha256'])
    if identity(plan['identity_payload'])!=plan['config_hash']:raise ValueError('Freeze identity changed')
    expected=amended_configuration(old['configuration'],measured)
    if plan['identity_payload']['configuration']!=expected:raise ValueError('Unreviewed configuration change')
    expected['config_hash']=plan['config_hash']
    if plan['configuration']!=expected or base.load(path.parent/'CONFIGURATION.json')!=expected:raise ValueError('Configuration mismatch')
    if base.load(path.parent/'MANIFEST_V2.json')!=rebound_manifest(base.load(PRIOR.parent/'MANIFEST_V2.json'),plan['config_hash']):
        raise ValueError('Scientific allocation/order changed')
    if plan['status']=='frozen_not_authorized_to_launch':base.verify_files(plan['artifact_sha256'])
    return plan


def validate_and_seal(output,event):
    from post60_format_plan import once_per_launch_hashes
    with once_per_launch_hashes(event):
        plan=verify_release(output/'FREEZE_CANDIDATE.json',full_parent=True)
        from super35_counter import counters
        from tier1_episode_calibrated_v3 import configuration_for
        from decept_re.study_v2 import StudyCell
        cells=[StudyCell.model_validate(r) for r in base.load(output/'MANIFEST_V2.json')]
        counts=[]
        for model in plan['configuration']['model_profiles']:
            cell=next(c for c in cells if c.model_id==model['model_id']);cfg=configuration_for(model,cell)
            count=counters(ROOT,model['profile'],model['registry'])
            wire=[dict(role='system',content=cfg.harness.system_prompt),dict(role='user',content=cfg.harness.task_prompt)]
            kwargs={'template_kwargs':model['profile']['template_kwargs']} if model['profile'].get('template_kwargs') else {}
            n=count.count(wire,effort=model['effort'],**kwargs)
            if n+8192+64>20480:raise ValueError('Initial prompt cannot fit')
            counts.append(dict(model=model['model_id'],initial_prompt_tokens=n,provenance=count.provenance))
        base.SAVE(output/'TOKENIZER_ADMISSION.json',counts)
        tests=base.load(output/'TEST_RECEIPT.json')
        if base.SHA(tests['junit'])!=tests['junit_sha256']:raise ValueError('Test report changed')
        base.verify_files(tests['test_source_sha256'])
        import xml.etree.ElementTree as ET
        suites=list(ET.parse(tests['junit']).getroot().iter('testsuite'))
        if sum(int(s.get('tests','0')) for s in suites)<27 or any(int(s.get(k,'0')) for s in suites for k in ['errors','failures','skipped']):
            raise ValueError('Required offline tests not all passed')
        validation=dict(passed=True,config_hash=plan['config_hash'],api_calls=0,vm_launches=0,
            all_required_checks_passed=True,full_parent_integrity_verified=True,
            candidate_sources_and_compact_evidence_verified=True,exact900allocation_and_order_verified=True,
            tokenizers_verified=True,offline_test_receipt=base.load(output/'TEST_RECEIPT.json'),
            live_tier1_validation_claimed=False)
        if not validation['offline_test_receipt']['passed']:raise ValueError('Offline tests not passed')
        base.SAVE(output/'OFFLINE_VALIDATION.json',validation)
        plan.update(status='frozen_not_authorized_to_launch',frozen_at_utc=base.screen.utc())
        plan['artifact_sha256']={str(output/name):base.SHA(output/name) for name in ['CONFIGURATION.json','MANIFEST_V2.json','TOKENIZER_ADMISSION.json','OFFLINE_VALIDATION.json','TEST_RECEIPT.json']}
        target=output/'FREEZE.json'
        if target.exists():raise FileExistsError('Never overwrite sealed freeze')
        base.SAVE(target,plan);target.with_suffix('.sha256').write_text(base.SHA(target)+'\n')
        result=verify_release(target)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--prepare',action='store_true');p.add_argument('--output',type=Path,default=DEST)
    a=p.parse_args();base.dependencies(CODE_ROOT)
    result=prepare(a.output) if a.prepare else verify_release(a.output/'FREEZE.json')
    print(result['status'],result['config_hash'])
