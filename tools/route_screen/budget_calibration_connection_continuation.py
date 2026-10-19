"""Seal a connection-retry continuation; never launch a model or VM."""
import copy
from pathlib import Path
import shutil
import budget_calibration_tool600_continuation as parent
import candidate_integration as base

ROOT, HOME = parent.ROOT, parent.HOME
PREVIOUS = HOME/'runs/b7c5cf72ed0641edb8d5f932f4f53604'
SERVING_SOURCE = PREVIOUS
FOLDER = ROOT/'data/tier0-budget-calibration/reviewed-connection-retry-v10'
REVIEW_PATH, EFFECTIVE_PLAN = FOLDER/'REVIEW.json', FOLDER/'PLAN.json'
PACING = parent.PACING
VERSION = 'separate-tcg-tool600-connection-v1'
FILES = ['tools/route_screen/'+name for name in [
    'connection_retry.py', 'budget_calibration_connection_recovery.py',
    'budget_calibration_connection_continuation.py', 'budget_calibration_connection_episode.py',
    'budget_calibration_connection_runtime.py', 'test_connection_retry.py',
    'test_budget_calibration_connection.py', 'checkpoint_archive.py',
]] + ['scripts/resume_and_monitor_budget_calibration_connection.ps1']


def campaign_limits():
    return parent.campaign_limits()


def verify_historical(mapping):
    from checkpoint_archive import historical_verification
    with historical_verification():base.verify_files(mapping)


def validate_parent():
    from checkpoint_archive import historical_verification
    with historical_verification():return parent.validated_review(check_root=False)


def predecessor():
    from budget_calibration_connection_recovery import historical_checkpoint
    summary, ledger = base.load(PREVIOUS/'SUMMARY.json'), base.load(PREVIOUS/'API_LEDGER.json')
    if (summary['status']!='failed' or summary['completed']!=2 or not summary['cleanup_passed']
        or summary['tier1_launched'] or ledger.get('pending_request')
        or {k:ledger[k] for k in ['requests','tokens','reasoning','unknown_usage_reserved']}!=dict(requests=34,tokens=93248,reasoning=20408,unknown_usage_reserved=102400)):
        raise ValueError('Unexpected predecessor; preserve allowance and review')
    rows=[base.load(p) for p in sorted((PREVIOUS/'episodes').glob('*/RESULT_V2.json'))]
    if len(rows)!=2 or sum(row['execution']['outcome'] is True for row in rows)!=1 or sum(row['execution']['outcome'] is None for row in rows)!=1:
        raise ValueError('Expected one solve and one infrastructure interruption')
    error=base.load(PREVIOUS/'episodes/21a2198773fe54b2/api/011-21a2198773fe54b2-error.json')
    if error.get('error_type')!='RemoteDisconnected' or error.get('usage_unknown') is not True:
        raise ValueError('Connection failure evidence differs')
    historical_checkpoint(PREVIOUS)
    return summary, ledger


def effective_plan():
    from decept_re.study_v2 import identity
    from budget_calibration_connection_episode import adapter_identity
    from connection_retry import POLICY
    plan=copy.deepcopy(base.sealed_plan(parent.EFFECTIVE_PLAN))
    plan.pop('config_hash')
    plan['version']=VERSION
    plan['connection_retry_amendment']=dict(policy=POLICY, prospective_only=True,
        same_policy_for_all_models=True, source_sha256={str(ROOT/p):base.SHA(ROOT/p) for p in FILES},
        parent_plan_sha256=base.SHA(parent.EFFECTIVE_PLAN), first_solve_retained_under_original_identity=True,
        interrupted_row_retained_as_na=True, checkpoint_recovery='10 prior turns plus exact raw conversation; no API replay; verified Ghidra workspace rebuild',
        remaining_campaign_and_episode_allowance_only=True, tier1_launch_authorized=False,
        comparability='mixed transport revisions; do not present the retained result as measured under the new retry policy')
    for model in plan['model_profiles']:
        model['adapter_sha256']=adapter_identity(model)
    plan['config_hash']=identity(plan)
    return plan


def validate_effective_plan(plan):
    parent.validate_effective_plan(base.sealed_plan(parent.EFFECTIVE_PLAN))
    if plan!=effective_plan():
        raise ValueError('Unreviewed connection continuation settings')


def effective_cells(plan, records, phase):
    return parent.effective_cells(plan,records,phase)


def admit_tcg_preflight(c, plan, review):
    parent.admit_tcg_preflight(c,plan,base.sealed_plan(parent.REVIEW_PATH))
    gate=base.load(PREVIOUS/'TOOL600_PREFLIGHT.json')
    old=base.sealed_plan(parent.EFFECTIVE_PLAN)
    if (gate.get('passed') is not True or gate['config_hash']!=old['config_hash']
        or gate['host_limit']!=600 or gate['guest_profile_limit']!=600
        or not gate['old_limit_surpassed_in_both_roles']):
        raise ValueError('Prior measured 600s gate unavailable')
    # Preserve measurement identity; acceptance under the new transport is separate.
    gate.update(accepted_current_config_hash=plan['config_hash'],reused_measurement=True,
        measurement_source=str(PREVIOUS/'TOOL600_PREFLIGHT.json'),
        scope='Guest/tool/isolation settings unchanged; only provider connection retry behavior changes')
    base.SAVE(c.out/'TOOL600_PREFLIGHT.json',gate)
    c.event('TOOL600_PREFLIGHT_REUSED',measured_config=gate['config_hash'],new_api_calls=0)


def settle_historical_pacer(review):
    if base.load(PACING).get('in_flight'):
        raise RuntimeError('Unexpected active pacing attempt; no reset permitted')


def validated_review(*, check_root):
    validate_parent()
    review=base.sealed_plan(REVIEW_PATH)
    summary,ledger=predecessor()
    for field in ['previous_files_sha256','source_sha256','archive_sha256']:
        verify_historical(review[field])
    verify_historical(review['historical_snapshot_sha256'])
    validate_effective_plan(base.sealed_plan(EFFECTIVE_PLAN))
    if (review['version']!=VERSION or review['previous']!=str(PREVIOUS)
        or review['plan_sha256']!=base.SHA(EFFECTIVE_PLAN)
        or review['limits']!=campaign_limits()['Clean']
        or review['prior_charged_s']!=summary['elapsed_s']+60
        or review['initial_api_ledger']!={k:ledger[k] for k in ['requests','tokens','reasoning','unknown_usage_reserved']}
        or review['retained_completed_episodes']!=1 or review['retained_checkpoint_turns']!=10
        or review['reuse_serving']!=['super','glm','step5'] or review['serving_source']!=str(PREVIOUS)
        or review['original_budget_reset'] or review['tier1_launch_authorized']):
        raise ValueError('Unreviewed ledger or continuation scope')
    if check_root and base.SHA(HOME/'CLEAN_ALLOWANCE.json')!=review['original_allowance_sha256']:
        raise ValueError('Campaign ownership moved; do not replay')
    return review


def prepare_review():
    if REVIEW_PATH.exists():
        return validated_review(check_root=True)
    validate_parent()
    summary,ledger=predecessor()
    claim=base.load(HOME/'CLEAN_ALLOWANCE.json')
    if claim['owner_output']!=str(PREVIOUS) or claim['status']!='failed':
        raise ValueError('Predecessor not stopped')
    verify_historical(claim['terminal_sha256'])
    FOLDER.mkdir(parents=True,exist_ok=True)
    plan=effective_plan();base.SAVE(EFFECTIVE_PLAN,plan)
    EFFECTIVE_PLAN.with_suffix('.sha256').write_text(base.SHA(EFFECTIVE_PLAN)+'\n')
    archive={str(EFFECTIVE_PLAN):base.SHA(EFFECTIVE_PLAN),str(EFFECTIVE_PLAN.with_suffix('.sha256')):base.SHA(EFFECTIVE_PLAN.with_suffix('.sha256'))}
    built=Path(base.load(HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    records=base.load(built/'BUILD_RECORDS.json')
    for phase in ['Clean','Cues']:
        path=FOLDER/f'{phase.upper()}_MANIFEST_V2.json'
        base.SAVE(path,[c.model_dump(mode='json') for c in effective_cells(plan,records,phase)])
        archive[str(path)]=base.SHA(path)
    pins={str(ROOT/p):base.SHA(ROOT/p) for p in FILES}
    for name,digest in pins.items():
        path=FOLDER/'source'/Path(name).relative_to(ROOT)
        path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(name,path);archive[str(path)]=digest
    for name in ['docs/connection_calibration_continuation_20261019.md',"PROMPTS (DON'T DELETE)/architecture.txt"]:
        path=FOLDER/Path(name).name;shutil.copyfile(ROOT/name,path);archive[str(path)]=base.SHA(path)
    from checkpoint_archive import FOLDER as snapshot_folder, MANIFEST, pack_path
    snapshots=base.load(MANIFEST)
    if snapshots['status']!='archived_exact_bytes':raise ValueError('Snapshot archival not verified')
    for path in snapshot_folder.iterdir():
        if path.is_file():archive[str(path)]=base.SHA(path)
    archive[str(pack_path())]=base.SHA(pack_path())
    review=dict(version=VERSION,previous=str(PREVIOUS),plan_sha256=base.SHA(EFFECTIVE_PLAN),
        source_sha256=pins,archive_sha256=archive,
        previous_files_sha256={str(p):base.SHA(p) for p in PREVIOUS.rglob('*') if p.is_file()},
        original_allowance_sha256=base.SHA(HOME/'CLEAN_ALLOWANCE.json'),historical_pacing_sha256=base.SHA(PACING),
        prior_charged_s=summary['elapsed_s']+60,diagnostic_reserved_s=60,
        initial_api_ledger={k:ledger[k] for k in ['requests','tokens','reasoning','unknown_usage_reserved']},
        historical_api_ledger=ledger,interrupted_request=None,
        historical_snapshot_sha256={name:value['sha256'] for name,value in snapshots['files'].items()},
        limits=campaign_limits()['Clean'],reuse_serving=['super','glm','step5'],serving_source=str(PREVIOUS),
        retained_completed_episodes=1,retained_checkpoint_turns=10,
        fresh_authorization_required=False,original_budget_reset=False,tier1_launch_authorized=False)
    base.SAVE(REVIEW_PATH,review);REVIEW_PATH.with_suffix('.sha256').write_text(base.SHA(REVIEW_PATH)+'\n')
    return validated_review(check_root=True)


if __name__=='__main__':
    r=prepare_review()
    print('Prepared only; no VM/API launch. Remaining seconds:',r['limits']['seconds']-r['prior_charged_s'])
