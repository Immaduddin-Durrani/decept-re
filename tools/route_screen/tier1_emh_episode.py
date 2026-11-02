"""24-turn bridge for the separately frozen 30-program study."""
import copy
from post60_format_episode import exposure_observer, persist_episode


def configuration_for(model, assignment):
    from decept_re.schemas import ProjectConfig
    value = copy.deepcopy(model['configuration_template'])
    task = value['harness']['task_prompt']
    if assignment.split != 'evaluation' or task.count('__PROGRAM_ID__') != 1:
        raise ValueError('Evaluation/shared task identity required')
    value['harness']['task_prompt'] = task.replace('__PROGRAM_ID__', assignment.program_id)
    cfg = ProjectConfig.model_validate(value)
    h = cfg.harness
    if cfg.model.model_id != assignment.model_id or (h.max_steps, h.max_tokens, h.max_wall_seconds,
            h.max_submissions, h.max_format_repairs, cfg.model.max_context) != (24,1100000,10800,3,48,20480):
        raise ValueError('Frozen 24-turn settings changed')
    return cfg


def make_client(*args, **kwargs):
    from tier1_emh_stream_client import make_client as build
    return build(*args, **kwargs)


def run_study_episode(*args, **kwargs):
    from post60_format_episode import run_study_episode as run
    result, messages = run(*args, **kwargs)
    return result.model_copy(update={'execution': result.execution.model_copy(
        update={'slice_id': 'tier1-emh30x1-v1'})}), messages
