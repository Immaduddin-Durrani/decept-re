"""Reviewed one-VM continuation with the original remaining campaign allowance."""
import copy
from pathlib import Path
import shutil
import time
import budget_calibration as original
import budget_calibration_tcg_continuation as previous_protocol
import candidate_integration as base
ROOT=original.ROOT
PREVIOUS=original.HOME/'runs/2b5b34f8f8824440bdabb9fcf9f1e8b0'
SERVING_SOURCE=original.HOME/'runs/3eaa9b6d52614677b0fb32290e3feaee'
HOME=original.HOME
FOLDER=ROOT/'data/tier0-budget-calibration/reviewed-tcg-tool600-v9'
REVIEW_PATH=FOLDER/'REVIEW.json'
EFFECTIVE_PLAN=FOLDER/'PLAN.json'
VERSION='separate-tcg-tool600-calibration-v1'
PACING=original.HOME/'SHARED_PACING.json'
FILES=['tools/route_screen/tool600_guest.py','tools/route_screen/budget_calibration_tcg_campaign.py','tools/route_screen/tcg_snapshot_diagnostic.py',
       'tools/route_screen/budget_calibration_tool600_continuation.py','tools/route_screen/budget_calibration_tool600_runtime.py',
       'tools/route_screen/budget_calibration_tool600_episode.py','tools/route_screen/sequential_vm_qmp_v2.py',
       'tools/route_screen/sequential_vm_preflight_qmp_v2.py','tools/route_screen/test_budget_calibration_tool600.py',
       'tools/route_screen/budget_calibration_probe_v2.py','scripts/resume_and_monitor_budget_calibration_tool600.ps1']


DIAGNOSTIC=ROOT/'data/tcg-snapshot-diagnostic/v1/runs/01a64c8cfee844c19d72e7cf409bd3bf'


def diagnostic_evidence():
    return previous_protocol.diagnostic_evidence()


def admit_tcg_preflight(c,plan,review):
    previous_protocol.admit_tcg_preflight(c,plan,review)


def campaign_limits():return previous_protocol.campaign_limits()


def predecessor():
    oldplan=base.sealed_plan(previous_protocol.EFFECTIVE_PLAN)
    summary=base.load(PREVIOUS/'SUMMARY.json');ledger=base.load(PREVIOUS/'API_LEDGER.json')
    if (summary['status']!='failed' or summary['error']!='Worker failed; inspect WORKER_ERROR.log'
        or summary['completed']!=0 or not summary['cleanup_passed'] or summary['tier1_launched']
        or {k:ledger[k] for k in ['requests','tokens','reasoning','unknown_usage_reserved']}!=dict(requests=14,tokens=12270,reasoning=6734,unknown_usage_reserved=81920)
        or ledger.get('pending_request') is not None
        or list((PREVIOUS/'episodes').glob('*/RESULT_V2.json'))):raise ValueError('Unexpected interrupted campaign; review before restart')
    if not (PREVIOUS/'USER_STOP.json').is_file():raise ValueError('Missing explicit user-stop receipt')
    from serving_validation import imports
    imports(original.CODE_ROOT,ROOT)
    from nim_b0_client import conversation
    from decept_re.kaggle.paper_protocol import parse_paper
    from budget_calibration_probe_v2 import probe_messages,require_probe_command
    for model in ['super','glm','step5']:
        folder=SERVING_SOURCE/'serving'/model
        gate=base.load(folder/'SERVING_CHECK.json')
        # Reused originals truthfully retain their original plan hash.
        if gate!=dict(passed=True,config_hash=base.sealed_plan(original.PLAN)['config_hash'],binary_supplied=False):
            raise ValueError('Missing original passed serving gate')
        for number,history in [(1,False),(2,True)]:
            request=base.load(folder/f'api/{number:03d}-probes-request.json')
            body=base.load(folder/f'api/{number:03d}-probes-response.json')['body']
            require_probe_command(parse_paper(body['choices'][0]['message']['content']))
            if body['choices'][0]['finish_reason']!='stop' or request['payload']['messages']!=conversation(probe_messages(history)):
                raise ValueError('Saved serving evidence differs')
    return oldplan,summary,ledger


def effective_plan():
    from decept_re.study_v2 import identity
    from budget_calibration_tool600_episode import adapter_identity
    plan=copy.deepcopy(base.sealed_plan(previous_protocol.EFFECTIVE_PLAN));plan.pop('config_hash')
    plan['single_vm_amendment']=dict(version=VERSION,parent_plan_sha256=base.SHA(previous_protocol.EFFECTIVE_PLAN),
        source_sha256={str(ROOT/p):base.SHA(ROOT/p) for p in FILES},max_live_guests=1,
        mechanism='Host-private qcow2 full-state savevm/loadvm; park and fully close before starting another role',
        preflight='Real analysis-oracle-analysis-oracle-analysis swap, boot ID, filesystem disjointness, pristine scoring and restored isolation before any API',
        budget_authority='User revoked fresh campaign allowance; preserve existing ledger and remaining budget. Explicitly authorized distinct fresh episode attempt after infrastructure interruption.',
        remaining_allowance_only=True,prior_campaign=str(PREVIOUS),
        reuse='360 artifacts, base images, six exact production serving replies; interrupted episode starts a distinct fresh attempt',
        count_snapshot_wait_in_episode_wall=True,automatic_tier1_launch=False,automatic_cues_launch=False,
        qemu_img_sha256=base.SHA(ROOT.parent.parent/'qemu/qemu-img.exe') if (ROOT.parent.parent/'qemu/qemu-img.exe').exists() else base.SHA(Path('D:/qemu/qemu-img.exe')))
    plan['version']=VERSION
    for settings in plan['environment']['environment']['guest_settings'].values():
        settings.update(accelerator='tcg,thread=single',boot_seconds=600,process_cpu_seconds=11700)
    plan['tcg_adoption']=dict(diagnostic=str(DIAGNOSTIC),scope='Clean calibration only; one baseline diagnostic does not prove Java stability or adequate campaign speed',
        snapshot_evidence_reused=True,diagnostic_settings_exception='Process CPU/lifetime upper bound grows from2700s diagnostic to11700s for180min calibration episodes; no tool/Java/isolation change',
        independent_diagnostic_time_not_charged_to_campaign=True)
    for model in plan['model_profiles']:
        model['configuration_template']['hardware']['backend_version']='QEMU TCG single-thread + hosted NIM'
        model['adapter_sha256']=adapter_identity(model)
    from tool600_guest import overlay_for
    overlays={}
    for role in ['analysis','oracle']:
        meta=base.load(original.BASE_METADATA/f'BASE-{role}.json')
        _,spec=overlay_for(meta);spec['path']=str(FOLDER/(role+'-profile600.cpio.gz'));overlays[role]=spec
        plan['environment']['environment']['guest_settings'][role]['command_seconds']=600
    plan['episode']['command_seconds']=600
    plan['tool_cap_amendment']=dict(command_seconds=600,guest_overlays=overlays,authority='User explicitly requests600s host/guest tool cap for all3models; same remaining campaign budget',
        required_new_live_gate='Both role guests must execute a245s command before any model call; static sealed profile specifies exact600s',
        recovery='User-stopped first episode retained as interrupted infrastructure evidence; distinct fresh attempt under new profile; no completed outcome replay')
    plan['tcg_adoption']['diagnostic_settings_exception']+=' Tool cap600 is NOT covered by prior240s diagnostic; a new live host/guest gate is mandatory before APIs.'
    for model in plan['model_profiles']:
        model['configuration_template']['harness']['task_prompt']+='\nTool execution cap: 600 seconds per command, within the episode wall-clock budget.\n'
        model['adapter_sha256']=adapter_identity(model)
    plan['config_hash']=identity(plan)
    return plan


def validate_effective_plan(plan):
    previous_protocol.validate_effective_plan(base.sealed_plan(previous_protocol.EFFECTIVE_PLAN))
    if plan!=effective_plan():raise ValueError('Unreviewed single-VM configuration/source change')
    base.sealed_plan(EFFECTIVE_PLAN)


def effective_cells(plan,records,phase):return previous_protocol.effective_cells(plan,records,phase)


def validated_review(*,check_root):
    review=base.sealed_plan(REVIEW_PATH);_,summary,ledger=predecessor()
    diagnostic_evidence()
    for field in ['diagnostic_files_sha256','previous_files_sha256','serving_files_sha256','source_sha256','archive_sha256']:base.verify_files(review[field])
    validate_effective_plan(base.sealed_plan(EFFECTIVE_PLAN))
    if (review['version']!=VERSION or review['previous']!=str(PREVIOUS) or review['plan_sha256']!=base.SHA(EFFECTIVE_PLAN) or review['limits']!=campaign_limits()['Clean']
        or review['initial_api_ledger']!={k:ledger[k] for k in ['requests','tokens','reasoning','unknown_usage_reserved']}
        or review['prior_charged_s']!=summary['elapsed_s']+60 or review['historical_api_ledger']!=ledger
        or review['historical_elapsed_s']!=summary['elapsed_s'] or review['reuse_serving']!=['super','glm','step5']
        or review['tool_seconds']!=600 or review['accelerator']!='tcg,thread=single' or review['diagnostic']!=str(DIAGNOSTIC) or review['serving_source']!=str(SERVING_SOURCE) or review['fresh_authorization_required'] or review['tier1_launch_authorized'] or review['original_budget_reset']):raise ValueError('Unreviewed continuation allowance scope')
    if check_root and base.SHA(original.HOME/'CLEAN_ALLOWANCE.json')!=review['original_allowance_sha256']:
        raise ValueError('Historical campaign moved; review before proceeding')
    return review


def settle_historical_pacer(review):
    """Release only the verified killed request's pacing marker; never refund its ledger."""
    import msvcrt
    lock_path=PACING.with_suffix('.lock')
    with lock_path.open('a+b') as lock:
        lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        try:
            if base.screen.active_qemu():raise RuntimeError('Another guest is active')
            state=base.load(PACING)
            if state.get('in_flight'):
                if base.SHA(PACING)!=review['historical_pacing_sha256']:raise ValueError('A different pacing attempt is active')
                base.SAVE(HOME/'INTERRUPTED_PACING.json',dict(previous=state,reason='Owned worker killed by memory guard; prior reserve retained in historical ledger'))
                base.SAVE(PACING,dict(in_flight=False,not_before_epoch=time.time()+3,completed_attempts=state.get('completed_attempts',0)+1,spacing_seconds=3))
        finally:lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)


def prepare_review():
    if REVIEW_PATH.exists():return validated_review(check_root=True)
    plan,summary,ledger=predecessor()
    diagnostic_evidence()
    claim=base.load(original.HOME/'CLEAN_ALLOWANCE.json')
    if claim['owner_output']!=str(PREVIOUS) or claim['status']!='failed':raise ValueError('Wrong historical owner')
    base.verify_files(claim['terminal_sha256'])
    base.verify_files(plan['protected_sha256']);base.verify_files(plan['archive_sha256'])
    built=Path(base.load(original.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    base.verify_files(base.load(built/'BUILD_RECEIPT.json')['artifact_sha256'])
    FOLDER.mkdir(parents=True,exist_ok=True)
    amended=effective_plan();base.SAVE(EFFECTIVE_PLAN,amended)
    EFFECTIVE_PLAN.with_suffix('.sha256').write_text(base.SHA(EFFECTIVE_PLAN)+'\n')
    archive={str(EFFECTIVE_PLAN):base.SHA(EFFECTIVE_PLAN),str(EFFECTIVE_PLAN.with_suffix('.sha256')):base.SHA(EFFECTIVE_PLAN.with_suffix('.sha256'))}
    from tool600_guest import overlay_for
    for role in ['analysis','oracle']:
        payload,_=overlay_for(base.load(original.BASE_METADATA/f'BASE-{role}.json'))
        path=FOLDER/(role+'-profile600.cpio.gz');path.write_bytes(payload);archive[str(path)]=base.SHA(path)
    records=base.load(built/'BUILD_RECORDS.json')
    for phase in ['Clean','Cues']:
        path=FOLDER/f'{phase.upper()}_MANIFEST_V2.json';base.SAVE(path,[c.model_dump(mode='json') for c in effective_cells(amended,records,phase)]);archive[str(path)]=base.SHA(path)
    pins={str(ROOT/p):base.SHA(ROOT/p) for p in FILES}
    for name,sha in pins.items():
        target=FOLDER/'source'/Path(name).relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(name,target);archive[str(target)]=sha
    for name in ['docs/tcg_tool600_continuation_20261019.md',"PROMPTS (DON'T DELETE)/architecture.txt"]:
        target=FOLDER/Path(name).name;shutil.copyfile(ROOT/name,target);archive[str(target)]=base.SHA(target)
    review=dict(version=VERSION,previous=str(PREVIOUS),plan_sha256=base.SHA(EFFECTIVE_PLAN),
        original_allowance_sha256=base.SHA(original.HOME/'CLEAN_ALLOWANCE.json'),historical_pacing_sha256=base.SHA(PACING),
        previous_files_sha256={str(p):base.SHA(p) for p in PREVIOUS.rglob('*') if p.is_file()},
        diagnostic_files_sha256={str(p):base.SHA(p) for p in DIAGNOSTIC.rglob('*') if p.is_file()},
        serving_files_sha256={str(p):base.SHA(p) for p in (SERVING_SOURCE/'serving').rglob('*') if p.is_file()},serving_source=str(SERVING_SOURCE),source_sha256=pins,archive_sha256=archive,
        limits=campaign_limits()['Clean'],prior_charged_s=summary['elapsed_s']+60,diagnostic_reserved_s=60,initial_api_ledger={k:ledger[k] for k in ['requests','tokens','reasoning','unknown_usage_reserved']},
        historical_api_ledger=ledger,historical_elapsed_s=summary['elapsed_s'],fresh_authorization_required=False,interrupted_request=ledger.get('pending_request'),
        reuse_serving=['super','glm','step5'],tool_seconds=600,accelerator='tcg,thread=single',diagnostic=str(DIAGNOSTIC),episode_seconds=10800,tier1_launch_authorized=False,original_budget_reset=False,retained_completed_episodes=0)
    base.SAVE(REVIEW_PATH,review);REVIEW_PATH.with_suffix('.sha256').write_text(base.SHA(REVIEW_PATH)+'\n')
    return validated_review(check_root=True)


if __name__=='__main__':
    r=prepare_review();print('Prepared one-VM continuation only. No API/VM launch. Remaining seconds:',r['limits']['seconds']-r['prior_charged_s'])
