"""Five saved turns, two additional streamed timeouts, no replay."""
import copy
import gzip
import json
from pathlib import Path
import budget_calibration_stream_recovery as original
OLD_SLOT='de736d2df7dd78b3'
ORIGINAL_PREVIOUS=Path(__file__).resolve().parents[2]/'data/tier0-budget-calibration/v1/runs/674da5aa2e9b42b9bd2fa379b180de81'


def historical_checkpoint(previous):
    previous=Path(previous);folder=previous/'episodes'/OLD_SLOT
    row=json.loads((folder/'RESULT_V2.json').read_bytes())
    cp=json.loads((folder/'CHECKPOINT_RECOVERED_INITIAL.json').read_bytes())
    transcript=(previous/row['execution']['transcript_path']).resolve()
    if not transcript.is_relative_to(previous.resolve()):raise ValueError('Unsafe transcript')
    with gzip.open(transcript,'rt',encoding='utf-8') as stream:messages=[json.loads(line) for line in stream]
    prior,_=original.historical_checkpoint(ORIGINAL_PREVIOUS)
    if (messages!=prior['messages'] or cp['messages']!=messages
        or (cp['step_index'],cp['tokens_in'],cp['tokens_out'],cp['submissions'])!=(5,21703,5202,[])
        or row['execution']['steps']!=5 or row['execution']['outcome'] is not None
        or row['execution']['wall_s']!=4972.548999999999):
        raise ValueError('Unexpected saved five-turn progress or spending')
    return cp,dict(prior_wall_s=row['execution']['wall_s'],sequence=15,reported_tokens=26905,
        unknown_usage_reserved=204800,reasoning_tokens=0,completed_turns=5,
        workspace_files_required=False,commands_replayed=0,original_na_preserved=True,
        diagnostic_answer_imported=False,prior_time_credits_not_reissued=True)


def resume_checkpoint(previous,cell):
    from decept_re.schemas import EpisodeCheckpoint
    cp,recovery=historical_checkpoint(previous)
    derived=copy.deepcopy(cp);derived.update(cell.execution_cell().model_dump(mode='json'))
    return EpisodeCheckpoint.model_validate(derived),recovery


def restore_client(client,recovery,previous):
    original.restore_client(client,recovery,ORIGINAL_PREVIOUS)
