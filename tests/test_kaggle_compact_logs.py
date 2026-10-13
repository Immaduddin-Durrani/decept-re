import io
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from kaggle_compact_logs import CompactNotebookStream, display_event
from view_nim_local_linux import render


def test_kaggle_step_matches_local_compact_display(tmp_path, capsys):
    case = tmp_path / 'cases' / 'model-mode' / 'attempt-1'
    step = case / 'episodes' / 'model-mode' / 'step-001.json'
    step.parent.mkdir(parents=True)
    step.write_text(json.dumps({'step': 1, 'tokens_in': 100, 'tokens_out': 20,
        'messages': [{'role': 'assistant', 'content': '{"command":"file /task/program","reason":"inspect"}'},
                     {'role': 'tool', 'content': '{"returncode":0,"timed_out":false,"output":"ELF executable"}'}]}))
    record = {'action': 'STEP_FINISHED', 'elapsed_s': 5, 'case': 'model-mode',
              'file': 'episodes/model-mode/step-001.json', 'tokens_remaining': 199880}
    render(record, case, False, compact=True)
    expected = capsys.readouterr().out
    display_event(record, tmp_path)
    assert capsys.readouterr().out == expected
    assert 'Action:' in expected and 'ELF executable' in expected and 'timeout=False' in expected


def test_stream_preserves_raw_records_while_displaying_compact(tmp_path, capsys):
    blob = json.dumps({'action': 'VM_PROGRESS', 'elapsed_s': 30, 'cpu_percent': 90, 'rss_mb': 1024}) + '\n'
    stream = CompactNotebookStream(io.StringIO(blob), tmp_path)
    stream.pump()
    assert (tmp_path / 'NOTEBOOK_CONSOLE.log').read_text() == blob
    assert '30s |  | VM_PROGRESS' in capsys.readouterr().out


def test_trace_path_cannot_escape_reports(tmp_path):
    with pytest.raises(ValueError, match='Unsafe trace path'):
        display_event({'action': 'STEP_FINISHED', 'file': '../private.json'}, tmp_path)


def test_non_event_line_keeps_saved_detail_but_bounds_display(tmp_path, capsys):
    blob = 'x' * 2000 + '\n'
    CompactNotebookStream(io.StringIO(blob), tmp_path).pump()
    assert (tmp_path / 'NOTEBOOK_CONSOLE.log').read_text() == blob
    assert len(capsys.readouterr().out.strip()) == 800
