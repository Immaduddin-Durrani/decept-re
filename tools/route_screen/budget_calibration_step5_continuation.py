"""Admit only the reviewed diagnostic failure; retain original Clean allowance."""

import copy
from pathlib import Path
import shutil

import budget_calibration as original
import candidate_integration as base

ROOT=original.ROOT
PREVIOUS=original.HOME/'runs/2f6d8f6fafcc407889051f84c0c19e23'
FOLDER=ROOT/'data/tier0-budget-calibration/reviewed-step5-timeout-v3'
REVIEW_PATH=FOLDER/'REVIEW.json'
FILES=['tools/route_screen/budget_calibration_step5_continuation.py',
    'tools/route_screen/budget_calibration_step5_runtime.py',
    'tools/route_screen/budget_calibration_probe_v2.py',
    'tools/route_screen/test_budget_calibration_step5.py',
    'scripts/resume_and_monitor_budget_calibration_step5.ps1']


def predecessor():
    plan=base.sealed_plan(original.PLAN)
    summary=base.load(PREVIOUS/'SUMMARY.json')
    ledger=base.load(PREVIOUS/'API_LEDGER.json')
    expected=dict(requests=6,tokens=7798,reasoning=6524,unknown_usage_reserved=20480)
    if (summary['status']!='failed' or summary['error']!='ModelDeadlineExceeded: episode_deadline_timeout'
        or summary['completed']!=0 or not summary['cleanup_passed'] or summary['tier1_launched']
        or summary['limits']!=original.LIMITS['Clean'] or ledger.get('pending_request')
        or {k:ledger[k] for k in expected}!=expected or summary['config_hash']!=plan['config_hash']
        or list((PREVIOUS/'episodes').glob('*/RESULT_V2.json'))):
        raise ValueError('Predecessor differs from the specifically reviewed one-request diagnostic failure')
    from serving_validation import imports
    imports(original.CODE_ROOT,ROOT)
    from nim_b0_client import conversation
    from decept_re.kaggle.paper_protocol import parse_paper
    from budget_calibration_probe_v2 import probe_messages,require_probe_command
    for model in ['super','glm']:
        folder=PREVIOUS/'serving'/model
        gate=base.load(folder/'SERVING_CHECK.json')
        if gate!=dict(passed=True,config_hash=plan['config_hash'],binary_supplied=False):
            raise ValueError('Missing exact passed serving check')
        for number,history in [(1,False),(2,True)]:
            request=base.load(folder/f'api/{number:03d}-probes-request.json')
            body=base.load(folder/f'api/{number:03d}-probes-response.json')['body']
            require_probe_command(parse_paper(body['choices'][0]['message']['content']))
            if (body['choices'][0]['finish_reason']!='stop' or
                request['payload']['messages']!=conversation(probe_messages(history))):
                raise ValueError('Passed serving probe differs from exact v2 fixture')
    pending=PREVIOUS/'serving/step5'
    err=base.load(pending/'api/001-probes-error.json')
    request=base.load(pending/'api/001-probes-request.json')
    if (err['stop_class']!='budget_time' or not err['usage_unknown'] or err['request_timeout_s']!=297
        or not request['episode_deadline_binding'] or list((pending/'api').glob('*-response.json'))
        or (pending/'SERVING_CHECK.json').exists()):
        raise ValueError('Different Step5 progress or failure; separate review required')
    return plan,summary,expected


def validated_review(*,check_root):
    review=base.sealed_plan(REVIEW_PATH)
    plan,summary,ledger=predecessor()
    base.verify_files(review['previous_files_sha256'])
    base.verify_files(review['source_sha256']);base.verify_files(review['archive_sha256'])
    original_claim=base.load(FOLDER/'ORIGINAL_CLEAN_ALLOWANCE.json')
    if (review['version']!='reviewed-budget-calibration-step5-timeout-v3' or review['previous']!=str(PREVIOUS)
        or review['plan_sha256']!=base.SHA(original.PLAN) or review['limits']!=original.LIMITS['Clean']
        or review['initial_api_ledger']!=ledger or review['prior_charged_s']!=summary['elapsed_s']+60
        or review['diagnostic_reserved_s']!=60 or review['retained_completed_episodes']!=0 or review['reuse_serving']!=['super','glm'] or review['probe_window_seconds']!=660
        or review['tier1_launch_authorized'] is not False or review['original_budget_reset'] is not False
        or original_claim['owner_output']!=str(PREVIOUS) or original_claim['status']!='failed'):
        raise ValueError('Unreviewed continuation scope or accounting change')
    if check_root and base.SHA(original.HOME/'CLEAN_ALLOWANCE.json')!=review['original_allowance_sha256']:
        raise ValueError('Clean allowance already moved; preserve current owner, no replay/reset')
    pacing=base.load(original.HOME/'SHARED_PACING.json')
    if pacing.get('in_flight'):
        raise ValueError('Unsettled provider pacing attempt; requires separate review')
    return review


def prepare_review():
    if REVIEW_PATH.exists(): return validated_review(check_root=True)
    plan,summary,ledger=predecessor()
    claim=base.load(original.HOME/'CLEAN_ALLOWANCE.json')
    if claim['owner_output']!=str(PREVIOUS) or claim['status']!='failed':
        raise ValueError('Unexpected current Clean owner')
    base.verify_files(claim['terminal_sha256'])
    base.verify_files(plan['protected_sha256']);base.verify_files(plan['archive_sha256'])
    build_claim=base.load(original.HOME/'BUILD_ALLOWANCE.json')
    if build_claim['status']!='completed': raise ValueError('Build not complete')
    built=Path(build_claim['owner_output'])
    base.verify_files(base.load(built/'BUILD_RECEIPT.json')['artifact_sha256'])
    pins={str(ROOT/f):base.SHA(ROOT/f) for f in FILES}
    FOLDER.mkdir(parents=True,exist_ok=True)
    saved=FOLDER/'ORIGINAL_CLEAN_ALLOWANCE.json'
    shutil.copyfile(original.HOME/'CLEAN_ALLOWANCE.json',saved)
    archive={str(saved):base.SHA(saved)}
    for name,sha in pins.items():
        target=FOLDER/'source'/Path(name).relative_to(ROOT)
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(name,target)
        archive[str(target)]=sha
    doc=ROOT/'docs/budget_calibration_step5_continuation_20261019.md'
    target=FOLDER/doc.name;shutil.copyfile(doc,target);archive[str(target)]=base.SHA(target)
    arch=ROOT/"PROMPTS (DON'T DELETE)/architecture.txt"
    target=FOLDER/'architecture.txt';shutil.copyfile(arch,target);archive[str(target)]=base.SHA(target)
    review=dict(version='reviewed-budget-calibration-step5-timeout-v3',previous=str(PREVIOUS),
        plan_sha256=base.SHA(original.PLAN),original_allowance_sha256=base.SHA(saved),
        previous_files_sha256={str(p):base.SHA(p) for p in PREVIOUS.rglob('*') if p.is_file()},
        source_sha256=pins,archive_sha256=archive,limits=copy.deepcopy(original.LIMITS['Clean']),
        prior_charged_s=summary['elapsed_s']+60,diagnostic_reserved_s=60,initial_api_ledger=ledger,
        retained_completed_episodes=0,reused_canonical_artifacts=360,phase='Clean',reuse_serving=['super','glm'],probe_window_seconds=660,
        reason='User requested investigation, diagnostic repair and reviewed continuation within saved remaining budget',
        only_change='Reuse passed Super/GLM probes; allow remaining Step5 probes660s total with unchanged300s per-request cap/retry policy. Task settings/manifest unchanged.',
        original_budget_reset=False,tier1_launch_authorized=False)
    base.SAVE(REVIEW_PATH,review);REVIEW_PATH.with_suffix('.sha256').write_text(base.SHA(REVIEW_PATH)+'\n')
    return validated_review(check_root=True)


if __name__=='__main__':
    r=prepare_review()
    print('Prepared reviewed continuation; prior charge:',r['prior_charged_s'],
        'remaining seconds:',r['limits']['seconds']-r['prior_charged_s'])
