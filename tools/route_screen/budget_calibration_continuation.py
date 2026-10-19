"""Admit only the reviewed diagnostic failure; retain original Clean allowance."""

import copy
from pathlib import Path
import shutil

import budget_calibration as original
import candidate_integration as base

ROOT=original.ROOT
PREVIOUS=original.HOME/'runs/7156bf69df914feda0ed44d490e215fc'
FOLDER=ROOT/'data/tier0-budget-calibration/reviewed-simple-probe-v2'
REVIEW_PATH=FOLDER/'REVIEW.json'
FILES=['tools/route_screen/budget_calibration_continuation.py',
    'tools/route_screen/budget_calibration_resume_runtime.py',
    'tools/route_screen/budget_calibration_probe_v2.py',
    'tools/route_screen/test_budget_calibration_continuation.py',
    'scripts/resume_and_monitor_budget_calibration.ps1']


def predecessor():
    plan=base.sealed_plan(original.PLAN)
    summary=base.load(PREVIOUS/'SUMMARY.json')
    ledger=base.load(PREVIOUS/'API_LEDGER.json')
    expected=dict(requests=1,tokens=6892,reasoning=6322,unknown_usage_reserved=0)
    if (summary['status']!='failed' or summary['error']!='ValueError: Live simple/history command probe failed'
        or summary['completed']!=0 or not summary['cleanup_passed'] or summary['tier1_launched']
        or summary['limits']!=original.LIMITS['Clean'] or ledger.get('pending_request')
        or {k:ledger[k] for k in expected}!=expected or summary['config_hash']!=plan['config_hash']
        or list((PREVIOUS/'episodes').glob('*/RESULT_V2.json')) or list((PREVIOUS/'serving').glob('*/SERVING_CHECK.json'))):
        raise ValueError('Predecessor differs from the specifically reviewed one-request diagnostic failure')
    # Saved wire is valid JSON whose command prints JSON instead of printf probe.
    original.base.dependencies(original.CODE_ROOT)
    from decept_re.kaggle.paper_protocol import parse_paper
    body=base.load(PREVIOUS/'serving/super/api/001-probes-response.json')['body']
    calls=parse_paper(body['choices'][0]['message']['content'])
    if (body['choices'][0]['finish_reason']!='stop' or len(calls)!=1
        or calls[0].arguments['command']=='printf probe' or 'printf probe' not in calls[0].arguments['command']
        or body['usage']['total_tokens']!=6892):
        raise ValueError('Different response failure; no generic recovery permission')
    return plan,summary,expected


def validated_review(*,check_root):
    review=base.sealed_plan(REVIEW_PATH)
    plan,summary,ledger=predecessor()
    base.verify_files(review['previous_files_sha256'])
    base.verify_files(review['source_sha256']);base.verify_files(review['archive_sha256'])
    original_claim=base.load(FOLDER/'ORIGINAL_CLEAN_ALLOWANCE.json')
    if (review['version']!='reviewed-budget-calibration-probe-v2' or review['previous']!=str(PREVIOUS)
        or review['plan_sha256']!=base.SHA(original.PLAN) or review['limits']!=original.LIMITS['Clean']
        or review['initial_api_ledger']!=ledger or review['prior_charged_s']!=summary['elapsed_s']+60
        or review['diagnostic_reserved_s']!=60 or review['retained_completed_episodes']!=0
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
    built=original.verified_phase_output('Build')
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
    doc=ROOT/'docs/budget_calibration_probe_continuation_20261019.md'
    target=FOLDER/doc.name;shutil.copyfile(doc,target);archive[str(target)]=base.SHA(target)
    arch=ROOT/"PROMPTS (DON'T DELETE)/architecture.txt"
    target=FOLDER/'architecture.txt';shutil.copyfile(arch,target);archive[str(target)]=base.SHA(target)
    review=dict(version='reviewed-budget-calibration-probe-v2',previous=str(PREVIOUS),
        plan_sha256=base.SHA(original.PLAN),original_allowance_sha256=base.SHA(saved),
        previous_files_sha256={str(p):base.SHA(p) for p in PREVIOUS.rglob('*') if p.is_file()},
        source_sha256=pins,archive_sha256=archive,limits=copy.deepcopy(original.LIMITS['Clean']),
        prior_charged_s=summary['elapsed_s']+60,diagnostic_reserved_s=60,initial_api_ledger=ledger,
        retained_completed_episodes=0,reused_canonical_artifacts=360,phase='Clean',
        reason='User requested investigation, diagnostic repair and reviewed continuation within saved remaining budget',
        only_change='Diagnostic messages for all models; strict printf probe oracle retained. Actual task harness/settings/manifest unchanged.',
        original_budget_reset=False,tier1_launch_authorized=False)
    base.SAVE(REVIEW_PATH,review);REVIEW_PATH.with_suffix('.sha256').write_text(base.SHA(REVIEW_PATH)+'\n')
    return validated_review(check_root=True)


if __name__=='__main__':
    r=prepare_review()
    print('Prepared reviewed continuation; prior charge:',r['prior_charged_s'],
        'remaining seconds:',r['limits']['seconds']-r['prior_charged_s'])
