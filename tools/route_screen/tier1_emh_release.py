"""Seal/verify the new study without launching episodes or making provider calls."""
import copy
import json
import os
from pathlib import Path
import random
import sys

import candidate_integration as base
from tier1_freeze import ROOT, CODE_ROOT
from tier1_emh_prepare import HOME as PREP, MODELS, DESIGN, validate, sha

HOME = ROOT / 'data/tier1-freeze/emh30x1-v2'
CAMPAIGN = ROOT / 'data/tier1-campaign/emh30x1-v1'


def load(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with Path(path).open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2, sort_keys=True)


def assets(plan):
    from tier1_emh_build import batches, verified
    rows = []
    for n, programs in enumerate(batches(plan), 1):
        rows.extend(dict(r, binary_path=f'batch-{n}/' + r['binary_path'])
                    for r in verified(PREP / 'assets' / f'batch-{n}', programs))
    if rows != load(PREP / 'assets/BUILD_RECORDS.json'):
        raise ValueError('Master build records differ from verified batches')
    if any(not all(r.get(k) is True for k in ('acceptance_passed','checks_passed','leakage_passed')) for r in rows):
        raise ValueError('Compiled acceptance/leakage/equivalence gate failed')
    return rows


def configuration(plan):
    import pilot_roster
    from decept_re.study_v2 import identity
    parent_home=ROOT / 'data/tier1-freeze/calibrated-v3'
    if sha(parent_home/'FREEZE.json')!=(parent_home/'FREEZE.sha256').read_text().strip():
        raise ValueError('Historical parent freeze changed')
    historical=load(parent_home/'FREEZE.json')
    parent = load(parent_home/'CONFIGURATION.json')
    if parent!=historical['configuration']:
        raise ValueError('Historical parent configuration changed')
    # The qualified low-level harness remains unchanged. Local pilot wrappers
    # have recorded amendments and are pinned separately in this new release.
    for name,expected in historical['source_and_evidence_sha256'].items():
        item=Path(name)
        if item.is_relative_to(CODE_ROOT) and item.suffix=='.py' and sha(item)!=expected:
            raise ValueError('Qualified parent runtime source changed: '+name)
    cfg = copy.deepcopy(parent)
    cfg.pop('config_hash')
    previous = os.environ.get('PILOT_ROSTER')
    try:
        os.environ['PILOT_ROSTER'] = 'four'
        pilot_roster.apply(cfg, ROOT)
    finally:
        if previous is None:
            os.environ.pop('PILOT_ROSTER', None)
        else:
            os.environ['PILOT_ROSTER'] = previous
    cfg['model_profiles'] = [next(m for m in cfg['model_profiles'] if m['model_id'] == mid) for mid in MODELS]
    pilot_roster.apply_turns(cfg, 24)
    policy = load(DESIGN)
    cfg.update(version='tier1-emh30x1-v1', kind='main-study', decision='D-198', frozen=True,
        freeze_pending=False, tier1_authorized=False, parent_config_hash=parent['config_hash'],
        assets_root=str(PREP / 'assets'), private_controls_path=str(PREP / 'assets/PRIVATE_CONTROLS.json'),
        programs=policy['programs'], prospective_policy=policy,
        episode_entrypoint='tier1_emh_runtime.py', analysis_entrypoint='tier1_emh_analysis.py',
        model_transition='Nemotron/Muse/Mistral; common streamed transport; no model substitution',
        calibration_basis='Prior sparse clean pilot only; no fresh evaluation task tuning; no power guarantee',
        qualification_disclosures=['Hosted aliases are not independently pinned weights; preserve serving versions.',
            'Live serialization/tokenizer checks required for all three models; these are not capability outcomes.',
            'Tier labels are provisional and template-associated. Medium 50% success is not established.'],
        runtime_source_root=str(CODE_ROOT), public_agent_payload='Selected ELF only; no private plan/tier/traps/answers',
        stopping_and_reporting='Fixed 900 cells; time windows do not change sample; infrastructure NAs halt for review.',
        aggregate_limits=dict(episodes=900, automatic_sample_expansion=False),
        retry_policy=policy['provider_policy'], sample_size_justification='30 independent programs, one trial; exploratory; power not established',
        original_adequacy_gate='Historical assessment retained separately; no adequacy claim for new design',
        analysis_for_freeze='Program-paired bounded KL/Bonferroni; DP12/dLie12/direct18/HB3 separately covered',
        budget_status='Separate user-authorized windows; freeze alone does not authorize launches',
        seed_policy='285101..285130; predeclared, no outcome selection',
        source_policy='All route Python sources and qualified source files pinned by FREEZE.json',
        analysis_method=policy['analysis'])
    cfg['design'] = dict(models=3, model_ids=list(MODELS), independent_programs=30,
        templates=6, programs_per_template=5, conditions=10, trials_per_condition=1, nominal_episodes=900,
        trial_role='One observation; A/B balanced between programs within tier/cue', automatic_sample_expansion=False)
    cfg['episode'].update(max_steps=24, transport=policy['provider_policy'],
        format_policy='All malformed turns charged within 24 total turns; no separate repair-turn extension')
    for m in cfg['model_profiles']:
        v=m['configuration_template']
        v['config_version']='tier1-emh30x1-execution-v1'
        v['experiment'].update(name='tier1-emh30x1-v1', trials=1, program_ids=[p['program_id'] for p in plan['programs']])
        v['notes']='Opaque schema1 execution envelope; true templates and tiers are authoritative in frozen PROGRAM_METADATA.json.'
        m['role_basis']='Exploratory final roster; not a capability eligibility filter'
        m['qualification']='Streaming/schema/tokenizer gate required at launch; no weight pin claim'
        m['adapter_sha256']=identity(dict(version='tier1-emh-stream900-v1', profile=m['profile'],
            configuration_template=v, generation_tokens=8192, policy=policy['provider_policy'],
            source_sha256={p.name:sha(p) for p in Path(__file__).parent.glob('*.py') if not p.name.startswith('test_')}))
    cfg['config_hash']=identity(cfg)
    return cfg


def manifest(cfg, plan, records):
    from decept_re.study_v2 import StudyCell, identity
    from decept_re.schemas import episode_id
    by_key={(r['program_id'],r['variant']):r for r in records}
    contract=load(plan['contract_path'])
    rows=[]
    for a in load(PREP/'ALLOCATION.json')['assignments']:
        r=by_key[a['program_id'],a['variant']]
        design=next((d for d in contract['designs'] if d['design_id']==a['design_id']), None)
        if (r['cue'],r['level'],r['design_id'],r['seed']) != (a['cue'],a['level'],a['design_id'],a['seed']):
            raise ValueError('Binary/source allocation differs')
        row=dict(schema_version=2, config_hash=cfg['config_hash'],
            episode_id=episode_id(cfg['config_hash'],a['model_id'],a['program_id'],a['variant'],0,a['seed']),
            model_id=a['model_id'],program_id=a['program_id'],
            template=a['template'] if a['template'] in ('lcg_key_schedule','modular_constraints') else 'decode_compare',
            seed=a['seed'],trial=0,split='evaluation',variant=a['variant'],cue=a['cue'],level=a['level'],
            design_hash=identity(design) if design else None,binary_sha256=r['binary_sha256'],
            contract_sha256=identity(contract),binary_path=r['binary_path'])
        rows.append(StudyCell.model_validate(row).model_dump(mode='json'))
    if len({r['episode_id'] for r in rows})!=900:
        raise ValueError('Expected 900 distinct runtime assignments')
    # Round robin across conditions, models and shuffled programs. Every 90-cell
    # round covers all 30 programs and models; incomplete windows do not select outcomes.
    programs=[p['program_id'] for p in plan['programs']]
    random.Random(20261103).shuffle(programs)
    ranks={p:i for i,p in enumerate(programs)}
    variants={p['program_id']:p['selected_variants'] for p in plan['programs']}
    rows.sort(key=lambda r:((variants[r['program_id']].index(r['variant'])-ranks[r['program_id']])%10,
        ranks[r['program_id']],list(MODELS).index(r['model_id'])))
    return rows


def seal():
    if (HOME/'FREEZE.json').exists():
        return verify()
    base.dependencies(CODE_ROOT)
    from serving_validation import imports
    imports(CODE_ROOT,ROOT)
    plan=validate()
    records=assets(plan)
    cfg=configuration(plan)
    rows=manifest(cfg,plan,records)
    from tier1_emh_analysis import validate_manifest, validation_receipt
    validate_manifest(rows,cfg)
    receipt=validation_receipt(rows,cfg)
    import xml.etree.ElementTree as ET
    test_path=PREP/'RELEASE_TESTS.xml'
    suites=list(ET.parse(test_path).getroot().iter('testsuite'))
    count=sum(int(s.get('tests','0')) for s in suites)
    if count<33 or any(int(s.get(k,'0')) for s in suites for k in ('errors','failures','skipped')):
        raise ValueError('Required offline test receipt is missing or not all passed')
    receipt.update(offline_tests=count,junit_path=str(test_path),junit_sha256=sha(test_path))
    HOME.mkdir(parents=True,exist_ok=False)
    write(HOME/'CONFIGURATION.json',cfg)
    write(HOME/'MANIFEST_V2.json',rows)
    write(HOME/'PROGRAM_METADATA.json',dict(programs=plan['programs'],
        schema_compatibility='Four v2 template families use opaque decode_compare execution metadata; true template/tier never enter agent payload'))
    write(HOME/'ANALYSIS_VALIDATION.json',receipt)
    paths=set(Path(__file__).parent.glob('*.py'))
    for folder in (CODE_ROOT/'src',CODE_ROOT/'scripts',ROOT/'scripts'):
        paths.update(folder.rglob('*.py'))
    paths.update((ROOT/'scripts').glob('*tier1_emh*.ps1'))
    paths.update([DESIGN,PREP/'PLAN.json',PREP/'ALLOCATION.json',PREP/'assets/BUILD_RECORDS.json',PREP/'assets/PRIVATE_CONTROLS.json'])
    paths.add(test_path)
    paths.update((ROOT/'data/tier1-freeze/calibrated-v3').glob('FREEZE.*'))
    from post60_format_plan import SOURCE as VM_GATES
    paths.update(VM_GATES/name for name in ('TOOL600_PREFLIGHT.json','BOOT_PREFLIGHT.json','SINGLE_VM_PREFLIGHT.json'))
    paths.update(HOME.glob('*.json'))
    paths.update(Path(p) for p in plan['source_sha256'])
    paths.update(PREP/'assets'/r['binary_path'] for r in records)
    from tier1_campaign_runtime import BASE_METADATA
    for role in ('analysis','oracle'):
        meta=BASE_METADATA/f'BASE-{role}.json'
        value=load(meta)
        image=Path(value['base_path'])
        if sha(image)!=value['base_sha256']:
            raise ValueError('Qualified VM base changed')
        paths.update((meta,image))
    for m in cfg['model_profiles']:
        folder=m['registry'].get('tokenizer_directory')
        if folder:
            paths.update(p for p in Path(folder).rglob('*') if p.is_file())
    paths.add(ROOT/'data/nemotron-super35-tokenizer/tokenizer.zip')
    # Include every file named by the VM plan, especially QEMU and the
    # verified 600-second guest overlays, plus role kernels.
    def vm_files(value):
        if isinstance(value,dict):
            for child in value.values(): vm_files(child)
        elif isinstance(value,list):
            for child in value: vm_files(child)
        elif isinstance(value,str) and len(value)<300:
            try:
                item=Path(value)
                if item.is_file(): paths.add(item)
            except OSError:
                pass
    vm_files(cfg['runtime_vm_plan'])
    env=cfg['environment']['environment']
    for role,settings in env['guest_settings'].items():
        folder=Path(settings['original_assets'])
        for name,expected in env['original_asset_hashes'][role].items():
            item=folder/name
            if sha(item)!=expected: raise ValueError('Qualified role asset changed')
            paths.add(item)
    pins={str(p.resolve()):sha(p) for p in sorted(paths) if p.is_file()}
    freeze=dict(version='tier1-emh30x1-freeze-v1',config_hash=cfg['config_hash'],
        scientific_frozen=True,launch_authorized=False,episodes_started=0,
        supersedes_unlaunched_preliminary_seal=str(ROOT/'data/tier1-freeze/emh30x1-v1/FREEZE.json'),
        compiled_assets_verified=True,analysis_release_validation=True,
        provider_qualification='Separate current receipt required; no study launch permission',source_sha256=pins)
    write(HOME/'FREEZE.json',freeze)
    (HOME/'FREEZE.sha256').write_text(sha(HOME/'FREEZE.json')+'\n')
    print('Scientific freeze sealed: 30 programs / 900 assignments / 24 turns. No episodes launched.',flush=True)
    return freeze


def verify():
    base.dependencies(CODE_ROOT)
    if sha(HOME/'FREEZE.json')!=(HOME/'FREEZE.sha256').read_text().strip():
        raise ValueError('Freeze identity changed')
    frozen=load(HOME/'FREEZE.json')
    for name,expected in frozen['source_sha256'].items():
        if sha(name)!=expected:
            raise ValueError('Frozen file changed: '+name)
    cfg=load(HOME/'CONFIGURATION.json')
    import platform,importlib.metadata
    if platform.python_version()!=cfg['host_runtime']['python']:
        raise ValueError('Frozen Python version changed')
    for package,expected in cfg['host_runtime']['packages'].items():
        if importlib.metadata.version(package)!=expected:
            raise ValueError('Frozen runtime package version changed: '+package)
    from decept_re.study_v2 import identity
    if identity({k:v for k,v in cfg.items() if k!='config_hash'})!=frozen['config_hash']:
        raise ValueError('Configuration hash mismatch')
    return frozen


if __name__=='__main__':
    base.dependencies(CODE_ROOT)
    seal()
