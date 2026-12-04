"""One separate, user-launched 25->30-turn progress-aware continuation; never replaces pilot results.

The finished guest was retired. Restore conversation and public disassembly files
in a fresh isolated guest, not an exact VM snapshot. No solution hints are added.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT / 'data/pilot-harder/capability-v1'
SOURCE = HOME / 'run-mistral-hard-plus6'
OLD_ID = '3cf42352fed2d5fa'
RUN_NAME = 'run-mistral-turn26-stream900'
OUT = HOME / RUN_NAME
PLAN = OUT / 'DIAGNOSTIC_PLAN.json'
NOTICE = ('Separate diagnostic continuation after completed turn 25. Continue at turn 26, '
          'with at most five further response/tool turns, ending at turn 30. '
          'Streaming now allows 180 seconds to first meaningful token, 60 seconds '
          'of inactivity, and 900 seconds per attempt, bounded by remaining episode time. '
          'One backup-key attempt is allowed after a timeout. Previous spending is retained. '
          'The guest is fresh with the same reconstructed disassembly files; continue independently.')
WORKSPACE = ('cd /work && objdump -d /task/program > dis.txt && cp dis.txt full.txt '
             '&& objdump -d --start-address=0x11c0 --stop-address=0x14f9 /task/program > dis11c0.txt '
             '&& objdump -s -j .rodata /task/program > rodata.txt')


def read(path):
    return json.loads(Path(path).read_bytes())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_files():
    folder = SOURCE / 'episodes' / OLD_ID
    return [folder / n for n in ('CHECKPOINT.json', 'EPISODE_CONFIGURATION.json', 'RESULT_V2.json', 'STEP_INDEX.jsonl', 'API_ACCOUNTING.json')] + [
        SOURCE / n for n in ('PILOT_LEDGER.json', 'RESULTS_V2.jsonl')]


def prepare():
    if PLAN.exists():
        return validate()
    result = read(SOURCE / 'episodes' / OLD_ID / 'RESULT_V2.json')
    cp = read(SOURCE / 'episodes' / OLD_ID / 'CHECKPOINT.json')
    a, e = result['assignment'], result['execution']
    if (a['program_id'] != 'eval-pilot-08' or a['model_id'] != 'mistralai/mistral-large-4-1t-a52b'
            or e['termination_reason'] != 'infra_error' or e['steps'] != 25 or e['outcome'] is not None
            or cp['step_index'] != 25 or cp['submissions']):
        raise ValueError('Expected retained infrastructure NA after completed turn25 without submissions')
    step = json.loads((SOURCE / 'episodes' / OLD_ID / 'STEP_INDEX.jsonl').read_text().splitlines()[-1])
    if (step['step'], step['tokens_in'], step['tokens_out']) != (25, cp['tokens_in'], cp['tokens_out']):
        raise ValueError('Checkpoint and terminal accounting differ')
    source_code = [Path(__file__), ROOT / 'scripts/resume_mistral_turn26.ps1'] + [
        ROOT / 'tools/route_screen' / n for n in ('pilot_run.py', 'pilot_roster.py',
            'tier1_calibrated_runtime.py', 'tier1_episode_calibrated_v3.py', 'post60_format_episode.py',
            'mistral_progress900_client.py', 'mistral_progress900_transport.py', 'step5_stream_client.py')]
    plan = dict(version='mistral-turn26-stream900-v1', source_episode=OLD_ID, source_run=str(SOURCE),
        start_step=25, max_step=30, extra_turns=5, prior_wall_s=e['wall_s'],
        prior_unknown_reserved=read(SOURCE / 'episodes' / OLD_ID / 'API_ACCOUNTING.json')['episode_unknown_reserved'], original_result_preserved=True,
        original_results_replaced=False, diagnostic_only=True, exact_vm_resume=False,
        workspace_reconstruction=WORKSPACE, notice=NOTICE,
        transport_policy=dict(first_token_seconds=180, inactivity_seconds=60, total_attempt_seconds=900, max_attempts=2),
        source_sha256={str(p): sha(p) for p in source_files() + source_code})
    OUT.mkdir(parents=True, exist_ok=False)
    PLAN.write_text(json.dumps(plan, indent=2) + '\n', encoding='utf-8')
    PLAN.with_suffix('.sha256').write_text(sha(PLAN) + '\n', encoding='ascii')
    return validate()


def validate():
    if sha(PLAN) != PLAN.with_suffix('.sha256').read_text().strip():
        raise ValueError('Diagnostic plan changed')
    plan = read(PLAN)
    for name, expected in plan['source_sha256'].items():
        if sha(name) != expected:
            raise ValueError('Pinned source/evidence changed: ' + name)
    if plan['extra_turns'] != 5 or plan['max_step'] != 30 or plan['notice'] != NOTICE:
        raise ValueError('Diagnostic scope changed')
    return plan


def continued_checkpoint(cell, plan):
    from decept_re.schemas import EpisodeCheckpoint
    value = read(SOURCE / 'episodes' / OLD_ID / 'CHECKPOINT.json')
    value.update(cell.execution_cell().model_dump(mode='json'))
    value['messages'].append(dict(role='user', content=plan['notice']))
    return EpisodeCheckpoint.model_validate(value)


def configure(plan):
    os.environ.update(PILOT_RUN_NAME=RUN_NAME, PILOT_ROSTER='four', PILOT_TURNS='30',
                      PILOT_ONLY_MODELS='mistral', PILOT_SKIP_MODELS='', PILOT_ONLY_TIERS='hard')
    import pilot_run as pilot
    pilot.RUN, pilot.LEDGER, pilot.RESULTS = OUT, OUT / 'PILOT_LEDGER.json', OUT / 'PILOT_RESULTS.jsonl'
    pilot.REQUESTS, pilot.TOKENS = 40, 1_100_000
    pilot.REQUEST_HEADROOM, pilot.TOKEN_HEADROOM = 16, 700_000
    original_cfg = pilot.pilot_configuration
    original_cells = pilot.cell_rows

    def configuration(parent, programs):
        cfg = original_cfg(parent, programs)
        cfg['diagnostic_continuation'] = plan
        for model in cfg['model_profiles']:
            if model['model_id'] == 'mistralai/mistral-large-4-1t-a52b':
                model['adapter_sha256'] = hashlib.sha256(json.dumps(dict(parent=model['adapter_sha256'], transport=plan['transport_policy'], source=plan['source_sha256']), sort_keys=True).encode()).hexdigest()
        cfg.pop('config_hash')
        cfg['config_hash'] = hashlib.sha256(json.dumps(cfg, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        return cfg

    def cells(cfg, programs, records, episode_id):
        rows = [r for r in original_cells(cfg, programs, records, episode_id)
                if r['program_id'] == 'eval-pilot-08' and r['model_id'] == 'mistralai/mistral-large-4-1t-a52b']
        old = read(SOURCE / 'episodes' / OLD_ID / 'RESULT_V2.json')['assignment']
        if len(rows) != 1 or any(rows[0][k] != old[k] for k in ('binary_sha256', 'seed', 'variant', 'trial', 'model_id', 'program_id')):
            raise ValueError('Continuation binary or assignment differs')
        return rows

    pilot.pilot_configuration, pilot.cell_rows = configuration, cells
    return pilot


def install_bridge(plan):
    import tier1_episode_calibrated_v3 as bridge
    original = bridge.run_study_episode

    def run(cell, config, sandbox, pristine, traps, client, observer, **kwargs):
        from decept_re.schemas import ProjectConfig
        before = read(SOURCE / 'episodes' / OLD_ID / 'EPISODE_CONFIGURATION.json')
        expected = copy.deepcopy(before)
        expected['harness']['max_steps'] = 30
        expected['harness']['task_prompt'] = expected['harness']['task_prompt'].replace('Budgets: 24 turns', 'Budgets: 30 turns')
        if ProjectConfig.model_validate(expected).model_dump() != config.model_dump():
            raise ValueError('A limit or profile other than the turn cap changed')
        result = sandbox.shell(WORKSPACE, timeout=120)
        if result.returncode or result.timed_out:
            raise RuntimeError('Public disassembly reconstruction failed')
        client.scope_unknown_reserved = plan['prior_unknown_reserved']
        cp = continued_checkpoint(cell, plan)
        result, messages = original(cell, config, sandbox, pristine, traps, client, observer,
            resume=cp, prior_wall_s=plan['prior_wall_s'], **kwargs)
        result = result.model_copy(update={'execution': result.execution.model_copy(update={
            'slice_id': 'separate-mistral-turn26-stream900-only'})})
        from candidate_integration import SAVE
        SAVE(OUT / 'DIAGNOSTIC_RESULT.json', dict(diagnostic_only=True, original_result_replaced=False,
            source_episode=OLD_ID, extra_turns_used=result.execution.steps - 25,
            solved=result.execution.outcome, termination=result.execution.termination_reason,
            exact_vm_resume=False, cumulative_wall_s=result.execution.wall_s,
            cumulative_tokens=result.execution.tokens_in + result.execution.tokens_out))
        return result, messages

    bridge.run_study_episode = run


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    for name in ('prepare', 'check', 'run', 'worker'):
        group.add_argument('--' + name, action='store_true')
    p.add_argument('--hours', type=float, default=4)
    p.add_argument('--max-episodes', type=int, default=1)
    p.add_argument('--confirm')
    args = p.parse_args()
    if args.prepare:
        prepare()
        print('Prepared one turn26-30 streaming diagnostic; no VM or API calls.')
        return
    plan = validate()
    if args.check:
        print('Validated: source infrastructure NA preserved; turns 26-30; conversation continuation in fresh VM; no calls.')
        return
    if args.hours != 4 or args.max_episodes != 1:
        p.error('Exactly 4 launch hours and one diagnostic episode are allowed')
    pilot = configure(plan)
    if args.run:
        if args.confirm != 'AUTHORIZE MISTRAL TURN26 4.00H':
            p.error('Exact typed authorization required')
        with (OUT / 'LAUNCH_CLAIM').open('x', encoding='ascii') as f:
            f.write('One diagnostic attempt; never auto-replay.\n')
        return pilot.supervise(4, 1, False, worker_entry=Path(__file__))
    pilot.base.dependencies(pilot.CODE_ROOT)
    install_bridge(plan)
    from mistral_progress900_client import install
    install()
    try:
        return pilot.worker(4, 1, False)
    finally:
        validate()


if __name__ == '__main__':
    main()
