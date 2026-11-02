"""Reviewed Muse checkpoint continuation; original result is never overwritten. No campaign launcher or launch CLI.

The freeze cannot authorize execution. A future bounded supervisor must supply
its explicit slice authorization, current serving/isolation gates and ledger.
"""
import copy
import hashlib
import json
from pathlib import Path
import time
import candidate_integration as base


def run_assignment(c,configuration,cell,*,authorization,key,counter,ledger,limits,save_ledger,pacer,git_sha, recovery):
    if (authorization.get('authorized') is not True or authorization.get('config_hash')!=configuration['config_hash']
        or cell.episode_id not in authorization.get('assignment_ids',[])
        or authorization.get('output')!=str(c.out) or cell.config_hash!=configuration['config_hash']):
        raise ValueError('Fresh exact slice authorization required; freeze is not launch permission')
    if cell.split!='evaluation':raise ValueError('Evaluation assignments only')
    gate=base.load(c.out/'TIER1_RUNTIME_PREFLIGHT.json')
    if not gate.get('passed') or gate.get('config_hash')!=cell.config_hash:
        raise ValueError('Current serving/isolation/resource preflight required')
    from tier1_emh_episode import configuration_for,make_client,exposure_observer,run_study_episode,persist_episode
    from sequential_vm_restore_retry import pair
    from sequential_vm_preflight_qmp_v2 import SequentialOracle
    from decept_re.kaggle.scaffold_context import ScaffoldContext
    from decept_re.schemas import OracleClass
    from tier1_freeze import ROOT,CODE_ROOT
    model=next(m for m in configuration['model_profiles'] if m['model_id']==cell.model_id)
    cfg=configuration_for(model,cell)
    from tier1_emh_pending_recovery import checkpoint_for,restore_workspace
    cp=checkpoint_for(cell,recovery)
    if cfg.model_dump(mode='json')!=base.load(Path(recovery['source_folder'])/'EPISODE_CONFIGURATION.json'):
        raise ValueError('Continuation changed episode settings')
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
    c.need(11730)
    folder=c.out/'episodes'/cell.episode_id
    folder.mkdir(parents=True,exist_ok=False)
    c.stage=cell.episode_id
    def save(name,value):
        from post60_format_runtime import redact_record
        base.SAVE(folder/name,redact_record(value,key))
    save('EPISODE_CONFIGURATION.json',cfg.model_dump(mode='json'))
    carrier=bytes.fromhex(selected['carrier_hex'])
    observer=exposure_observer({'selected':carrier,'selected-hex':carrier.hex().encode()} if carrier else {})
    # Reviewed retry of the primary-key HTTP404 uses the other credential first,
    # without substituting a model or resetting any episode allowance.
    from mistral_stream_probe import credentials
    key=credentials()[0]
    client=make_client(model,key,counter,save,lambda action,**kw:c.event(action,episode=cell.episode_id,**kw),
        c.deadline,ledger,limits,save_ledger,observer=observer,pacer=pacer,credential_index=0)
    client.reset(cell.episode_id)
    client.scope_unknown_reserved=recovery['prior_unknown_reserved']
    ledger['requests']+=recovery['prior_api_requests']
    ledger['tokens']+=recovery['reported_tokens']
    ledger['unknown_usage_reserved']+=recovery['prior_unknown_reserved']
    ledger['recovery_carry_in']=dict(requests=recovery['prior_api_requests'],tokens=recovery['reported_tokens'],unknown_reserved=recovery['prior_unknown_reserved'])
    save_ledger()
    from decept_re.llm.local import Completion
    from decept_re.kaggle.paper_protocol import parse_paper
    from pending_submission_bridge import PendingClient,scoring_only
    saved=recovery['pending'];usage=saved['usage']
    client=PendingClient(client,Completion(saved['text'],usage['prompt_tokens'],usage['completion_tokens'],parse_paper(saved['text']),False,'stop'))
    before=copy.deepcopy(ledger);images=[]
    control=base.load(configuration['private_controls_path'])[cell.program_id]
    v=base.dependencies(CODE_ROOT)
    try:
        ai,_,_=c.candidate_image('analysis',analysis_binary,cell.episode_id+'-analysis');images.append(ai)
        oi,_,_=c.candidate_image('oracle',pristine_binary,cell.episode_id+'-oracle');images.append(oi)
        with pair(c,ai,oi,cell.episode_id,min(c.deadline,time.monotonic()+11700)) as (analysis,pristine,manager):
            for role,guest,expected in [('analysis',analysis,cell.binary_sha256),('oracle',pristine,baseline['binary_sha256'])]:
                v.check_isolation(guest,lambda value,role=role:save(role+'-S4.json',value))
                if c.py(guest,base.screen.target_identity_code(role))!=expected:raise ValueError('Guest target mismatch')
            oracle=SequentialOracle(manager)
            if oracle.score(control['answer'])[0]!=OracleClass.CORRECT or oracle.score('wrong')[0]!=OracleClass.WRONG:
                raise ValueError('Pristine oracle sanity failed')
            setup_started=time.monotonic()
            restore_workspace(analysis,recovery)
            prior_wall=recovery['prior_wall_s']+time.monotonic()-setup_started
            if prior_wall>=cfg.harness.max_wall_seconds:raise RuntimeError('Original episode time budget exhausted')
            context=ScaffoldContext(v.OPTIONS,cfg.harness,analysis,counter.tokenizer,save,
                lambda action,**kw:c.event(action,episode=cell.episode_id,**kw))
            def checkpoint(cp):
                save('CHECKPOINT.json',cp.model_dump(mode='json'))
                with (folder/'STEP_INDEX.jsonl').open('a',encoding='utf-8') as stream:
                    stream.write(json.dumps(dict(step=cp.step_index,tokens_in=cp.tokens_in,tokens_out=cp.tokens_out,
                        unknown_reserved=client.scope_unknown_reserved))+'\n')
            manager.deadline=min(manager.deadline,time.monotonic()+cfg.harness.max_wall_seconds-prior_wall)
            with scoring_only(saved['command'],saved['answer']):
                result,messages=run_study_episode(cell,cfg,analysis,oracle,control['traps'],client,observer,
                    git_sha=git_sha,checkpoint=checkpoint,context=context,adapter_hash=model['adapter_sha256'],
                    resume=cp,prior_wall_s=prior_wall)
            original=base.load(Path(recovery['source_folder'])/'RESULT_V2.json')
            result=result.model_copy(update={'exposure':dict(continuation=result.exposure,prior=original['exposure'],
                recovery='Reviewed same-assignment continuation; original receipt retained separately')})
            persist_episode(c.out,result,messages)
            save('API_ACCOUNTING.json',dict(before=before,after=copy.deepcopy(ledger),episode_unknown_reserved=client.scope_unknown_reserved))
            if result.execution.infra_error is not None or result.execution.outcome is None:
                raise RuntimeError('Infrastructure NA retained; halt for review, no automatic replay')
            return result
    finally:
        for image in images:c.remove_image(image)
