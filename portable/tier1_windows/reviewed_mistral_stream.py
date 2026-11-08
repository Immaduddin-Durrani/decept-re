"""Reviewed worker03 turn10 cold continuation;no failed-output or solver replay."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
from .reviewed_interrupt import ROOT, HOME, load, sha, write, body

EPISODE = '72ac9135786436fd'
RUN = HOME / 'runs/20261105-221414'
SOURCE = RUN / 'episodes' / EPISODE
DEST = HOME / 'recoveries/mistral-stream-turn10-v1'
PLAN = DEST / 'PLAN.json'
CHECKPOINT_SHA = '6418a43dc10155bfeff192163879b6c8775642c340a89f5f65ad404c0a9d4b4f'
REQUEST_SHA = '11e229b076f492fe73757f53a3efd2ffa6d7bb33e287dc6b5b5f04bf212eef0a'
RESULT_SHA = '0c7796ef40e559f89b8d7a2c52deda967366faabcf40b47d2cb9d16e83e4e479'
HELD = {'c4992830844b2c69': 'completed-on-worker02',
        '9ae44f31859447df': 'completed-on-worker02',
        '64af6550da8f3e21': 'completed-on-worker02',
        '8db41d07616257fe': 'paused-on-worker02'}


def workspace(checkpoint):
    files = {}
    for message in checkpoint['messages']:
        for call in message.get('tool_calls', []):
            command = call['arguments'].get('command', '')
            match = re.match(r"cat > /work/(solve\.py|mitm\.py|mitm2\.py) <<'PY'\n(.*?)\nPY(?:\n|$)", command, re.S)
            if match:
                files[match[1]] = (match[2] + '\n').encode()
    if set(files) != {'solve.py', 'mitm.py', 'mitm2.py'}:
        raise ValueError('Reviewed workspace incomplete')
    return files


def accounting(checkpoint, responses, account):
    if (checkpoint['step_index'], checkpoint['tokens_in'], checkpoint['tokens_out']) != (10, 53340, 18831):
        raise ValueError('Expected saved turn10 accounting')
    if checkpoint['submissions'] or len(responses) != 10:
        raise ValueError('Unexpected submissions or completed response count')
    if (sum(r['usage']['prompt_tokens'] for r in responses),
            sum(r['usage']['completion_tokens'] for r in responses)) != (53340, 18831):
        raise ValueError('Completed provider usage differs from checkpoint')
    if (account['after']['requests'] - account['before']['requests'] != 13
            or account['episode_unknown_reserved'] != 61440
            or account['after']['unknown_usage_reserved'] - account['before']['unknown_usage_reserved'] != 61440):
        raise ValueError('Failed request accounting changed')
    if account['after']['tokens'] - account['before']['tokens'] != 72171:
        raise ValueError('Reported token accounting changed')


def prepare():
    if PLAN.exists():
        return validate()
    for path, digest in [(SOURCE / 'CHECKPOINT.json', CHECKPOINT_SHA),
                         (SOURCE / f'api/013-{EPISODE}-request.json', REQUEST_SHA),
                         (SOURCE / 'RESULT_V2.json', RESULT_SHA)]:
        if sha(path) != digest:
            raise ValueError('Reviewed source differs: ' + path.name)
    checkpoint = load(SOURCE / 'CHECKPOINT.json')
    account = load(SOURCE / 'API_ACCOUNTING.json')
    response_paths = sorted((SOURCE / 'api').glob('*-response.json'))
    accounting(checkpoint, [body(p) for p in response_paths], account)
    if len(list((SOURCE / 'api').glob('*-request.json'))) != 13:
        raise ValueError('Request history changed')
    failed = load(SOURCE / f'api/013-{EPISODE}-stream.json')
    if failed['done'] is not False or failed['usage'] is not None or (SOURCE / f'api/013-{EPISODE}-response.json').exists():
        raise ValueError('Expected incomplete request13;never consume diagnostic output')
    result = load(SOURCE / 'RESULT_V2.json')
    if result['execution']['steps'] != 10 or result['execution']['termination_reason'] != 'infra_error':
        raise ValueError('Unexpected original result')
    if not 0 < result['execution']['wall_s'] < 10800:
        raise ValueError('No remaining original episode time')
    if not load(RUN / 'FINAL_CLEANUP.json')['passed'] or not load(RUN / 'WORKER_SUMMARY.json')['cleanup_passed']:
        raise ValueError('Prior cleanup did not pass')
    ledger = load(HOME / 'CAMPAIGN_LEDGER.json')
    original = ledger['cells'][EPISODE]
    if original['status'] != 'infra_na' or Path(original['run_folder']).resolve() != RUN.resolve():
        raise ValueError('Interrupted entry changed')
    if any(ledger['cells'][eid]['status'] != 'pending' for eid in HELD):
        raise ValueError('External conflict ledger states changed;review before continuation')
    completed = {eid: row for eid, row in ledger['cells'].items() if row['status'] == 'completed'}
    if len(completed) != 41:
        raise ValueError('Expected 41 retained completions')
    content = workspace(checkpoint)
    files = [p for p in SOURCE.rglob('*') if p.is_file()]
    files += list((RUN / (EPISODE + '-analysis-commands')).glob('*.json'))
    files += [RUN / name for name in ('PROGRESS.jsonl', 'SUMMARY.json', 'WORKER_SUMMARY.json', 'FINAL_CLEANUP.json', 'HOST_BINDING.json')]
    files += [Path(row['run_folder']) / 'episodes' / eid / 'RESULT_V2.json' for eid, row in completed.items()]
    files += [Path(__file__), ROOT / 'portable/tier1_windows/reviewed_interrupt.py',
              ROOT / 'portable/tier1_windows/team_worker.py', ROOT / 'portable/tier1_windows/SOURCE_AMENDMENT.json',
              ROOT / 'scripts/run_tier1_team_window.ps1', ROOT / 'tests/test_mistral_stream_recovery.py']
    DEST.mkdir(parents=True, exist_ok=False)
    for name, data in content.items():
        with (DEST / name).open('xb') as stream:
            stream.write(data)
        files.append(DEST / name)
    write(DEST / 'LEDGER_BEFORE.json', ledger)
    files.append(DEST / 'LEDGER_BEFORE.json')
    plan = dict(version='reviewed-mistral-stream-turn10-v1', episode_id=EPISODE,
        config_hash=checkpoint['config_hash'], original_entry=original, completed_entries=completed,
        checkpoint_sha256=CHECKPOINT_SHA, prior_wall_s=result['execution']['wall_s'],
        start_step=10, remaining_turns=14, prior_api_requests=13, prior_unknown_reserved=61440,
        prior_reported_tokens=72171, exact_vm_resume=False, requires_amended_analysis=True,
        held_external_ids=HELD, workspace_files={name: hashlib.sha256(data).hexdigest() for name, data in content.items()},
        note='Restore original checkpoint and exact script bytes only;no solver replay;failed request13 output never executable;diagnostic responses excluded.',
        source_sha256={str(p.resolve()): sha(p) for p in files})
    write(PLAN, plan)
    with PLAN.with_suffix('.sha256').open('x') as stream:
        stream.write(sha(PLAN) + '\n')
    return validate()


def validate():
    if sha(PLAN) != PLAN.with_suffix('.sha256').read_text().strip():
        raise ValueError('Recovery plan changed')
    plan = load(PLAN)
    if (plan['episode_id'], plan['start_step'], plan['remaining_turns'], plan['prior_api_requests'],
            plan['prior_unknown_reserved']) != (EPISODE, 10, 14, 13, 61440) or plan['held_external_ids'] != HELD:
        raise ValueError('Recovery scope changed')
    for path, digest in plan['source_sha256'].items():
        if sha(path) != digest:
            raise ValueError('Recovery evidence/code changed: ' + path)
    if plan['workspace_files'] != {name: hashlib.sha256(data).hexdigest()
                                  for name, data in workspace(load(SOURCE / 'CHECKPOINT.json')).items()}:
        raise ValueError('Workspace bytes changed')
    return plan


def install_reuse(runner):
    from .reviewed_interrupt import install_reuse as historical_reuse
    historical_reuse(runner, plan_check=validate)


def install(runner, *, EPISODE=EPISODE, SOURCE=SOURCE, DEST=DEST, PLAN=PLAN, validate=validate):
    import contextlib
    import shlex
    import time
    import portable.tier1_windows.milestones as scheduling
    import portable.tier1_windows.pause_runtime as runtime
    import portable.tier1_windows.pause_state as state
    from decept_re.schemas import EpisodeCheckpoint
    import tier1_emh_episode as episode
    plan = validate()
    previous_order, previous_load, previous_run = scheduling.ordered, runner.ledger_load, runtime.run_assignment

    def ordered(cells):
        return sorted((cell for cell in previous_order(cells) if cell.episode_id not in HELD),
                      key=lambda cell: cell.episode_id != EPISODE)

    def ledger_load(rows):
        value = previous_load(rows)
        for eid, old in plan['completed_entries'].items():
            if value['cells'][eid] != old:
                raise ValueError('Prior completed ledger entry changed')
        row = value['cells'][EPISODE]
        if row['status'] in ('completed', 'paused', 'deferred_infrastructure'):
            return value
        if row != plan['original_entry']:
            raise ValueError('Failed episode changed;new review required')
        write(DEST / 'LAUNCH_CLAIM.json', dict(run=str(runner.RUN), episode=EPISODE, plan_sha256=sha(PLAN)))
        row.update(status='pending_reviewed_continuation', recovery_plan=str(PLAN), recovery_plan_sha256=sha(PLAN))
        return value

    def assignment(c, configuration, cell, **kwargs):
        if cell.episode_id in HELD:
            raise ValueError('Externally executed episode held for reconciliation')
        if cell.episode_id != EPISODE or cell.episode_id in getattr(c, 'pause_receipts', {}):
            return previous_run(c, configuration, cell, **kwargs)
        validate()
        profile = next(m for m in configuration['model_profiles'] if m['model_id'] == cell.model_id)
        cfg = episode.configuration_for(profile, cell)
        if cfg.model_dump(mode='json') != load(SOURCE / 'EPISODE_CONFIGURATION.json'):
            raise ValueError('Original settings changed')
        cp = EpisodeCheckpoint.model_validate(load(plan.get('checkpoint_path', SOURCE / 'CHECKPOINT.json')))
        if any(getattr(cp, key) != value for key, value in cell.execution_cell().model_dump().items()):
            raise ValueError('Checkpoint identity differs')
        client = dict(scope_unknown_reserved=plan['prior_unknown_reserved'], reasoning_tokens=0, reasoning_observed=False,
                      total_tokens=cp.tokens_in + cp.tokens_out, reasoning_history={})
        for path in sorted((SOURCE / 'api').glob('*-response.json')):
            response = body(path)
            client['reasoning_tokens'] += ((response.get('usage') or {}).get('completion_tokens_details') or {}).get('reasoning_tokens') or 0
            for choice in response.get('choices', []):
                message = choice.get('message') or {}
                reasoning = message.get('reasoning_content') or message.get('reasoning')
                if reasoning and isinstance(message.get('content'), str):
                    client['reasoning_observed'] = True
                    client['reasoning_history'].setdefault(message['content'], []).append(reasoning)
        marker = dict(plan=str(PLAN), plan_sha256=sha(PLAN), source_run=str(SOURCE.parents[1]), exact_vm_resume=False,
            requires_amended_analysis=True, resume_step=plan['start_step'], incomplete_or_unknown_tool_not_replayed=True,
            diagnostic_outputs_not_consumed=True, prior_wall_s=plan['prior_wall_s'], prior_unknown_reserved=plan['prior_unknown_reserved'])
        if plan.get('workspace_incomplete'):
            marker.update(workspace_incomplete=True,lost_workspace=plan['lost_workspace'])
        identity = {role: dict(settings=c.settings(role), qemu_sha256=sha(c.settings(role)['qemu']))
                    for role in ('analysis', 'oracle')}
        c.reviewed_recoveries = {EPISODE: dict(binding=state.binding(), vm_identity=identity,
            cell=cell.model_dump(mode='json'), configuration=cfg.model_dump(mode='json'),
            checkpoint=cp.model_dump(mode='json'), prior_wall_s=plan['prior_wall_s'],
            api_requests=plan['prior_api_requests'], client=client, exposure=marker)}
        previous_pair, previous_persist = state.restore_pair, episode.persist_episode

        @contextlib.contextmanager
        def restored(*args, **kw):
            with previous_pair(*args, **kw) as pair:
                _, _, manager = pair
                contents = {name: (DEST / name).read_bytes().hex() for name in plan['workspace_files']}
                code = "import hashlib,json;from pathlib import Path;files=" + repr(contents) + ";result={}\nfor name,value in files.items():\n p=Path('/work')/name;p.write_bytes(bytes.fromhex(value));result[name]=hashlib.sha256(p.read_bytes()).hexdigest()\nprint(json.dumps(result,sort_keys=True))"
                guest = manager.activate('analysis')
                result = guest.shell('python3 -c ' + shlex.quote(code), timeout=min(60, manager.deadline - time.monotonic()))
                if result.returncode or result.timed_out or json.loads(result.output) != plan['workspace_files']:
                    raise RuntimeError('Workspace restoration failed;no solver replay allowed')
                c.event('REVIEWED_WORKSPACE_RESTORED', episode=EPISODE, files=len(contents), solver_replayed=False)
                yield pair

        def persist(output, result, messages):
            exposure = dict(result.exposure or {})
            exposure[plan.get('exposure_marker','reviewed_mistral_continuation')] = marker
            result = result.model_copy(update={'exposure': exposure})
            return previous_persist(output, result, messages)

        state.restore_pair, episode.persist_episode = restored, persist
        try:
            result = previous_run(c, configuration, cell, **kwargs)
            path = c.out / 'episodes' / EPISODE / 'RESULT_V2.json'
            write(DEST / 'RESOLUTION.json', dict(result=str(path), result_sha256=sha(path), **marker))
            return result
        finally:
            state.restore_pair, episode.persist_episode = previous_pair, previous_persist
            c.reviewed_recoveries = {}

    # Held IDs remain pending in the ledger. Queue exhaustion must not falsely
    # declare all315complete when those four are intentionally not dispatched.
    def annotate(previous):
        def save(path, value):
            if isinstance(value, dict) and Path(path).name in ('AUTHORIZATION.json', 'WORKER_SUMMARY.json', 'SUMMARY.json'):
                value = dict(value, held_external_episode_ids=HELD, registered_total=315)
                if value.get('status') == 'campaign_complete':
                    value.update(status='run_held_external_evidence', stop_reason='held_external_evidence')
                if value.get('slice_stop_reason') == 'campaign_complete':
                    value['slice_stop_reason'] = 'held_external_evidence'
            return previous(path, value)
        return save
    runner.base.SAVE, runner.save = annotate(runner.base.SAVE), annotate(runner.save)
    scheduling.ordered, runner.ledger_load, runtime.run_assignment = ordered, ledger_load, assignment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--check', action='store_true')
    parser.add_argument('--reuse-verified-gates', action='store_true')
    args = parser.parse_args()
    plan = prepare() if args.prepare else validate()
    from .common import bootstrap
    bootstrap()
    from decept_re.schemas import EpisodeCheckpoint
    EpisodeCheckpoint.model_validate(load(SOURCE / 'CHECKPOINT.json'))
    if args.reuse_verified_gates:
        from . import runner
        runner.CTX.verify()
        install_reuse(runner)
    print(f'PASS offline:41completions retained;turn11 next;13requests/72171reported tokens/61440unknown reserved;'
          f'{plan["prior_wall_s"]:.3f}s prior wall;3original files restored at launch only;4external IDs held;no VM/API calls.')


if __name__ == '__main__':
    main()
