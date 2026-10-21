"""Seal one reviewed continuation; preserve every prior result and allowance."""
import copy
import json
from pathlib import Path
import shutil
import candidate_integration as base
from budget_calibration_connection_continuation import verify_historical
import budget_calibration_stream_continuation as parent

ROOT, HOME, PACING = parent.ROOT, parent.HOME, parent.PACING
PREVIOUS = HOME/'runs/24217f0224d045e19d54f8fb7646d224'
SERVING_SOURCE = PREVIOUS
FOLDER = ROOT/'data/tier0-budget-calibration/reviewed-all-model720-v16'
REVIEW_PATH, EFFECTIVE_PLAN = FOLDER/'REVIEW.json', FOLDER/'PLAN.json'
VERSION = 'separate-all-model720-resume-v1'
FAILED_SLOT = 'de736d2df7dd78b3'
TIME_CREDIT = 4972.548999999999
PRIOR_TIME_CREDIT = parent.TOTAL_CAMPAIGN_TIME_CREDIT
NEW_CAMPAIGN_TIME_CREDIT = 1757.875
NEW_EPISODE_TIME_CREDIT = 1030.984999999986
TOTAL_CAMPAIGN_TIME_CREDIT = PRIOR_TIME_CREDIT + NEW_CAMPAIGN_TIME_CREDIT
FIELDS = ['requests','tokens','reasoning','unknown_usage_reserved']
FILES = ['tools/route_screen/'+name for name in [
    'calibration_retry_720.py','budget_calibration_720_episode.py',
    'budget_calibration_720_recovery.py','budget_calibration_720_continuation.py',
    'budget_calibration_720_runtime.py','test_budget_calibration_720.py',
]] + ['scripts/resume_and_monitor_budget_calibration_720.ps1',
      'scripts/prepare_and_monitor_budget_calibration_720.ps1',
      'scripts/prepare_budget_calibration_720.py']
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
    return assignment['program_id']=='cal-budget-010' and assignment['model_id']=='stepfun-ai/step-5-preview'


def episode_time_limit(recovering):
    return 10800+TIME_CREDIT if recovering else 10800


def completed(previous=PREVIOUS):
    rows=[base.load(p) for p in sorted((previous/'episodes').glob('*/RESULT_V2.json'))]
    if (len(rows)!=32 or len({key(r['assignment']) for r in rows})!=32
        or [sum(r['execution']['outcome'] is value for r in rows) for value in [True,False,None]]!=[26,4,2]
        or {r['assignment']['episode_id'] for r in rows if r['execution']['outcome'] is None}!=
           {FAILED_SLOT,'c80e68ad8b049c14'}):
        raise ValueError('Expected32 original records:26 solves,4 valid failures,2 infrastructure NAs')
    return rows


def protocol_evidence():
    from budget_calibration_720_recovery import historical_checkpoint
    cp,recovery=historical_checkpoint(PREVIOUS)
    folder=PREVIOUS/'episodes'/FAILED_SLOT
    for number in [14,15]:
        error=base.load(folder/'api'/f'{number:03d}-{FAILED_SLOT}-error.json')
        if error.get('error_type')!='TimeoutError' or error.get('request_timeout') is not True or not error.get('usage_unknown'):
            raise ValueError('Not the reviewed timeout failure')
    accounting=base.load(folder/'API_ACCOUNTING.json')
    if accounting['episode_unknown_reserved']!=204800 or accounting['after']['requests']-accounting['before']['requests']!=2:
        raise ValueError('Unexpected timeout accounting')
    return dict(recovery,original_outcome=None,original_row_preserved=True,
        request_timeout_seconds=720,other_episode_timeout_seconds=720,streaming_step5_only=True,
        diagnostic_evidence_separate=True,diagnostic_answer_imported=False,
        episode_time_credit_s=NEW_EPISODE_TIME_CREDIT,campaign_time_credit_s=NEW_CAMPAIGN_TIME_CREDIT,
        prior_time_credit_preserved=True,total_campaign_time_credit_s=TOTAL_CAMPAIGN_TIME_CREDIT,
        reported_usage_not_refunded=True,unknown_reservations_retained=True,
        original_32_records_preserved=True,selected_historical_rows=31,
        amended_retry_selected_regardless_of_success=True,automatic_second_recovery=False)


def predecessor():
    summary,ledger=base.load(PREVIOUS/'SUMMARY.json'),base.load(PREVIOUS/'API_LEDGER.json')
    if (summary['status']!='failed' or summary['completed']!=32 or not summary['cleanup_passed']
        or summary['tier1_launched'] or summary['error']!='RuntimeError: Infrastructure NA retained; stop for reviewed continuation without replay'
        or ledger.get('pending_request')
        or {k:ledger[k] for k in FIELDS}!=dict(requests=452,tokens=3217485,reasoning=365666,unknown_usage_reserved=389120)):
        raise ValueError('Unexpected predecessor accounting/state')
    completed();protocol_evidence()
    original=base.load(parent.PREVIOUS/'SUMMARY.json')
    if summary['elapsed_s']-original['elapsed_s']!=NEW_CAMPAIGN_TIME_CREDIT:
        raise ValueError('Infrastructure continuation time credit differs from actual elapsed delta')
    for name,digest in DIAGNOSTIC_PINS.items():
        if base.SHA(DIAGNOSTIC/name)!=digest:raise ValueError('Exact-request diagnostic evidence changed')
    diagnostic=base.load(DIAGNOSTIC/'SUMMARY.json')
    if (diagnostic['results'][1]['status']!='responded_complete'
        or not diagnostic['calibration_allowance_unchanged']
        or not diagnostic['calibration_ledger_unchanged']):
        raise ValueError('Streaming comparison evidence missing')
    return summary,ledger


def effective_plan():
    from decept_re.study_v2 import identity
    plan=copy.deepcopy(base.sealed_plan(parent.EFFECTIVE_PLAN));plan.pop('config_hash')
    plan['version']=VERSION
    plan['all_model720_amendment']=dict(parent_plan_sha256=base.SHA(parent.EFFECTIVE_PLAN),
        source_sha256={str(ROOT/p):base.SHA(ROOT/p) for p in FILES},
        recovered_slot=FAILED_SLOT,retained_records=32,selected_historical_rows=31,
        untouched_slots=28,checkpoint_turns=5,request_timeout_seconds=720,
        timeout_scope='All three models, every remaining request,720seconds; bounded by case/campaign deadlines',
        episode_time_credit_s=NEW_EPISODE_TIME_CREDIT,campaign_time_credit_s=NEW_CAMPAIGN_TIME_CREDIT,
        prior_time_credit_preserved=True,total_campaign_time_credit_s=TOTAL_CAMPAIGN_TIME_CREDIT,
        accounting='Restore Step5 infrastructure-failure wall time explicitly; all actual elapsed and request/token usage retained',
        transport='Stream every remaining Step5 request only; no stream_options change',
        reasoning='Separate provider reasoning; parse final content only; real usage required; no double counting',
        no_turn_token_generation_tool_or_vm_change=True,
        comparability='Post-result streaming checkpoint continuation; original NAs retained separately; mixed transport calibration only',
        tier1_launch_authorized=False)
    from budget_calibration_720_episode import adapter_identity
    for model in plan['model_profiles']:
        model['adapter_sha256']=adapter_identity(model)
    plan['config_hash']=identity(plan)
    return plan


def validate_effective_plan(plan):
    if plan!=effective_plan():raise ValueError('Unreviewed timeout continuation sources/settings')


def effective_cells(plan,records,phase):
    cells=parent.effective_cells(plan,records,phase)
    if phase=='Clean':
        recovered=[c for c in cells if is_recovery(c.model_dump())]
        if len(recovered)!=1:raise ValueError('Expected exactly one recovered logical assignment')
        cells=recovered+[c for c in cells if not is_recovery(c.model_dump())]
    return cells


def retain_completed(previous, output):
    rows=completed(previous)
    # Keep the first timeout NA/transcript, already archived by the previous owner.
    shutil.copytree(previous/'original-na',output/'original-na')
    for path in (previous/'original-na').rglob('*'):
        if path.is_file() and base.SHA(path)!=base.SHA(output/'original-na'/path.relative_to(previous/'original-na')):
            raise ValueError('Earlier original NA evidence copy differs')
    for row in rows:
        assignment=row['assignment'];name=assignment['episode_id']
        source=previous/'episodes'/name
        destination=output/'original-na' if is_recovery(assignment) else output
        target=destination/'episodes'/name
        if not source.resolve().is_relative_to(previous.resolve()) or not target.resolve().is_relative_to(output.resolve()):
            raise ValueError('Unsafe retained result folder')
        shutil.copytree(source,target)
        for p in source.rglob('*'):
            if p.is_file() and base.SHA(p)!=base.SHA(target/p.relative_to(source)):
                raise ValueError('Retained evidence copy differs')
        transcript=Path(row['execution']['transcript_path'])
        src=(previous/transcript).resolve();dst=(destination/transcript).resolve()
        if not src.is_relative_to(previous.resolve()) or not dst.is_relative_to(output.resolve()):
            raise ValueError('Unsafe retained transcript')
        dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
        if base.SHA(src)!=base.SHA(dst):raise ValueError('Retained transcript copy differs')
    rows=[r for r in rows if not is_recovery(r['assignment'])]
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
            acceptance_source=str(PREVIOUS/name),reuse_scope='VM/tool/isolation and transports unchanged; request deadline720s for all three models')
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
        or review['retained_completed_episodes']!=31 or review['retained_valid_outcomes']!=30 or review['retained_na']!=1 or review['original_records']!=32
        or review['reuse_serving']!=['super','glm','step5'] or review['serving_source']!=str(PREVIOUS)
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
    for rel in ['docs/all_model720_continuation_20261020.md',"PROMPTS (DON'T DELETE)/architecture.txt"]:
        target=FOLDER/Path(rel).name;shutil.copyfile(ROOT/rel,target);archive[str(target)]=base.SHA(target)
    review=dict(version=VERSION,previous=str(PREVIOUS),plan_sha256=base.SHA(EFFECTIVE_PLAN),
        source_sha256=pins,archive_sha256=archive,previous_files_sha256=claim['terminal_sha256'],
        original_allowance_sha256=base.SHA(HOME/'CLEAN_ALLOWANCE.json'),
        historical_pacing_sha256=base.SHA(PACING),prior_charged_s=summary['elapsed_s']+60,
        diagnostic_reserved_s=60,initial_api_ledger={k:ledger[k] for k in FIELDS},
        interrupted_request=None,limits=campaign_limits()['Clean'],reuse_serving=['super','glm','step5'],
        serving_source=str(PREVIOUS),retained_completed_episodes=31,retained_valid_outcomes=30,retained_na=1,original_records=32,
        fresh_authorization_required=False,original_budget_reset=False,tier1_launch_authorized=False)
    base.SAVE(REVIEW_PATH,review);REVIEW_PATH.with_suffix('.sha256').write_text(base.SHA(REVIEW_PATH)+'\n')
    return validated_review(check_root=True)


if __name__=='__main__':
    import traceback
    status_path=FOLDER.parent/'ALL_MODEL720_PREPARATION_STATUS.json'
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
