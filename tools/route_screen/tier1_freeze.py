"""Verify immutable readiness evidence and seal an exploratory study configuration.

No launch function exists here. Fresh workload/quota authorization and final
runtime preflight are mandatory after this scientific/configuration freeze.
"""

import argparse
import copy
import json
import importlib.metadata
from pathlib import Path
import platform
import sys
import candidate_integration as base

ROOT=Path(__file__).resolve().parents[2]
CODE_ROOT=Path('D:/Orca/home/workspaces/Project/Comsec-Project')
ASSETS=ROOT/'data/tier1-preparation/evaluation-v1-continuation1'
DESTINATION=ROOT/'data/tier1-freeze/exploratory-v1'
HIGH=ROOT/'data/tier0-high-qualification/runs/904694bf538f4bef8f54401ca825f380'
GLM=ROOT/'data/tier0-high-qualification/runs/0db8e45833e246fd9d9ca4e149f5a442'
LOW=ROOT/'data/tier0-clean-qualification/runs/43011f54a4d241e48739c8249bb3b115'
INTEGRATION=ROOT/'data/tier0-resolved-cues/integration/runs/1b859c438b414ff1be70672935cfdec1'


def profiles(programs):
    base.dependencies(CODE_ROOT)
    from decept_re.schemas import ProjectConfig
    from tier1_episode import adapter_identity
    high,glm,low=(base.sealed_plan(p/'PLAN.json') for p in (HIGH,GLM,LOW))
    supercase=high['cases'][0]
    cases=[supercase,next(c for c in glm['cases'] if c['profile']['model']=='glm'),
        next(c for c in low['cases'] if c['profile']['model']=='step5')]
    result=[]
    for case in cases:
        config=copy.deepcopy(supercase['config'])
        config['model']=copy.deepcopy(case['config']['model'])
        config['model']['max_context']=20480
        config['model']['role']='ceiling'
        config['model']['known_quirks']=[q for q in config['model']['known_quirks'] if not q.startswith('Unprobed candidate;')]
        config['model']['known_quirks'].append('Hosted alias may change without an independently pinned weight revision; preserve reported serving evidence.')
        if case['profile']['model']=='step5':
            config['model']['known_quirks'].append('Final shared-setting transfer is waived, not empirically requalified; prior-settings ceiling only, D-128.')
        config['config_version']='tier1-exploratory-execution-v1'
        config['frozen']=True
        config['notes']='Opaque v1 harness envelope only. Scientific conditions, analysis and study identity are authoritative in frozen schema2 manifest and FREEZE.json. Legacy analysis field is unused; use tier1_analysis.py.'
        config['experiment'].update(name='tier1-exploratory-v1',tier=1,trials=2,seed=20261019,
            program_ids=[p['program_id'] for p in programs])
        task=config['harness']['task_prompt']
        original=supercase['cell']['program_id']
        if task.count(original)!=1:
            raise ValueError('Unexpected qualified shared task text')
        config['harness']['task_prompt']=task.replace(original,'__PROGRAM_ID__')
        config['run'].update(budget_hours=600.0,concurrency=1,auto_fallback=False)
        config['analysis']['include_resumed']=False
        config=ProjectConfig.model_validate(config).model_dump(mode='json')
        profile=copy.deepcopy(case['profile'])
        # Explicit prospective limits, not stale 200K screening labels.
        profile['budget']=250000
        registry=copy.deepcopy(high['registry'][profile['model']])
        if registry.get('tokenizer_directory'):
            # Eliminate code-root/import-order ambiguity; file bytes and
            # tokenizer revision hashes remain the qualified ones.
            registry['tokenizer_directory']=str((ROOT/registry['tokenizer_directory']).resolve())
        result.append(dict(model_id=config['model']['model_id'],profile=profile,effort=case['effort'],
            configuration_template=config,registry=registry,generation_tokens=8192,
            role_basis='Clean-screen ceiling only; Step5 uses prior-settings evidence/transfer assumption. Unused as an inference/eligibility filter.',
            qualification='prior-settings transfer waiver D-128' if profile['model']=='step5' else 'amended HIGH measured screen'))
    if any(p['configuration_template']['harness']!=result[0]['configuration_template']['harness'] for p in result):
        raise ValueError('Shared prompt/tools/budgets differ across models')
    for record in result:
        record['adapter_sha256']=adapter_identity(record)
    return result


def check_assets(records,contract):
    from decept_re.study_v2 import identity
    from decept_re.generator.templates import generate_program
    from resolved_candidates import candidates,carrier
    from elftools.elf.elffile import ELFFile
    import io
    if len(records)!=270 or len({(r['program_id'],r['variant']) for r in records})!=270:
        raise ValueError('All270 canonical evaluation artifacts required')
    programs=base.load(ASSETS/'PREPARATION_PLAN.json')['programs']
    mapping={(r['program_id'],r['variant']):r for r in records}
    controls=base.load(ASSETS/'PRIVATE_CONTROLS.json')
    for p in programs:
        program=generate_program(p['template'],p['seed'],p['program_id'],length=6,rounds=1)
        if controls[p['program_id']]['answer']!=program.answer:
            raise ValueError('Private key differs from exact prospective generator')
        if controls[p['program_id']]['traps']!={identity(d):d['trap_candidates'] for d in contract['designs'] if d['trap_candidates']}:
            raise ValueError('Private trap definitions changed')
        clean=mapping[(p['program_id'],'B0')]
        for r in [r for r in records if r['program_id']==p['program_id']]:
            path=ASSETS/r['binary_path']
            if not path.resolve().is_relative_to(ASSETS) or path.is_symlink() or base.SHA(path)!=r['binary_sha256']:
                raise ValueError('Canonical ELF identity/path mismatch')
            if not all(r[k] for k in ['checks_passed','acceptance_passed','leakage_passed']) or r['acceptance_inputs']<70:
                raise ValueError('Binary equivalence/leakage checks incomplete')
            elf=ELFFile(io.BytesIO(path.read_bytes()))
            if r['cue']=='names' and r['text_sha256']!=clean['text_sha256']:
                raise ValueError('Names arm executable text differs')
            if r['design_id']:
                design=next(d for d in contract['designs'] if d['design_id']==r['design_id'])
                raw=carrier(design,r['level'])
                section=elf.get_section_by_name('.strtab' if r['cue']=='names' else '.rodata')
                if r['carrier_hex']!=raw.hex() or section.data().count(raw)!=1:
                    raise ValueError('Reviewed cue bytes changed')
        for d in contract['designs']:
            a,b=(mapping[(p['program_id'],d['design_id']+'-'+l)] for l in ['misleading','neutral'])
            if a['physical']!=b['physical']:
                raise ValueError('Matched-control physical metadata differs')
    return programs


def verify_freeze(path):
    path=Path(path).resolve()
    frozen=base.sealed_plan(path)
    if frozen['version']!='tier1-exploratory-freeze-v1' or frozen['status']!='frozen_not_authorized_to_launch':
        raise ValueError('No accepted scientific freeze')
    if frozen['tier1_launch_authorized'] is not False:
        raise ValueError('Freeze record must not imply launch permission')
    base.verify_files(frozen['artifact_sha256'])
    base.dependencies(Path(frozen['code_root']))
    from decept_re.study_v2 import identity
    if identity(frozen['identity_payload'])!=frozen['config_hash']:
        raise ValueError('Scientific configuration identity changed')
    config=base.load(path.parent/'CONFIGURATION.json')
    if config!=frozen['configuration'] or config['config_hash']!=frozen['config_hash']:
        raise ValueError('Configuration differs from freeze')
    from decept_re.study_v2 import StudyCell,validate_disjoint
    cells=[StudyCell.model_validate(c) for c in base.load(path.parent/'MANIFEST_V2.json')]
    validate_disjoint(cells)
    if len(cells)!=900 or any(c.config_hash!=config['config_hash'] or c.split!='evaluation' for c in cells):
        raise ValueError('Frozen allocation is not the complete900-assignment evaluation')
    if config['design']['nominal_episodes']!=900 or config['analysis_method']!='bounded_kl_bonferroni' or not config['frozen'] or config['tier1_authorized']:
        raise ValueError('Scope/method/launch status differs from the frozen design')
    return frozen


def prepare_draft(output):
    """Materialize exact allocation and settings; seal only after validation receipt."""
    if output.exists():
        raise FileExistsError('Never overwrite a freeze candidate')
    base.dependencies(CODE_ROOT)
    from decept_re.study_v2 import identity,StudyCell,validate_disjoint
    from resolved_candidates import manifest
    from qualification_retry import POLICY
    from serving_validation import imports,counters
    imports(CODE_ROOT,ROOT)
    summary=base.load(ASSETS/'SUMMARY.json')
    if summary['status']!='evaluation_assets_verified' or summary['model_episodes']!=0:
        raise ValueError('Verified evaluation build required')
    prep=base.sealed_plan(ASSETS/'PREPARATION_PLAN.json')
    base.verify_files(prep['source_and_history_sha256'])
    contract=base.load(prep['contract'])
    records=base.load(ASSETS/'BUILD_RECORDS.json')
    programs=check_assets(records,contract)
    toolchains=[base.load(ASSETS/f'batch-{j}/TOOLCHAIN.json') for j in (1,2,3)]
    if any(t!=toolchains[0] for t in toolchains):
        raise ValueError('Compiler identity changed across evaluation batches')
    integration=base.load(INTEGRATION/'SUMMARY.json')
    if integration['completed']!=100 or integration['status']!='passed_revised_technical_integration_only' or integration['cleanup_errors']:
        raise ValueError('Affected integration incomplete')
    disposition=base.load(ROOT/'data/tier0-readiness/ceiling-disposition-v1/DISPOSITION.json')
    base.verify_files(disposition['evidence_sha256'])
    high=base.sealed_plan(HIGH/'PLAN.json')
    base.verify_files(high['protected_sha256'])
    integrated_plan=base.sealed_plan(INTEGRATION/'PLAN.json')
    base.verify_files(integrated_plan['protected_sha256'])
    base.verify_files(integrated_plan['review_gate']['files'])
    # Revalidate all evidence that supported the completed statistical review.
    statistics=ROOT/'data/tier0-statistical-repair/runs/f97272888f5d43cdbf8de1a70ce3d12d'
    statsplan=base.sealed_plan(statistics/'PLAN.json')
    base.verify_files(statsplan['source_sha256'])
    base.verify_files(statsplan['evidence_sha256'])
    base.verify_files(statsplan['numeric_runtime_sha256'])
    gate=base.load(ROOT/'data/tier0-readiness/gate-review-v1/READINESS_REVIEW.json')
    base.verify_files(gate['source_result_sha256'])
    if gate['original_confirmatory_targets_met'] is not False or gate['selected_exploratory_design']['episodes']!=900:
        raise ValueError('Scope amendment/evidence mismatch')
    model_profiles=profiles(programs)
    tokenizers=[]
    for model in model_profiles:
        count=counters(ROOT,model['profile'],model['registry'])
        harness=model['configuration_template']['harness']
        wire=[dict(role='system',content=harness['system_prompt']),dict(role='user',content=harness['task_prompt'].replace('__PROGRAM_ID__',programs[0]['program_id']))]
        kwargs={'template_kwargs':model['profile']['template_kwargs']} if model['profile'].get('template_kwargs') else {}
        tokens=count.count(wire,effort=model['effort'],**kwargs)
        if tokens+8192+64>20480:
            raise ValueError('Initial shared prompt cannot fit frozen context')
        tokenizers.append(dict(model=model['model_id'],initial_prompt_tokens=tokens,provenance=count.provenance))
    draft=base.load(ROOT/'configs/experiment/tier1_exploratory_readiness_v1.json')
    draft.update(version='tier1-exploratory-configuration-v1',kind='frozen_scientific_configuration',
        authority='User authorized completion of readiness review and freeze conditional on checks; explicitly prohibited Tier1 launch',
        model_profiles=model_profiles,programs=programs,retry_policy=POLICY,
        assets_root=str(ASSETS),private_controls_path=str(ASSETS/'PRIVATE_CONTROLS.json'),
        public_agent_payload='Only the selected canonical ELF and qualified public runtime; no host source/controls/reviews/manifest metadata',
        compiler=toolchains[0],
        environment=high['environment'],scaffold=high['cases'][0]['profile']['scaffold_context'],
        endpoint_amendment=base.sealed_plan(INTEGRATION/'PLAN.json')['review_gate'],
        analysis_entrypoint=str(ROOT/'tools/route_screen/tier1_analysis_final.py'),analysis_method='bounded_kl_bonferroni',
        seed_policy='Exact15 fresh eval seeds; deterministic SHA256 episode order seed20261019, no outcome-dependent ordering',
        aggregate_limits=dict(episodes=900,max_reported_plus_reserved_tokens=225000000,max_transport_attempts=108000,
            max_total_wall_seconds=2160000,wall_hours=600,
            explanation='600h ceiling includes900x(1800s episode+540s guest startup+30s cleanup) plus27000s campaign preparation/export margin; not expected duration or authorized quota',
            per_episode_transport_attempt_ceiling=120,unused_contingency_fraction=.25,
            contingency_policy='25-percent compute planning reserve held outside these workload caps; no automatic replay or spend authorization'),
        frozen=True,tier1_authorized=False,freeze_pending=[])
    packages=['numpy','pydantic','pydantic_core','tokenizers','jinja2','PyYAML','pyelftools']
    draft['host_runtime']=dict(python=platform.python_version(),executable=sys.executable,
        packages={name:importlib.metadata.version(name) for name in packages})
    draft['analysis_for_freeze'].update(primary_candidate='bounded_kl_bonferroni',method_must_be_wired_and_hash_verified_at_freeze=False,
        design_sensitivity='Paired design-specific point estimates only; no additional simultaneous inferential claims',
        relative_DP='Not reported in Tier1; retain absolute contrasts, avoiding unstable baseline division',
        finite_traps='Descriptive first-submission events and clean/neutral backgrounds; no belief/causal-source inference')
    # Configuration identity includes bytes/code/evidence but excludes its own
    # manifest and freeze receipt, preventing a circular content hash.
    pins={}
    for folder in [ASSETS]:
        for p in folder.rglob('*'):
            if p.is_file() and p.suffix not in ('.gz','.deb'):
                pins[str(p)]=base.SHA(p)
    pins.update(prep['source_and_history_sha256'])
    pins.update(high['protected_sha256'])
    pins.update(integrated_plan['protected_sha256'])
    pins.update(integrated_plan['review_gate']['files'])
    pins.update(statsplan['source_sha256'])
    pins.update(statsplan['evidence_sha256'])
    pins.update(statsplan['numeric_runtime_sha256'])
    pins.update(gate['source_result_sha256'])
    pins.update(disposition['evidence_sha256'])
    pins[str(Path(sys.executable))]=base.SHA(Path(sys.executable))
    for name in packages:
        dist=importlib.metadata.distribution(name)
        for member in dist.files or []:
            p=Path(dist.locate_file(member)).resolve()
            if p.is_file() and p.suffix in ('.py','.pyd','.dll','.json') and '__pycache__' not in p.parts:
                pins[str(p)]=base.SHA(p)
    pins[str(ROOT/'notebooks/nim-tokenizer.zip')]=base.SHA(ROOT/'notebooks/nim-tokenizer.zip')
    for model in model_profiles:
        directory=model['registry'].get('tokenizer_directory')
        if directory:
            for name,expected in model['registry']['tokenizer']['files'].items():
                p=ROOT/directory/name
                if base.SHA(p)!=expected:
                    raise ValueError('Tokenizer bytes changed')
                pins[str(p)]=expected
    env=high['environment']['environment']
    qemu=Path(env['guest_settings']['analysis']['qemu'])
    if base.SHA(qemu)!=env['qemu_sha256']:
        raise ValueError('Qualified QEMU executable changed')
    pins[str(qemu)]=env['qemu_sha256']
    for name,expected in env['runtime_sources'].items():
        p=CODE_ROOT/name
        if base.SHA(p)!=expected:
            raise ValueError('Qualified harness/tool source changed: '+name)
        pins[str(p)]=expected
    for role in ('analysis','oracle'):
        assets=Path(env['guest_settings'][role]['original_assets'])
        ready=base.load(assets/'VM_READY.json')
        pins[str(assets/'VM_READY.json')]=base.SHA(assets/'VM_READY.json')
        for name,expected in ready['files'].items():
            p=assets/name
            if base.SHA(p)!=expected:
                raise ValueError('Canonical environment image/kernel changed')
            pins[str(p)]=expected
    for name in ['tier1_analysis.py','tier1_analysis_final.py','tier1_freeze.py','tier1_episode.py','tier1_validate_release.py','test_tier1_freeze.py','statistical_repair_math.py']:
        p=ROOT/'tools/route_screen'/name
        pins[str(p)]=base.SHA(p)
    verifier=ROOT/'scripts/verify_tier1_freeze.ps1'
    pins[str(verifier)]=base.SHA(verifier)
    # Freeze a copy of the prospective architecture rather than the living
    # path, which must remain appendable after the freeze receipt is issued.
    architecture=ROOT/"PROMPTS (DON'T DELETE)/architecture.txt"
    review_doc=ROOT/'docs/tier1_readiness_review_20261019.md'
    snapshot_files={p.name:p.read_bytes() for p in (architecture,review_doc)}
    for p in [ROOT/'configs/experiment/tier1_exploratory_readiness_v1.json',ROOT/'data/tier0-readiness/ceiling-disposition-v1/DISPOSITION.json',
        ROOT/'data/tier0-readiness/gate-review-v1/READINESS_REVIEW.json',INTEGRATION/'SUMMARY.json',INTEGRATION/'PLAN.json',INTEGRATION/'PLAN.sha256']:
        pins[str(p)]=base.SHA(p)
    payload=dict(configuration=draft,asset_and_source_sha256=pins)
    payload['prospective_document_sha256']={name:__import__('hashlib').sha256(blob).hexdigest() for name,blob in snapshot_files.items()}
    config_hash=identity(payload)
    draft=copy.deepcopy(draft)
    draft['config_hash']=config_hash
    cells=[]
    for model in draft['design']['model_ids']:
        cells.extend(manifest(records,contract,config_hash,model_id=model,trials=2,split='evaluation'))
    cells.sort(key=lambda c:identity(dict(order_seed=20261019,episode=c.episode_id)))
    validate_disjoint(cells)
    if len(cells)!=900 or any(c.split!='evaluation' for c in cells):
        raise ValueError('Wrong main-study allocation')
    output.mkdir(parents=True)
    archive=output/'preregistration'
    archive.mkdir()
    for name,blob in snapshot_files.items():
        (archive/name).write_bytes(blob)
    # Retain exact small source bytes, not just checksums or dependence on
    # an uncommitted working tree. Large environments stay at canonical pins.
    source_archive={}
    for name,expected in pins.items():
        p=Path(name)
        if p.suffix!='.py':
            continue
        if p.is_relative_to(ROOT/'tools/route_screen') or p.is_relative_to(ROOT/'scripts'):
            relative=Path('project')/p.relative_to(ROOT)
        elif p.is_relative_to(CODE_ROOT/'src') or p.is_relative_to(CODE_ROOT/'scripts'):
            relative=Path('qualified-runtime')/p.relative_to(CODE_ROOT)
        else:
            continue
        target=output/'source'/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        blob=p.read_bytes()
        target.write_bytes(blob)
        if base.SHA(target)!=expected:
            raise ValueError('Source changed during archival copy')
        source_archive[str(target)]=expected
    base.SAVE(output/'SOURCE_ARCHIVE_SHA256.json',source_archive)
    base.SAVE(output/'CONFIGURATION.json',draft)
    base.SAVE(output/'MANIFEST_V2.json',[c.model_dump(mode='json') for c in cells])
    base.SAVE(output/'TOKENIZER_ADMISSION.json',tokenizers)
    base.SAVE(output/'FREEZE_CANDIDATE.json',dict(version='tier1-exploratory-freeze-v1',config_hash=config_hash,
        identity_payload=payload,configuration=draft,artifact_sha256=pins,code_root=str(CODE_ROOT),
        status='candidate_not_frozen',tier1_launch_authorized=False,
        remaining_launch_gates=['fresh bounded workload/quota authorization','current provider/accounting/isolation/disk/resource preflight','verify freeze hashes immediately before each launch slice']))
    return config_hash


def seal(output):
    candidate=base.load(output/'FREEZE_CANDIDATE.json')
    validation=base.load(output/'OFFLINE_VALIDATION.json')
    if validation['passed'] is not True or validation['config_hash']!=candidate['config_hash'] or not validation['all_required_checks_passed']:
        raise ValueError('Freeze validation missing or failed')
    base.verify_files(candidate['artifact_sha256'])
    candidate['artifact_sha256'].update({str(p):base.SHA(p) for p in output.iterdir() if p.name in ['CONFIGURATION.json','MANIFEST_V2.json','TOKENIZER_ADMISSION.json','OFFLINE_VALIDATION.json']})
    source_archive=base.load(output/'SOURCE_ARCHIVE_SHA256.json')
    base.verify_files(source_archive)
    candidate['artifact_sha256'].update(source_archive)
    candidate['artifact_sha256'][str(output/'SOURCE_ARCHIVE_SHA256.json')]=base.SHA(output/'SOURCE_ARCHIVE_SHA256.json')
    for p in (output/'validation').iterdir():
        candidate['artifact_sha256'][str(p)]=base.SHA(p)
    for p in (output/'preregistration').iterdir():
        expected=candidate['identity_payload']['prospective_document_sha256'][p.name]
        if base.SHA(p)!=expected:
            raise ValueError('Prospective text snapshot changed')
        candidate['artifact_sha256'][str(p)]=expected
    candidate.update(status='frozen_not_authorized_to_launch',frozen_at_utc=base.screen.utc())
    destination=output/'FREEZE.json'
    if destination.exists():
        raise FileExistsError('Freeze already exists; new version required')
    base.SAVE(destination,candidate)
    destination.with_suffix('.sha256').write_text(base.SHA(destination)+'\n')
    verify_freeze(destination)
    return destination


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=DESTINATION)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare',action='store_true')
    mode.add_argument('--seal',action='store_true')
    mode.add_argument('--verify',action='store_true')
    args=parser.parse_args()
    if args.prepare:
        print(prepare_draft(args.output.resolve()))
    elif args.seal:
        print(seal(args.output.resolve()))
    else:
        print(verify_freeze(args.output.resolve()/'FREEZE.json')['status'])
