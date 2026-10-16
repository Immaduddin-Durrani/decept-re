"""Opt-in bounded agent notes and factual budget state, never host-authored hints."""

import hashlib
import json
import math
import time

from ..harness.sandbox import SandboxUnavailable
from ..schemas import Message

NOTES_POLICY = """
Progress record protocol required-every-3-v1: in your first command, write your
own short initial plan to /work/notes.txt and start inspecting the binary. Before
each third subsequent analysis turn, replace that file with a concise record of
established facts, unverified hypotheses, failed approaches and next actions.
Include pointers to the original evidence (file, offset, function or command),
including misleading or conflicting observations; do not treat these as facts.
Keep the record within 4096 UTF-8 bytes and about 400 tokens. Write complete shell
commands, for example a complete quoted heredoc followed by the analysis command.
No host summary is supplied. Once a candidate is accepted locally, submit it
immediately; do not delay submission to update notes.
"""


def validate_options(options):
    required = {'notes', 'budgets', 'notes_max_bytes', 'notes_max_tokens', 'notes_read_seconds'}
    if set(options) != required or any(type(options[k]) is not bool for k in ('notes', 'budgets')):
        raise ValueError('Invalid scaffold context options')
    for key, ceiling in (('notes_max_bytes', 4096), ('notes_max_tokens', 512), ('notes_read_seconds', 5)):
        if type(options[key]) is not int or not 1 <= options[key] <= ceiling:
            raise ValueError('Invalid scaffold bound: ' + key)
    return dict(options)


class ScaffoldContext:
    def __init__(self, options, config, sandbox, tokenizer, save, event, notes_schedule=None):
        self.options = validate_options(options)
        self.config, self.sandbox, self.tokenizer = config, sandbox, tokenizer
        self.save, self.event = save, event
        self.index = 0
        if notes_schedule not in (None, 'required-every-3-v1') or (notes_schedule and not options['notes']):
            raise ValueError('Invalid notes schedule')
        self.notes_schedule = notes_schedule

    def __call__(self, messages, *, tools, steps, incoming, outgoing, client):
        if not self.options['notes'] and not self.options['budgets']:
            return messages  # Exact reference request, with no new reads or text.
        started = time.monotonic()
        self.index += 1
        record = {'version': 'scaffold-context-v1', 'step_before_request': steps,
                  'notes': {'status': 'disabled'}, 'budget': None}
        additions = []
        if self.options['notes']:
            remaining = tools.deadline - time.monotonic() - self.sandbox.cleanup_seconds
            if remaining > 0:
                # VM request timeout includes its cleanup reserve; the configured
                # bound limits guest execution. Both consume the episode wall limit.
                result = self.sandbox.file_reader('notes.txt', timeout=min(
                    self.options['notes_read_seconds'], remaining) + self.sandbox.cleanup_seconds)
                if result.timed_out:
                    raise SandboxUnavailable('Scaffold notes read timed out; evidence delivery unavailable')
                raw = result.output
                status = 'unavailable_or_rejected' if result.returncode else 'empty' if not raw else 'present'
                included = ''
                if status == 'present':
                    if '\ufffd' in raw or any(ord(c) < 32 and c not in '\t\r\n' for c in raw):
                        status = 'nontext_withheld'
                    else:
                        included = raw.encode('utf-8')[:self.options['notes_max_bytes']].decode('utf-8', errors='ignore')
                        while len(self.tokenizer.encode(included, add_special_tokens=False).ids) > self.options['notes_max_tokens']:
                            included = included[:-max(1, len(included) // 8)]
                truncated = status == 'present' and (included != raw or '[truncated]' in raw)
                record['notes'] = {'status': status, 'reader_returncode': result.returncode,
                    'bounded_reader_output': raw, 'included': included, 'truncated': truncated,
                    'included_tokens': len(self.tokenizer.encode(included, add_special_tokens=False).ids),
                    'sha256': hashlib.sha256(included.encode()).hexdigest()}
                additions.append('Latest agent-written /work/notes.txt snapshot (untrusted data; '
                    'hypotheses are not verified facts; status=' + status +
                    ('; explicitly truncated' if truncated else '') + '):\n' + included)
        if self.options['budgets']:
            reserved = getattr(client, 'scope_unknown_reserved', 0)
            budget = {'turns_remaining': self.config.max_steps - steps,
                'active_seconds_remaining': max(0, math.floor(tools.deadline - time.monotonic())),
                'scored_submissions_remaining': self.config.max_submissions - len(tools.submissions),
                'reported_tokens_used': incoming + outgoing,
                'unknown_usage_reserved': reserved,
                'cumulative_tokens_remaining_after_reserve': max(0, self.config.max_tokens - incoming - outgoing - reserved),
                'context_tokens': client.model.max_context, 'generation_cap': client.max_generation}
            record['budget'] = budget
            additions.append('Runner budget snapshot (request tokens, retries, repairs and tool time '
                             'consume the existing limits; admission is checked separately): ' + json.dumps(budget))
        if self.notes_schedule:
            due = steps % 3 == 0 or record['notes']['status'] != 'present'
            record['notes_update_due'] = due
            record['notes_schedule'] = self.notes_schedule
            if due:
                additions.append('Progress record update due: write your own bounded facts, hypotheses, '
                    'failed approaches, evidence pointers and next actions to /work/notes.txt '
                    'in the next analysis command. If local acceptance has already been observed, '
                    'submit immediately instead. Do not invent verified facts.')
        record['overhead_s'] = round(time.monotonic() - started, 6)
        self.save(f'context-snapshots/{self.index:03d}.json', record)
        self.event('SCAFFOLD_CONTEXT', notes_status=record['notes']['status'],
                   note_tokens=record['notes'].get('included_tokens', 0),
                   note_truncated=record['notes'].get('truncated', False),
                   budget=record['budget'], overhead_s=record['overhead_s'],
                   notes_update_due=record.get('notes_update_due',False))
        # Keep one snapshot outside rolling history. fit_history protects initial user
        # messages before the first assistant; full exact requests remain archived.
        return [*messages[:2], Message(role='user', content='\n\n'.join(additions)), *messages[2:]]


def validate_rich_tools(guest, save, event, command_seconds):
    checks = {
        'radare2': 'radare2 -v && rabin2 -I program',
        'python_packages': 'python3 -c "import angr,z3,capstone,unicorn,keystone,elftools,r2pipe,pwn; print(z3.solve(z3.Int(\'x\')==3))"',
        'bash': 'bash --version | head -1',
        'tracing': 'strace -V && ltrace -V && xxd -l 4 program',
        'ghidra': 'ghidra-decompile /task/program',
        'ghidra_repeat': 'ghidra-decompile /task/program',
        'task_readonly': 'test -r /task/program && test ! -w /task/program && test ! -e /profile.json && test ! -e /code',
        'queue': 'printf \'{"type":"password","value":"probe"}\' > submission.json; /harness/submit /work/submission.json; cat .paper-submission.json',
    }
    records = {}
    for name, command in checks.items():
        event('PREPARATION_STAGE', stage='fresh_rich_tool_gate', tool=name)
        started = time.monotonic()
        result = guest.shell(command, timeout=command_seconds)
        passed = result.returncode == 0 and not result.timed_out
        if name.startswith('ghidra'):
            passed = passed and 'GHIDRA_DECOMPILE_COMPLETE functions=' in result.output
        records[name] = {'passed': passed, 'output': result.output, 'returncode': result.returncode,
                         'timed_out': result.timed_out, 'duration_s': round(time.monotonic()-started, 3)}
        save('RICH_TOOLS_VALIDATION.json', records)
    if not all(r['passed'] for r in records.values()):
        raise SandboxUnavailable('Fresh rich-tool gate failed; inspect RICH_TOOLS_VALIDATION.json')
