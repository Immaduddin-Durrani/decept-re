"""Reviewed continuation of the interrupted clean15; never a fresh allowance."""

import argparse
import copy
from pathlib import Path
import sys
import traceback
import qualification_pipeline as original
from qualification_retry import POLICY

PREVIOUS = 'data/tier0-clean-qualification/runs/699645268c644ea08815faf67e3eef9e'
PLAN = 'data/tier0-clean-qualification/plans/retry-amendment-v1/PLAN.json'


def validate_checkpoint(previous, old):
    summary = original.load(previous / 'SUMMARY.json')
    if len(summary['records']) != 2 or summary['cleanup_errors'] or not summary['previous_evidence_preserved']:
        raise ValueError('Unexpected original outcome or cleanup')
    first, interrupted = summary['records']
    if first['infra_error'] is not None or first['outcome'] is not False or interrupted['outcome'] is not None:
        raise ValueError('Unexpected retained/interrupted rows')
    folder = previous / 'cases' / interrupted['profile']
    cp = original.load(folder / 'CHECKPOINT.json')
    result = original.load(folder / 'RESULT.json')
    if cp['step_index'] != 3 or cp['submissions'] or result['wall_s'] >= 600:
        raise ValueError('No reviewed residual episode allowance')
    # This exact saved history contains only these two read-only commands; the third response was malformed.
    # No /work state, background process or filesystem mutation needs replay.
    commands = [c['arguments']['command'] for m in cp['messages'] for c in m.get('tool_calls', [])]
    expected = ['file /task/program && strings -n 8 /task/program | head -50',
                "objdump -d -M intel /task/program | sed -n '1,200p'"]
    if (commands != expected or original.SHA(folder / 'CHECKPOINT.json') !=
            'e9cb9048effcd6da571ec7f35158a57e48bb18c2530650acd9ad2257b998dd8f'):
        raise ValueError('Checkpoint workspace reconstruction has not been reviewed')
    error = original.load(next((folder / 'api').glob('004-*-error.json')))
    if error.get('request_timeout') is not True:
        raise ValueError('Interrupted request is not the reviewed timeout')
    responses = [original.load(p) for p in sorted((folder / 'api').glob('*-response.json'))]
    if len(responses) != 3:
        raise ValueError('Unexpected API response history')
    reasoning = sum((r['body'].get('usage', {}).get('completion_tokens_details') or {}).get('reasoning_tokens', 0) for r in responses)
    recovery = dict(label=interrupted['profile'], checkpoint=str(folder / 'CHECKPOINT.json'),
                    prior_wall_s=result['wall_s'], prior_case_wall_s=interrupted['wall_seconds'],
                    sequence=4, reasoning_tokens=reasoning, unknown_usage_reserved=16384,
                    workspace_reconstruction='fresh identical ELF; two read-only tool calls; malformed third response retained; no replay')
    return [first], recovery


def prepare(args):
    previous = args.inputs / PREVIOUS
    old = original.sealed_plan(previous / 'PLAN.json')
    original.verify_files(old['protected_sha256'])
    clock = original.load(previous / 'SUPERVISOR_CLOCK.json')
    allowance = args.inputs / 'data/tier0-clean-qualification/runs/ALLOWANCE.json'
    if original.load(allowance) != clock or clock['status'] != 'failed':
        raise ValueError('Original allowance changed or is active')
    retained, recovery = validate_checkpoint(previous, old)
    plan = copy.deepcopy(old)
    plan['cases'] = old['cases'][1:]
    plan['cells'] = [c['cell'] for c in plan['cases']]
    plan['retained_records'] = retained
    plan['checkpoint_recovery'] = recovery
    plan['initial_api_ledger'] = original.load(previous / 'SUMMARY.json')['api_ledger']
    # Add a diagnostic reserve within, never on top of, original caps.
    plan['continuation'] = dict(previous=str(previous), original_allowance=clock,
                                charged_s=clock['elapsed_s'] + 60,
                                diagnostic_charge_s=60, allowance_sha256=original.SHA(allowance))
    plan['transport_amendment'] = dict(policy=POLICY, prospective_only=True,
        prior_valid_result_retained=True, prior_incomplete_row_preserved=True,
        same_policy_for_all_remaining_models=True, original_episode_seconds=600,
        comparability='mixed transport versions; readiness review required, no silent pooling claim',
        rate_limit='40 RPM user-supplied assumption; three-second spacing targets <=20 RPM within this runner')
    plan['limits']['max_retries'] = POLICY['max_retries']
    plan['settings']['transport_amendment'] = plan['transport_amendment']
    sources = dict(plan['prepared_source_sha256'])
    for name in ['qualification_retry.py', 'qualification_retry_pipeline.py', 'qualification_retry_runtime.py']:
        path = args.inputs / 'tools/route_screen' / name
        sources[str(path)] = original.SHA(path)
    launcher = args.inputs / 'scripts/resume_and_monitor_clean_qualification.ps1'
    sources[str(launcher)] = original.SHA(launcher)
    plan['prepared_source_sha256'] = sources
    pins = dict(plan['protected_sha256'])
    pins.update(sources)
    pins.update({str(p): original.SHA(p) for p in previous.rglob('*') if p.is_file()})
    plan['protected_sha256'] = pins
    original.verify_files(pins)
    args.plan.parent.mkdir(parents=True, exist_ok=False)
    original.SAVE(args.plan, plan)
    args.plan.with_suffix('.sha256').write_text(original.SHA(args.plan) + '\n')
    print('Prepared, not launched:', args.plan, flush=True)


def reviewed_continuation(plan, allowed, previous):
    c = plan['continuation']
    if (Path(c['previous']).resolve() != Path(previous).resolve()
            or original.load(allowed / 'ALLOWANCE.json') != c['original_allowance']
            or original.SHA(allowed / 'ALLOWANCE.json') != c['allowance_sha256']):
        raise ValueError('Continuation identity/allowance changed; no replay')
    return c['charged_s']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for name in ['prepare', 'run', 'worker']:
        modes.add_argument('--' + name, action='store_true')
    parser.add_argument('--inputs', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--plan', type=Path)
    args = parser.parse_args()
    args.inputs = args.inputs.resolve()
    args.plan = args.plan or args.inputs / PLAN
    if args.prepare:
        return prepare(args) or 0
    plan = original.sealed_plan(args.plan)
    if plan.get('transport_amendment', {}).get('policy') != POLICY:
        raise ValueError('Unreviewed retry policy')
    args.root = Path(plan['code_root'])
    args.continue_from = Path(plan['continuation']['previous'])
    args.continuation_validator = reviewed_continuation
    args.worker_entry = 'qualification_retry_pipeline.py'
    if plan['version'] != original.VERSION or plan['phase'] != 'qualification' or str(args.inputs) != plan['inputs']:
        raise ValueError('Wrong continuation roots or phase')
    try:
        original.verify_authorization(args, plan)
        if args.worker:
            from qualification_retry_runtime import worker
            return worker(args)
        return original.supervise(args)
    except BaseException as error:
        if args.output and args.output.is_dir():
            (args.output / 'RUNNER_ERROR.log').write_text(traceback.format_exc())
            if not (args.output / 'SUMMARY.json').exists():
                original.SAVE(args.output / 'SUMMARY.json', dict(status='continuation_stopped', error=str(error)))
        print(type(error).__name__ + ': ' + str(error), flush=True)
        return 2


if __name__ == '__main__':
    sys.exit(main())
