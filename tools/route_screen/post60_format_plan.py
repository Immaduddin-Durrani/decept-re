"""Separate post-60 diagnostics. Preparing never starts inference or a VM."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import time
from contextlib import contextmanager
import candidate_integration as base
import budget_calibration_super35_continuation as parent

ROOT, CODE_ROOT = parent.ROOT, __import__('tier1_freeze').CODE_ROOT
ORIGINAL_HOME = parent.HOME
SOURCE = ORIGINAL_HOME/'runs/c152f16fe6524e55bb74ab5382a95c85'
HOME = ROOT/'data/post60-format-diagnostics/v1'
FOLDER = HOME/'reviewed-v1'
REVIEW_PATH, EFFECTIVE_PLAN = FOLDER/'REVIEW.json', FOLDER/'PLAN.json'
PACING = HOME/'SHARED_PACING.json'
VERSION = 'separate-post60-format540-v1'
EXPECTED = {'06b26b54483a9551','c349a9c5b8da5e21','43526f913acd71bc','623423e095faffe0'}
RELATED = 'c80e68ad8b049c14'
BOUNDS = dict(seconds=72000,max_requests=984,max_api_tokens=6000000,episodes=5)
FILES = ['tools/route_screen/'+n for n in ['post60_format_plan.py','post60_format_runtime.py',
    'post60_format_episode.py','diagnostic_retry540.py','test_post60_format.py']]+[
    'scripts/run_and_monitor_post60_format_diagnostics.ps1',
    'scripts/prepare_post60_format_diagnostics.ps1',
    'scripts/watch_post60_format_diagnostics.ps1']


def key(a):
    return tuple(a[n] for n in ['model_id','program_id','variant','trial','seed'])


def source_state():
    claim=base.load(ORIGINAL_HOME/'CLEAN_ALLOWANCE.json')
    summary=base.load(SOURCE/'SUMMARY.json')
    rows=[json.loads(s) for s in (SOURCE/'RESULTS_V2.jsonl').read_text().splitlines() if s.strip()]
    if (claim['owner_output']!=str(SOURCE) or claim['status']!='completed'
        or summary['status']!='completed_separate_calibration_review_required'
        or summary['completed']!=60 or not summary['cleanup_passed']
        or summary['tier1_launched'] or len(rows)!=60 or len({key(r['assignment']) for r in rows})!=60):
        raise ValueError('All60 must be terminal with passed cleanup before diagnostics')
    failures={r['assignment']['episode_id'] for r in rows if r['execution']['termination_reason']=='model_format_error_limit'}
    if failures!=EXPECTED:raise ValueError('Final format-failure set differs; re-review manifest')
    related=next(r for r in rows if r['assignment']['episode_id']==RELATED)
    path=SOURCE/'episodes'/RELATED/'api'/('013-'+RELATED+'-response.json')
    body=base.load(path);body=body.get('body',body)
    choice=body['choices'][0]
    if related['execution']['outcome'] is not None or choice['finish_reason']!='length' or choice['message'].get('content'):
        raise ValueError('Related legacy empty-final infrastructure evidence changed')
    return claim,summary,rows


def effective_plan():
    from decept_re.study_v2 import identity
    from post60_format_episode import adapter_identity
    _,summary,rows=source_state()
    old=base.sealed_plan(parent.EFFECTIVE_PLAN)
    plan=copy.deepcopy(old);plan.pop('config_hash');plan['version']=VERSION
    targets=sorted([r for r in rows if r['assignment']['episode_id'] in EXPECTED|{RELATED}],
                   key=lambda r:(r['assignment']['episode_id']==RELATED,r['assignment']['model_id'],r['assignment']['program_id']))
    for model in plan['model_profiles']:
        model['configuration_template']['harness']['max_format_repairs']=48
        model['adapter_sha256']=adapter_identity(model)
    plan['post60_format_diagnostics']=dict(source=str(SOURCE),original_records=60,
        original_outcomes_preserved=True,original_ledger_unchanged=True,targets=[r['assignment'] for r in targets],
        original_selected_results=[dict(assignment=r['assignment'],execution=r['execution']) for r in targets],
        scope='Targeted exploratory scaffold diagnostics; no substitution in original60 or confirmatory model ranking',
        bounds=BOUNDS,request_timeout_s=540,max_provider_retries=3,max_total_attempts=4,
        format_policy='No independent format cutoff:48model turns total including every malformed/correction response',
        episode_limits=dict(turns=48,wall_s=10800,tokens=1100000,generation_tokens=8192,context_tokens=20480,submissions=3),
        same_prompt=True,same_binaries_and_seeds=True,start_from_turn=1,
        transports='Step5 streaming; GLM/Super3.5 nonstreaming unchanged',
        unrelated48turn_failures_excluded=True,related_legacy_na_included_separately=RELATED,
        causal_limit='Both timeout/retry and repair policy differ; not an isolated repair-policy effect',
        original_remaining_campaign_s=summary['residual_s'],original_remaining_is_not_reissued=True,
        tier1_launch_authorized=False,source_sha256={str(ROOT/p):base.SHA(ROOT/p) for p in FILES})
    plan['config_hash']=identity(plan)
    return plan


def effective_cells(plan,records,phase):
    from decept_re.schemas import episode_id
    from decept_re.study_v2 import StudyCell
    if phase!='Clean':raise ValueError('Diagnostic phase only')
    result=[]
    for original in plan['post60_format_diagnostics']['targets']:
        a=copy.deepcopy(original);a['config_hash']=plan['config_hash']
        a['episode_id']=episode_id(plan['config_hash'],a['model_id'],a['program_id'],a['variant'],a['trial'],a['seed'])
        result.append(StudyCell.model_validate(a))
    if len(result)!=5 or len({key(c.model_dump()) for c in result})!=5:raise ValueError('Wrong diagnostic allocation')
    return result


def validated_review(*,check_root=False):
    r=base.sealed_plan(REVIEW_PATH);plan=base.sealed_plan(EFFECTIVE_PLAN)
    source_state()
    if r['version']!=VERSION or r['plan_sha256']!=base.SHA(EFFECTIVE_PLAN) or r['limits']!=BOUNDS:
        raise ValueError('Wrong sealed diagnostic scope')
    base.verify_files(r['source_sha256'])
    base.verify_files(r['archive_sha256'])
    if plan!=effective_plan():raise ValueError('Diagnostic settings changed')
    if base.SHA(ORIGINAL_HOME/'CLEAN_ALLOWANCE.json')!=r['original_claim_sha256']:
        raise ValueError('Original campaign changed; review before diagnostics')
    if check_root and (HOME/'CLEAN_ALLOWANCE.json').exists():raise ValueError('Diagnostic allowance already claimed; no replay')
    return r


def prepare():
    if REVIEW_PATH.exists():return validated_review()
    claim,summary,rows=source_state()
    FOLDER.mkdir(parents=True,exist_ok=False)
    plan=effective_plan();base.SAVE(EFFECTIVE_PLAN,plan)
    EFFECTIVE_PLAN.with_suffix('.sha256').write_text(base.SHA(EFFECTIVE_PLAN)+'\n')
    build=Path(base.load(ORIGINAL_HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    manifest=FOLDER/'CLEAN_MANIFEST_V2.json'
    base.SAVE(manifest,[c.model_dump(mode='json') for c in effective_cells(plan,base.load(build/'BUILD_RECORDS.json'),'Clean')])
    pins={str(ROOT/p):base.SHA(ROOT/p) for p in FILES}
    pins[str(manifest)]=base.SHA(manifest)
    archive={str(p):base.SHA(p) for p in [EFFECTIVE_PLAN,EFFECTIVE_PLAN.with_suffix('.sha256'),manifest]}
    for name in FILES:
        target=FOLDER/'source'/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,target)
        archive[str(target)]=pins[str(ROOT/name)]
    r=dict(version=VERSION,plan_sha256=base.SHA(EFFECTIVE_PLAN),limits=BOUNDS,
        original_claim_sha256=base.SHA(ORIGINAL_HOME/'CLEAN_ALLOWANCE.json'),source_sha256=pins,archive_sha256=archive,
        source=str(SOURCE),reuse_serving=[],serving_source=str(SOURCE),prior_charged_s=0,
        initial_api_ledger=dict(requests=0,tokens=0,reasoning=0,unknown_usage_reserved=0),
        separate_allowance=True,original_results_replaced=False,tier1_launch_authorized=False,
        original_outcome_counts={str(v):sum(r['execution']['outcome'] is v for r in rows) for v in [True,False,None]})
    base.SAVE(REVIEW_PATH,r);REVIEW_PATH.with_suffix('.sha256').write_text(base.SHA(REVIEW_PATH)+'\n')
    return validated_review()


@contextmanager
def once_per_launch_hashes(event):
    """Full content verification once per file during this verification stage only.

    Cache is process-local, never persisted or reused on another launch. Changed
    file metadata forces re-reading; frozen evidence must remain unmodified.
    """
    original=base.SHA;cache={};count=0;byte_count=0;last=time.monotonic()
    def digest(path):
        nonlocal count,byte_count,last
        path=Path(path).resolve();before=path.stat()
        signature=(before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)
        if path in cache and cache[path][0]==signature:return cache[path][1]
        h=hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda:stream.read(1024**2),b''):
                h.update(block);byte_count+=len(block)
                if time.monotonic()-last>=10:
                    event('HASH_PROGRESS',files_verified=count,bytes_read=byte_count);last=time.monotonic()
        after=path.stat()
        if signature!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns):
            raise ValueError('Evidence changed while hashing')
        value=h.hexdigest();cache[path]=(signature,value);count+=1
        return value
    base.SHA=digest
    try:
        yield
        event('HISTORICAL_VERIFICATION_PASSED',files_verified=count,bytes_read=byte_count)
    finally:base.SHA=original


def verify_once(c,plan):
    import budget_calibration_super35_runtime as old_runtime
    claim,_,_=source_state()
    with once_per_launch_hashes(c.event):
        validated_review()
        parent.validated_review(check_root=False)
        old_runtime.verify(base.sealed_plan(parent.EFFECTIVE_PLAN),full_parent=True)
        base.verify_files(claim['terminal_sha256'])
        build_claim=base.load(ORIGINAL_HOME/'BUILD_ALLOWANCE.json')
        base.verify_files(build_claim['terminal_sha256'])
        built=Path(build_claim['owner_output'])
        base.verify_files(base.load(built/'BUILD_RECEIPT.json')['artifact_sha256'])
    base.SAVE(c.out/'RUNTIME_VERIFICATION.json',dict(passed=True,scope='Full inherited integrity chain once in this launch before inference/VMs',
        process_local_cache_only=True,metadata_is_not_a_substitute_for_initial_content_verification=True,
        original_claim_sha256=base.SHA(ORIGINAL_HOME/'CLEAN_ALLOWANCE.json'),plan_sha256=base.SHA(EFFECTIVE_PLAN)))


def admit_tcg_preflight(c,plan,review):
    old=base.sealed_plan(parent.EFFECTIVE_PLAN)
    for name in ['TOOL600_PREFLIGHT.json','BOOT_PREFLIGHT.json','SINGLE_VM_PREFLIGHT.json']:
        gate=base.load(SOURCE/name)
        if not gate.get('passed') or gate.get('accepted_current_config_hash')!=old['config_hash']:
            raise ValueError('Prior VM/tool isolation gate changed')
        gate.update(accepted_current_config_hash=plan['config_hash'],reused_measurement=True,
            acceptance_source=str(SOURCE/name),reuse_scope='Identical VM/tools/resources/restore logic; prospective client limits only')
        base.SAVE(c.out/name,gate)
    c.event('BOOT_PREFLIGHT_REUSED',new_api_calls=0,new_vm_launches=0)


if __name__=='__main__':
    base.dependencies(CODE_ROOT);r=prepare()
    print('Prepared5 separate diagnostics only. No VM/API calls. Maximum20h/984attempts/6Mreported+reserved tokens.')
