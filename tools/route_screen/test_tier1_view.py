"""Offline: compact viewer rendering and authorization phrase agreement with the PowerShell script."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parent))
import tier1_view as v
import tier1_campaign_runtime as r


def test_turn_preview_shows_question_answer_and_result_compactly():
    cp=dict(step_index=7,tokens_in=12345,tokens_out=678,submissions=[],messages=[
        dict(role='assistant',content=json.dumps(dict(command='ls',reason='old'))),
        dict(role='tool',content=json.dumps(dict(output='previous output '+'x'*500,returncode=0,timed_out=False))),
        dict(role='assistant',content=json.dumps(dict(command='objdump -d /task/program | head -50\x00',reason='Inspect code'))),
        dict(role='tool',content=json.dumps(dict(output='line1\nline2\x00',returncode=1,timed_out=False)))])
    lines=v.turn_lines('abcdef0123456789',cp)
    assert lines[0].startswith('  turn 7/48 | abcdef01 | tokens 13,023')
    assert any(l.startswith('  asked  : exit=0 | previous output') and len(l)<=200 for l in lines)
    assert any('answer : objdump -d' in l for l in lines) and any('reason : Inspect code' in l for l in lines)
    assert any('result : exit=1' in l and '\x00' not in l for l in lines)


def test_format_problem_and_submission_are_visible():
    cp=dict(step_index=2,tokens_in=1,tokens_out=1,submissions=[dict(oracle_class='wrong')],
        messages=[dict(role='user',content='task'),dict(role='assistant',content='prose, not json')])
    lines=v.turn_lines('e'*16,cp)
    assert any('[format problem]' in l for l in lines) and any('submissions: wrong' in l for l in lines)


def test_event_lines_are_bounded_and_confirmation_phrase_matches_powershell():
    row=dict(event='PROVIDER_RETRY',stage='x'*40,elapsed_s=12.4,detail='y'*500)
    assert len(v.fmt_event(row))<=230
    assert r.phrase(3,12*3600,1944,11491520)=='AUTHORIZE SLICE 3 12.00H 1944REQ 11491520TOK'
