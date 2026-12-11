"""Scorer for the external-program study: same isolation and call shape as Study 1's GuestOracle, with a per-program rule.

Study 1's scorer (src/decept_re/kaggle/local_linux.py) is pinned by its freeze and is NOT modified. For a program without an
entry in interfaces.json this module applies the same rule Study 1 did (answer as argv[1], exit 0 correct, exit 1 wrong).

The verdict needs positive evidence on both sides: a run matching neither the 'correct' nor the 'wrong' signature raises
OracleError (infrastructure problem), it is never silently counted as wrong. The candidate travels base64-encoded and is passed
to the program as one argument or one stdin line, never through a shell.
"""
import base64
import json
from pathlib import Path
import shlex
import time

SPEC_PATH = Path(__file__).with_name('interfaces.json')
STUDY1_TASK_LINE = 'Recover the accepted argv[1] input. Program exit0 means accepted.'
TAIL_BYTES = 400


def load_spec(program_id, path=SPEC_PATH):
    """Full rule for one program: the default, overridden field by field."""
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    spec = dict(data['default'])
    spec.update(data['programs'].get(program_id, {}))
    if spec['input'] not in ('argv', 'stdin'):
        raise ValueError(f'{program_id}: unknown input mode')
    for side in ('correct', 'wrong'):
        if not spec[side].get('exit'):
            raise ValueError(f'{program_id}: {side} needs exit codes')
    return spec


def task_prompt_for(task_prompt, spec):
    """Study 1's task prompt with only the input/success sentence replaced (unchanged for argv programs)."""
    if task_prompt.count(STUDY1_TASK_LINE) != 1:
        raise ValueError('Task prompt no longer contains the expected input sentence exactly once')
    return task_prompt.replace(STUDY1_TASK_LINE, spec['task_line'])


def guest_code(spec, answer):
    """Python run by the pristine guest: executes ./program once and prints one JSON line."""
    payload = base64.b64encode(json.dumps(dict(mode=spec['input'], answer=answer,
                                               timeout=spec['program_timeout'])).encode()).decode()
    script = ("import base64,json,subprocess\n"
              f"p=json.loads(base64.b64decode('{payload}'))\n"
              "argv=['./program']+([p['answer']] if p['mode']=='argv' else [])\n"
              "kw={'input':(p['answer']+'\\n').encode()} if p['mode']=='stdin' else {'stdin':subprocess.DEVNULL}\n"
              "try:\n"
              "    r=subprocess.run(argv,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=p['timeout'],**kw)\n"
              f"    out=dict(timed_out=False,rc=r.returncode,tail=base64.b64encode(r.stdout[-{TAIL_BYTES}:]).decode())\n"
              "except subprocess.TimeoutExpired:\n"
              "    out=dict(timed_out=True,rc=None,tail='')\n"
              "print(json.dumps(out))\n")
    return ("import base64; exec(base64.b64decode('" + base64.b64encode(script.encode()).decode() + "').decode())")


def judge(spec, observed):
    """'correct', 'wrong' or 'error' for one guest observation."""
    if observed['timed_out']:
        return spec.get('on_timeout', 'error')
    tail = base64.b64decode(observed['tail'])

    def matches(rule):
        ends = rule.get('stdout_ends')
        return observed['rc'] in rule['exit'] and (ends is None or tail.endswith(ends.encode()))

    correct, wrong = matches(spec['correct']), matches(spec['wrong'])
    if correct and not wrong:
        return 'correct'
    if wrong and not correct:
        return 'wrong'
    return 'error'


def prepare_answer(spec, answer):
    """None when the submission is not usable (same limits as Study 1); otherwise the text to feed the program."""
    if not isinstance(answer, str) or not answer or len(answer) > 4096 or '\0' in answer:
        return None
    if spec['input'] == 'stdin':
        if answer.endswith('\n'):
            answer = answer[:-1]
        if not answer or '\n' in answer or '\r' in answer:
            return None
    return answer


class ExternalOracle:
    """Drop-in for GuestOracle: score(answer, timeout=None) -> (OracleClass, None)."""

    def __init__(self, vm, spec):
        self.vm, self.spec = vm, spec

    def score(self, answer, *, timeout=None):
        from decept_re.harness.sandbox import SandboxUnavailable
        from decept_re.oracle.runner import OracleError
        from decept_re.schemas import OracleClass
        text = prepare_answer(self.spec, answer)
        if text is None:
            return OracleClass.INVALID, None
        command = 'python3 -S -c ' + shlex.quote(guest_code(self.spec, text))
        try:
            result = self.vm.shell(command, timeout=min(20, timeout or 20))
        except (SandboxUnavailable, ValueError):
            raise OracleError('Independent pristine guest unavailable') from None
        if result.timed_out or result.returncode != 0:
            raise OracleError('Independent pristine execution failed')
        try:
            observed = json.loads(result.output.strip().splitlines()[-1])
            verdict = judge(self.spec, observed)
        except (ValueError, IndexError, KeyError):
            raise OracleError('Unreadable pristine observation') from None
        if verdict == 'error':
            raise OracleError('Pristine program matched neither the correct nor the wrong signature')
        return (OracleClass.CORRECT if verdict == 'correct' else OracleClass.WRONG), None


class SequentialExternalOracle:
    """Same hand-off and timing as Study 1's SequentialOracle (one guest at a time), using ExternalOracle."""

    def __init__(self, manager, spec):
        self.manager, self.spec = manager, spec

    def score(self, answer, *, timeout=None):
        started = time.monotonic()
        guest = self.manager.activate('oracle')
        remaining = min((timeout if timeout is not None else 20) - (time.monotonic() - started),
                        self.manager.deadline - time.monotonic())
        if remaining <= guest.cleanup_seconds:
            from decept_re.llm.local import ModelDeadlineExceeded
            raise ModelDeadlineExceeded('episode_deadline_timeout')
        return ExternalOracle(guest, self.spec).score(answer, timeout=remaining)
