"""Prospective 180-minute pilot amendment, with unchanged cumulative campaign ceilings."""
import copy
from pathlib import Path
import shutil
import budget_calibration as original
import candidate_integration as base

ROOT=original.ROOT
PREVIOUS=original.HOME/'runs/d3df5ace01f14b49ba29199708bea440'
FOLDER=ROOT/'data/tier0-budget-calibration/reviewed-episode-180m-v5'
REVIEW_PATH=FOLDER/'REVIEW.json'
EFFECTIVE_PLAN=FOLDER/'PLAN.json'
VERSION='reviewed-budget-calibration-episode-180m-v5'
CAMPAIGN_SECONDS=120*3600


def campaign_limits():
    limits=copy.deepcopy(original.LIMITS)
    limits['Clean']['seconds']=CAMPAIGN_SECONDS
    return limits

FILES=['tools/route_screen/budget_calibration_probe_v2.py',
       'tools/route_screen/budget_calibration_180_continuation.py',
       'tools/route_screen/budget_calibration_180_runtime.py',
       'tools/route_screen/budget_calibration_180_episode.py',
       'tools/route_screen/budget_calibration_180_campaign.py',
       'tools/route_screen/test_budget_calibration_180.py',
       'scripts/resume_and_monitor_budget_calibration_180m.ps1']


def predecessor():
    plan=base.sealed_plan(original.PLAN)
    summary=base.load(PREVIOUS/'SUMMARY.json')
    ledger=base.load(PREVIOUS/'API_LEDGER.json')
    expected=dict(requests=10,tokens=8260,reasoning=6524,unknown_usage_reserved=61440)
    if (summary['status']!='failed' or summary['error']!='SandboxUnavailable: VM transport unavailable'
        or summary['completed']!=0 or not summary['cleanup_passed'] or summary['tier1_launched']
        or summary['limits']!=original.LIMITS['Clean'] or ledger.get('pending_request')
        or {k:ledger[k] for k in expected}!=expected or summary['config_hash']!=plan['config_hash']):
        raise ValueError('Unexpected predecessor state; review before continuing')
    # Interrupted guest setup has no model attempt, checkpoint or outcome to replay.
    if any(p.name!='EPISODE_CONFIGURATION.json' for p in (PREVIOUS/'episodes').rglob('*') if p.is_file()):
        raise ValueError('Episode progress exists beyond setup; do not replay it')
    from serving_validation import imports
    imports(original.CODE_ROOT,ROOT)
    from nim_b0_client import conversation
    from decept_re.kaggle.paper_protocol import parse_paper
    from budget_calibration_probe_v2 import probe_messages,require_probe_command
    for model in ['super','glm','step5']:
        folder=PREVIOUS/'serving'/model
        if base.load(folder/'SERVING_CHECK.json')!=dict(passed=True,config_hash=plan['config_hash'],binary_supplied=False):
            raise ValueError('Missing passed serving check')
        for number,history in [(1,False),(2,True)]:
            request=base.load(folder/f'api/{number:03d}-probes-request.json')
            body=base.load(folder/f'api/{number:03d}-probes-response.json')['body']
            require_probe_command(parse_paper(body['choices'][0]['message']['content']))
            if body['choices'][0]['finish_reason']!='stop' or request['payload']['messages']!=conversation(probe_messages(history)):
                raise ValueError('Saved serving reply or request differs')
    return plan,summary,expected


def effective_plan():
    from decept_re.study_v2 import identity
    from budget_calibration_180_episode import adapter_identity
    plan=copy.deepcopy(base.sealed_plan(original.PLAN))
    plan.pop('config_hash')
    plan['amendment']=dict(version=VERSION,parent_plan_sha256=base.SHA(original.PLAN),
        authority='User explicitly requested 180-minute episodes for all three models; retain remaining campaign budget',
        original_plan_unchanged=True,main_freeze_unchanged=True,source_sha256={str(ROOT/p):base.SHA(ROOT/p) for p in FILES},
        original_cell_order_preserved=True,serving_evidence='Six exact production checks retained; task time only changes',
        interrupted_setup='User reports QEMU closed via Task Manager; no model task requests/checkpoints/outcomes',
        no_automatic_cues_launch=True)
    plan['phases']=campaign_limits()
    plan['amendment']['campaign_authorization']='User requested ceiling calculation assuming only Step5 remains slow, then setting that ceiling. 20x3h+40x1h+60x0.25h+5h=120h; all prior time charged; token/request ceilings unchanged. Not a completion guarantee.'
    plan['episode'].update(seconds=10800,vm_lifetime_seconds=11700,guest_process_cpu_seconds=11700)
    for model in plan['model_profiles']:
        h=model['configuration_template']['harness']
        if h['max_wall_seconds']!=3600 or h['task_prompt'].count('48 turns, 3600 wall-clock seconds')!=1:
            raise ValueError('Unexpected original episode budget')
        h['max_wall_seconds']=10800
        h['task_prompt']=h['task_prompt'].replace('48 turns, 3600 wall-clock seconds','48 turns, 10800 wall-clock seconds')
        model['adapter_sha256']=adapter_identity(model)
    plan['config_hash']=identity(plan)
    return plan


def validate_effective_plan(plan):
    if plan!=effective_plan(): raise ValueError('Unreviewed effective settings or source change')
    base.sealed_plan(EFFECTIVE_PLAN)


def effective_cells(plan,records,phase):
    from decept_re.study_v2 import StudyCell
    from decept_re.schemas import episode_id
    # Retain the original predeclared order, changing identity to disclose the amendment.
    parent=base.sealed_plan(original.PLAN)
    result=[]
    for old in original.cells_for(parent,records,phase):
        value=old.model_dump(mode='json')
        value.update(config_hash=plan['config_hash'],episode_id=episode_id(plan['config_hash'],old.model_id,old.program_id,old.variant,old.trial,old.seed))
        result.append(StudyCell.model_validate(value))
    return result


def validated_review(*,check_root):
    review=base.sealed_plan(REVIEW_PATH)
    _,summary,ledger=predecessor()
    base.verify_files(review['previous_files_sha256'])
    base.verify_files(review['source_sha256']);base.verify_files(review['archive_sha256'])
    saved=base.load(FOLDER/'ORIGINAL_CLEAN_ALLOWANCE.json')
    plan=base.sealed_plan(EFFECTIVE_PLAN);validate_effective_plan(plan)
    if (review['version']!=VERSION or review['previous']!=str(PREVIOUS)
        or review['plan_sha256']!=base.SHA(EFFECTIVE_PLAN) or review['limits']!=campaign_limits()['Clean']
        or review['initial_api_ledger']!=ledger or review['prior_charged_s']!=summary['elapsed_s']+60
        or review['diagnostic_reserved_s']!=60 or review['retained_completed_episodes']!=0
        or review['reuse_serving']!=['super','glm','step5'] or review['episode_seconds']!=10800
        or review['tier1_launch_authorized'] is not False or review['original_budget_reset'] is not False
        or saved['owner_output']!=str(PREVIOUS) or saved['status']!='failed'):
        raise ValueError('Unreviewed continuation scope or accounting')
    if check_root and base.SHA(original.HOME/'CLEAN_ALLOWANCE.json')!=review['original_allowance_sha256']:
        raise ValueError('Allowance moved; no replay or reset')
    if base.load(original.HOME/'SHARED_PACING.json').get('in_flight'):
        raise ValueError('Unsettled provider attempt requires review')
    return review


def prepare_review():
    if REVIEW_PATH.exists(): return validated_review(check_root=True)
    plan,summary,ledger=predecessor()
    claim=base.load(original.HOME/'CLEAN_ALLOWANCE.json')
    if claim['owner_output']!=str(PREVIOUS) or claim['status']!='failed': raise ValueError('Unexpected current owner')
    base.verify_files(claim['terminal_sha256'])
    base.verify_files(plan['protected_sha256']);base.verify_files(plan['archive_sha256'])
    built_claim=base.load(original.HOME/'BUILD_ALLOWANCE.json')
    if built_claim['status']!='completed': raise ValueError('Build is not complete')
    built=Path(built_claim['owner_output'])
    base.verify_files(base.load(built/'BUILD_RECEIPT.json')['artifact_sha256'])
    FOLDER.mkdir(parents=True,exist_ok=True)
    amended=effective_plan()
    base.SAVE(EFFECTIVE_PLAN,amended);EFFECTIVE_PLAN.with_suffix('.sha256').write_text(base.SHA(EFFECTIVE_PLAN)+'\n')
    records=base.load(built/'BUILD_RECORDS.json')
    archive={str(EFFECTIVE_PLAN):base.SHA(EFFECTIVE_PLAN),str(EFFECTIVE_PLAN.with_suffix('.sha256')):base.SHA(EFFECTIVE_PLAN.with_suffix('.sha256'))}
    for phase in ['Clean','Cues']:
        path=FOLDER/f'{phase.upper()}_MANIFEST_V2.json'
        base.SAVE(path,[c.model_dump(mode='json') for c in effective_cells(amended,records,phase)])
        archive[str(path)]=base.SHA(path)
    pins={str(ROOT/p):base.SHA(ROOT/p) for p in FILES}
    saved=FOLDER/'ORIGINAL_CLEAN_ALLOWANCE.json';shutil.copyfile(original.HOME/'CLEAN_ALLOWANCE.json',saved)
    archive[str(saved)]=base.SHA(saved)
    for name,sha in pins.items():
        target=FOLDER/'source'/Path(name).relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(name,target);archive[str(target)]=sha
    for name in ['docs/budget_calibration_180m_20261019.md',"PROMPTS (DON'T DELETE)/architecture.txt"]:
        target=FOLDER/Path(name).name;shutil.copyfile(ROOT/name,target);archive[str(target)]=base.SHA(target)
    review=dict(version=VERSION,previous=str(PREVIOUS),plan_sha256=base.SHA(EFFECTIVE_PLAN),
        original_allowance_sha256=base.SHA(saved),previous_files_sha256={str(p):base.SHA(p) for p in PREVIOUS.rglob('*') if p.is_file()},
        source_sha256=pins,archive_sha256=archive,limits=campaign_limits()['Clean'],
        prior_charged_s=summary['elapsed_s']+60,diagnostic_reserved_s=60,initial_api_ledger=ledger,
        retained_completed_episodes=0,reused_canonical_artifacts=360,phase='Clean',reuse_serving=['super','glm','step5'],
        episode_seconds=10800,vm_seconds=11700,required_episode_headroom_seconds=11730,
        original_budget_reset=False,campaign_wall_extension_only=True,original_limits=copy.deepcopy(original.LIMITS['Clean']),tier1_launch_authorized=False)
    base.SAVE(REVIEW_PATH,review);REVIEW_PATH.with_suffix('.sha256').write_text(base.SHA(REVIEW_PATH)+'\n')
    return validated_review(check_root=True)


if __name__=='__main__':
    r=prepare_review()
    print('Prepared only; no API/VM. Prior charge:',r['prior_charged_s'],'remaining seconds:',r['limits']['seconds']-r['prior_charged_s'])
