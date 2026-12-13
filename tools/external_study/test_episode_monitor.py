"""Read-only monitor tests using synthetic events, never a live run."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import episode_monitor as monitor
import episode_state as state


def event(name,**detail):
    return dict(at=state.now(),event=name,episode_id='one',turn=3,detail=detail)


def test_reasoning_and_content_survive_heartbeat_overwrite():
    rows=[event('MODEL_REQUEST_STARTED',request=4),event('MODEL_HTTP_HEADERS',status=200),event('STREAM_FIRST_BYTE'),event('STREAM_REASONING_STARTED'),event('HEARTBEAT')]
    text='\n'.join(monitor.activity_lines(rows,'one'))
    assert 'reasoning text stream observed' in text and 'Request #4' in text
    assert 'reasoning text has arrived' in text
    rows += [event('STREAM_CONTENT_STARTED'),event('HEARTBEAT')]
    text='\n'.join(monitor.activity_lines(rows,'one'))
    assert 'content text has arrived' in text and 'STREAM_CONTENT_STARTED' in text


def test_waiting_is_not_claimed_as_hidden_reasoning():
    text='\n'.join(monitor.activity_lines([event('MODEL_REQUEST_STARTED',request=1),event('HEARTBEAT')],'one'))
    assert 'waiting for first response bytes' in text
    assert 'reasoning text has arrived' not in text


def test_reply_usage_tool_event_and_no_raw_command_exposure():
    rows=[event('MODEL_REQUEST_STARTED',request=1),event('MODEL_REQUEST_FINISHED',tokens_in=400,tokens_out=80,duration_s=2,finish_reason='stop'),event('TOOL_CALL_TIMING',tool='shell',seconds=1,command='PRIVATE RAW COMMAND'),event('HEARTBEAT')]
    text='\n'.join(monitor.activity_lines(rows,'one'))
    assert 'in=400 out=80' in text and 'tool call completed' in text
    assert 'waiting for first response bytes' not in text and 'PRIVATE RAW COMMAND' not in text


def test_partial_events_ignored_and_cross_episode_not_mixed(tmp_path):
    path=tmp_path/'events.jsonl'
    path.write_text(json.dumps(event('STREAM_REASONING_STARTED'))+'\n{"partial":',encoding='utf-8')
    assert len(monitor.events(path))==1
    assert 'waiting for the first detailed event' in '\n'.join(monitor.activity_lines(monitor.events(path),'other'))


def test_screen_reads_events_and_checkpoint_without_mutating_any_file(tmp_path,monkeypatch):
    monkeypatch.setattr(state,'HOME',tmp_path);home=tmp_path/'immad';run=home/'runs/r1';segment=run/'episodes/runtime'
    ledger=dict(worker='immad',cells={'one':dict(status='running',outcome=None,last_run=str(run),segments=[str(segment)])})
    state.save(home/'LEDGER.json',ledger)
    state.save(home/'LIVE_STATUS.json',dict(milestone='M1',episode_id='one',model_id='model',condition='C03',turn=3,event='HEARTBEAT',elapsed_s=60))
    state.save(segment/'CHECKPOINT.json',dict(step_index=3,tokens_in=100,tokens_out=50,submissions=[dict(oracle_class='wrong',answer='PRIVATE ANSWER')]))
    run.mkdir(parents=True,exist_ok=True);(run/'PROGRESS.jsonl').write_text(json.dumps(event('STREAM_CONTENT_STARTED'))+'\n',encoding='utf-8')
    original={p:p.read_bytes() for p in home.rglob('*') if p.is_file()}
    text=monitor.screen('immad')
    assert 'action/content text stream observed' in text and 'oracle submissions 1/3' in text and 'Oracle labels: wrong' in text
    assert 'PRIVATE ANSWER' not in text
    assert all(p.read_bytes()==b for p,b in original.items())


def test_timers_and_request_turn_are_explicit():
    rows=[event('EPISODE_STARTED'),event('MODEL_REQUEST_STARTED',request=7),event('STREAM_REASONING_STARTED')]
    text='\n'.join(monitor.activity_lines(rows,'one'))
    assert 'Episode segment elapsed' in text and 'request elapsed' in text
    assert 'request turn 4/24' in text and 'Request #7' in text
    assert monitor.clock(3661)=='01:01:01'
    assert monitor.local_time('2026-12-13T14:00:00+00:00')=='19:00:00'


def test_program_difficulty_model_episode_and_launch_time(tmp_path,monkeypatch):
    monkeypatch.setattr(state,'HOME',tmp_path);home=tmp_path/'immad'
    state.save(home/'LEDGER.json',dict(worker='immad',cells={'H03-SUP-C03':dict(status='running',outcome=None,segments=[])}))
    state.save(home/'LIVE_STATUS.json',dict(milestone='M1',episode_id='H03-SUP-C03',program_slot='H03',model_id='nvidia/nemotron-3.5-super-vl-120b-a12b',condition='C03',turn=8,event='HEARTBEAT',elapsed_s=3661))
    text=monitor.screen('immad')
    assert 'episode 1/1 [H03-SUP-C03]' in text and 'difficulty hard' in text
    assert 'SEED' in text and 'completed turns 8/24' in text and 'launch elapsed 01:01:01' in text
    assert 'Model nvidia/nemotron-3.5-super-vl-120b-a12b' in text


def test_scrolling_console_prints_new_events_once_and_retains_context():
    console=monitor.EventConsole();ledger=dict(cells={'H03-SUP-C03':dict(status='running',outcome=None)})
    def row(name,elapsed,**detail):return dict(at=state.now(),event=name,episode_id='H03-SUP-C03',program_slot='H03',condition='C03',turn=12,elapsed_s=elapsed,detail=detail)
    history=[row('CREDENTIAL_ATTEMPT',10,credential='primary'),row('MODEL_REQUEST_STARTED',11,request=13),row('STREAM_REASONING_STARTED',13)]
    text='\n'.join(console.update('immad',ledger,history,'run1'))
    assert 'H03-SUP-C03' in text and 'SEED hard SUP C03 turn 13/24 req 13 key primary' in text
    assert 'STREAM_REASONING_STARTED' in text
    assert console.update('immad',ledger,history,'run1')==[]
    history.append(row('STREAM_CONTENT_STARTED',15))
    new=console.update('immad',ledger,history,'run1')
    assert len(new)==1 and 'STREAM_CONTENT_STARTED' in new[0] and 'STREAM_REASONING_STARTED' not in new[0]


def test_scrolling_request_timer_stops_at_reply_completion():
    console=monitor.EventConsole();ledger=dict(cells={'one':dict(status='running',outcome=None)})
    history=[dict(event('MODEL_REQUEST_STARTED',request=1),elapsed_s=10),dict(event('MODEL_REQUEST_FINISHED'),elapsed_s=15),dict(event('TOOL_CALL_TIMING'),elapsed_s=30)]
    text='\n'.join(console.update('immad',ledger,history,'run'))
    assert 'req-time 00:00:05 | TOOL_CALL_TIMING' in text


def test_event_console_never_opens_mutable_snapshots(tmp_path,monkeypatch):
    monkeypatch.setattr(state,'HOME',tmp_path/'private');monkeypatch.setattr(state,'ASSIGNMENT',tmp_path/'assignment')
    state.ASSIGNMENT.mkdir();(state.ASSIGNMENT/'queue_immad.csv').write_text('episode_id\none\n')
    run=state.HOME/'immad/runs/r1';run.mkdir(parents=True)
    record=event('MODEL_REQUEST_STARTED',request=1);record['counts']=dict(total=1,completed=0,solved=0,unsolved=0)
    (run/'PROGRESS.jsonl').write_text(json.dumps(record)+'\n')
    # Simulate snapshots held exclusively. The event view must not need them.
    def forbidden(*a,**k):raise AssertionError('Snapshot reader must not be called')
    monkeypatch.setattr(state,'load',forbidden)
    text='\n'.join(monitor.console_update('immad',monitor.EventConsole()))
    assert 'MODEL_REQUEST_STARTED' in text and 'completed 0/1' in text


def test_user_approved_scrolling_line_contract():
    console=monitor.EventConsole();ledger=dict(cells={'H03-SUP-C03':dict(status='running',outcome=None)})
    def row(name,elapsed,**detail):return dict(at='2026-12-13T14:00:00+00:00',event=name,episode_id='H03-SUP-C03',program_slot='H03',condition='C03',turn=12,elapsed_s=elapsed,detail=detail)
    rows=[row('CREDENTIAL_ATTEMPT',10,credential='primary'),row('MODEL_REQUEST_STARTED',11,request=13),row('STREAM_REASONING_STARTED',13)]
    lines=console.update('immad',ledger,rows,'run')
    assert lines[-1]=='19:00:00 +00:00:13 | ep 1/1 [H03-SUP-C03] H03 SEED hard SUP C03 turn 13/24 req 13 key primary req-time 00:00:02 | STREAM_REASONING_STARTED'
