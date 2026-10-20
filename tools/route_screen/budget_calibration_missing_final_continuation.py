"""Seal one reviewed continuation; preserve every prior result and allowance."""
import copy
import json
from pathlib import Path
import shutil
import candidate_integration as base
import budget_calibration_boot_continuation as parent

ROOT, HOME, PACING = parent.ROOT, parent.HOME, parent.PACING
PREVIOUS = HOME/'runs/7ac1cb9d04c44ade9cef7d82670d14d9'
SERVING_SOURCE = PREVIOUS
FOLDER = ROOT/'data/tier0-budget-calibration/reviewed-missing-final-v12'
REVIEW_PATH, EFFECTIVE_PLAN = FOLDER/'REVIEW.json', FOLDER/'PLAN.json'
VERSION = 'separate-optional-reasoning-length-format-v1'
FAILED_SLOT = 'c80e68ad8b049c14'
FIELDS = ['requests','tokens','reasoning','unknown_usage_reserved']
FILES = ['tools/route_screen/'+s for s in ['missing_final_client.py',
    'budget_calibration_missing_final_episode.py','budget_calibration_missing_final_continuation.py',
    'budget_calibration_missing_final_runtime.py','test_budget_calibration_missing_final.py']] + [
    'scripts/resume_and_monitor_budget_calibration_missing_final.ps1']


def campaign_limits():
    return parent.campaign_limits()


def key(assignment):
    return tuple(assignment[x] for x in ['model_id','program_id','variant','trial','seed'])


def completed(previous=PREVIOUS):
    rows=[base.load(p) for p in sorted((previous/'episodes').glob('*/RESULT_V2.json'))]
    na=[r for r in rows if r['execution']['outcome'] is None]
    if (len(rows)!=23 or len({key(r['assignment']) for r in rows})!=23
        or sum(r['execution']['outcome'] is True for r in rows)!=19
        or sum(r['execution']['outcome'] is False for r in rows)!=3
        or len(na)!=1 or na[0]['assignment']['episode_id']!=FAILED_SLOT
        or na[0]['execution']['termination_reason']!='infra_error'
        or any(r['execution']['infra_error'] is not None for r in rows if r['execution']['outcome'] is not None)):
        raise ValueError('Expected22 valid outcomes plus the preserved Step5 NA; no outcome rewriting')
    return rows


def protocol_evidence():
    folder=PREVIOUS/'episodes'/FAILED_SLOT
    response=base.load(folder/'api'/('013-'+FAILED_SLOT+'-response.json'))['body']
    choice=response['choices'][0];message=choice['message'];usage=response['usage']
    if (choice['finish_reason']!='length' or message.get('content') is not None
        or not isinstance(message.get('reasoning_content'),str) or not message['reasoning_content']
        or message.get('tool_calls') or message.get('function_call')
        or usage['prompt_tokens']!=11760 or usage['completion_tokens']!=8192):
        raise ValueError('Unexpected final response; no generic protocol bypass')
    import gzip,re
    row=base.load(folder/'RESULT_V2.json')
    transcript=PREVIOUS/row['execution']['transcript_path']
    with gzip.open(transcript,'rt',encoding='utf-8') as stream:messages=[json.loads(line) for line in stream]
    cp=base.load(folder/'CHECKPOINT.json')
    sanitized=re.sub(r'(?:nvapi-|sk-)[A-Za-z0-9_-]+','[REDACTED]',json.dumps(messages,ensure_ascii=True,allow_nan=False))
    repairs=sum(m['role']=='user' and m['content'].startswith('Return exactly one JSON object with command and reason strings.') for m in messages)
    if (json.loads(sanitized)!=cp['messages'] or cp['step_index']!=12
        or cp['tokens_in']+cp['tokens_out']!=95323 or repairs!=2 or row['execution']['submissions']):
        raise ValueError('Unexpected checkpoint or repair allowance')
    return dict(original_outcome=None,original_row_preserved=True,completed_turns=12,
        prior_format_repairs=repairs,empty_length_response_would_be_format_failure_number=3,
        corrected_handling_would_stop='model_format_error_limit',derived_valid_outcome_created=False,
        replay_or_extra_repair_authorized=False,reported_usage_of_last_call=19952,
        retained_logical_slot=True,provider_calls_replayed=0)


def predecessor():
    summary,ledger=base.load(PREVIOUS/'SUMMARY.json'),base.load(PREVIOUS/'API_LEDGER.json')
    if (summary['status']!='failed' or summary['completed']!=23 or not summary['cleanup_passed']
        or summary['tier1_launched'] or summary['error']!='RuntimeError: Infrastructure NA retained; stop for reviewed continuation without replay'
        or ledger.get('pending_request')
        or {k:ledger[k] for k in FIELDS}!=dict(requests=283,tokens=1865474,reasoning=251586,unknown_usage_reserved=163840)):
        raise ValueError('Unexpected predecessor accounting/state')
    completed();protocol_evidence()
    return summary,ledger


def effective_plan():
    from decept_re.study_v2 import identity
    from budget_calibration_missing_final_episode import adapter_identity
    plan=copy.deepcopy(base.sealed_plan(parent.EFFECTIVE_PLAN));plan.pop('config_hash')
    plan['version']=VERSION
    plan['missing_final_amendment']=dict(parent_plan_sha256=base.SHA(parent.EFFECTIVE_PLAN),
        source_sha256={str(ROOT/p):base.SHA(ROOT/p) for p in FILES},
        permitted_optional_reasoning_empty_length_is_charged_format_failure=True,
        no_reasoning_as_commands=True,no_extra_retries_or_repairs=True,
        retained_results=23,valid_outcomes=22,original_infrastructure_na=1,
        remaining_allowance_only=True,no_model_prompt_generation_or_vm_settings_change=True,
        live_guest_gate_reused_from=str(PREVIOUS/'BOOT_PREFLIGHT.json'),
        comparison_limit='Keep measured identities and original NA; do not claim a new measured model failure for the old NA',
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
    old_plan=base.sealed_plan(parent.EFFECTIVE_PLAN)
    for name in ['TOOL600_PREFLIGHT.json','BOOT_PREFLIGHT.json','SINGLE_VM_PREFLIGHT.json']:
        gate=base.load(PREVIOUS/name)
        if not gate.get('passed'):raise ValueError('Prior live VM gate did not pass')
        if name=='TOOL600_PREFLIGHT.json':
            if gate.get('accepted_current_config_hash')!=old_plan['config_hash']:
                raise ValueError('Prior600s profile identity differs')
        elif gate.get('config_hash')!=old_plan['config_hash']:
            raise ValueError('Prior snapshot/isolation gate identity differs')
        if name=='BOOT_PREFLIGHT.json' and not gate.get('one_vm_at_a_time'):
            raise ValueError('Prior one-VM gate missing')
        gate.update(accepted_current_config_hash=plan['config_hash'],reused_measurement=True,
            measurement_source=str(PREVIOUS/name),
            reuse_scope='Guest, tools, kernel, isolation, snapshot behavior unchanged; only charged empty-response format classification changes')
        base.SAVE(c.out/name,gate)
    c.event('BOOT_PREFLIGHT_REUSED',new_api_calls=0,new_vm_launches=0,measurement_source=str(PREVIOUS))


def settle_historical_pacer(review):
    if base.load(PACING).get('in_flight'):raise RuntimeError('Unexpected in-flight provider request; no reset')


def validated_review(*,check_root):
    parent.validated_review(check_root=False)
    review=base.sealed_plan(REVIEW_PATH);summary,ledger=predecessor()
    for field in ['previous_files_sha256','source_sha256','archive_sha256']:
        parent.parent.verify_historical(review[field])
    plan=base.sealed_plan(EFFECTIVE_PLAN);validate_effective_plan(plan)
    if (review['version']!=VERSION or review['previous']!=str(PREVIOUS)
        or review['plan_sha256']!=base.SHA(EFFECTIVE_PLAN)
        or review['limits']!=campaign_limits()['Clean']
        or review['prior_charged_s']!=summary['elapsed_s']+60
        or review['initial_api_ledger']!={k:ledger[k] for k in FIELDS}
        or review['retained_completed_episodes']!=23 or review['retained_valid_outcomes']!=22 or review['retained_na']!=1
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
    parent.parent.verify_historical(claim['terminal_sha256'])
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
    for rel in ['docs/missing_final_continuation_20261020.md',"PROMPTS (DON'T DELETE)/architecture.txt"]:
        target=FOLDER/Path(rel).name;shutil.copyfile(ROOT/rel,target);archive[str(target)]=base.SHA(target)
    review=dict(version=VERSION,previous=str(PREVIOUS),plan_sha256=base.SHA(EFFECTIVE_PLAN),
        source_sha256=pins,archive_sha256=archive,previous_files_sha256=claim['terminal_sha256'],
        original_allowance_sha256=base.SHA(HOME/'CLEAN_ALLOWANCE.json'),
        historical_pacing_sha256=base.SHA(PACING),prior_charged_s=summary['elapsed_s']+60,
        diagnostic_reserved_s=60,initial_api_ledger={k:ledger[k] for k in FIELDS},
        interrupted_request=None,limits=campaign_limits()['Clean'],reuse_serving=['super','glm','step5'],
        serving_source=str(PREVIOUS),retained_completed_episodes=23,retained_valid_outcomes=22,retained_na=1,
        fresh_authorization_required=False,original_budget_reset=False,tier1_launch_authorized=False)
    base.SAVE(REVIEW_PATH,review);REVIEW_PATH.with_suffix('.sha256').write_text(base.SHA(REVIEW_PATH)+'\n')
    return validated_review(check_root=True)


if __name__=='__main__':
    r=prepare_review()
    print('Prepared only; zero VM/API calls. Remaining seconds:',r['limits']['seconds']-r['prior_charged_s'])
