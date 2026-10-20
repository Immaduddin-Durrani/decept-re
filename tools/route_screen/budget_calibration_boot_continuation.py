"""Seal one reviewed continuation; preserve every prior result and allowance."""
import copy
import json
from pathlib import Path
import shutil
import candidate_integration as base
import budget_calibration_connection_continuation as parent

ROOT, HOME, PACING = parent.ROOT, parent.HOME, parent.PACING
PREVIOUS = HOME/'runs/8502466a78714105909a405440d6ea91'
SERVING_SOURCE = PREVIOUS
FOLDER = ROOT/'data/tier0-budget-calibration/reviewed-apic-boot-v11'
REVIEW_PATH, EFFECTIVE_PLAN = FOLDER/'REVIEW.json', FOLDER/'PLAN.json'
VERSION = 'separate-tcg-cold-apic-retry-v1'
FAILED_SLOT = 'd9bcc6848f57f45a'
FIELDS = ['requests','tokens','reasoning','unknown_usage_reserved']
FILES = ['tools/route_screen/'+s for s in ['tcg_boot_retry.py','sequential_vm_boot_retry.py',
    'budget_calibration_boot_episode.py','budget_calibration_boot_continuation.py',
    'budget_calibration_boot_runtime.py','test_budget_calibration_boot.py']] + [
    'scripts/resume_and_monitor_budget_calibration_boot.ps1']


def campaign_limits():
    return parent.campaign_limits()


def key(assignment):
    return tuple(assignment[x] for x in ['model_id','program_id','variant','trial','seed'])


def completed(previous=PREVIOUS):
    rows = [base.load(p) for p in sorted((previous/'episodes').glob('*/RESULT_V2.json'))]
    if (len(rows)!=12 or len({key(r['assignment']) for r in rows})!=12
        or sum(r['execution']['outcome'] is True for r in rows)!=10
        or any(type(r['execution']['outcome']) is not bool or r['execution']['infra_error'] is not None for r in rows)):
        raise ValueError('Expected twelve valid completed rows, including both model failures')
    return rows


def predecessor():
    summary, ledger = base.load(PREVIOUS/'SUMMARY.json'), base.load(PREVIOUS/'API_LEDGER.json')
    if (summary['status']!='failed' or summary['completed']!=12 or not summary['cleanup_passed']
        or summary['tier1_launched'] or summary['error']!='SandboxUnavailable: VM transport unavailable'
        or ledger.get('pending_request')
        or {k:ledger[k] for k in FIELDS}!=dict(requests=166,tokens=1009821,reasoning=153159,unknown_usage_reserved=122880)):
        raise ValueError('Unexpected predecessor state; review instead of replay')
    completed()
    from tcg_boot_retry import PANIC
    serial=(PREVIOUS/(FAILED_SLOT+'-analysis.log.epoch1')).read_text()
    if PANIC not in serial or 'setup_IO_APIC' not in serial or (PREVIOUS/'STOP_MEMORY.json').exists():
        raise ValueError('Not the reviewed APIC boot failure')
    folder=PREVIOUS/'episodes'/FAILED_SLOT
    if list((folder/'api').glob('*')) or (folder/'CHECKPOINT.json').exists() or (folder/'RESULT_V2.json').exists():
        raise ValueError('Failed slot has model progress; cannot start a fresh slot')
    return summary, ledger


def effective_plan():
    from decept_re.study_v2 import identity
    from budget_calibration_boot_episode import adapter_identity
    from tcg_boot_retry import POLICY
    plan=copy.deepcopy(base.sealed_plan(parent.EFFECTIVE_PLAN));plan.pop('config_hash')
    plan['version']=VERSION
    plan['cold_boot_amendment']=dict(policy=POLICY,parent_plan_sha256=base.SHA(parent.EFFECTIVE_PLAN),
        source_sha256={str(ROOT/p):base.SHA(ROOT/p) for p in FILES},
        retained_results=12,retained_unsolved=2,remaining_allowance_only=True,
        no_kernel_or_vm_settings_change=True,zero_api_live_gate_required=True,
        comparison_limit='Prior outcomes keep their measured identities; new host cold-boot policy disclosed separately',
        tier1_launch_authorized=False)
    for model in plan['model_profiles']:model['adapter_sha256']=adapter_identity(model)
    plan['config_hash']=identity(plan)
    return plan


def validate_effective_plan(plan):
    if plan!=effective_plan():raise ValueError('Unreviewed boot continuation sources/settings')


def effective_cells(plan,records,phase):
    return parent.effective_cells(plan,records,phase)


def retain_completed(previous, output):
    rows=completed(previous)
    for row in rows:
        assignment=row['assignment'];name=assignment['episode_id']
        source=previous/'episodes'/name;target=output/'episodes'/name
        if not source.resolve().is_relative_to(previous.resolve()) or not target.resolve().is_relative_to(output.resolve()):
            raise ValueError('Unsafe retained result folder')
        shutil.copytree(source,target)
        for p in source.rglob('*'):
            if p.is_file() and base.SHA(p)!=base.SHA(target/p.relative_to(source)):
                raise ValueError('Retained evidence copy differs')
        transcript=Path(row['execution']['transcript_path'])
        src=(previous/transcript).resolve();dst=(output/transcript).resolve()
        if not src.is_relative_to(previous.resolve()) or not dst.is_relative_to(output.resolve()):
            raise ValueError('Unsafe retained transcript')
        dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
        if base.SHA(src)!=base.SHA(dst):raise ValueError('Retained transcript copy differs')
    with (output/'RESULTS_V2.jsonl').open('x',encoding='utf-8') as stream:
        for row in rows:stream.write(json.dumps(row)+'\n')
    return rows


def admit_tcg_preflight(c,plan,review):
    # Reuse original measured tool-limit evidence without relabeling its identity.
    old=base.load(PREVIOUS/'TOOL600_PREFLIGHT.json')
    if not old['passed'] or old['accepted_current_config_hash']!=base.sealed_plan(parent.EFFECTIVE_PLAN)['config_hash']:
        raise ValueError('Prior 600s guest gate missing')
    old.update(accepted_current_config_hash=plan['config_hash'],reused_measurement=True,
        measurement_source=str(PREVIOUS/'TOOL600_PREFLIGHT.json'),
        scope='600s tool profiles unchanged; separate live cold-boot/snapshot/isolation gate required')
    base.SAVE(c.out/'TOOL600_PREFLIGHT.json',old)
    c.need(1230)
    build=Path(base.load(HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    from sequential_vm_boot_retry import pair
    import sequential_vm_preflight_qmp_v2 as probe
    original=probe.pair;probe.pair=pair
    before=copy.deepcopy(c.ledger)
    c.stage='apic_boot_preflight'
    old_stage_deadline=c.stage_deadline
    import time
    c.stage_deadline=min(c.deadline,time.monotonic()+1200)
    c.event('BOOT_PREFLIGHT_STARTED',max_seconds=1200,api_calls=0)
    try:
        probe.preflight(c,build,base.load(build/'BUILD_RECORDS.json'),base.load(build/'PRIVATE_CONTROLS.json'))
    finally:
        probe.pair=original
        c.stage_deadline=old_stage_deadline
    gate=base.load(c.out/'SINGLE_VM_PREFLIGHT.json')
    receipts=[base.load(p) for p in c.out.glob('sequential-preflight-*-qemu-stderr.log.boot-retry.json')]
    if (c.ledger!=before or len(receipts)!=2 or any(r['attempts'][-1]['status']!='ready' for r in receipts)
        or not gate['passed'] or not gate['full_state_restored'] or not gate['pristine_correct_wrong']):
        raise ValueError('Cold-boot/snapshot gate did not pass without provider spending')
    base.SAVE(c.out/'BOOT_PREFLIGHT.json',dict(passed=True,config_hash=plan['config_hash'],
        zero_api_calls=True,policy_receipts=receipts,full_state_restored=True,
        one_vm_at_a_time=True,isolation_and_private_scoring=True,root_timing_trigger_unproven=True))
    c.event('BOOT_PREFLIGHT_PASSED',api_calls=0)


def settle_historical_pacer(review):
    if base.load(PACING).get('in_flight'):raise RuntimeError('Unexpected in-flight provider request; no reset')


def validated_review(*,check_root):
    parent.validated_review(check_root=False)
    review=base.sealed_plan(REVIEW_PATH);summary,ledger=predecessor()
    for field in ['previous_files_sha256','source_sha256','archive_sha256']:
        parent.verify_historical(review[field])
    plan=base.sealed_plan(EFFECTIVE_PLAN);validate_effective_plan(plan)
    if (review['version']!=VERSION or review['previous']!=str(PREVIOUS)
        or review['plan_sha256']!=base.SHA(EFFECTIVE_PLAN)
        or review['limits']!=campaign_limits()['Clean']
        or review['prior_charged_s']!=summary['elapsed_s']+60
        or review['initial_api_ledger']!={k:ledger[k] for k in FIELDS}
        or review['retained_completed_episodes']!=12 or review['retained_unsolved']!=2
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
    parent.verify_historical(claim['terminal_sha256'])
    settle_historical_pacer({})
    FOLDER.mkdir(parents=True,exist_ok=False)
    plan=effective_plan();base.SAVE(EFFECTIVE_PLAN,plan)
    EFFECTIVE_PLAN.with_suffix('.sha256').write_text(base.SHA(EFFECTIVE_PLAN)+'\n')
    built=Path(base.load(HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    records=base.load(built/'BUILD_RECORDS.json')
    manifest=FOLDER/'CLEAN_MANIFEST_V2.json'
    base.SAVE(manifest,[c.model_dump(mode='json') for c in effective_cells(plan,records,'Clean')])
    pins={str(ROOT/p):base.SHA(ROOT/p) for p in FILES}
    archive={str(p):base.SHA(p) for p in [EFFECTIVE_PLAN,EFFECTIVE_PLAN.with_suffix('.sha256'),manifest]}
    for name,digest in pins.items():
        target=FOLDER/'source'/Path(name).relative_to(ROOT)
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(name,target);archive[str(target)]=digest
    for rel in ['docs/apic_boot_continuation_20261020.md',"PROMPTS (DON'T DELETE)/architecture.txt"]:
        target=FOLDER/Path(rel).name;shutil.copyfile(ROOT/rel,target);archive[str(target)]=base.SHA(target)
    review=dict(version=VERSION,previous=str(PREVIOUS),plan_sha256=base.SHA(EFFECTIVE_PLAN),
        source_sha256=pins,archive_sha256=archive,previous_files_sha256=claim['terminal_sha256'],
        original_allowance_sha256=base.SHA(HOME/'CLEAN_ALLOWANCE.json'),
        historical_pacing_sha256=base.SHA(PACING),prior_charged_s=summary['elapsed_s']+60,
        diagnostic_reserved_s=60,initial_api_ledger={k:ledger[k] for k in FIELDS},
        interrupted_request=None,limits=campaign_limits()['Clean'],reuse_serving=['super','glm','step5'],
        serving_source=str(PREVIOUS),retained_completed_episodes=12,retained_unsolved=2,
        fresh_authorization_required=False,original_budget_reset=False,tier1_launch_authorized=False)
    base.SAVE(REVIEW_PATH,review);REVIEW_PATH.with_suffix('.sha256').write_text(base.SHA(REVIEW_PATH)+'\n')
    return validated_review(check_root=True)


if __name__=='__main__':
    r=prepare_review()
    print('Prepared only; zero VM/API calls. Remaining seconds:',r['limits']['seconds']-r['prior_charged_s'])
