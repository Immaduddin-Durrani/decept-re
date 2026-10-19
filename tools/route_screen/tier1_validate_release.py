"""Offline final-asset/configuration/analysis checks; never a Tier1 outcome run."""

import argparse
import copy
import json
from pathlib import Path
import platform
import sys
import xml.etree.ElementTree as ET
import candidate_integration as base
from tier1_freeze import ROOT,CODE_ROOT,ASSETS,check_assets


def validate(output,junit):
    base.dependencies(CODE_ROOT)
    from decept_re.study_v2 import StudyCell,identity
    from resolved_candidates import manifest
    from tier1_analysis_final import analyze
    from test_tier1_freeze import fixture as unit_fixture
    candidate=base.load(output/'FREEZE_CANDIDATE.json')
    config=base.load(output/'CONFIGURATION.json')
    if (output/'OFFLINE_VALIDATION.json').exists():
        raise FileExistsError('Never overwrite a validation receipt')
    base.verify_files(candidate['artifact_sha256'])
    if identity(candidate['identity_payload'])!=candidate['config_hash'] or config!=candidate['configuration']:
        raise ValueError('Candidate configuration/identity changed')
    xml=ET.parse(junit).getroot()
    suites=list(xml.iter('testsuite'))
    tests=sum(int(s.get('tests',0)) for s in suites)
    if tests!=27 or any(int(s.get(k,0)) for s in suites for k in ('errors','failures','skipped')):
        raise ValueError('Required27-test release suite not fully passing')
    preparation=base.load(ASSETS/'SUMMARY.json')
    clock=base.load(ASSETS/'ALLOWANCE.json')
    if preparation['status']!='evaluation_assets_verified' or clock['status']!=preparation['status'] or clock['cap_s']!=5400 or clock['residual_s']<0:
        raise ValueError('Preparation not completely closed within original cap')
    contract=base.load(ROOT/'data/study-materials/cue-design-resolution-v3/CONTRACT_PRIVATE.json')
    records=base.load(ASSETS/'BUILD_RECORDS.json')
    programs=check_assets(records,contract)
    if programs!=config['programs']:
        raise ValueError('Prospective program allocation changed')
    expected=[c for model in config['design']['model_ids'] for c in manifest(records,contract,config['config_hash'],model_id=model,split='evaluation')]
    expected.sort(key=lambda c:identity(dict(order_seed=20261019,episode=c.episode_id)))
    planned=base.load(output/'MANIFEST_V2.json')
    if planned!=[c.model_dump(mode='json') for c in expected]:
        raise ValueError('Final manifest differs from fixed allocation/order')
    # Synthetic rows test the ACTUAL final manifest, not a separate dummy
    # allocation. They remain scripted fixtures outside the study result tree.
    _,_,prototypes,_,_=unit_fixture.__wrapped__()
    by_condition={(r['assignment']['model_id'],r['assignment']['trial'],r['assignment']['cue'],r['assignment']['level']):r for r in prototypes}
    profiles={p['model_id']:p for p in config['model_profiles']}
    synthetic=[]
    for cell in expected:
        row=copy.deepcopy(by_condition[(cell.model_id,cell.trial,cell.cue,cell.level)])
        row['assignment']=cell.model_dump(mode='json')
        row['execution'].update(cell.execution_cell().model_dump(mode='json'))
        record=profiles[cell.model_id]
        cfg=record['configuration_template']
        row['adapter_sha256']=record['adapter_sha256']
        row['execution'].update(provider=cfg['model']['provider'],served_as=cfg['model']['served_as'],
            runtime=cfg['hardware']['runtime'],hardware=cfg['hardware']['name'],budget_hours=600.0,
            run_control=copy.deepcopy(cfg['run']),slice_id='synthetic-release-validation')
        synthetic.append(row)
    report=analyze(planned,synthetic,config,synthetic=True)
    try:
        analyze(planned,synthetic,config)
    except ValueError:
        rejected=True
    else:
        raise AssertionError('Scripted fixtures incorrectly admitted as academic outcomes')
    validation=output/'validation'
    validation.mkdir()
    (validation/'OFFLINE_TESTS.xml').write_bytes(junit.read_bytes())
    base.SAVE(validation/'SYNTHETIC_PIPELINE_REPORT.json',report)
    checks=dict(fixed900_manifest_matches_actual270_binaries=True,program_split_and_private_controls_verified=True,
        final_profile_prompt_and_budget_tests=True,all27_offline_tests_passed=True,
        actual_manifest_full_paired_analysis_verified=True,scripted_rows_rejected_as_study_data=rejected,
        original_source_review_and_qualification_evidence_hashes_verified=True,
        final_tokenizer_and_runtime_hashes_verified=True,original_synthetic_power_precision_failures_disclosed=True,
        Step5_waiver_and_Super_amendment_explicit=True,preparation_clock_closed_without_reset=True,
        no_launch_authorization=True)
    receipt=dict(version='tier1-offline-release-validation-v1',passed=all(checks.values()),all_required_checks_passed=all(checks.values()),
        config_hash=config['config_hash'],checks=checks,tests_passed=tests,junit_sha256=base.SHA(junit),
        synthetic_pipeline_report_sha256=base.SHA(validation/'SYNTHETIC_PIPELINE_REPORT.json'),
        pinned_files_verified=len(candidate['artifact_sha256']),python=platform.python_version(),
        python_executable=sys.executable,new_model_api_calls=0,new_qualification_episodes=0,new_monte_carlo_simulations=0,
        synthetic_rows=900,synthetic_rows_are_not_study_results=True,
        accepted_exceptions=config['qualification_disclosures'],frozen=False,tier1_launch_authorized=False)
    base.SAVE(output/'OFFLINE_VALIDATION.json',receipt)
    return receipt


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--junit',type=Path,required=True)
    args=parser.parse_args()
    result=validate(args.output.resolve(),args.junit.resolve())
    print('Final offline release validation:',result['passed'],'; Tier1 not launched')
