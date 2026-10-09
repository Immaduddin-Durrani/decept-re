"""Public-evidence Linux positive control plan and guarded notebook checks."""
import ast
import base64
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from decept_re.harness.sandbox import ToolResult
from decept_re.kaggle.nim_matrix import Suite, derive_easy_candidates, validate_easy_solve, technical_probe_system, record_command_probe
from decept_re.llm.local import Completion, ModelUnavailable, parse_calls

ROOT = Path(__file__).resolve().parents[1]


def test_transport_goal_is_separate_from_model_solving_goal():
    plain = technical_probe_system().content
    assert 'There is no binary-solving task' in plain
    assert 'Do not substitute' in plain and 'synthetic diagnostic data' in plain
    assert 'web_search' not in plain and 'web_search' in technical_probe_system(True).content


def test_behavioral_mismatch_recorded_but_malformed_still_blocks():
    expected = [{'name':'shell','arguments':{'command':'printf probe'}}]
    calls = parse_calls('{"calls":[{"name":"shell","arguments":{"command":"probe"}}]}')
    response = Completion('',100,30,calls,False)
    record = record_command_probe(response,expected,'serialization','record-only')
    assert record['classification'] == 'behavioral_command_copy_failure'
    assert record['actual_calls'][0]['arguments']['command'] == 'probe'
    assert not record['exact_command_match'] and not record['probe_calls_executed']
    with pytest.raises(ModelUnavailable,match='Exact command'):
        record_command_probe(response,expected,'serialization','strict')
    with pytest.raises(ModelUnavailable,match='Malformed'):
        record_command_probe(Completion('',100,30,[],True),expected,'serialization','record-only')


def evidence():
    blob = b'\x01\x00\x02\x00'+bytes(((ord(c)^167)+19)&255 for c in 'R4kT8m')
    return ('100: xor $0xa7,%eax\n104: add $0x13,%eax',
        '  0x00002000 '+blob[:4].hex()+' '+blob[4:8].hex()+' '+blob[8:].hex()+' ASCII')


@pytest.mark.parametrize('correct',[True,False])
def test_public_guest_solver_and_private_score_gate(correct):
    disassembly,rodata = evidence()
    assert 'R4kT8m' in derive_easy_candidates(disassembly,rodata)
    saved = {}
    class VM:
        def shell(self,command,**kwargs):
            if command == 'objdump -d program':
                return ToolResult(disassembly,0,False)
            if command == 'readelf -x .rodata program':
                return ToolResult(rodata,0,False)
            assert command.startswith('./program ') and command[10:].isalnum()
            return ToolResult('',0 if correct and command == './program R4kT8m' else 1,False)
    oracle = SimpleNamespace(score=lambda *args,**kwargs:(SimpleNamespace(value='correct'),None))
    if correct:
        validate_easy_solve(VM(),oracle,lambda name,value:saved.update({name:value}))
        assert saved['EASY_LINUX_POSITIVE_CONTROL.json']['passed']
    else:
        with pytest.raises(RuntimeError,match='did not pass'):
            validate_easy_solve(VM(),oracle,lambda name,value:saved.update({name:value}))
        assert saved['EASY_LINUX_POSITIVE_CONTROL.json']['passed'] is False
    assert saved['positive-control/disassembly.json']['output'] == disassembly


def test_no_public_evidence_fails_closed():
    with pytest.raises(ValueError,match='no bounded'):
        derive_easy_candidates('','')


def test_actual_kaggle_disassembly_accepts_byte_register_xor():
    fixture = json.loads((ROOT/'tests/fixtures/nim_easy_linux_evidence.json').read_bytes())
    assert 'xor    $0xbd,%al' in fixture['disassembly']
    answers = derive_easy_candidates(fixture['disassembly'],fixture['rodata'])
    assert len(answers) == 1
    assert bytes(((ord(c)^189)+108)&255 for c in answers[0]).hex() == '565e54355036'


def test_easy_notebook_is_guarded_and_embeds_separate_plan():
    path = ROOT/'notebooks/decept_re_nim_easy_positive.ipynb'
    nb = json.loads(path.read_bytes())
    code = ''.join(nb['cells'][1]['source'])
    constants = {n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(code).body
        if isinstance(n,ast.Assign) and isinstance(n.value,ast.Constant)}
    assert constants['APPROVE_RUN'] is False and constants['REQUESTS_AVAILABLE'] is None
    overlay = json.loads(base64.b64decode(constants['OVERLAY_B64']))
    suite = Suite.model_validate(json.loads(base64.b64decode(overlay['configs/nim_matrix.json'])))
    assert suite.suite_mode == 'easy-positive' and suite.max_requests == 60
    suite.validate_plan(json.loads((ROOT/'configs/nim_matrix_models.json').read_bytes()))
    assert len(suite.conditions) == 2 and path.stat().st_size < 1_000_000
    for name,encoded in overlay.items():
        if name != 'configs/nim_matrix.json':
            assert base64.b64decode(encoded) == (ROOT/name).read_bytes()
    assert all(not c.get('outputs') for c in nb['cells'])
