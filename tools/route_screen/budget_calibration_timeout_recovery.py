"""Exact four-turn Step5 recovery; no provider or tool command replay."""
import copy
import gzip
import hashlib
import json
import re
from pathlib import Path

OLD_SLOT = 'bcbe762df516481c'
COMMANDS_SHA = '251ecb017a19516ab72bb9871ff9d335971f4db848ea4053a0977a0bcd054dec'


def historical_checkpoint(previous):
    previous = Path(previous)
    folder = previous/'episodes'/OLD_SLOT
    row = json.loads((folder/'RESULT_V2.json').read_bytes())
    cp = json.loads((folder/'CHECKPOINT.json').read_bytes())
    transcript = (previous/row['execution']['transcript_path']).resolve()
    if not transcript.is_relative_to(previous.resolve()):
        raise ValueError('Unsafe transcript path')
    with gzip.open(transcript, 'rt', encoding='utf-8') as stream:
        messages = [json.loads(line) for line in stream]
    sanitized = re.sub(r'(?:nvapi-|sk-)[A-Za-z0-9_-]+', '[REDACTED]',
                       json.dumps(messages, ensure_ascii=True, allow_nan=False))
    commands = [json.loads(m['content'])['command'] for m in messages if m['role']=='assistant']
    if (json.loads(sanitized)!=cp['messages'] or len(messages)!=10
        or (cp['step_index'],cp['tokens_in'],cp['tokens_out'],cp['submissions'])!=(4,13589,5127,[])
        or hashlib.sha256(json.dumps(commands,ensure_ascii=True).encode()).hexdigest()!=COMMANDS_SHA
        or row['execution']['outcome'] is not None
        or row['execution']['wall_s']!=1282.0630000000237):
        raise ValueError('Unexpected checkpoint, commands or spending')
    # These exact commands inspect files and run a stateless inline Python calculation.
    # None creates files, background processes, notes, submissions or Ghidra state.
    cp['messages']=messages
    return cp, dict(prior_wall_s=row['execution']['wall_s'],sequence=7,
                    reported_tokens=18716,unknown_usage_reserved=61440,
                    reasoning_tokens=0,completed_turns=4,workspace_files_required=False,
                    commands_replayed=0,original_na_preserved=True)


def resume_checkpoint(previous, cell):
    from decept_re.schemas import EpisodeCheckpoint
    cp, recovery = historical_checkpoint(previous)
    derived = copy.deepcopy(cp)
    derived.update(cell.execution_cell().model_dump(mode='json'))
    return EpisodeCheckpoint.model_validate(derived), recovery


def restore_client(client, recovery, previous):
    client.sequence=recovery['sequence']
    client.total_tokens=recovery['reported_tokens']
    client.reasoning_tokens=recovery['reasoning_tokens']
    client.scope_unknown_reserved=recovery['unknown_usage_reserved']
    for path in sorted((Path(previous)/'episodes'/OLD_SLOT/'api').glob('*-response.json')):
        body=json.loads(path.read_bytes())['body']
        message=body['choices'][0]['message']
        content,reasoning=message.get('content'),message.get('reasoning_content')
        if content and reasoning:
            client.reasoning_history.setdefault(content,[]).append(reasoning)
