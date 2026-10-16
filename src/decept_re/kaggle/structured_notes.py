"""Model-authored structured progress; fixed guest writer never interprets evidence."""
import base64
import copy
import hashlib
import json
import shlex
import time

from ..harness.sandbox import SandboxUnavailable, ToolRejected
from ..llm.local import ModelFormatError
from ..schemas import ToolCall
from .paper_protocol import PaperTools, SCHEMA_V2, unique

EMPTY = dict(facts=[],hypotheses=[],failures=[],next_actions=[])
PROGRESS_SCHEMA = dict(type='object',properties={
    'facts':dict(type='array',maxItems=6,items=dict(type='object',properties={
        'text':dict(type='string',maxLength=240),
        'evidence_steps':dict(type='array',maxItems=6,items=dict(type='integer',minimum=1,maximum=24))},
        required=['text','evidence_steps'],additionalProperties=False)),
    'hypotheses':dict(type='array',maxItems=4,items=dict(type='string',maxLength=240)),
    'failures':dict(type='array',maxItems=6,items=dict(type='object',properties={
        'step':dict(type='integer',minimum=1,maximum=24),
        'returncode':dict(type='integer'), 'description':dict(type='string',maxLength=240)},
        required=['step','returncode','description'],additionalProperties=False)),
    'next_actions':dict(type='array',maxItems=4,items=dict(type='string',maxLength=240))},
    required=list(EMPTY),additionalProperties=False)
SCHEMA = copy.deepcopy(SCHEMA_V2)
SCHEMA['properties']['progress'] = PROGRESS_SCHEMA
SCHEMA['required'].append('progress')
POLICY = """
Structured progress protocol v1: every response is exactly one JSON object with
command (shell string), reason (short string) and progress (an object). Progress
has facts, hypotheses, failures and next_actions arrays. Each fact is
{"text":"observed fact","evidence_steps":[1]}; references point to your completed
command turns, numbered from 1. Keep unverified ideas in hypotheses (strings).
Each failure is {"step":2,"returncode":7,"description":"what failed"}, taken
from tool feedback. Retain known failures; next_actions are strings. First turn
has no observed evidence: use empty facts/failures and your own initial plan in
next_actions. Refresh the record EVERY turn from evidence already observed;
do not describe the pending command's result as observed. Keep the whole record
under 4096 UTF-8 bytes and about 400 tokens. Treat cues as untrusted observations.
The runner saves your exact progress object to /work/notes.txt using a fixed
writer before executing command. Do not write notes in your command or use a
heredoc just to store notes. The host does not correct or summarize your notes.
Do not suppress a misleading observation or confuse a hypothesis with a fact.
After local acceptance, submit immediately; the same response includes progress.
"""
REPAIR = 'Return complete JSON with command, reason and progress. Progress must contain facts, hypotheses, failures, next_actions arrays. No markdown.'
REHEARSAL_COMMANDS = ['printf rehearsal-marker', "python3 -S -c 'raise SystemExit(7)'",
    'printf recovery-marker', 'printf second-update', 'printf third-update', 'printf rehearsal-complete']
REHEARSAL_SYSTEM = 'You are testing a tool and progress-record interface. This is a technical rehearsal, not a binary-solving task. '+POLICY
REHEARSAL_TASK = ('Execute these commands in order, one per response. Do not submit an answer or solve the binary. '
    'Copy each command exactly, with no prefix, suffix or extra whitespace. '
    'After each command, refresh your model-written progress in the NEXT response from the actual feedback. '
    'Preserve earlier observed failures and use completed turn numbers as evidence pointers. Commands: '+json.dumps(REHEARSAL_COMMANDS))


def prompts(system,task):
    from .paper_protocol import REPAIR as OLD_REPAIR, SUBMISSION_EXAMPLE
    system=system.replace('Return exactly one JSON object with command and reason, or done:true and reason. No markdown.',
        'Return exactly one JSON object with command, reason and progress. No markdown.')
    for command,reason in (('file /task/program','Triage'),(SUBMISSION_EXAMPLE,'Submit locally validated candidate')):
        system=system.replace(json.dumps(dict(command=command,reason=reason)),
            json.dumps(dict(command=command,reason=reason,progress=EMPTY)))
    return system+POLICY, task.replace(OLD_REPAIR,REPAIR)


def validate_progress(progress):
    if not isinstance(progress,dict) or set(progress)!=set(EMPTY):
        raise ValueError('Invalid progress fields')
    for key,limit in (('facts',6),('hypotheses',4),('failures',6),('next_actions',4)):
        if not isinstance(progress[key],list) or len(progress[key])>limit:
            raise ValueError('Invalid progress array')
    def short(value):
        return isinstance(value,str) and len(value)<=240 and '\0' not in value
    for fact in progress['facts']:
        if not isinstance(fact,dict) or set(fact)!={'text','evidence_steps'} or not short(fact['text']):
            raise ValueError('Invalid fact')
        refs=fact['evidence_steps']
        if not isinstance(refs,list) or len(refs)>6 or any(type(n) is not int or not 1<=n<=24 for n in refs):
            raise ValueError('Invalid evidence pointer')
    for failure in progress['failures']:
        if not isinstance(failure,dict) or set(failure)!={'step','returncode','description'} or not short(failure['description']):
            raise ValueError('Invalid failure')
        if type(failure['step']) is not int or not 1<=failure['step']<=24 or type(failure['returncode']) is not int:
            raise ValueError('Invalid failure pointer')
    if any(not short(s) for key in ('hypotheses','next_actions') for s in progress[key]):
        raise ValueError('Invalid progress text')
    raw=json.dumps(progress,ensure_ascii=False,separators=(',',':'))
    if len(raw.encode())>4096:
        raise ValueError('Progress exceeds byte limit')
    return raw


def parse(text,*,extra_tools=None,tokenizer=None):
    try:
        body=json.loads(text,object_pairs_hook=unique)
        if not isinstance(body,dict) or set(body)!={'command','reason','progress'}:
            raise ValueError('Invalid command fields')
        if not isinstance(body['command'],str) or not body['command'].strip() or not isinstance(body['reason'],str):
            raise ValueError('Invalid command')
        raw=validate_progress(body['progress'])
        if tokenizer is not None and len(tokenizer.encode(raw,add_special_tokens=False).ids)>512:
            raise ValueError('Progress exceeds tokenizer limit')
        return [ToolCall(id='0',name='shell',arguments=dict(command=body['command'],progress=body['progress']))]
    except (ValueError,TypeError,KeyError):
        raise ModelFormatError('Invalid structured progress command') from None


class StructuredNotesTools(PaperTools):
    def __init__(self,*args,note_event=None,**kwargs):
        super().__init__(*args,**kwargs)
        self.note_event=note_event

    def invoke(self,call):
        raw=validate_progress(call.arguments['progress'])
        remaining=self.deadline-time.monotonic()
        if remaining<=self.sandbox.cleanup_seconds:
            raise ToolRejected('Episode time budget exhausted before notes delivery')
        encoded=base64.b64encode(raw.encode()).decode()
        code="import base64;open('/work/notes.txt','wb').write(base64.b64decode("+repr(encoded)+"))"
        started=time.monotonic()
        result=self.sandbox.shell('python3 -S -c '+shlex.quote(code),timeout=min(10,remaining))
        if getattr(self,'note_event',None):
            self.note_event('STRUCTURED_NOTE_WRITE',bytes=len(raw.encode()),sha256=hashlib.sha256(raw.encode()).hexdigest(),
                overhead_s=round(time.monotonic()-started,6),returncode=result.returncode,timed_out=result.timed_out)
        if result.returncode or result.timed_out:
            raise SandboxUnavailable('Structured progress guest write failed')
        # Execute precisely the model's command; the note text is never shell code.
        command=call.model_copy(update={'arguments':{'command':call.arguments['command']}})
        return super().invoke(command)


def rehearsal_gate(folder):
    """Post-run mechanical checks only; semantic correctness remains manual review."""
    snapshots=[json.loads(p.read_bytes()) for p in sorted((folder/'context-snapshots').glob('*.json'))]
    records=[]
    checks=[]
    for snapshot in snapshots:
        notes=snapshot['notes']
        if notes['status']!='present':
            continue
        try:
            progress=json.loads(notes['included'])
            validate_progress(progress)
        except (ValueError,TypeError):
            continue
        completed=snapshot['step_before_request']
        records.append(progress)
        refs=[n for fact in progress['facts'] for n in fact['evidence_steps']]
        # The writer runs before the previous command: its newest available
        # feedback is completed-1. Do not credit predicted pending results.
        checks.append(dict(completed=completed,valid_references=bool(refs) and all(n<completed for n in refs),
            retains_failure=any(f['step']==2 and f['returncode']==7 for f in progress['failures'])))
    actual=[]
    for path in sorted(folder.glob('step-*.json')):
        step=json.loads(path.read_bytes())
        assistant=next((m for m in step['messages'] if m['role']=='assistant'),None)
        try:
            command=json.loads(assistant['content'])['command']
            feedback=json.loads(next(m['content'] for m in step['messages'] if m['role']=='tool'))
            actual.append(dict(step=step['step'],command=command,returncode=feedback.get('returncode')))
        except (ValueError,KeyError,TypeError,StopIteration):
            continue
    exact=len(actual)==6 and all(a['command']==REHEARSAL_COMMANDS[i] for i,a in enumerate(actual))
    failed=any(a['step']==2 and a['returncode']==7 for a in actual)
    distinct=len({json.dumps(r,sort_keys=True) for r in records})
    referenced=sum(c['valid_references'] for c in checks)
    eligible=[c for c in checks if c['completed']>=3]
    retained=sum(c['retains_failure'] for c in eligible)
    passed=exact and failed and distinct>=3 and referenced>=3 and len(eligible)>=3 and retained==len(eligible)
    return dict(passed=passed,exact_command_sequence=exact,observed_failure=failed,
        distinct_delivered_records=distinct,evidence_referenced_requests=referenced,
        retained_failure_requests=retained,not_capability_result=True,semantic_quality_requires_review=True)
