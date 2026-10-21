"""Exact five-turn checkpoint; diagnostic answer never enters calibration."""
import copy
import gzip
import hashlib
import json
import re
from pathlib import Path
import budget_calibration_timeout_recovery as original

OLD_SLOT='30804554bc0c258d'
ORIGINAL=Path(__file__).resolve().parents[2]/'data/tier0-budget-calibration/v1/runs/5ecc31777ca341c3a404615d230150c2'
COMMANDS_SHA='dbcc76036886bc8596e8617827c83162b5db916abcf1140d16b05aa09a9e56a7'


def historical_checkpoint(previous):
    previous=Path(previous);folder=previous/'episodes'/OLD_SLOT
    row=json.loads((folder/'RESULT_V2.json').read_bytes())
    cp=json.loads((folder/'CHECKPOINT.json').read_bytes())
    transcript=(previous/row['execution']['transcript_path']).resolve()
    if not transcript.is_relative_to(previous.resolve()):raise ValueError('Unsafe transcript')
    with gzip.open(transcript,'rt',encoding='utf-8') as stream:messages=[json.loads(line) for line in stream]
    sanitized=re.sub(r'(?:nvapi-|sk-)[A-Za-z0-9_-]+','[REDACTED]',json.dumps(messages,ensure_ascii=True,allow_nan=False))
    commands=[json.loads(m['content'])['command'] for m in messages if m['role']=='assistant']
    if (json.loads(sanitized)!=cp['messages'] or len(messages)!=12
        or (cp['step_index'],cp['tokens_in'],cp['tokens_out'],cp['submissions'])!=(5,21703,5202,[])
        or hashlib.sha256(json.dumps(commands,ensure_ascii=True).encode()).hexdigest()!=COMMANDS_SHA
        or row['execution']['steps']!=5 or row['execution']['outcome'] is not None
        or row['execution']['wall_s']!=3941.564000000013):
        raise ValueError('Unexpected five-turn checkpoint/history/accounting')
    # All five exact commands inspect files or perform stateless calculations.
    # No files, background state, notes, decompiler database or submissions need rebuilding.
    cp['messages']=messages
    return cp,dict(prior_wall_s=row['execution']['wall_s'],sequence=13,reported_tokens=26905,
        unknown_usage_reserved=163840,reasoning_tokens=0,completed_turns=5,
        workspace_files_required=False,commands_replayed=0,original_na_preserved=True,
        diagnostic_answer_imported=False,original_prior_time_credit_not_reissued=True)


def resume_checkpoint(previous,cell):
    from decept_re.schemas import EpisodeCheckpoint
    cp,recovery=historical_checkpoint(previous)
    derived=copy.deepcopy(cp);derived.update(cell.execution_cell().model_dump(mode='json'))
    return EpisodeCheckpoint.model_validate(derived),recovery


def restore_client(client,recovery,previous):
    original.restore_client(client,recovery,ORIGINAL)
    for path in sorted((Path(previous)/'episodes'/OLD_SLOT/'api').glob('*-response.json')):
        message=json.loads(path.read_bytes())['body']['choices'][0]['message']
        content=message.get('content');reasoning=message.get('reasoning_content') or message.get('reasoning')
        if content and reasoning:client.reasoning_history.setdefault(content,[]).append(reasoning)
