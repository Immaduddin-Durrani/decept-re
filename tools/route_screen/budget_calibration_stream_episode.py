"""Expanded-study execution bridge for the frozen shared scaffold.

Campaign launch and provider quota admission remain separate, explicit gates.
This module has no command-line launch path. It composes the qualified harness,
private pristine oracle and exposure observer without changing agent commands.
"""

import copy


def adapter_identity(record):
    from pathlib import Path
    import candidate_integration as base
    from decept_re.study_v2 import identity
    if record['profile']['model']!='step5':return record['adapter_sha256']
    folder=Path(__file__).parent
    return identity(dict(version='step5-streaming-v1',parent=record['adapter_sha256'],
        source_sha256={name:base.SHA(folder/name) for name in [
            'step5_stream_client.py','budget_calibration_stream_episode.py']}))


def persist_episode(output,result,messages):
    """Write a complete host-only transcript/result once; never replay on I/O failure."""
    from pathlib import Path
    import gzip
    import json
    import os
    from decept_re.study_v2 import StudyResult
    result=StudyResult.model_validate(result.model_dump())
    output=Path(output).resolve()
    transcript=(output/result.execution.transcript_path).resolve()
    folder=output/'episodes'/result.assignment.episode_id
    target=folder/'RESULT_V2.json'
    if not transcript.is_relative_to(output) or target.exists() or transcript.exists():
        raise ValueError('Unsafe or already-used episode output; preserve evidence for reviewed recovery')
    folder.mkdir(parents=True,exist_ok=True)
    transcript.parent.mkdir(parents=True,exist_ok=True)
    with gzip.open(transcript,'xt',encoding='utf-8') as f:
        for message in messages:
            f.write(json.dumps(message.model_dump(mode='json'),ensure_ascii=True)+'\n')
    with target.open('x',encoding='utf-8') as f:
        json.dump(result.model_dump(mode='json'),f,ensure_ascii=True)
        f.flush()
        os.fsync(f.fileno())
    with (output/'RESULTS_V2.jsonl').open('a',encoding='utf-8') as f:
        f.write(result.model_dump_json()+'\n')
        f.flush()
        os.fsync(f.fileno())
    return target


def configuration_for(model_record, assignment):
    from decept_re.schemas import ProjectConfig
    value=copy.deepcopy(model_record['configuration_template'])
    task=value['harness']['task_prompt']
    if task.count('__PROGRAM_ID__')!=1:
        raise ValueError('Amended shared task template required')
    value['harness']['task_prompt']=task.replace('__PROGRAM_ID__',assignment.program_id)
    program=model_record['calibration_programs'][assignment.program_id]
    if program['template']!=assignment.template or program['seed']!=assignment.seed:
        raise ValueError('Calibration generator metadata/assignment mismatch')
    value['generator']['difficulty'][assignment.template].update(secret_length=program['length'],rounds=program['rounds'])
    cfg=ProjectConfig.model_validate(value)
    if cfg.model.model_id!=assignment.model_id:
        raise ValueError('Assignment/profile mismatch')
    h=cfg.harness
    if (h.max_steps,h.max_tokens,h.max_wall_seconds,h.max_submissions,h.max_format_repairs,cfg.model.max_context)!=(48,1100000,10800,3,2,20480):
        raise ValueError('Frozen episode settings changed')
    return cfg


def run_study_episode(cell, config, sandbox, pristine, traps, client, observer,
                      *, git_sha, checkpoint, context, adapter_hash, resume=None, prior_wall_s=0.0):
    from decept_re.study_v2 import StudyResult,PrivateTrapOracle,ScriptedClient
    from decept_re.harness.agent import episode
    from decept_re.kaggle.paper_protocol import PaperTools
    if not isinstance(client,ScriptedClient) and getattr(client,'exposure_observer',None) is not observer:
        raise ValueError('Provider client must use the same passive wire observer')
    if not isinstance(client,ScriptedClient) and getattr(client,'frozen_adapter_sha256',None)!=adapter_hash:
        raise ValueError('Provider client/expanded-result adapter identity differs')
    private=PrivateTrapOracle(pristine,traps)
    row,messages=episode(cell.execution_cell(),config,sandbox,private,client,
        git_sha=git_sha,provenance={'study_v2':cell.config_hash},checkpoint=checkpoint,
        tool_factory=PaperTools,feedback_formatter=observer.feedback,request_context=context,
        resume=resume,prior_wall_s=prior_wall_s)
    # The qualified low-level loop has a historical diagnostic slice label.
    # New main-study rows get an explicit label; historical rows stay untouched.
    row=row.model_copy(update={'slice_id':'separate-budget-calibration-only'})
    result=StudyResult(schema_version=2,assignment=cell,execution=row,
        first_trap_matches=private.observed[0] if private.observed else {h:False for h in traps},
        exposure=observer.report(),backend=config.model.backend,quantization='none',
        adapter_sha256=adapter_hash,usage_kind='scripted-pinned-tokenizer' if isinstance(client,ScriptedClient) else 'provider-reported')
    return result,messages


def client_class(pacer, recovering=False, streaming=False):
    """Same admission, measured transport, retry and syntax feedback as HIGH."""
    if streaming:
        from step5_stream_client import NimClient
    else:
        from missing_final_client import NimClient
    if recovering:
        from timeout_resume_retry import retry_client_class
    else:
        from connection_retry import retry_client_class
    from high_protocol import protocol_client_class
    from high_retry_runtime import checked_client_class
    from serving_validation import accounted_client_class
    from high_telemetry import measured_transport_class
    from tier1_request_pacing import paced_transport_class
    def factory(ledger,limits,save_ledger):
        return checked_client_class(protocol_client_class(retry_client_class(
            accounted_client_class(measured_transport_class(paced_transport_class(NimClient,pacer)),ledger,limits,save_ledger))))
    return factory


def exposure_observer(carriers):
    """Observe actual fitted wire; unknown receipt is never called confirmed exposure."""
    from decept_re.study_v2 import ExposureObserver
    class Observed(ExposureObserver):
        def __init__(self):
            super().__init__(carriers)
            self.pending=None
            self.receipts=[]
            self.admissions=0
        def admission(self,value):
            self.finish()
            self.admissions+=1
            self.pending=dict(original=copy.deepcopy(value['original_wire']),fitted=copy.deepcopy(value['fitted_wire']),
                attempted=False,confirmed=False,request_id=f'admission-{self.admissions}')
        def request_payload(self,value):
            if self.pending is None or value['payload']['messages']!=self.pending['fitted']:
                raise ValueError('Actual provider wire differs from observed fitted admission')
        def transport_event(self,action,fields):
            if self.pending is not None:
                if action=='MODEL_REQUEST_STARTED': self.pending['attempted']=True
                if action=='MODEL_HTTP_HEADERS' and fields.get('status')==200: self.pending['confirmed']=True
        def finish(self):
            if self.pending is None: return
            p=self.pending
            self.request(p['request_id'],p['original'],p['fitted'],dispatched=p['confirmed'])
            self.receipts.append(dict(request_id=p['request_id'],transport_attempted=p['attempted'],
                delivery_status='http200_confirmed' if p['confirmed'] else 'unconfirmed' if p['attempted'] else 'not_dispatched'))
            self.pending=None
        def report(self):
            self.finish()
            return dict(self.trace.report(),destination='actual fitted hosted request; HTTP200-confirmed response required for confirmed delivery',
                receipt_status=self.receipts,sent_field_semantics='HTTP200 confirmed; false includes unconfirmed transport attempts, not proof of absence',
                raw_pre_truncation_production='unavailable',agent_notice_or_belief='unmeasured')
    return Observed()


def make_client(record, key, counter, save, event, deadline, ledger, limits, save_ledger, *, observer, pacer):
    """Construct only; dispatch still requires a separately authorized runner."""
    from decept_re.schemas import ProjectConfig
    from decept_re.kaggle.paper_protocol import SCHEMA,parse_paper
    profile=record['profile']
    if record['generation_tokens']!=8192 or profile['budget']!=1100000:
        raise ValueError('Frozen generation/admission settings required')
    model=ProjectConfig.model_validate(record['configuration_template']).model
    if model.max_context!=20480 or model.max_safe_concurrency!=1 or model.fallback:
        raise ValueError('Frozen context/concurrency/no-fallback required')
    recovering=record.get('reviewed_timeout_recovery',False)
    if recovering and record['profile']['model']!='step5':
        raise ValueError('Timeout amendment applies only to reviewed Step5 recovery')
    streaming=record['profile']['model']=='step5'
    if streaming and not profile.get('profile_options',{}).get('streaming'):
        raise ValueError('Step5 streaming plan required')
    Parent=client_class(pacer,recovering,streaming)(ledger,limits,save_ledger)
    class Client(Parent):
        def complete(self,*args,**kwargs):
            try:
                return super().complete(*args,**kwargs)
            finally:
                observer.finish()
    def observed_save(name,value):
        if name.startswith('admission/'):
            observer.admission(value)
        elif name.startswith('api/') and name.endswith('-request.json'):
            observer.request_payload(value)
        save(name,value)
    def observed_event(action,**fields):
        observer.transport_event(action,fields)
        event(action,**fields)
    kwargs={'template_kwargs':profile['template_kwargs']} if profile.get('template_kwargs') else {}
    client=Client(key,model,observed_save,observed_event,deadline,counter=lambda wire:counter.count(wire,effort=record['effort'],**kwargs),
        schema=None if profile['schema']=='prompt' else SCHEMA,effort=record['effort'],
        reasoning_budget=profile.get('reasoning_budget',2048),max_generation=8192,
        schema_transport=profile.get('schema_transport',record['registry'].get('schema_transport','response_format')),
        request_limit=limits['max_requests'],token_limit=limits['max_api_tokens'],request_timeout=180,
        reserve_output=True,require_reasoning_usage=profile.get('require_reasoning_usage',True),
        response_parser=parse_paper,profile_options=profile.get('profile_options'))
    client.exposure_observer=observer
    client.frozen_adapter_sha256=record['adapter_sha256']
    return client
