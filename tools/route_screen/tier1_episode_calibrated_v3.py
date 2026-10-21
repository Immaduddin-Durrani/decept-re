"""Frozen Tier1 episode bridge using the post60 measured client and harness.

No CLI or campaign launch. Scientific assignments remain evaluation-only.
"""
import copy
from pathlib import Path
import candidate_integration as base
from post60_format_episode import make_client,exposure_observer,persist_episode


def adapter_identity(record):
    from decept_re.study_v2 import identity
    folder=Path(__file__).parent
    names=['tier1_episode_calibrated_v3.py','post60_format_episode.py','diagnostic_retry540.py',
           'step5_stream_client.py','missing_final_client.py','high_protocol.py',
           'high_retry_runtime.py','high_telemetry.py','serving_validation.py','tier1_request_pacing.py']
    return identity(dict(version='tier1-calibrated-adapter-v3',profile=record['profile'],
        configuration_template=record['configuration_template'],generation_tokens=8192,
        source_sha256={name:base.SHA(folder/name) for name in names}))


def configuration_for(model,assignment):
    from decept_re.schemas import ProjectConfig
    if assignment.split!='evaluation':raise ValueError('Only frozen evaluation assignments allowed')
    value=copy.deepcopy(model['configuration_template'])
    if value['harness']['task_prompt'].count('__PROGRAM_ID__')!=1:
        raise ValueError('Shared task template changed')
    value['harness']['task_prompt']=value['harness']['task_prompt'].replace('__PROGRAM_ID__',assignment.program_id)
    cfg=ProjectConfig.model_validate(value);h=cfg.harness
    if cfg.model.model_id!=assignment.model_id or (h.max_steps,h.max_tokens,h.max_wall_seconds,
            h.max_submissions,h.max_format_repairs,cfg.model.max_context)!=(48,1100000,10800,3,48,20480):
        raise ValueError('Frozen model or episode limits changed')
    return cfg


def run_study_episode(cell,config,sandbox,pristine,traps,client,observer,**kwargs):
    from post60_format_episode import run_study_episode as run
    if cell.split!='evaluation':raise ValueError('Calibration cannot enter Tier1 execution')
    result,messages=run(cell,config,sandbox,pristine,traps,client,observer,**kwargs)
    result=result.model_copy(update={'execution':result.execution.model_copy(update={'slice_id':'tier1-calibrated-v3'})})
    return result,messages
