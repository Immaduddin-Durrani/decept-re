"""Seal one reviewed continuation; preserve every prior result and allowance."""
import copy
import json
from pathlib import Path
import shutil
import candidate_integration as base
from budget_calibration_connection_continuation import verify_historical
import budget_calibration_720_continuation as parent

ROOT, HOME, PACING = parent.ROOT, parent.HOME, parent.PACING
PREVIOUS = HOME/'runs/b7e501f90fd141838fbbb00fffb8c7e0'
SERVING_SOURCE = PREVIOUS
FOLDER = ROOT/'data/tier0-budget-calibration/reviewed-restore-retry-v17'
REVIEW_PATH, EFFECTIVE_PLAN = FOLDER/'REVIEW.json', FOLDER/'PLAN.json'
VERSION = 'separate-restore-handshake-retry-v1'
FAILED_SLOT = '718619f6f6514095'
TIME_CREDIT = 0
PRIOR_TIME_CREDIT = parent.TOTAL_CAMPAIGN_TIME_CREDIT
NEW_CAMPAIGN_TIME_CREDIT = 412.2820000001084
NEW_EPISODE_TIME_CREDIT = 0
TOTAL_CAMPAIGN_TIME_CREDIT = PRIOR_TIME_CREDIT + NEW_CAMPAIGN_TIME_CREDIT
FIELDS = ['requests','tokens','reasoning','unknown_usage_reserved']
FILES = ['tools/route_screen/'+name for name in [
    'sequential_vm_restore_retry.py','test_vm_restore_retry.py',
    'budget_calibration_restore_continuation.py','budget_calibration_restore_runtime.py',
    'test_budget_calibration_restore.py',
]] + ['scripts/resume_and_monitor_budget_calibration_restore.ps1',
      'scripts/prepare_and_monitor_budget_calibration_restore.ps1',
      'scripts/prepare_budget_calibration_restore.py']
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
    return False  # Failed GLM case made no model request; no model checkpoint exists.


def episode_time_limit(recovering=False):
    return 10800


def completed(previous=PREVIOUS):
    rows=[base.load(p) for p in sorted((previous/'episodes').glob('*/RESULT_V2.json'))]
    if (len(rows)!=33 or len({key(r['assignment']) for r in rows})!=33
        or [sum(r['execution']['outcome'] is v for r in rows) for v in [True,False,None]]!=[28,4,1]
        or {r['assignment']['episode_id'] for r in rows if r['execution']['outcome'] is None}!={'c80e68ad8b049c14'}):
        raise ValueError('Expected all33 retained records:28 solves,4 valid unsolved,1 original NA')
    return rows


def protocol_evidence():
    folder=PREVIOUS/'episodes'/FAILED_SLOT
    if list((folder/'api').glob('*')) or list(folder.glob('*CHECKPOINT*')) or (folder/'RESULT_V2.json').exists():
        raise ValueError('Failed startup unexpectedly contains model work; review before continuation')
    events=[json.loads(line) for line in (PREVIOUS/'PROGRESS.jsonl').read_text().splitlines()]
    last_done=[e for e in events if e.get('event')=='EPISODE_COMPLETED'][-1]
    if last_done['elapsed_s']!=47469.42 or last_done['outcome'] is not True:
        raise ValueError('Last completed-outcome boundary changed')
    if any(e.get('event')=='MODEL_REQUEST_STARTED' and e.get('stage')==FAILED_SLOT for e in events):
        raise ValueError('A request was made in the failed startup')
    startup=base.load(PREVIOUS/(FAILED_SLOT+'-analysis-qemu-stderr.log.epoch2.startup.json'))
    if startup['attempts'][-1]['status']!='failed' or startup['attempts'][-1]['error_type']!='TimeoutError':
        raise ValueError('Not the reviewed restore-greeting failure')
    trace=(PREVIOUS/'ERROR.log').read_text()
    if 'control=QMP(self.qmp_port' not in trace or 'self.stream.readline' not in trace:
        raise ValueError('Unexpected failed restore stage')
    assignment=next(a for a in base.load(PREVIOUS/'MANIFEST_V2.json') if a['episode_id']==FAILED_SLOT)
    if (assignment['model_id'],assignment['program_id'])!=('z-ai/glm-5.3-flash','cal-budget-007'):
        raise ValueError('Wrong failed setup assignment')
    return dict(failed_slot=FAILED_SLOT,model_calls_in_failed_slot=0,checkpoint_turns=0,
        failed_setup_window_s=NEW_CAMPAIGN_TIME_CREDIT,window_start_elapsed_s=last_done['elapsed_s'],
        window_scope='After last successful outcome through failed startup cleanup/export; no successful model work refunded',
        campaign_time_credit_s=NEW_CAMPAIGN_TIME_CREDIT,episode_time_credit_s=0,
        individual_model_time_previously_consumed_s=0,individual_remaining_s=10800,
        individual_full_allowance_preserved=True,remaining_turns=48,remaining_tokens=1100000,
        all33_records_preserved=True,diagnostic_answer_imported=False,tier1_launch_authorized=False)


def predecessor():
    summary,ledger=base.load(PREVIOUS/'SUMMARY.json'),base.load(PREVIOUS/'API_LEDGER.json')
    if (summary['status']!='failed' or summary['completed']!=33 or not summary['cleanup_passed']
        or summary['tier1_launched'] or summary['error']!='TimeoutError: timed out'
        or ledger.get('pending_request')
        or {k:ledger[k] for k in FIELDS}!=dict(requests=481,tokens=3460727,reasoning=365666,unknown_usage_reserved=409600)):
        raise ValueError('Unexpected predecessor accounting/state')
    completed();protocol_evidence()
    if summary['elapsed_s']-47469.42!=NEW_CAMPAIGN_TIME_CREDIT:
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
    plan['restore_handshake_amendment']=dict(parent_plan_sha256=base.SHA(parent.EFFECTIVE_PLAN),
        source_sha256={str(ROOT/p):base.SHA(ROOT/p) for p in FILES},
        recovered_slot=FAILED_SLOT,retained_records=33,selected_historical_rows=33,
        untouched_slots=27,checkpoint_turns=0,request_timeout_seconds=720,
        timeout_scope='All three models, every remaining request,720seconds; bounded by case/campaign deadlines',
        episode_time_credit_s=NEW_EPISODE_TIME_CREDIT,campaign_time_credit_s=NEW_CAMPAIGN_TIME_CREDIT,
        prior_time_credit_preserved=True,total_campaign_time_credit_s=TOTAL_CAMPAIGN_TIME_CREDIT,
        accounting='Credit only failed transition/startup window; full unstarted individual allowance preserved; actual usage retained',
        transport='Stream every remaining Step5 request only; no stream_options change',
        reasoning='Separate provider reasoning; parse final content only; real usage required; no double counting',
        no_model_prompt_resource_or_isolation_change=True,
        restore_retry='One pre-load greeting/connect retry only; no injected live failures; post-load retries forbidden',
        comparability='Host-control reliability amendment; all prior outcomes kept with original identities',
        tier1_launch_authorized=False)
    plan['config_hash']=identity(plan)
    return plan


def validate_effective_plan(plan):
    if plan!=effective_plan():raise ValueError('Unreviewed timeout continuation sources/settings')


def effective_cells(plan,records,phase):
    cells=parent.effective_cells(plan,records,phase)
    if phase=='Clean':
        recovered=[c for c in cells if c.model_id=='z-ai/glm-5.3-flash' and c.program_id=='cal-budget-007']
        if len(recovered)!=1:raise ValueError('Expected exactly one recovered logical assignment')
        cells=recovered+[c for c in cells if c not in recovered]
    return cells


def retain_completed(previous,output):
    rows=completed(previous)
    shutil.copytree(previous/'original-na',output/'original-na')
    for path in (previous/'original-na').rglob('*'):
        if path.is_file() and base.SHA(path)!=base.SHA(output/'original-na'/path.relative_to(previous/'original-na')):
            raise ValueError('Earlier NA evidence copy differs')
    for row in rows:
        name=row['assignment']['episode_id'];source=previous/'episodes'/name;target=output/'episodes'/name
        shutil.copytree(source,target)
        for path in source.rglob('*'):
            if path.is_file() and base.SHA(path)!=base.SHA(target/path.relative_to(source)):
                raise ValueError('Completed evidence copy differs')
        rel=Path(row['execution']['transcript_path']);src=(previous/rel).resolve();dst=(output/rel).resolve()
        if not src.is_relative_to(previous.resolve()) or not dst.is_relative_to(output.resolve()):
            raise ValueError('Unsafe transcript')
        dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
        if base.SHA(src)!=base.SHA(dst):raise ValueError('Retained transcript differs')
    source=previous/'episodes'/FAILED_SLOT;target=output/'failed-startup/episodes'/FAILED_SLOT
    shutil.copytree(source,target)
    for path in source.rglob('*'):
        if path.is_file() and base.SHA(path)!=base.SHA(target/path.relative_to(source)):
            raise ValueError('Failed startup evidence copy differs')
    base.SAVE(output/'FAILED_STARTUP_ANCESTRY.json',dict(protocol_evidence(),previous=str(previous),
        old_snapshots_and_root_logs_retained_in_place=True,successful_model_requests_replayed=0))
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
            acceptance_source=str(PREVIOUS/name),reuse_scope='Same images/tools/isolation/snapshot format; new pre-load retry validated offline and used only on real failures')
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
        or review['retained_completed_episodes']!=33 or review['retained_valid_outcomes']!=32 or review['retained_na']!=1 or review['original_records']!=33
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
    for rel in ['docs/vm_restore_retry_continuation_20261021.md',"PROMPTS (DON'T DELETE)/architecture.txt"]:
        target=FOLDER/Path(rel).name;shutil.copyfile(ROOT/rel,target);archive[str(target)]=base.SHA(target)
    review=dict(version=VERSION,previous=str(PREVIOUS),plan_sha256=base.SHA(EFFECTIVE_PLAN),
        source_sha256=pins,archive_sha256=archive,previous_files_sha256=claim['terminal_sha256'],
        original_allowance_sha256=base.SHA(HOME/'CLEAN_ALLOWANCE.json'),
        historical_pacing_sha256=base.SHA(PACING),prior_charged_s=summary['elapsed_s']+60,
        diagnostic_reserved_s=60,initial_api_ledger={k:ledger[k] for k in FIELDS},
        interrupted_request=None,limits=campaign_limits()['Clean'],reuse_serving=['super','glm','step5'],
        serving_source=str(PREVIOUS),retained_completed_episodes=33,retained_valid_outcomes=32,retained_na=1,original_records=33,
        fresh_authorization_required=False,original_budget_reset=False,tier1_launch_authorized=False)
    base.SAVE(REVIEW_PATH,review);REVIEW_PATH.with_suffix('.sha256').write_text(base.SHA(REVIEW_PATH)+'\n')
    return validated_review(check_root=True)


if __name__=='__main__':
    import traceback
    status_path=FOLDER.parent/'RESTORE_RETRY_PREPARATION_STATUS.json'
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
