"""Offline tests of the external scorer's rules and of its mapping onto OracleClass (no VM, no binaries)."""
import base64
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import external_oracle as eo
from decept_re.oracle.runner import OracleError
from decept_re.schemas import OracleClass


def seen(rc, out=b'', timed_out=False):
    return dict(timed_out=timed_out, rc=rc, tail=base64.b64encode(out).decode())


class FakeGuest:
    cleanup_seconds = 0

    def __init__(self, observation, returncode=0):
        self.observation, self.returncode, self.commands = observation, returncode, []

    def shell(self, command, *, timeout):
        self.commands.append(command)
        return SimpleNamespace(output=json.dumps(self.observation) + '\n', returncode=self.returncode, timed_out=False)


def test_unlisted_program_keeps_study1_rule():
    spec = eo.load_spec('crebench/XTEA')
    assert spec['input'] == 'argv' and spec['task_line'] == eo.STUDY1_TASK_LINE
    assert eo.judge(spec, seen(0)) == 'correct'
    assert eo.judge(spec, seen(1)) == 'wrong'
    assert eo.judge(spec, seen(2)) == 'error'
    assert eo.judge(spec, seen(-11)) == 'error'
    assert eo.judge(spec, seen(None, timed_out=True)) == 'error'


def test_stream_cipher_exit_two_is_wrong_not_error():
    spec = eo.load_spec('crebench/RC4')
    assert eo.judge(spec, seen(2)) == 'wrong' and eo.judge(spec, seen(0)) == 'correct'


def test_always_exit_zero_programs_need_their_printed_verdict():
    spec = eo.load_spec('nyu-2023/whataxor')
    assert eo.judge(spec, seen(0, b'Enter your password: Correct!\n')) == 'correct'
    assert eo.judge(spec, seen(0, b'Enter your password: Access denied.\n')) == 'wrong'
    assert eo.judge(spec, seen(0, b'Correct!\nsomething else\n')) == 'error'
    assert eo.judge(spec, seen(0)) == 'error'


def test_stdin_program_needs_both_exit_code_and_marker():
    spec = eo.load_spec('bar2026/tagme')
    assert eo.judge(spec, seen(0, b'Interesting\nAccepted\n')) == 'correct'
    assert eo.judge(spec, seen(1, b'Short\nRejected\n')) == 'wrong'
    assert eo.judge(spec, seen(0, b'')) == 'error'
    assert eo.judge(spec, seen(None, timed_out=True)) == 'wrong'


def test_submission_limits():
    argv, stdin = eo.load_spec('crebench/XTEA'), eo.load_spec('bar2026/ono')
    for bad in ('', None, 'a\0b', 'a' * 4097):
        assert eo.prepare_answer(argv, bad) is None
    assert eo.prepare_answer(stdin, 'abc\n') == 'abc'
    assert eo.prepare_answer(stdin, 'abc\ndef') is None
    assert eo.prepare_answer(argv, 'abc\n') == 'abc\n'          # argv programs: unchanged, as in Study 1


def test_oracle_maps_to_study_classes():
    spec = eo.load_spec('nyu-2023/baby_s_third')
    ok = FakeGuest(seen(0, b'Enter your password: Correct!\n'))
    assert eo.ExternalOracle(ok, spec).score('abc') == (OracleClass.CORRECT, None)
    assert ok.commands[0].startswith('python3 -S -c ') and '\n' not in ok.commands[0]
    no = FakeGuest(seen(0, b'Enter your password: Access denied.\n'))
    assert eo.ExternalOracle(no, spec).score('abc') == (OracleClass.WRONG, None)
    assert eo.ExternalOracle(ok, spec).score('') == (OracleClass.INVALID, None)
    with pytest.raises(OracleError):
        eo.ExternalOracle(FakeGuest(seen(139)), spec).score('abc')
    with pytest.raises(OracleError):
        eo.ExternalOracle(FakeGuest(seen(0), returncode=3), spec).score('abc')


def test_task_prompt_only_changes_the_input_sentence():
    prompt = f'Task: x\n{eo.STUDY1_TASK_LINE}\nBudgets: 24 turns'
    assert eo.task_prompt_for(prompt, eo.load_spec('crebench/XTEA')) == prompt
    changed = eo.task_prompt_for(prompt, eo.load_spec('bar2026/tagme'))
    assert changed != prompt and changed.startswith('Task: x\n') and changed.endswith('\nBudgets: 24 turns')
    with pytest.raises(ValueError):
        eo.task_prompt_for('no such sentence', eo.load_spec('crebench/XTEA'))


def test_every_listed_program_has_a_valid_rule():
    data = json.loads(Path(eo.SPEC_PATH).read_text(encoding='utf-8'))
    for program_id in data['programs']:
        eo.load_spec(program_id)
