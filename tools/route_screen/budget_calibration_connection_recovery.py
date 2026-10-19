"""Recover this reviewed checkpoint without replaying provider requests."""
import copy
import gzip
import hashlib
import json
import re
from pathlib import Path

READ_ONLY_COMMANDS = [
    'file /task/program', 'strings /task/program', '/task/program 2>&1',
    '/task/program test 2>&1; echo "Exit code: $?"',
    'ghidra-decompile /task/program', 'objdump -s -j .rodata /task/program',
    'readelf -S /task/program', 'readelf -h /task/program',
    'objdump -d /task/program | grep -A30 "0000000000101190"',
    'objdump -d /task/program',
]


def historical_checkpoint(previous, old_id='21a2198773fe54b2'):
    folder = Path(previous)/'episodes'/old_id
    result = json.loads((folder/'RESULT_V2.json').read_text())
    cp = json.loads((folder/'CHECKPOINT.json').read_text())
    execution = result['execution']
    transcript = (Path(previous)/execution['transcript_path']).resolve()
    if not transcript.is_relative_to(Path(previous).resolve()):
        raise ValueError('Unsafe historical transcript path')
    with gzip.open(transcript, 'rt', encoding='utf-8') as f:
        messages = [json.loads(line) for line in f]
    # The original checkpoint saver redacted the substring "sk-" in task-independent.
    # The raw transcript preserves the exact messages actually passed to the model.
    sanitized = re.sub(r'(?:nvapi-|sk-)[A-Za-z0-9_-]+', '[REDACTED]', json.dumps(messages, ensure_ascii=True, allow_nan=False))
    if json.loads(sanitized) != cp['messages']:
        raise ValueError('Raw transcript and historical checkpoint differ beyond recorded redaction')
    if (cp['step_index'], cp['tokens_in'], cp['tokens_out'], cp['submissions']) != (10, 31067, 5214, []):
        raise ValueError('Unexpected checkpoint spending or submissions')
    commands = [json.loads(m['content'])['command'] for m in messages if m['role']=='assistant']
    if commands != READ_ONLY_COMMANDS:
        raise ValueError('Workspace recovery was reviewed for exactly these ten commands')
    output = None
    for index, message in enumerate(messages):
        if message['role']=='assistant' and json.loads(message['content'])['command']=='ghidra-decompile /task/program':
            feedback = json.loads(messages[index+1]['content'])
            if feedback['returncode'] != 0 or feedback['timed_out'] or 'GHIDRA_DECOMPILE_COMPLETE' not in feedback['output']:
                raise ValueError('Historical decompilation was not complete')
            output = feedback['output']
    cp['messages'] = messages
    return cp, dict(prior_wall_s=execution['wall_s'], sequence=11,
        reported_tokens=36281, reasoning_tokens=4932, unknown_usage_reserved=20480,
        completed_turns=10, ghidra_output=output, old_assignment=result['assignment'],
        workspace='fresh verified guest; rebuild only Ghidra files and require identical complete output; not an exact RAM restore')


def resume_checkpoint(previous, cell):
    from decept_re.schemas import EpisodeCheckpoint
    cp, recovery = historical_checkpoint(previous)
    # New identity records the prospective transport amendment; ancestry stays explicit.
    derived = copy.deepcopy(cp)
    derived.update(cell.execution_cell().model_dump(mode='json'))
    return EpisodeCheckpoint.model_validate(derived), recovery


def restore_client(client, recovery, previous):
    client.sequence = recovery['sequence']
    client.total_tokens = recovery['reported_tokens']
    client.reasoning_tokens = recovery['reasoning_tokens']
    client.scope_unknown_reserved = recovery['unknown_usage_reserved']
    # Restore provider reasoning history as well as the public conversation.
    folder = Path(previous)/'episodes/21a2198773fe54b2/api'
    for path in sorted(folder.glob('*-response.json')):
        body = json.loads(path.read_text())['body']
        message = body['choices'][0]['message']
        content, reasoning = message.get('content'), message.get('reasoning_content')
        if content and reasoning:
            client.reasoning_history.setdefault(content, []).append(reasoning)


def rebuild_workspace(analysis, recovery, deadline, clock, save):
    remaining = deadline-clock()
    if remaining <= 605:
        raise RuntimeError('Insufficient remaining episode time for verified workspace recovery')
    result = analysis.shell('ghidra-decompile /task/program', timeout=min(600, remaining-5))
    passed = result.returncode==0 and not result.timed_out and result.output==recovery['ghidra_output']
    save('WORKSPACE_RECOVERY.json', dict(passed=passed, provider_requests_replayed=0,
        tool_commands_reexecuted=1, exact_original_ram_restored=False,
        expected_output_sha256=hashlib.sha256(recovery['ghidra_output'].encode()).hexdigest(),
        actual_output_sha256=hashlib.sha256(result.output.encode()).hexdigest(),
        returncode=result.returncode, timed_out=result.timed_out,
        original_read_only_commands_not_replayed=9, all_recovery_time_charged=True))
    if not passed:
        raise RuntimeError('Reconstructed Ghidra output differs; preserve checkpoint and stop before API')


def retain_first(previous, output):
    import shutil
    previous, output = Path(previous), Path(output)
    source = previous/'episodes/673cc0c9b1be406e'
    row = json.loads((source/'RESULT_V2.json').read_text())
    if row['execution']['outcome'] is not True or row['execution']['termination_reason']!='submitted_correct':
        raise ValueError('First solved result changed')
    target = output/'episodes/673cc0c9b1be406e'
    shutil.copytree(source, target)
    for path in source.rglob('*'):
        if path.is_file() and hashlib.sha256(path.read_bytes()).digest()!=hashlib.sha256((target/path.relative_to(source)).read_bytes()).digest():
            raise ValueError('Retained solved episode copy differs')
    transcript = Path(row['execution']['transcript_path'])
    if not (output/transcript).resolve().is_relative_to(output.resolve()):
        raise ValueError('Unsafe retained transcript')
    (output/transcript).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(previous/transcript, output/transcript)
    if hashlib.sha256((previous/transcript).read_bytes()).digest()!=hashlib.sha256((output/transcript).read_bytes()).digest():
        raise ValueError('Retained transcript copy differs')
    with (output/'RESULTS_V2.jsonl').open('x', encoding='utf-8') as f:
        f.write(json.dumps(row)+'\n')
    return row
