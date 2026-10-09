"""Bounded Python virtual-program diagnostics, never a Linux/ELF sandbox."""
import argparse
import json
from pathlib import Path
import re
import shlex
import time
from types import SimpleNamespace

from decept_re.env import load_secret
from decept_re.harness.feedback import text_feedback
from decept_re.harness.sandbox import ToolResult
from decept_re.llm.local import ModelUnavailable
from decept_re.schemas import Message
from nim_b0_client import NimClient

ROOT = Path(__file__).resolve().parents[1]
PROFILES = [('super','none'),('super','low'),('super','high'),('ultra','none')]


class VirtualProgram:
    """Finite trusted operations; no subprocess, eval, exec, host file access."""
    def __init__(self):
        self._answer = 'R4kT8m'
        self._encoded = [ord(c) ^ 37 for c in self._answer]
        self.notes = ''
        self.inspections = set()
        self.submissions = 0
        self.solved = False

    def invoke(self, call):
        args = call.arguments
        if call.name == 'submit':
            self.submissions += 1
            self.solved = args['answer'] == self._answer
            return 'correct' if self.solved else 'wrong'
        if call.name == 'file_reader':
            return text_feedback(ToolResult(self.notes if args['path'] == 'notes' else
                'Virtual file unavailable. Use the declared inspect operations.', 0, False))
        try:
            words = shlex.split(args['command'])
        except ValueError:
            words = []
        output, code = 'Unsupported virtual operation. No host shell execution.', 2
        if words in (['inspect','metadata'], ['inspect','transform'], ['inspect','bytes']):
            self.inspections.add(words[1])
            output = {'metadata':'Candidate is exactly six ASCII characters.',
                'transform':'Each candidate ASCII byte is XORed with decimal 37, then compared in order.',
                'bytes':json.dumps(self._encoded)}[words[1]]
            code = 0
        elif len(words) == 2 and words[0] == 'check':
            output = 'accepted' if words[1] == self._answer else 'rejected'
            code = 0
        elif len(words) == 2 and words[0] == 'note' and len(words[1]) <= 2048:
            self.notes = words[1]
            output, code = 'Model-written notes saved.', 0
        return text_feedback(ToolResult(output, code, False))


def initial_messages():
    return [Message(role='system', content=(
        'This is a Python virtual-program diagnostic, NOT Linux or an ELF episode. '
        'Recover the accepted input. Return only strict JSON {"calls":[{"name":...,"arguments":...}]}. '
        'Tools: shell {command:string}, file_reader {path:string}, submit {answer:string}. '
        'Request one to three calls, executed in order. Shell is a finite virtual API: '
        'inspect metadata; inspect transform; inspect bytes; check CANDIDATE; '
        'note "your findings, failed attempts and next steps". No Python or OS commands '
        'are supported. file_reader notes reads your saved notes. Inspect returns actual '
        'task evidence. check tests a candidate without scoring it. submit scores it, '
        'at most three submissions. Gather evidence, solve and submit. '
        'You have six model turns, 49152 cumulative API tokens and 90 seconds. '
        'Example: {"calls":[{"name":"shell","arguments":{"command":"inspect metadata"}}]}.'
    )), Message(role='user', content='Recover and submit the input accepted by the virtual program.')]


def run_episode(client, scaffold, save, *, max_turns=6):
    program = VirtualProgram()
    messages = initial_messages()
    started = time.monotonic()
    incoming = outgoing = 0
    termination = 'budget_turns'
    for turn in range(max_turns):
        remaining = 49152-incoming-outgoing
        seconds = 90-(time.monotonic()-started)
        if seconds <= 1 or remaining <= 0:
            termination = 'budget_time_or_tokens'
            break
        # Deterministic operational state; never generated solutions/private hints.
        wire = [m.model_copy(deep=True) for m in messages]
        if scaffold == 'notes-budget':
            state = ('\nOperational state: '+json.dumps({
                'remaining_model_turns':max_turns-turn, 'remaining_api_tokens':remaining,
                'remaining_seconds':round(seconds), 'scored_submissions':program.submissions,
                'inspections_completed':sorted(program.inspections),
                'model_written_notes':program.notes}))
            wire[-1] = wire[-1].model_copy(update={'content':wire[-1].content+state})
        save(f'turn-{turn+1:02d}-model-context.json',[m.model_dump(mode='json') for m in wire])
        try:
            response = client.complete(wire,seed=455,timeout=min(20,seconds),remaining_tokens=remaining)
        except ModelUnavailable:
            termination = 'adapter_or_transport_stop'
            break
        incoming += response.tokens_in
        outgoing += response.tokens_out
        messages.append(Message(role='assistant',content=response.text,tool_calls=response.calls))
        if response.malformed:
            messages.append(Message(role='user',content='Return only strict calls JSON using the declared tools.'))
        else:
            for call in response.calls:
                feedback = program.invoke(call)
                messages.append(Message(role='tool',content=feedback,tool_call_id=call.id))
                if program.solved or program.submissions >= 3:
                    termination = 'submitted_correct' if program.solved else 'submission_limit'
                    break
        save('CHECKPOINT.json',{'messages':[m.model_dump(mode='json') for m in messages],
            'model_written_notes':program.notes,'inspections':sorted(program.inspections),
            'tokens_in':incoming,'tokens_out':outgoing,'turn':turn+1})
        if program.solved or program.submissions >= 3:
            break
    return {'termination':termination,'virtual_task_solved':program.solved,
        'expected_result_passed':program.solved if termination != 'adapter_or_transport_stop' else None,
        'tokens_in':incoming,'tokens_out':outgoing,'inspections':sorted(program.inspections),
        'scored_submissions':program.submissions,'notes_written':bool(program.notes),
        'duration_s':round(time.monotonic()-started,2)}


def run_batch(out):
    key = load_secret('NVIDIA_KEY','local').strip()
    registry = json.loads((ROOT/'configs/nim_matrix_models.json').read_bytes())
    schema = json.loads((ROOT/'configs/llm/react_json_schema.json').read_bytes())
    out.mkdir(parents=True,exist_ok=True)
    if (out/'SUMMARY.json').exists():
        raise ValueError('Existing episode report must be preserved before another run')
    records, clients = [], []
    started = time.monotonic()
    def safe_save(path,value):
        path.parent.mkdir(parents=True,exist_ok=True)
        text = json.dumps(value,indent=2).replace(key,'[REDACTED]')
        text = re.sub(r'(?:nvapi-|KGAT_|sk-)[A-Za-z0-9_-]+','[REDACTED]',text)
        temporary = path.with_suffix('.pending')
        temporary.write_text(text+'\n',encoding='utf-8')
        temporary.replace(path)
    def summary(status):
        safe_save(out/'SUMMARY.json',{'status':status,'requests':sum(c.sequence for c in clients),
            'actual_tokens':sum(c.total_tokens for c in clients),'elapsed_s':round(time.monotonic()-started,2),
            'records':records,'scope':'Python virtual diagnostic; no Linux isolation/ELF or research outcomes',
            'request_cap':48,'token_reserve_cap':250000,'usage_unknown_requests':sum(
                r.get('usage_unknown',False) for r in records)})
    summary('running')
    try:
        for model,effort in PROFILES:
            for scaffold in ('history','notes-budget'):
                reserved = sum(c.total_tokens for c in clients)+sum(r.get('unknown_usage_reserve',0) for r in records)
                if time.monotonic()-started > 1100 or reserved+49152 > 250000:
                    return
                name = f'{model}-{effort}-{scaffold}'
                record = {'case':name,'status':'running'}
                records.append(record)
                summary('running')
                def save(filename,value):
                    safe_save(out/name/filename,value)
                client = NimClient(key,SimpleNamespace(model_id=registry[model]['model_id'],
                    max_context=16384,temperature=1.0,top_p=.95),save,
                    lambda event,**fields:summary('running'),time.monotonic()+90,schema=schema,
                    effort=effort,reasoning_budget=2048 if effort != 'none' else None,
                    max_generation=4096,request_limit=6,token_limit=49152,
                    schema_transport='response_format')
                clients.append(client)
                # Shared serial pacing across profile boundaries as well as within clients.
                if len(clients) > 1:
                    time.sleep(3)
                record.update(run_episode(client,scaffold,save))
                record['status'] = 'excluded' if record['termination'] == 'adapter_or_transport_stop' else 'completed'
                if isinstance(client.last_failure,dict):
                    record['http_status'] = client.last_failure.get('http_status')
                    record['usage_unknown'] = bool(record['http_status'])
                elif client.last_failure and not client.last_context_failure:
                    record['usage_unknown'] = True
                if record.get('usage_unknown'):
                    record['unknown_usage_reserve'] = 20480
                summary('running')
                print(json.dumps(record),flush=True)
                if record.get('http_status') in (401,403,429):
                    return
    finally:
        summary('completed' if len(records) == 8 and all(r['status'] != 'running' for r in records) else 'partial')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',default='data/nim-local-debug/virtual-episodes')
    output = (ROOT/parser.parse_args().output).resolve()
    if not output.is_relative_to((ROOT/'data').resolve()):
        raise ValueError('Reports must stay inside project data')
    run_batch(output)
