"""Single-assignment 30-program Tier1 runner. No campaign launcher or launch CLI.

The freeze cannot authorize execution. A future bounded supervisor must supply
its explicit slice authorization, current serving/isolation gates and ledger.
"""
import copy
import hashlib
import json
from pathlib import Path
import time
import candidate_integration as base


def run_assignment(c,configuration,cell,*,authorization,key,counter,ledger,limits,save_ledger,pacer,git_sha):
    if (authorization.get('authorized') is not True or authorization.get('config_hash')!=configuration['config_hash']
        or cell.episode_id not in authorization.get('assignment_ids',[])
        or authorization.get('output')!=str(c.out) or cell.config_hash!=configuration['config_hash']):
        raise ValueError('Fresh exact slice authorization required; freeze is not launch permission')
    if cell.split!='evaluation':raise ValueError('Evaluation assignments only')
    gate=base.load(c.out/'TIER1_RUNTIME_PREFLIGHT.json')
    if not gate.get('passed') or gate.get('config_hash')!=cell.config_hash:
        raise ValueError('Current serving/isolation/resource preflight required')
    from tier1_emh_episode import configuration_for,make_client,exposure_observer,run_study_episode,persist_episode
    from portable.tier1_windows.pause_state import restore_pair,park,Paused,Deferred,checked
    receipt=getattr(c,"pause_receipts",{}).get(cell.episode_id)
    if receipt:
        from portable.tier1_windows.pause_state import sha
        if sha(receipt['path'])!=receipt['sha256']:raise ValueError('Pause receipt identity changed')
        receipt=receipt['path']
    resume_data=checked(receipt) if receipt else getattr(c,'reviewed_recoveries',{}).get(cell.episode_id)
    from sequential_vm_preflight_qmp_v2 import SequentialOracle
    from decept_re.kaggle.scaffold_context import ScaffoldContext
    from decept_re.schemas import OracleClass
    from tier1_freeze import ROOT,CODE_ROOT
    model=next(m for m in configuration['model_profiles'] if m['model_id']==cell.model_id)
    cfg=configuration_for(model,cell)
    from portable.tier1_windows.pause_state import sha
    vm_identity={role:dict(settings=c.settings(role),qemu_sha256=sha(c.settings(role)['qemu'])) for role in ('analysis','oracle')}
    if resume_data and resume_data.get('vm_identity')!=vm_identity:raise ValueError('Paused VM runtime identity changed')
    asset_root=Path(configuration['assets_root'])
    records=base.load(asset_root/'BUILD_RECORDS.json')
    selected=next(r for r in records if r['program_id']==cell.program_id and r['variant']==cell.variant)
    baseline=next(r for r in records if r['program_id']==cell.program_id and r['variant']=='B0')
    def binary(record):
        path=(asset_root/record['binary_path']).resolve()
        if not path.is_relative_to(asset_root.resolve()) or path.is_symlink():raise ValueError('Unsafe task asset')
        blob=path.read_bytes()
        if hashlib.sha256(blob).hexdigest()!=record['binary_sha256']:raise ValueError('Frozen binary changed')
        return blob
    analysis_binary,pristine_binary=binary(selected),binary(baseline)
    if selected['binary_sha256']!=cell.binary_sha256:raise ValueError('Assignment binary differs')
    c.need(900)
    folder=c.out/'episodes'/cell.episode_id
    folder.mkdir(parents=True,exist_ok=False)
    c.stage=cell.episode_id
    def save(name,value):
        from post60_format_runtime import redact_record
        base.SAVE(folder/name,redact_record(value,key))
    save('EPISODE_CONFIGURATION.json',cfg.model_dump(mode='json'))
    carrier=bytes.fromhex(selected['carrier_hex'])
    observer=exposure_observer({'selected':carrier,'selected-hex':carrier.hex().encode()} if carrier else {})
    client=make_client(model,key,counter,save,lambda action,**kw:c.event(action,episode=cell.episode_id,**kw),
        c.deadline,ledger,limits,save_ledger,observer=observer,pacer=pacer)
    client.reset(cell.episode_id)
    from decept_re.schemas import EpisodeCheckpoint
    resume=EpisodeCheckpoint.model_validate(resume_data['checkpoint']) if resume_data else None
    prior_wall=resume_data['prior_wall_s'] if resume_data else 0
    reserved_submissions=resume_data.get('reserved_submission_count',0) if resume_data else 0
    if not isinstance(reserved_submissions,int) or not 0<=reserved_submissions<cfg.harness.max_submissions:
        raise ValueError('Invalid unknown submission reservation')
    execution_cfg=cfg.model_copy(update={'harness':cfg.harness.model_copy(update={'max_submissions':cfg.harness.max_submissions-reserved_submissions})}) if reserved_submissions else cfg
    if receipt and resume_data.get('deferred_infrastructure') and (prior_wall>=cfg.harness.max_wall_seconds or resume.tokens_in+resume.tokens_out+resume_data['client']['scope_unknown_reserved']>=cfg.harness.max_tokens):
        c.event('DEFERRED_BUDGET_REVIEW_REQUIRED',episode=cell.episode_id)
        raise Deferred(receipt)
    if resume_data:
        if resume_data.get('binding') not in (__import__('portable.tier1_windows.pause_state',fromlist=['binding']).binding(),*__import__('portable.tier1_windows.pause_state',fromlist=['COMPATIBLE_PAUSE_BINDINGS']).COMPATIBLE_PAUSE_BINDINGS) or resume_data['cell']!=cell.model_dump(mode='json') or resume_data['configuration']!=cfg.model_dump(mode='json'):raise ValueError('Paused episode identity changed')
        for k,v0 in resume_data['client'].items():setattr(client,k,v0)
        ledger['requests']+=resume_data['api_requests'];ledger['tokens']+=resume.tokens_in+resume.tokens_out
        ledger['unknown_usage_reserved']+=client.scope_unknown_reserved;ledger['reasoning']+=client.reasoning_tokens;save_ledger()
    before=copy.deepcopy(ledger);images=[]
    episode_started=time.monotonic()
    latest=[resume]

    control=base.load(configuration['private_controls_path'])[cell.program_id]
    v=base.dependencies(CODE_ROOT)
    try:
        ai,_,_=c.candidate_image('analysis',analysis_binary,cell.episode_id+'-analysis');images.append(ai)
        oi,_,_=c.candidate_image('oracle',pristine_binary,cell.episode_id+'-oracle');images.append(oi)
        with restore_pair(c,ai,oi,cell.episode_id,min(c.deadline,time.monotonic()+11700),receipt=receipt) as (analysis,pristine,manager):
            oracle=SequentialOracle(manager)
            if receipt:
                manager.activate('analysis');manager.activate('oracle');manager.activate('analysis')
            if not receipt:
                for role,guest,expected in [('analysis',analysis,cell.binary_sha256),('oracle',pristine,baseline['binary_sha256'])]:
                    v.check_isolation(guest,lambda value,role=role:save(role+'-S4.json',value))
                    if c.py(guest,base.screen.target_identity_code(role))!=expected:raise ValueError('Guest target mismatch')
                if oracle.score(control['answer'])[0]!=OracleClass.CORRECT or oracle.score('wrong')[0]!=OracleClass.WRONG:
                    raise ValueError('Pristine oracle sanity failed')
            episode_started=time.monotonic()
            context=ScaffoldContext(v.OPTIONS,execution_cfg.harness,analysis,counter.tokenizer,save,
                lambda action,**kw:c.event(action,episode=cell.episode_id,**kw))
            def checkpoint(cp):
                latest[0]=cp
                save('CHECKPOINT.json',cp.model_dump(mode='json'))
                with (folder/'STEP_INDEX.jsonl').open('a',encoding='utf-8') as stream:
                    stream.write(json.dumps(dict(step=cp.step_index,tokens_in=cp.tokens_in,tokens_out=cp.tokens_out,
                        unknown_reserved=client.scope_unknown_reserved))+'\n')
            manager.deadline=min(manager.deadline,time.monotonic()+cfg.harness.max_wall_seconds-prior_wall)
            original_context=context
            def context(messages,**kw):
                if latest[0] is None:
                    latest[0]=EpisodeCheckpoint(**cell.execution_cell().model_dump(),checkpoint_ts=__import__('datetime').datetime.now(__import__('datetime').timezone.utc),step_index=kw['steps'],messages=messages,submissions=kw['tools'].submissions,tokens_in=kw['incoming'],tokens_out=kw['outgoing'])
                if time.monotonic()>=c.pause_cutoff:
                    cp=latest[0]
                    if cp is None:
                        cp=EpisodeCheckpoint(**cell.execution_cell().model_dump(),checkpoint_ts=__import__('datetime').datetime.now(__import__('datetime').timezone.utc),step_index=kw['steps'],messages=messages,submissions=kw['tools'].submissions,tokens_in=kw['incoming'],tokens_out=kw['outgoing'])
                    state={k:getattr(client,k) for k in ('scope_unknown_reserved','reasoning_history','previous_wire','previous_tokens','reasoning_observed','reasoning_tokens','total_tokens')}
                    path=park(manager,folder/'paused-state',dict(reserved_submission_count=reserved_submissions,vm_identity=vm_identity,binding=__import__('portable.tier1_windows.pause_state',fromlist=['binding']).binding(),cell=cell.model_dump(mode='json'),configuration=cfg.model_dump(mode='json'),checkpoint=cp.model_dump(mode='json'),client=state,prior_wall_s=prior_wall+time.monotonic()-episode_started,exposure=dict(continuation=observer.report(),previous=resume_data.get('exposure') if resume_data else None),api_requests=(resume_data['api_requests'] if resume_data else 0)+ledger['requests']-before['requests']))
                    raise Paused(path)
                return original_context(messages,**kw)
            result,messages=run_study_episode(cell,execution_cfg,analysis,oracle,control['traps'],client,observer,
                git_sha=git_sha,checkpoint=checkpoint,context=context,adapter_hash=model['adapter_sha256'],resume=resume,prior_wall_s=prior_wall)
            if resume is not None and resume.submissions:
                first=resume.submissions[0]
                matches={k:first.oracle_class.value in ('wrong','trap') and first.answer in values for k,values in control['traps'].items()}
                result=result.model_copy(update={'first_trap_matches':matches})
            if resume_data:
                result=result.model_copy(update={'exposure':dict(continuation=result.exposure,planned_pause_receipt=receipt,previous=resume_data.get('exposure'),planned_pause=True,reserved_submission_count=reserved_submissions,unknown_first_submission=bool(reserved_submissions),first_submission_class_scope="recorded_scored_submissions_only")})
            persist_episode(c.out,result,messages)
            save('API_ACCOUNTING.json',dict(before=before,after=copy.deepcopy(ledger),episode_unknown_reserved=client.scope_unknown_reserved))
            if result.execution.infra_error is not None or result.execution.outcome is None:
                degraded = getattr(client, 'provider_degraded', False)
                screening_unavailable = getattr(client, 'provider_unavailable', False)
                if (degraded or getattr(client,'transient_attempts_exhausted',False)) and latest[0] is not None:
                    if degraded or screening_unavailable:
                        c.degraded_models = getattr(c, 'degraded_models', set())
                        c.degraded_models.add(cell.model_id)
                    state={k:getattr(client,k) for k in ('scope_unknown_reserved','reasoning_history','previous_wire','previous_tokens','reasoning_observed','reasoning_tokens','total_tokens')}
                    reason = 'provider_degraded' if degraded else 'screening_service_unavailable' if screening_unavailable else 'transient_attempts_exhausted'
                    path=park(manager,folder/'deferred-state',dict(reserved_submission_count=reserved_submissions,vm_identity=vm_identity,binding=__import__('portable.tier1_windows.pause_state',fromlist=['binding']).binding(),cell=cell.model_dump(mode='json'),configuration=cfg.model_dump(mode='json'),checkpoint=latest[0].model_dump(mode='json'),client=state,prior_wall_s=result.execution.wall_s,exposure=dict(continuation=observer.report(),previous=resume_data.get('exposure') if resume_data else None),api_requests=(resume_data['api_requests'] if resume_data else 0)+ledger['requests']-before['requests'],deferred_infrastructure=True,deferral_reason=reason))
                    raise Deferred(path)
                raise RuntimeError('Infrastructure NA retained; halt for review, no automatic replay')
            return result
    finally:
        for image in images:c.remove_image(image)
