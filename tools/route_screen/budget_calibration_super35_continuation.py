"""Seal one reviewed continuation; preserve every prior result and allowance."""
import copy
import json
from pathlib import Path
import shutil
import candidate_integration as base
from budget_calibration_connection_continuation import verify_historical
import budget_calibration_restore_continuation as parent

ROOT, HOME, PACING = parent.ROOT, parent.HOME, parent.PACING
PREVIOUS = HOME/'runs/c116d1d8768f4d478bc9386feeacc5d1'
SERVING_SOURCE = PREVIOUS
FOLDER = ROOT/'data/tier0-budget-calibration/reviewed-super35-v18'
REVIEW_PATH, EFFECTIVE_PLAN = FOLDER/'REVIEW.json', FOLDER/'PLAN.json'
VERSION = 'separate-super35-prospective-v1'
FAILED_SLOT = '01243b6f63b3221c'
OLD_MODEL = 'nvidia/nemotron-3-super-120b-a12b'
NEW_MODEL = 'nvidia/nemotron-3.5-super-vl-120b-a12b'
TOKENIZER = ROOT/'data/nemotron-super35-tokenizer/tokenizer.zip'
STRUCTURED_PROBE = ROOT/'data/nemotron-endpoint-diagnostic-20261021/super35-structured.json'
TIME_CREDIT = 0
PRIOR_TIME_CREDIT = parent.TOTAL_CAMPAIGN_TIME_CREDIT
NEW_CAMPAIGN_TIME_CREDIT = 349.93800000011106
NEW_EPISODE_TIME_CREDIT = 15.687999999965541
TOTAL_CAMPAIGN_TIME_CREDIT = PRIOR_TIME_CREDIT + NEW_CAMPAIGN_TIME_CREDIT
FIELDS = ['requests','tokens','reasoning','unknown_usage_reserved']
FILES = ['tools/route_screen/'+name for name in [
    'budget_calibration_super35_continuation.py','budget_calibration_super35_runtime.py',
    'super35_counter.py','test_budget_calibration_super35.py',
]] + ['scripts/resume_and_monitor_budget_calibration_super35.ps1',
      'scripts/prepare_and_monitor_budget_calibration_super35.ps1',
      'scripts/prepare_budget_calibration_super35.py',
      'data/nemotron-super35-tokenizer/tokenizer.zip',
      'data/nemotron-super35-tokenizer/PROVENANCE.json',
      'data/nemotron-endpoint-diagnostic-20261021/super35-structured.json']
DIAGNOSTIC = ROOT/'data/step5-exact-transport-diagnostic-20261020/runs/e8e87e44865249b28407f8e99fe21fbb'
DIAGNOSTIC_PINS = {
    'SUMMARY.json':'127dafefd89336f54c69650395677aa061ce84b36bc77d78ae65f25727175931',
}




def campaign_limits():
    limits=copy.deepcopy(parent.campaign_limits())
    limits['Clean']['seconds']+=NEW_CAMPAIGN_TIME_CREDIT
    return limits


def key(assignment):
    return tuple(assignment[x] for x in ['model_id','program_id','variant','trial','seed'])


def is_recovery(assignment):
    return False  # Replacement model starts a fresh zero-turn logical slot.


def episode_time_limit(recovering=False):
    return 10800


def completed(previous=PREVIOUS):
    rows=[base.load(p) for p in sorted((previous/'episodes').glob('*/RESULT_V2.json'))]
    if len(rows)!=38 or len({key(r['assignment']) for r in rows})!=38 or [sum(r['execution']['outcome'] is v for r in rows) for v in [True,False,None]]!=[32,4,2]:
        raise ValueError('Expected all38 original records:32 solves,4 valid unsolved,2 infrastructure NAs')
    failed=next(r for r in rows if r['assignment']['episode_id']==FAILED_SLOT)
    if failed['execution']['steps']!=0 or failed['execution']['outcome'] is not None or failed['assignment']['model_id']!=OLD_MODEL:
        raise ValueError('Wrong zero-turn superseded infrastructure attempt')
    return [r for r in rows if r is not failed]


def protocol_evidence():
    folder=PREVIOUS/'episodes'/FAILED_SLOT
    error=base.load(next((folder/'api').glob('*-error.json')))
    row=base.load(folder/'RESULT_V2.json')
    if error['http_status']!=404 or row['execution']['steps']!=0 or list((folder/'api').glob('*-response.json')):
        raise ValueError('Not the reviewed first-request404')
    events=[json.loads(line) for line in (PREVIOUS/'PROGRESS.jsonl').read_text().splitlines()]
    last_done=[e for e in events if e.get('event')=='EPISODE_COMPLETED' and e.get('outcome') is not None][-1]
    if last_done['elapsed_s']!=52380.296:raise ValueError('Valid outcome boundary changed')
    probe=base.load(STRUCTURED_PROBE)
    if not probe.get('passed') or probe['http_status']!=200 or probe['model']!=NEW_MODEL:
        raise ValueError('3.5 structured diagnostic did not pass')
    from super35_counter import counters
    old=base.sealed_plan(parent.EFFECTIVE_PLAN)
    model=next(m for m in old['model_profiles'] if m['model_id']==OLD_MODEL)
    entry=copy.deepcopy(model['registry']);entry['tokenizer']=base.load(ROOT/'data/nemotron-super35-tokenizer/PROVENANCE.json');entry['model_id']=NEW_MODEL
    count=counters(ROOT,model['profile'],entry).count(probe['payload']['messages'],effort='high',template_kwargs=probe['payload']['chat_template_kwargs'])
    if count!=probe['response']['usage']['prompt_tokens']:raise ValueError('New tokenizer/server mismatch')
    return dict(failed_slot=FAILED_SLOT,old_model=OLD_MODEL,new_model=NEW_MODEL,
        original_records=38,selected_historical_records=37,remaining_slots=23,
        completed_model_turns_in_failed_slot=0,failed_request_count=1,
        campaign_time_credit_s=NEW_CAMPAIGN_TIME_CREDIT,episode_time_credit_s=NEW_EPISODE_TIME_CREDIT,
        individual_previously_charged_s=row['execution']['wall_s'],individual_remaining_s=10800,
        individual_credit_applied_as_restoration_not_extra_above_cap=True,
        window_start_elapsed_s=last_done['elapsed_s'],remaining_turns=48,remaining_tokens=1100000,
        diagnostic_answer_imported=False,diagnostic_usage_imported=False,
        old_results_relabelled=False,tier1_launch_authorized=False)


def predecessor():
    summary,ledger=base.load(PREVIOUS/'SUMMARY.json'),base.load(PREVIOUS/'API_LEDGER.json')
    if (summary['status']!='failed' or summary['completed']!=38 or not summary['cleanup_passed']
        or summary['tier1_launched'] or 'Infrastructure NA retained' not in summary['error']
        or ledger.get('pending_request')
        or {k:ledger[k] for k in FIELDS}!=dict(requests=514,tokens=3558431,reasoning=367463,unknown_usage_reserved=430080)):
        raise ValueError('Unexpected predecessor accounting/state')
    completed();proof=protocol_evidence()
    if summary['elapsed_s']-proof['window_start_elapsed_s']!=NEW_CAMPAIGN_TIME_CREDIT:raise ValueError('Time credit differs from actual failed interval')
    if proof['individual_previously_charged_s']!=NEW_EPISODE_TIME_CREDIT:raise ValueError('Individual credit differs')
    return summary,ledger


def effective_plan():
    from decept_re.study_v2 import identity
    plan=copy.deepcopy(base.sealed_plan(parent.EFFECTIVE_PLAN));plan.pop('config_hash')
    plan['version']=VERSION
    model=next(m for m in plan['model_profiles'] if m['model_id']==OLD_MODEL)
    model['model_id']=NEW_MODEL
    model['configuration_template']['model'].update(model_id=NEW_MODEL,license='OpenMDW-1.1',probe_passed=True)
    model['registry'].update(model_id=NEW_MODEL,license='OpenMDW-1.1',tokenizer=base.load(ROOT/'data/nemotron-super35-tokenizer/PROVENANCE.json'))
    model['profile']['id']='super35-high-gen8k-v1'
    model['qualification']='Prospective model amendment; small structured probe passed; full workload qualification pending'
    model['role_basis']='Pilot resource calibration only; no transferred old-model capability or Tier1 eligibility claim'
    model['adapter_sha256']=identity(dict(parent=model['adapter_sha256'],model=NEW_MODEL,tokenizer=model['registry']['tokenizer'],counter_sha256=base.SHA(ROOT/'tools/route_screen/super35_counter.py')))
    plan['super35_amendment']=dict(parent_plan_sha256=base.SHA(parent.EFFECTIVE_PLAN),
        source_sha256={str(ROOT/p):base.SHA(ROOT/p) for p in FILES},
        old_model=OLD_MODEL,new_model=NEW_MODEL,retained_original_records=38,
        selected_historical_records=37,remaining_slots=23,new_super35_slots=9,
        archived_failed_attempt=FAILED_SLOT,request_timeout_seconds=720,
        campaign_time_credit_s=NEW_CAMPAIGN_TIME_CREDIT,episode_time_credit_s=NEW_EPISODE_TIME_CREDIT,
        individual_time_cap_s=10800,total_campaign_time_credit_s=TOTAL_CAMPAIGN_TIME_CREDIT,
        prior_credits_preserved=True,request_or_token_refund=False,
        reasoning='Separate reasoning; execute final JSON only; retain measured provider usage',
        transport='Existing nonstreaming for Super and GLM; Step5 streaming unchanged',
        comparability='User-approved untested performance-transfer assumption: use old Super Tier0 calibration to plan3.5; retain actual model IDs and label any family aggregate assumption-based',
        performance_transfer_assumption=dict(user_authorized=True,empirically_validated=False,
            source_model=OLD_MODEL,target_model=NEW_MODEL,scope='Resource planning and prospective Tier1 design only; not evidence of equal capability',
            motivation='Old NVIDIA NIM hosted route404 for two accounts;3.5 route works. Official retirement and permanence unconfirmed',
            future_tier1_model=NEW_MODEL,tier1_launch_authorized=False),
        tier1_launch_authorized=False)
    plan['config_hash']=identity(plan)
    return plan


def validate_effective_plan(plan):
    if plan!=effective_plan():raise ValueError('Unreviewed timeout continuation sources/settings')


def effective_cells(plan,records,phase):
    if phase!='Clean':raise ValueError('Only Clean continuation authorized')
    from decept_re.schemas import episode_id
    old=base.sealed_plan(parent.EFFECTIVE_PLAN)
    cells=parent.effective_cells(old,records,phase)
    retained={key(r['assignment']):r['assignment'] for r in completed()}
    result=[];first=None
    from decept_re.study_v2 import StudyCell
    for cell in cells:
        a=cell.model_dump(mode='json')
        if key(a) in retained:
            updated=StudyCell.model_validate(retained[key(a)])
        else:
            if a['model_id']==OLD_MODEL:a['model_id']=NEW_MODEL
            a['config_hash']=plan['config_hash']
            a['episode_id']=episode_id(plan['config_hash'],a['model_id'],a['program_id'],a['variant'],a['trial'],a['seed'])
            updated=StudyCell.model_validate(a)
            if cell.episode_id==FAILED_SLOT:first=updated
        result.append(updated)
    if len(result)!=60 or len({c.episode_id for c in result})!=60 or first is None:raise ValueError('Invalid logical slot mapping')
    return [first]+[c for c in result if c!=first]


def retain_completed(previous,output):
    rows=completed(previous)
    for name in ['original-na','failed-startup']:
        if (previous/name).exists():shutil.copytree(previous/name,output/name)
    # Retain every original record byte-for-byte, including the superseded404.
    all_rows=[base.load(p) for p in sorted((previous/'episodes').glob('*/RESULT_V2.json'))]
    for row in all_rows:
        name=row['assignment']['episode_id'];source=previous/'episodes'/name
        target=(output/'superseded-na/episodes'/name) if name==FAILED_SLOT else (output/'episodes'/name)
        shutil.copytree(source,target)
        rel=Path(row['execution']['transcript_path']);src=(previous/rel).resolve();dst=(output/rel).resolve()
        if not src.is_relative_to(previous.resolve()) or not dst.is_relative_to(output.resolve()):raise ValueError('Unsafe transcript')
        dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
        if base.SHA(src)!=base.SHA(dst):raise ValueError('Transcript changed')
    for dirname in ['original-na','failed-startup']:
        source=previous/dirname
        if source.exists():
            for path in source.rglob('*'):
                if path.is_file() and base.SHA(path)!=base.SHA(output/dirname/path.relative_to(source)):raise ValueError('Archive copy changed')
    for row in all_rows:
        name=row['assignment']['episode_id'];source=previous/'episodes'/name
        target=(output/'superseded-na/episodes'/name) if name==FAILED_SLOT else (output/'episodes'/name)
        for path in source.rglob('*'):
            if path.is_file() and base.SHA(path)!=base.SHA(target/path.relative_to(source)):raise ValueError('Original result copy changed')
    base.SAVE(output/'MODEL_CHANGE_DISPOSITION.json',dict(protocol_evidence(),previous=str(previous),old_root_evidence_retained_in_place=True,successful_requests_replayed=0))
    with (output/'RESULTS_V2.jsonl').open('x',encoding='utf-8') as stream:
        for row in rows:stream.write(json.dumps(row)+'\n')
    return rows


def admit_tcg_preflight(c,plan,review):
    old=base.sealed_plan(parent.EFFECTIVE_PLAN)
    for name in ['TOOL600_PREFLIGHT.json','BOOT_PREFLIGHT.json','SINGLE_VM_PREFLIGHT.json']:
        gate=base.load(PREVIOUS/name)
        if not gate.get('passed') or gate.get('accepted_current_config_hash')!=old['config_hash']:
            raise ValueError('Prior live gate identity or status differs')
        if name=='BOOT_PREFLIGHT.json' and not gate.get('one_vm_at_a_time'):
            raise ValueError('One-VM proof missing')
        gate.update(accepted_current_config_hash=plan['config_hash'],reused_measurement=True,
            acceptance_source=str(PREVIOUS/name),reuse_scope='Same images/tools/isolation/snapshot format and restore retry; hosted model change only; new serving checks before guests')
        base.SAVE(c.out/name,gate)
    c.event('BOOT_PREFLIGHT_REUSED',new_api_calls=0,new_vm_launches=0,measurement_source=str(PREVIOUS))


def settle_historical_pacer(review):
    if base.load(PACING).get('in_flight'):raise RuntimeError('Unexpected in-flight provider request; no reset')


def validated_review(*,check_root):
    parent.validated_review(check_root=False)
    review=base.sealed_plan(REVIEW_PATH);summary,ledger=predecessor()
    for field in ['previous_files_sha256','source_sha256','archive_sha256']:
        verify_historical(review[field])
    plan=base.sealed_plan(EFFECTIVE_PLAN);validate_effective_plan(plan)
    if (review['version']!=VERSION or review['previous']!=str(PREVIOUS)
        or review['plan_sha256']!=base.SHA(EFFECTIVE_PLAN)
        or review['limits']!=campaign_limits()['Clean']
        or review['prior_charged_s']!=summary['elapsed_s']+60
        or review['initial_api_ledger']!={k:ledger[k] for k in FIELDS}
        or review['retained_completed_episodes']!=37 or review['retained_valid_outcomes']!=36 or review['retained_na']!=1 or review['original_records']!=38
        or review['reuse_serving']!=['glm','step5'] or review['serving_source']!=str(PREVIOUS)
        or review['original_budget_reset'] or review['tier1_launch_authorized']):
        raise ValueError('Unreviewed spending/result/continuation scope')
    if check_root and base.SHA(HOME/'CLEAN_ALLOWANCE.json')!=review['original_allowance_sha256']:
        raise ValueError('Campaign ownership changed; no replay')
    return review


def prepare_review():
    if REVIEW_PATH.exists():return validated_review(check_root=True)
    parent.validated_review(check_root=False)
    summary,ledger=predecessor();claim=base.load(HOME/'CLEAN_ALLOWANCE.json')
    if claim['owner_output']!=str(PREVIOUS) or claim['status']!='failed':
        raise ValueError('Reviewed predecessor no longer owns failed allowance')
    verify_historical(claim['terminal_sha256'])
    settle_historical_pacer({})
    FOLDER.mkdir(parents=True,exist_ok=False)
    plan=effective_plan();base.SAVE(EFFECTIVE_PLAN,plan)
    EFFECTIVE_PLAN.with_suffix('.sha256').write_text(base.SHA(EFFECTIVE_PLAN)+'\n')
    built=Path(base.load(HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    records=base.load(built/'BUILD_RECORDS.json')
    manifest=FOLDER/'CLEAN_MANIFEST_V2.json'
    base.SAVE(manifest,[c.model_dump(mode='json') for c in effective_cells(plan,records,'Clean')])
    pins={str(ROOT/p):base.SHA(ROOT/p) for p in FILES}
    pins.update({str(DIAGNOSTIC/name):digest for name,digest in DIAGNOSTIC_PINS.items()})
    archive={str(p):base.SHA(p) for p in [EFFECTIVE_PLAN,EFFECTIVE_PLAN.with_suffix('.sha256'),manifest]}
    for name,digest in pins.items():
        target=FOLDER/'source'/Path(name).relative_to(ROOT)
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(name,target);archive[str(target)]=digest
    for rel in ['docs/super35_continuation_20261021.md',"PROMPTS (DON'T DELETE)/architecture.txt"]:
        target=FOLDER/Path(rel).name;shutil.copyfile(ROOT/rel,target);archive[str(target)]=base.SHA(target)
    review=dict(version=VERSION,previous=str(PREVIOUS),plan_sha256=base.SHA(EFFECTIVE_PLAN),
        source_sha256=pins,archive_sha256=archive,previous_files_sha256=claim['terminal_sha256'],
        original_allowance_sha256=base.SHA(HOME/'CLEAN_ALLOWANCE.json'),
        historical_pacing_sha256=base.SHA(PACING),prior_charged_s=summary['elapsed_s']+60,
        diagnostic_reserved_s=60,initial_api_ledger={k:ledger[k] for k in FIELDS},
        interrupted_request=None,limits=campaign_limits()['Clean'],reuse_serving=['glm','step5'],
        serving_source=str(PREVIOUS),retained_completed_episodes=37,retained_valid_outcomes=36,retained_na=1,original_records=38,
        fresh_authorization_required=False,original_budget_reset=False,tier1_launch_authorized=False)
    base.SAVE(REVIEW_PATH,review);REVIEW_PATH.with_suffix('.sha256').write_text(base.SHA(REVIEW_PATH)+'\n')
    return validated_review(check_root=True)


if __name__=='__main__':
    import traceback
    status_path=FOLDER.parent/'SUPER35_PREPARATION_STATUS.json'
    try:
        from tier1_freeze import CODE_ROOT
        base.dependencies(CODE_ROOT)
        r=prepare_review()
        base.SAVE(status_path,dict(status='passed',review_sha256=base.SHA(REVIEW_PATH),
            remaining_campaign_s=r['limits']['seconds']-r['prior_charged_s'],
            api_requests=0,vm_launches=0,calibration_launched=False))
        print('Prepared only; zero VM/API calls. Remaining seconds:',r['limits']['seconds']-r['prior_charged_s'],flush=True)
    except BaseException as exc:
        base.SAVE(status_path,dict(status='failed',error_type=type(exc).__name__,
            api_requests=0,vm_launches=0,calibration_launched=False))
        raise
