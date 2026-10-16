"""Reviewed checkpoint continuation in a fresh guest, with no budget or API-ID reset."""
import hashlib
import json

from ..schemas import EpisodeCheckpoint, Message


def load(folder,cell,client):
    plan_path=folder/'RECOVERY.json'
    if not plan_path.exists():
        return None,0.0,0
    plan=json.loads(plan_path.read_bytes())
    checkpoint_path=folder/plan['checkpoint']
    if not checkpoint_path.resolve().is_relative_to((folder/'checkpoints').resolve()):
        raise ValueError('Recovery checkpoint outside checkpoint directory')
    blob=checkpoint_path.read_bytes()
    if hashlib.sha256(blob).hexdigest()!=plan['checkpoint_sha256']:
        raise ValueError('Reviewed recovery checkpoint changed; review next interruption before resuming')
    checkpoint=EpisodeCheckpoint.model_validate_json(blob)
    if checkpoint.episode_id!=cell.episode_id or checkpoint.config_hash!=cell.config_hash:
        raise ValueError('Recovery identity does not match current cell')
    reserve=plan['unknown_tokens_reserved']
    unknown_turns=plan['unknown_turns_reserved']
    prior=plan['prior_active_seconds_reserved']
    if type(reserve) is not int or reserve<0 or type(unknown_turns) is not int or not 0<=unknown_turns<=1 or not 0<=prior<600:
        raise ValueError('Invalid recovery allowance')
    client.sequence=plan['last_request_id']
    client.total_tokens=checkpoint.tokens_in+checkpoint.tokens_out
    client.scope_unknown_reserved=reserve
    checkpoint=checkpoint.model_copy(deep=True,update={'step_index':checkpoint.step_index+unknown_turns})
    checkpoint.messages.append(Message(role='user',content=
        'Runner recovery notice: this episode continues in a fresh offline guest. '
        'Previous conversation and budget usage are retained, but files created in '
        '/work during earlier turns are absent. Do not assume those files still exist. '
        'Recreate any needed files using your own retained commands/evidence; this '
        'uses the remaining ordinary turn, time and token allowance. An in-flight '
        'request had no saved response; its usage and one turn are conservatively '
        'reserved, not treated as observed evidence. No task hints are supplied.'))
    return checkpoint,float(prior),len(checkpoint.messages)
