"""Continue only the sealed Muse checkpoint; no launch CLI or partial execution."""
import copy
import hashlib
import json
from pathlib import Path
import time

from .common import load
from .recovery import EPISODE, restore_workspace, write_resolution


def bind_first_turn_attempt_limit(client, plan):
    """Turn19 already used two of its four total transport attempts."""
    from decept_re.llm.local import ModelUnavailable
    previous_complete, previous_event = client.complete, client.event
    state = dict(first=True, attempts=0)
    maximum = plan['first_resumed_turn_new_attempts']
    if plan['prior_failed_turn_attempts'] + maximum != 4:
        raise ValueError('Reviewed original-turn attempt allowance differs')
    client.reviewed_prior_turn_attempts = plan['prior_failed_turn_attempts']
    def event(action, **fields):
        if state['first']:
            if action == 'CREDENTIAL_ATTEMPT':
                if state['attempts'] >= maximum:
                    raise ModelUnavailable('Original turn transport-attempt ceiling exhausted; preserve recovery evidence')
                state['attempts'] += 1
                fields = dict(fields, prior_turn_attempts=plan['prior_failed_turn_attempts'],
                              cumulative_turn_attempt=plan['prior_failed_turn_attempts'] + state['attempts'])
            elif action in ('RETRY_AFTER_INCOMPLETE_STREAM', 'RETRY_AFTER_EMPTY_RESPONSE',
                            'RETRY_AFTER_HTTP502', 'RETRY_AFTER_HTTP404', 'RETRY_AFTER_INFERENCE_HTTP500', 'RETRY_AFTER_DEGRADED_FUNCTION', 'BACKUP_AFTER_TIMEOUT') and state['attempts'] >= maximum:
                raise ModelUnavailable('Original turn transport-attempt ceiling exhausted; no extra backoff/attempt')
        previous_event(action, **fields)
    def complete(*args, **kwargs):
        result = previous_complete(*args, **kwargs)
        state['first'] = False
        client.reviewed_prior_turn_attempts = 0
        return result
    client.event, client.complete = event, complete
    return state


def require_carry_in(recovery,authorization,ledger):
    expected=recovery['window_accounting_carry_in']
    delayed=recovery.get('dispatch_policy')=='worker02-nondeferred-nonmuse-first-v1'
    if delayed and (authorization.get('dispatch_policy')!=recovery['dispatch_policy']
                    or {k:authorization.get('accounting_carry_in',{}).get(k) for k in expected}!=expected):
        raise ValueError('Delayed continuation requires exact sealed window carry-in')
    if any((ledger[k] < expected[k] if delayed else ledger[k] != expected[k])
           for k in ('requests','tokens','reasoning','unknown_usage_reserved')):
        raise ValueError('Source study accounting must be carried once, without importing diagnostics or double charging prefix')


def run_assignment(c, configuration, cell, *, authorization, key, counter, ledger,
                   limits, save_ledger, pacer, git_sha, recovery):
    recovery_started = time.monotonic()
    import candidate_integration as base
    if (cell.episode_id != recovery.get('episode_id', EPISODE) or authorization.get('authorized') is not True
            or authorization.get('config_hash') != configuration['config_hash']
            or cell.episode_id not in authorization.get('assignment_ids', [])
            or authorization.get('output') != str(c.out) or cell.split != 'evaluation'
            or cell.config_hash != configuration['config_hash']):
        raise ValueError('Exact reviewed evaluation assignment and fresh window authorization required')
    gate = load(c.out / 'TIER1_RUNTIME_PREFLIGHT.json')
    if not gate.get('passed') or gate['config_hash'] != cell.config_hash:
        raise ValueError('Current actual qualification required; never bypass gates')
    from decept_re.schemas import EpisodeCheckpoint, OracleClass
    from tier1_emh_episode import configuration_for, exposure_observer, run_study_episode, persist_episode
    from .retry_client import make_client
    from sequential_vm_restore_retry import pair
    from sequential_vm_preflight_qmp_v2 import SequentialOracle
    from decept_re.kaggle.scaffold_context import ScaffoldContext
    from tier1_freeze import CODE_ROOT
    model = next(m for m in configuration['model_profiles'] if m['model_id'] == cell.model_id)
    cfg = configuration_for(model, cell)
    source = Path(recovery['source_folder'])
    checkpoint_path=Path(recovery.get('checkpoint_path',source / 'CHECKPOINT.json'))
    cp = EpisodeCheckpoint.model_validate(load(checkpoint_path))
    if (any(getattr(cp, k) != v for k, v in cell.execution_cell().model_dump().items())
            or cfg.model_dump(mode='json') != load(source / 'EPISODE_CONFIGURATION.json')
            or cp.step_index != recovery.get('start_step', 18)
            or cp.tokens_in != recovery.get('prior_tokens_in', 107190)
            or cp.tokens_out != recovery.get('prior_tokens_out', 5553)):
        raise ValueError('Original checkpoint/configuration changed')
    require_carry_in(recovery,authorization,ledger)
    assets = Path(configuration['assets_root'])
    records = load(assets / 'BUILD_RECORDS.json')
    selected = next(r for r in records if r['program_id'] == cell.program_id and r['variant'] == cell.variant)
    baseline = next(r for r in records if r['program_id'] == cell.program_id and r['variant'] == 'B0')
    def binary(record):
        path = (assets / record['binary_path']).resolve()
        if not path.is_relative_to(assets.resolve()) or path.is_symlink():
            raise ValueError('Unsafe frozen task path')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != record['binary_sha256']:
            raise ValueError('Frozen task identity changed')
        return raw
    analysis_binary, pristine_binary = binary(selected), binary(baseline)
    if selected['binary_sha256'] != cell.binary_sha256:
        raise ValueError('Assigned task binary changed')
    c.need(11730)
    folder = c.out / 'episodes' / cell.episode_id
    folder.mkdir(parents=True, exist_ok=False)
    c.stage = cell.episode_id
    def save(name, value):
        from post60_format_runtime import redact_record
        base.SAVE(folder / name, redact_record(value, key))
    save('EPISODE_CONFIGURATION.json', cfg.model_dump(mode='json'))
    save('CHECKPOINT.json', cp.model_dump(mode='json'))
    if load(folder / 'CHECKPOINT.json')['messages'] != load(checkpoint_path)['messages']:
        raise ValueError('Retained conversation prefix changed during saving')
    save('RECOVERY_CONTEXT.json', dict(plan=recovery['_plan_path'], prior_turns=cp.step_index, remaining_turns=24-cp.step_index,
         prior_reported_tokens=cp.tokens_in+cp.tokens_out, prior_unknown_reserved=recovery['prior_unknown_reserved'], prior_api_requests=recovery['prior_api_requests'],
         prior_failed_turn_attempts=recovery['prior_failed_turn_attempts'], first_resumed_turn_new_attempts=recovery['first_resumed_turn_new_attempts'], maximum_total_attempts_per_turn=4,
         exact_vm_resume=False, requires_analysis_review=True,
         original_na_retained=recovery.get('version') not in ('hamza-muse-crash60-turn10-v1','hamza-super053-crash-turn23-v1','hamza-super912f-memory-startup-v1'),
         source_interruption_retained=recovery.get('version') in ('hamza-muse-crash60-turn10-v1','hamza-super053-crash-turn23-v1','hamza-super912f-memory-startup-v1')))
    carrier = bytes.fromhex(selected['carrier_hex'])
    observer = exposure_observer({'selected': carrier, 'selected-hex': carrier.hex().encode()} if carrier else {})
    client = make_client(model, key, counter, save,
        lambda action, **kw: c.event(action, episode=cell.episode_id, **kw), c.deadline,
        ledger, limits, save_ledger, observer=observer, pacer=pacer,hamza_feedback=recovery['version'] in ('hamza-super-feedback-turn8-v1','hamza-super-empty-turn20-v1','hamza-muse-crash60-turn10-v1','hamza-super053-crash-turn23-v1','hamza-muse-degraded-cda76-turn0-v1','hamza-super912f-memory-startup-v1'))
    client.reset(cell.episode_id)
    client.sequence = recovery['prior_api_requests']
    client.total_tokens = cp.tokens_in + cp.tokens_out
    client.scope_unknown_reserved = recovery['prior_unknown_reserved']
    if recovery.get('version') in ('hamza-super-feedback-turn8-v1','hamza-super-empty-turn20-v1','hamza-muse-crash60-turn10-v1','hamza-super053-crash-turn23-v1'):
        completed_request=recovery['prior_api_requests']-recovery['prior_failed_turn_attempts']
        request=load(source/f"api/{completed_request:03d}-{cell.episode_id}-request.json")
        response=load(source/f"api/{completed_request:03d}-{cell.episode_id}-response.json")
        client.previous_wire=request['payload']['messages'];client.previous_tokens=response['body']['usage']['prompt_tokens']
        client.reasoning_tokens=recovery['prior_reasoning_tokens']
        client.reasoning_history=copy.deepcopy(recovery['reasoning_history'])
        client.reasoning_observed=bool(client.reasoning_history) or client.reasoning_tokens>0
    bind_first_turn_attempt_limit(client, recovery)
    before = copy.deepcopy(ledger)
    control = load(configuration['private_controls_path'])[cell.program_id]
    v = base.dependencies(CODE_ROOT)
    images = []
    try:
        ai, _, _ = c.candidate_image('analysis', analysis_binary, cell.episode_id + '-analysis')
        images.append(ai)
        oi, _, _ = c.candidate_image('oracle', pristine_binary, cell.episode_id + '-oracle')
        images.append(oi)
        with pair(c, ai, oi, cell.episode_id, min(c.deadline, recovery_started+cfg.harness.max_wall_seconds-recovery['prior_wall_s'])) as (analysis, pristine, manager):
            for role, guest, expected_sha in [('analysis', analysis, cell.binary_sha256),
                                              ('oracle', pristine, baseline['binary_sha256'])]:
                v.check_isolation(guest, lambda value, role=role: save(role + '-S4.json', value))
                if c.py(guest, base.screen.target_identity_code(role)) != expected_sha:
                    raise ValueError('Guest target identity changed')
            oracle = SequentialOracle(manager)
            if oracle.score(control['answer'])[0] != OracleClass.CORRECT or oracle.score('wrong')[0] != OracleClass.WRONG:
                raise ValueError('Pristine oracle sanity check failed')
            restore_workspace(manager.activate('analysis'), recovery)
            # Charge all new recovery setup, not only the file write, to the old cap.
            prior_wall = recovery['prior_wall_s'] + time.monotonic() - recovery_started
            if prior_wall >= cfg.harness.max_wall_seconds:
                raise RuntimeError('Original episode wall-time budget exhausted')
            context = ScaffoldContext(v.OPTIONS, cfg.harness, analysis, counter.tokenizer, save,
                lambda action, **kw: c.event(action, episode=cell.episode_id, **kw))
            latest_checkpoint=[cp]
            def checkpoint(value):
                latest_checkpoint[0]=value
                save('CHECKPOINT.json', value.model_dump(mode='json'))
                with (folder / 'STEP_INDEX.jsonl').open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps(dict(step=value.step_index, tokens_in=value.tokens_in,
                        tokens_out=value.tokens_out, unknown_reserved=client.scope_unknown_reserved)) + '\n')
            manager.deadline = min(manager.deadline, time.monotonic() + cfg.harness.max_wall_seconds - prior_wall)
            result, messages = run_study_episode(cell, cfg, analysis, oracle, control['traps'], client, observer,
                git_sha=git_sha, checkpoint=checkpoint, context=context, adapter_hash=model['adapter_sha256'],
                resume=cp, prior_wall_s=prior_wall)
            if not result.execution.resumed or not cp.step_index <= result.execution.steps <= 24:
                raise ValueError('Continuation must preserve resumed flag and original turn cap')
            if recovery.get('version') in ('hamza-muse-crash60-turn10-v1','hamza-super053-crash-turn23-v1','hamza-super912f-memory-startup-v1'):
                prior=dict(source_result_unavailable=True,source_checkpoint_sha256=recovery['source_checkpoint_sha256'],
                    source_interruption_preserved=True,original_observer_state_unavailable=True,
                    original_exact_interrupted_wall_s=None,conservative_prior_wall_s=recovery['prior_wall_s'])
                description=('Fresh guest after verified read-only commands;no solver command replay;original interruption retained;not exact VM state;analysis review required'
                    if recovery['version']=='hamza-super053-crash-turn23-v1' else
                    'Saved-file fresh guest;original crash evidence retained;not exact VM state;analysis review required')
                if recovery['version']=='hamza-super912f-memory-startup-v1':
                    description='Fresh isolated guest after verified pre-model memory stop;no completed turn replay;sourceVM retained but unverified for exact restore;conservative prior setup time charged;analysis review required'
            else:
                prior=load(source / 'RESULT_V2.json')['exposure']
                description='Saved-file fresh guest; sourceNA retained; analysis review required'
            result = result.model_copy(update={'exposure': dict(prior=prior, continuation=result.exposure,
                recovery=description,requires_analysis_review=True)})
            from .feedback_view import annotate
            if getattr(client,'hamza_feedback',False):result=annotate(result)
            persist_episode(c.out, result, messages)
            save('API_ACCOUNTING.json', dict(before=before, after=copy.deepcopy(ledger),
                episode_unknown_reserved=client.scope_unknown_reserved, prior_reported_tokens=cp.tokens_in+cp.tokens_out,
                prior_api_requests=recovery['prior_api_requests'], diagnostic_accounting_imported=False))
            write_resolution(recovery, folder / 'RESULT_V2.json')
            if result.execution.infra_error is not None or result.execution.outcome is None:
                if recovery['version']=='hamza-muse-degraded-cda76-turn0-v1' and (getattr(client,'transient_attempts_exhausted',False) or getattr(client,'provider_degraded',False) or getattr(client,'provider_function_unavailable',False)):
                    from .pause_state import park,Deferred,binding
                    from .common import sha
                    if getattr(client,'provider_degraded',False) or getattr(client,'provider_unavailable',False):
                        c.degraded_models=getattr(c,'degraded_models',set())
                        c.degraded_models.add(cell.model_id)
                    state={k:getattr(client,k) for k in ('scope_unknown_reserved','reasoning_history','previous_wire','previous_tokens','reasoning_observed','reasoning_tokens','total_tokens')}
                    identity={role:dict(settings=c.settings(role),qemu_sha256=sha(c.settings(role)['qemu'])) for role in ('analysis','oracle')}
                    receipt=park(manager,folder/'deferred-state',dict(vm_identity=identity,binding=binding(),cell=cell.model_dump(mode='json'),
                        configuration=cfg.model_dump(mode='json'),checkpoint=latest_checkpoint[0].model_dump(mode='json'),client=state,
                        prior_wall_s=result.execution.wall_s,exposure=dict(continuation=observer.report(),previous=result.exposure),
                        api_requests=recovery['prior_api_requests']+ledger['requests']-before['requests'],deferred_infrastructure=True,
                        reviewed_recovery_plan_sha256=sha(recovery['_plan_path'])))
                    raise Deferred(receipt)
                raise RuntimeError('Infrastructure NA retained; halt for review, no automatic replay')
            return result
    finally:
        for image in images:
            c.remove_image(image)
