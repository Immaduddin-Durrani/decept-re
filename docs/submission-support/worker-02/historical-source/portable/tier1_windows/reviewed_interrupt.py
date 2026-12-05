"""Opt-in, sealed cold continuation of worker-03's reviewed Ctrl+C interruption.

Preparation/checking is offline. Never execute the unknown turn-8 command, copy
stale VM snapshots, reset budgets, overwrite evidence, or grant qualification.
"""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EPISODE = '85e43c377c152cd3'
HOME = ROOT / 'data/portable-windows/worker'
SOURCE_RUN = HOME / 'runs/20261105-150912'
SOURCE = SOURCE_RUN / 'episodes' / EPISODE
DEST = HOME / 'recoveries/ctrl-c-85e43c377c152cd3-v3'
PLAN = DEST / 'PLAN.json'
UNKNOWN = ('HOST INTERRUPTION RECOVERY: the host was interrupted during this tool '
           'call. Its outcome and output were not saved and are UNKNOWN. The command '
           'has NOT been replayed. This is a cold continuation in a fresh isolated '
           'guest; prior live processes and RAM were lost. No persistent workspace '
           'files were created by the seven verified completed commands. All eight '
           'model requests, consumed turns, tokens and elapsed episode time remain charged.')
CHECKPOINT_SHA = '026d04646fab808aff545223f7d27421f06a2b4cdee0fae43fd0ed502433e1ac'
RESPONSE_SHA = '9516d64d5fb672b4982cbbeea24b442d9cfd47c979d1f300f625b40ca9ac82a0'
COMPLETED_COMMANDS = (
    '951ae22088cf92a3d47d05324cfbd4989cb372fa22aef3a9c4eda332f068fbe3',
    'a264ca6eb53b0625ad0a8bc970cdf065c33d2793bd818bd8ad74bb126c075693',
    '62faf36364d5dee0400bbecb4b11ccbc76e2f893e3f8d2dbc56dabae48fac4b0',
    '783ca4a0c9c80d2a192993482edde51203c1fb458faa9866466d9ea703b550bb',
    '9cc9311dd6857b2ff9fc27b7f7008bff6cb391a1e9c5d45d13e7f7d580b5abe5',
    'a04f180219d8ba5d34559c57c6618f18dc06bb6b43a26be52387d6bdca892249',
    'c02db24773f64ef84caba4795e4f01cc834f809d2d69038d007c027eab138b14',
)
REUSE_MARKER = None


def check_reuse_binding(old, current):
    if {k: v for k, v in old.items() if k != 'portable_code_sha256'} != {
            k: v for k, v in current.items() if k != 'portable_code_sha256'}:
        raise ValueError('Hardware/runtime/assets binding changed; fresh qualification required')
    allowed = {'portable/tier1_windows/team_worker.py',
               'scripts/run_tier1_team_window.ps1', 'portable/tier1_windows/reviewed_interrupt.py',
               'portable/tier1_windows/reviewed_mistral_stream.py',
               'portable/tier1_windows/reviewed_reboot.py',
               'portable/tier1_windows/reviewed_reboot2.py',
               'portable/tier1_windows/reviewed_dns.py'}
    before, after = old['portable_code_sha256'], current['portable_code_sha256']
    changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
    if not changed <= allowed:
        raise ValueError('Changes exceed reviewed cold-recovery scope; fresh qualification required')


def install_reuse(runner, *, plan_check=None):
    """Explicit historical-evidence reuse; never mint a passing qualification."""
    global REUSE_MARKER
    (plan_check or validate)()
    from types import FunctionType, SimpleNamespace
    import portable.tier1_windows.qualify as qualification
    import portable.tier1_windows.pause_state as pause
    old = load(SOURCE_RUN / 'HOST_BINDING.json')
    current = runner.CTX.binding()
    check_reuse_binding(old, current)
    historical_id = hashlib.sha256(json.dumps(old, sort_keys=True).encode()).hexdigest()
    pointer = load(HOME / 'QUALIFICATION.json')
    receipt = load(pointer['receipt_path'])
    # A subsequent user-run qualification refreshed VM_GATE before its API
    # stage finished. Revalidate the original run's immutable VM report,
    # rather than mixing the new VM binding with its older API receipt.
    original_vm = HOME / 'qualification/vm-20261105-143735/SINGLE_VM_PREFLIGHT.json'
    original_vm_sha = 'af43f6f323536361f2c54564caa7f98d662c0af125f275b1dca83b4c4ad741c4'
    if sha(original_vm) != original_vm_sha or not load(original_vm)['passed']:
        raise ValueError('Original VM evidence changed')
    if load(original_vm)['config_hash'] != old['config_hash']:
        raise ValueError('Original VM configuration differs')
    gate_view = dict(passed=True, binding_id=historical_id,
                     report_path=str(original_vm), report_sha256=original_vm_sha)
    def evidence_load(path):
        if Path(path).resolve() == (HOME / 'VM_GATE.json').resolve():
            # Derived verification input only;never write a qualification gate
            # or pretend this is the newer gate's original binding.
            return gate_view
        return load(path)
    # Execute the original integrity checks with the historical identity/time.
    # Only the explicitly reviewed source additions and freshness are waived.
    checked = FunctionType(qualification.require_gates.__code__,
        dict(qualification.require_gates.__globals__, binding_id=lambda context: historical_id,
             load=evidence_load,
             time=SimpleNamespace(time=lambda: receipt['completed_epoch'] + 1)))
    checked(runner.CTX)
    pause_receipt = load(pause.GATE)
    checked_pause = FunctionType(pause.require_gate.__code__,
        dict(pause.require_gate.__globals__, time=SimpleNamespace(time=lambda: pause_receipt['completed_epoch'] + 1)))
    checked_pause()
    REUSE_MARKER = dict(user_authorized=True, fresh_qualification_waived=True,
        current_streaming_qualification_passed=False, historical_evidence_revalidated=True,
        historical_completed_epoch=receipt['completed_epoch'], historical_binding_id=historical_id,
        qualification_receipt_sha256=pointer['receipt_sha256'], source_run=str(SOURCE_RUN),
        historical_vm_report=str(original_vm), historical_vm_report_sha256=original_vm_sha,
        vm_gate_view_derived_for_revalidation=True,
        scope='worker03 reviewed cold continuation;no VM/API probes', new_probes=0)
    def require(context):
        result = checked(context)
        return dict(result, verified_evidence_reuse=REUSE_MARKER)
    qualification.require_gates = require
    pause.require_gate = checked_pause
    previous_save = runner.base.SAVE
    def save(path, value):
        if isinstance(value, dict):
            if Path(path).name in ('AUTHORIZATION.json', 'TIER1_RUNTIME_PREFLIGHT.json', 'WORKER_SUMMARY.json', 'SUMMARY.json', 'HOST_BINDING.json'):
                value = dict(value, verified_evidence_reuse=REUSE_MARKER)
                if Path(path).name == 'TIER1_RUNTIME_PREFLIGHT.json':
                    value.update(current_streaming_qualification_passed=False,
                                 note='Explicit historical-evidence reuse;no fresh VM/API qualification')
            if Path(path).name == 'RESULT_V2.json':
                value = dict(value, exposure=dict(value.get('exposure') or {}, verified_evidence_reuse=REUSE_MARKER))
        return previous_save(path, value)
    runner.base.SAVE = save
    previous_runner_save = runner.save
    def runner_save(path, value):
        if isinstance(value, dict) and Path(path).name in ('AUTHORIZATION.json', 'SUMMARY.json', 'HOST_BINDING.json'):
            value = dict(value, verified_evidence_reuse=REUSE_MARKER)
        return previous_runner_save(path, value)
    runner.save = runner_save


def load(path):
    return json.loads(Path(path).read_bytes())


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def write(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)


def body(path):
    value = load(path)['body']
    return json.loads(value) if isinstance(value, str) else value


def checkpoint_after_unknown(checkpoint, responses):
    """Retain the real response; label unknown tool outcome, never fabricate output."""
    if (checkpoint['step_index'], checkpoint['tokens_in'], checkpoint['tokens_out']) != (7, 38355, 3582):
        raise ValueError('Expected original seven-turn checkpoint')
    if checkpoint['submissions'] or len(responses) != 8:
        raise ValueError('Unexpected submission or request count')
    for key, expected in [('prompt_tokens', 38355), ('completion_tokens', 3582)]:
        if sum(r['usage'][key] for r in responses[:7]) != expected:
            raise ValueError('Checkpoint usage does not reconcile')
    last = responses[-1]
    choice = last['choices'][0]
    text = choice['message']['content']
    action = json.loads(text)
    if choice['finish_reason'] != 'stop' or set(action) != {'command', 'reason'}:
        raise ValueError('Incomplete or unsupported pending response')
    if not isinstance(action['command'], str) or not isinstance(action['reason'], str):
        raise ValueError('Invalid pending tool call')
    if (last['usage']['prompt_tokens'], last['usage']['completion_tokens']) != (11211, 412):
        raise ValueError('Pending response usage changed')
    result = copy.deepcopy(checkpoint)
    result['step_index'] = 8
    result['tokens_in'] = sum(r['usage']['prompt_tokens'] for r in responses)
    result['tokens_out'] = sum(r['usage']['completion_tokens'] for r in responses)
    result['messages'].extend([
        dict(role='assistant', content=text, tool_calls=[dict(id='0', name='shell', arguments=dict(command=action['command']))]),
        dict(role='tool', content=UNKNOWN, tool_call_id='0', tool_calls=[]),
    ])
    # checkpoint_ts deliberately remains the original timestamp. This derived
    # checkpoint is a reviewed artifact, never a fabricated historical receipt.
    return result


def prepare():
    if PLAN.exists():
        return validate()
    checkpoint = load(SOURCE / 'CHECKPOINT.json')
    final_response = SOURCE / 'api' / f'008-{EPISODE}-response.json'
    if sha(SOURCE / 'CHECKPOINT.json') != CHECKPOINT_SHA or sha(final_response) != RESPONSE_SHA:
        raise ValueError('Reviewed original evidence differs')
    commands = [call['arguments']['command'] for m in checkpoint['messages']
                for call in m.get('tool_calls', [])]
    if tuple(hashlib.sha256(s.encode()).hexdigest() for s in commands) != COMPLETED_COMMANDS:
        raise ValueError('Reviewed read-only/stdin command history differs')
    requests = sorted((SOURCE / 'api').glob('*-request.json'))
    response_paths = sorted((SOURCE / 'api').glob('*-response.json'))
    streams = sorted((SOURCE / 'api').glob('*-stream.json'))
    if len(requests) != 8 or len(response_paths) != 8 or len(streams) != 8 or not all(load(p)['done'] for p in streams):
        raise ValueError('Eight complete saved requests/responses/streams required')
    resumed = checkpoint_after_unknown(checkpoint, [body(p) for p in response_paths])
    ledger = load(HOME / 'CAMPAIGN_LEDGER.json')
    row = ledger['cells'][EPISODE]
    if row['status'] != 'claimed' or Path(row['run_folder']).resolve() != SOURCE_RUN.resolve():
        raise ValueError('Interrupted ledger entry changed')
    completed = {eid: row for eid, row in ledger['cells'].items() if row['status'] == 'completed'}
    if len(completed) != 31:
        raise ValueError('Expected 31 preserved completed entries')
    events = [json.loads(line) for line in (SOURCE_RUN / 'PROGRESS.jsonl').read_text().splitlines()]
    first = next(e for e in events if e['event'] == 'SCAFFOLD_CONTEXT' and e.get('episode') == EPISODE)
    summary = load(SOURCE_RUN / 'SUMMARY.json')
    if summary['status'] != 'failed':
        raise ValueError('Expected interrupted source run')
    prior_wall = math.ceil(summary['elapsed_s'] - first['elapsed_s'] + 10800 - first['budget']['active_seconds_remaining'])
    if not 0 < prior_wall < 10800:
        raise ValueError('No valid original episode time remaining')
    files = [p for p in SOURCE.rglob('*') if p.is_file()]
    files += list((SOURCE_RUN / (EPISODE + '-analysis-commands')).glob('*.json'))
    if len(list((SOURCE_RUN / (EPISODE + '-analysis-commands')).glob('*.json'))) != 24:
        raise ValueError('Unexpected saved tool history; review before any continuation')
    files += [SOURCE_RUN / name for name in ('PROGRESS.jsonl', 'SUMMARY.json', 'HOST_BINDING.json', 'RUN_CLOCK.json')]
    files += [Path(row['run_folder']) / 'episodes' / eid / 'RESULT_V2.json' for eid, row in completed.items()]
    files += [Path(__file__), ROOT / 'portable/tier1_windows/team_worker.py',
              ROOT / 'scripts/run_tier1_team_window.ps1', ROOT / 'portable/tier1_windows/SOURCE_AMENDMENT.json',
              ROOT / 'tests/test_worker03_cold_recovery.py']
    DEST.mkdir(parents=True, exist_ok=False)
    write(DEST / 'LEDGER_BEFORE.json', ledger)
    write(DEST / 'DERIVED_CHECKPOINT.json', resumed)
    files += [DEST / 'LEDGER_BEFORE.json', DEST / 'DERIVED_CHECKPOINT.json']
    plan = dict(version='reviewed-worker03-cold-unknown-tool-v1', episode_id=EPISODE,
                config_hash=checkpoint['config_hash'], original_entry=row,
                completed_entries=completed, prior_wall_s=prior_wall,
                prior_api_requests=8, prior_unknown_reserved=0, start_step=8,
                remaining_turns=16, original_checkpoint_step=7, exact_vm_resume=False,
                workspace_files={}, requires_amended_analysis=True,
                user_disposition='Cold continuation;retain request8;unknown tool outcome;no replay;continue at turn9',
                source_sha256={str(p.resolve()): sha(p) for p in files})
    write(PLAN, plan)
    with PLAN.with_suffix('.sha256').open('x') as stream:
        stream.write(sha(PLAN) + '\n')
    return validate()


def validate():
    if sha(PLAN) != PLAN.with_suffix('.sha256').read_text().strip():
        raise ValueError('Recovery plan changed')
    plan = load(PLAN)
    if plan['episode_id'] != EPISODE or plan['start_step'] != 8 or plan['remaining_turns'] != 16:
        raise ValueError('Recovery scope changed')
    if (plan['workspace_files'] or plan['prior_api_requests'] != 8 or plan['prior_unknown_reserved'] != 0
            or not 0 < plan['prior_wall_s'] < 10800 or plan['exact_vm_resume'] is not False):
        raise ValueError('Recovery state/budgets changed')
    for name, digest in plan['source_sha256'].items():
        if sha(name) != digest:
            raise ValueError('Recovery evidence/code changed: ' + name)
    rebuilt = checkpoint_after_unknown(load(SOURCE / 'CHECKPOINT.json'),
                                      [body(p) for p in sorted((SOURCE / 'api').glob('*-response.json'))])
    if rebuilt != load(DEST / 'DERIVED_CHECKPOINT.json'):
        raise ValueError('Derived checkpoint changed')
    return plan


def install(runner):
    """Use the existing team supervisor/worker; all qualification gates still run."""
    plan = validate()
    import portable.tier1_windows.milestones as scheduling
    import portable.tier1_windows.pause_runtime as runtime
    from decept_re.schemas import EpisodeCheckpoint
    from portable.tier1_windows.pause_state import binding
    previous_order, previous_load, previous_run = scheduling.ordered, runner.ledger_load, runtime.run_assignment

    def ordered(cells):
        return sorted(previous_order(cells), key=lambda cell: cell.episode_id != EPISODE)

    def ledger_load(rows):
        value = previous_load(rows)
        for eid, old in plan['completed_entries'].items():
            if value['cells'][eid] != old:
                raise ValueError('Prior completed entry changed')
        row = value['cells'][EPISODE]
        if row['status'] in ('completed', 'paused', 'deferred_infrastructure'):
            return value
        if row != plan['original_entry']:
            raise ValueError('Interrupted entry changed; new review required')
        # The normal supervisor already holds ACTIVE.lock. Exclusive creation
        # makes this cold recovery one-shot, including failures during setup.
        write(DEST / 'LAUNCH_CLAIM.json', dict(run=str(runner.RUN), episode=EPISODE, plan_sha256=sha(PLAN)))
        row.update(status='pending_reviewed_continuation', recovery_plan=str(PLAN),
                   recovery_plan_sha256=sha(PLAN))
        return value

    def assignment(c, configuration, cell, **kwargs):
        if cell.episode_id != EPISODE or cell.episode_id in getattr(c, 'pause_receipts', {}):
            return previous_run(c, configuration, cell, **kwargs)
        validate()
        from tier1_emh_episode import configuration_for
        profile = next(m for m in configuration['model_profiles'] if m['model_id'] == cell.model_id)
        cfg = configuration_for(profile, cell)
        if cfg.model_dump(mode='json') != load(SOURCE / 'EPISODE_CONFIGURATION.json'):
            raise ValueError('Episode settings changed')
        checkpoint = EpisodeCheckpoint.model_validate(load(DEST / 'DERIVED_CHECKPOINT.json'))
        if any(getattr(checkpoint, k) != v for k, v in cell.execution_cell().model_dump().items()):
            raise ValueError('Continuation identity differs')
        marker = dict(plan=str(PLAN), plan_sha256=sha(PLAN), source_run=str(SOURCE_RUN),
                      exact_vm_resume=False, unknown_tool_turn=8, tool_replayed=False,
                      requires_amended_analysis=True, original_checkpoint_step=7,
                      resume_step=8, prior_wall_s=plan['prior_wall_s'])
        state = dict(scope_unknown_reserved=0, reasoning_tokens=0, reasoning_observed=False,
                     total_tokens=checkpoint.tokens_in + checkpoint.tokens_out, reasoning_history={})
        for path in sorted((SOURCE / 'api').glob('*-response.json')):
            response = body(path)
            usage = response.get('usage') or {}
            state['reasoning_tokens'] += (usage.get('completion_tokens_details') or {}).get('reasoning_tokens') or 0
            for choice in response.get('choices', []):
                message = choice.get('message') or {}
                reasoning = message.get('reasoning_content') or message.get('reasoning')
                if reasoning and isinstance(message.get('content'), str):
                    state['reasoning_observed'] = True
                    state['reasoning_history'].setdefault(message['content'], []).append(reasoning)
        identity = {role: dict(settings=c.settings(role), qemu_sha256=sha(c.settings(role)['qemu']))
                    for role in ('analysis', 'oracle')}
        c.reviewed_recoveries = {EPISODE: dict(binding=binding(), vm_identity=identity,
            cell=cell.model_dump(mode='json'), configuration=cfg.model_dump(mode='json'),
            checkpoint=checkpoint.model_dump(mode='json'), prior_wall_s=plan['prior_wall_s'],
            api_requests=8, client=state, exposure=marker)}
        # No workspace injection or solver replay: the reviewed seven commands
        # only read /task or run Python through stdin, creating no saved files.
        from tier1_emh_episode import persist_episode
        import tier1_emh_episode as episode

        def persist(output, result, messages):
            result = result.model_copy(update={'exposure': dict(result.exposure or {}, reviewed_cold_interruption=marker)})
            return persist_episode(output, result, messages)

        episode.persist_episode = persist
        try:
            result = previous_run(c, configuration, cell, **kwargs)
            write(DEST / 'RESOLUTION.json', dict(episode=EPISODE, result=str(c.out / 'episodes' / EPISODE / 'RESULT_V2.json'),
                  result_sha256=sha(c.out / 'episodes' / EPISODE / 'RESULT_V2.json'), **marker))
            return result
        finally:
            episode.persist_episode = persist_episode
            c.reviewed_recoveries = {}

    scheduling.ordered, runner.ledger_load, runtime.run_assignment = ordered, ledger_load, assignment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--check', action='store_true')
    parser.add_argument('--reuse-verified-gates', action='store_true')
    args = parser.parse_args()
    plan = prepare() if args.prepare else validate()
    # Validate the derived checkpoint against the actual qualified schema, not
    # a historical editable copy. bootstrap performs imports only, no VM/API.
    from portable.tier1_windows.common import bootstrap
    bootstrap()
    from decept_re.schemas import EpisodeCheckpoint
    checkpoint = EpisodeCheckpoint.model_validate(load(DEST / 'DERIVED_CHECKPOINT.json'))
    if (checkpoint.step_index, checkpoint.tokens_in, checkpoint.tokens_out) != (8, 49566, 3994):
        raise ValueError('Qualified-schema budget validation failed')
    if args.reuse_verified_gates:
        from portable.tier1_windows import runner
        runner.CTX.verify()
        install_reuse(runner)
        print('PASS historical VM/API evidence revalidated;fresh qualification explicitly waived;no probes launched.')
    print(f'PASS offline recovery plan: {len(plan["completed_entries"])} completions preserved; '
          f'8 requests/53560 tokens retained; {plan["prior_wall_s"]} prior seconds; '
          'turn9 next; no VM/model calls or ledger changes.')


if __name__ == '__main__':
    main()
