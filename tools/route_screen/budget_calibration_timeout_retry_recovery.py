"""Second explicit recovery; retain every charged attempt and raw conversation."""
import copy
import gzip
import json
import re
from pathlib import Path
import budget_calibration_timeout_recovery as original

OLD_SLOT='2506e2b24fef1bec'
ORIGINAL=Path(__file__).resolve().parents[2]/'data/tier0-budget-calibration/v1/runs/5ecc31777ca341c3a404615d230150c2'


def historical_checkpoint(previous):
    previous=Path(previous)
    folder=previous/'episodes'/OLD_SLOT
    row=json.loads((folder/'RESULT_V2.json').read_bytes())
    cp=json.loads((folder/'CHECKPOINT_RECOVERED_INITIAL.json').read_bytes())
    transcript=(previous/row['execution']['transcript_path']).resolve()
    if not transcript.is_relative_to(previous.resolve()):raise ValueError('Unsafe transcript')
    with gzip.open(transcript,'rt',encoding='utf-8') as stream:
        messages=[json.loads(line) for line in stream]
    old,_=original.historical_checkpoint(ORIGINAL)
    sanitized=re.sub(r'(?:nvapi-|sk-)[A-Za-z0-9_-]+','[REDACTED]',json.dumps(messages,ensure_ascii=True,allow_nan=False))
    if (messages!=old['messages'] or json.loads(sanitized)!=cp['messages']
        or (cp['step_index'],cp['tokens_in'],cp['tokens_out'],cp['submissions'])!=(4,13589,5127,[])
        or row['execution']['steps']!=4 or row['execution']['outcome'] is not None
        or row['execution']['wall_s']!=2325.17300000001):
        raise ValueError('Unexpected latest checkpoint, history or time accounting')
    cp['messages']=messages
    return cp,dict(prior_wall_s=row['execution']['wall_s'],sequence=9,
        reported_tokens=18716,unknown_usage_reserved=102400,reasoning_tokens=0,
        completed_turns=4,workspace_files_required=False,commands_replayed=0,
        original_na_preserved=True,original_prior_time_credit_not_reissued=True)


def resume_checkpoint(previous,cell):
    from decept_re.schemas import EpisodeCheckpoint
    cp,recovery=historical_checkpoint(previous)
    derived=copy.deepcopy(cp);derived.update(cell.execution_cell().model_dump(mode='json'))
    return EpisodeCheckpoint.model_validate(derived),recovery


def restore_client(client,recovery,previous):
    # Last attempt received no responses. Preserve reasoning from the original
    # successful responses as well as the two additional unknown-use reservations.
    original.restore_client(client,recovery,ORIGINAL)
