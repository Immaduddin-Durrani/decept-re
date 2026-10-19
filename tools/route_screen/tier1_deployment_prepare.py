"""Prepare/verify a prospective budget amendment. No provider or main launch path."""

import argparse
import copy
import hashlib
from pathlib import Path
import shutil
import sys

import candidate_integration as base
from tier1_freeze import ROOT,CODE_ROOT

PRIOR=ROOT/'data/tier1-freeze/exploratory-v1/FREEZE.json'
PRIOR_SHA='d4666826500455c4b3c0db0a80fc3ed9801981e78da249df277bec19d7702a6d'
DEST=ROOT/'data/tier1-deployment/budget-v2'
SOURCES=['tier1_deployment_prepare.py','tier1_episode_budget_v2.py',
    'tier1_analysis_budget_v2.py','tier1_request_pacing.py','budget_calibration.py',
    'test_budget_calibration.py']


def original(*,full=False):
    if base.SHA(PRIOR)!=PRIOR_SHA:
        raise ValueError('Original immutable freeze receipt changed')
    if full:
        from tier1_freeze import verify_freeze
        return verify_freeze(PRIOR)
    return base.sealed_plan(PRIOR)


def amended_configuration(old):
    from tier1_episode_budget_v2 import adapter_identity
    c=copy.deepcopy(old)
    c.pop('config_hash',None)
    c.update(version='tier1-exploratory-budget-configuration-v2',decision='D-133',
        analysis_entrypoint=str(ROOT/'tools/route_screen/tier1_analysis_budget_v2.py'))
    c['episode']['max_tokens_including_unknown_usage_reservations']=600000
    c['aggregate_limits']['max_reported_plus_reserved_tokens']=540000000
    c['provider_admission']=dict(provider='NVIDIA NIM',rpm_assumption=40,
        provenance='User-supplied operating assumption; quota research declined',
        quota_independently_verified=False,unlimited_total_allowance_verified=False,
        shared_completion_to_next_start_spacing_seconds=3,
        main_launch_authorized=False)
    c['budget_status']='Prospective bounded ceilings; fresh explicit slice expenditure authorization required'
    for p in c['model_profiles']:
        p['profile']['budget']=600000
        cfg=p['configuration_template']
        cfg['config_version']='tier1-exploratory-execution-budget-v2'
        cfg['experiment']['name']='tier1-exploratory-budget-v2'
        cfg['harness']['max_tokens']=600000
        cfg['harness']['task_prompt']=cfg['harness']['task_prompt'].replace('250000 cumulative tokens','600000 cumulative tokens')
        cfg['notes']+=' Prospective D-133 cumulative allowance amendment; use tier1_analysis_budget_v2.py; no new qualification claim.'
        p['adapter_sha256']=adapter_identity(p)
    return c


def rebound_manifest(old,config_hash):
    from decept_re.schemas import episode_id
    from decept_re.study_v2 import StudyCell,validate_disjoint
    rows=copy.deepcopy(old)
    # Preserve relative schedule from v1; do NOT re-sort the changed IDs.
    for r in rows:
        r['config_hash']=config_hash
        r['episode_id']=episode_id(config_hash,r['model_id'],r['program_id'],r['variant'],r['trial'],r['seed'])
    validate_disjoint([StudyCell.model_validate(r) for r in rows])
    return rows


def assert_same_allocation(old,new):
    if len(old)!=900 or len(new)!=900:
        raise ValueError('Exact900 allocation required')
    def unchanged(r):
        return {k:v for k,v in r.items() if k not in ('config_hash','episode_id')}
    if [unchanged(r) for r in old]!=[unchanged(r) for r in new]:
        raise ValueError('Scientific cells/ELFs/order changed')


def prepare(output=DEST):
    base.dependencies(CODE_ROOT)
    from decept_re.study_v2 import identity
    if output.exists():
        raise FileExistsError('Preserve deployment version; never overwrite')
    old=original()
    config=amended_configuration(old['configuration'])
    pins={str(ROOT/'tools/route_screen'/name):base.SHA(ROOT/'tools/route_screen'/name) for name in SOURCES}
    for name in ['deploy_and_monitor_budget_calibration.ps1','watch_budget_calibration.ps1']:
        p=ROOT/'scripts'/name;pins[str(p)]=base.SHA(p)
    documents=[ROOT/'docs/tier1_budget_review_20261019.md',ROOT/"PROMPTS (DON'T DELETE)/architecture.txt"]
    docs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in documents}
    payload=dict(configuration=config,parent_freeze_sha256=PRIOR_SHA,source_sha256=pins,
        prospective_document_sha256=docs)
    config_hash=identity(payload)
    config=copy.deepcopy(config);config['config_hash']=config_hash
    manifest=rebound_manifest(base.load(PRIOR.parent/'MANIFEST_V2.json'),config_hash)
    assert_same_allocation(base.load(PRIOR.parent/'MANIFEST_V2.json'),manifest)
    output.mkdir(parents=True)
    archive={}
    for name,sha in pins.items():
        p=Path(name);target=output/'source'/p.relative_to(ROOT)
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
        archive[str(target)]=sha
    for p in documents:
        target=output/'preregistration'/p.name;target.parent.mkdir(exist_ok=True)
        shutil.copyfile(p,target);archive[str(target)]=docs[p.name]
    base.SAVE(output/'SOURCE_ARCHIVE_SHA256.json',archive)
    base.SAVE(output/'CONFIGURATION.json',config)
    base.SAVE(output/'MANIFEST_V2.json',manifest)
    plan=dict(version='tier1-budget-amendment-v2',status='candidate_not_frozen',
        tier1_launch_authorized=False,config_hash=config_hash,identity_payload=payload,
        parent_freeze=str(PRIOR),parent_freeze_sha256=PRIOR_SHA,code_root=str(CODE_ROOT),
        configuration=config,source_sha256=pins,archive_sha256=archive,
        main_slice_proposal=dict(episodes=10,max_api_tokens=6000000,max_requests=1200,
            max_wall_seconds=28800,assignment_ids=[r['episode_id'] for r in manifest[:10]],authorized=False),
        offline_preflight=dict(cap_seconds=3600,export_reserve_seconds=180,diagnostic_reserve_seconds=60,
            api_calls=0,model_episodes=0,vm_pairs=1,automatic_replay=False),
        remaining_launch_gates=['successful deployment preflight receipt','fresh explicit bounded spending authorization',
            'current provider serving/admission check','reviewed authorized main campaign launcher'])
    base.SAVE(output/'DEPLOYMENT_CANDIDATE.json',plan)
    (output/'DEPLOYMENT_CANDIDATE.sha256').write_text(base.SHA(output/'DEPLOYMENT_CANDIDATE.json')+'\n')
    return plan


def verify_candidate(path=DEST/'DEPLOYMENT_CANDIDATE.json',*,full_parent=True):
    base.dependencies(CODE_ROOT)
    from decept_re.study_v2 import identity,StudyCell
    path=Path(path);plan=base.sealed_plan(path)
    old=original(full=full_parent)
    if plan['parent_freeze_sha256']!=PRIOR_SHA or plan['tier1_launch_authorized'] is not False:
        raise ValueError('Parent identity/launch boundary changed')
    if plan['version']!='tier1-budget-amendment-v2' or plan['status'] not in ('candidate_not_frozen','frozen_not_authorized_to_launch'):
        raise ValueError('Unsupported amendment/status')
    base.verify_files(plan['source_sha256']);base.verify_files(plan['archive_sha256'])
    if identity(plan['identity_payload'])!=plan['config_hash']:
        raise ValueError('Budget amendment identity changed')
    expected=amended_configuration(old['configuration'])
    if expected!=plan['identity_payload']['configuration']:
        raise ValueError('Change outside the reviewed budget/pacing amendment')
    config=copy.deepcopy(expected);config['config_hash']=plan['config_hash']
    if base.load(path.parent/'CONFIGURATION.json')!=config or plan['configuration']!=config:
        raise ValueError('Amended configuration mismatch')
    manifest=base.load(path.parent/'MANIFEST_V2.json')
    expected_manifest=rebound_manifest(base.load(PRIOR.parent/'MANIFEST_V2.json'),plan['config_hash'])
    if manifest!=expected_manifest:
        raise ValueError('Amended allocation/identity mismatch')
    assert_same_allocation(base.load(PRIOR.parent/'MANIFEST_V2.json'),manifest)
    for r in manifest: StudyCell.model_validate(r)
    return plan


def seal(output,validation):
    plan=verify_candidate(output/'DEPLOYMENT_CANDIDATE.json',full_parent=False)
    if (output/'FREEZE.json').exists():
        return verify_release(output/'FREEZE.json',full_parent=False)
    if not validation.get('passed') or validation.get('config_hash')!=plan['config_hash'] or validation.get('api_calls')!=0:
        raise ValueError('Offline release checks required before sealing amendment')
    receipt=copy.deepcopy(plan)
    receipt.update(status='frozen_not_authorized_to_launch',frozen_at_utc=base.screen.utc())
    receipt['artifact_sha256']={str(output/name):base.SHA(output/name) for name in [
        'CONFIGURATION.json','MANIFEST_V2.json','SOURCE_ARCHIVE_SHA256.json','OFFLINE_VALIDATION.json']}
    target=output/'FREEZE.json'
    base.SAVE(target,receipt);target.with_suffix('.sha256').write_text(base.SHA(target)+'\n')
    return verify_release(target,full_parent=False)


def verify_release(path,*,full_parent=True):
    plan=verify_candidate(path,full_parent=full_parent)
    if plan['status']!='frozen_not_authorized_to_launch':
        raise ValueError('Amendment has not passed offline sealing gate')
    base.verify_files(plan['artifact_sha256'])
    checks=base.load(Path(path).parent/'OFFLINE_VALIDATION.json')
    if not checks['passed'] or checks['config_hash']!=plan['config_hash']:
        raise ValueError('Offline validation identity mismatch')
    return plan


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prepare',action='store_true');p.add_argument('--output',type=Path,default=DEST)
    a=p.parse_args()
    result=prepare(a.output) if a.prepare else verify_candidate(a.output/'DEPLOYMENT_CANDIDATE.json')
    print(result['status'],result['config_hash'])
