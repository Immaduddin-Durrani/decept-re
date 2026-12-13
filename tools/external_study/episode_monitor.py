"""Read-only episode progress; no process control or provider/VM calls."""
import argparse
import csv
import json
from pathlib import Path
import time
from collections import deque
from datetime import datetime, timezone, timedelta
import episode_state as state

ACTIVITY={
    'EPISODE_STARTED':'booting/initializing episode guests; no model request implied',
    'MODEL_REQUEST_STARTED':'request dispatched; waiting for response',
    'MODEL_REQUEST_WAITING':'waiting for provider response',
    'MODEL_HTTP_HEADERS':'HTTP response headers received',
    'STREAM_FIRST_BYTE':'first response bytes received',
    'STREAM_REASONING_STARTED':'reasoning text stream observed',
    'STREAM_CONTENT_STARTED':'action/content text stream observed',
    'MODEL_REQUEST_FINISHED':'model reply finished',
    'ADAPTER_CALL_TIMING':'adapter call ended',
    'TOOL_CALL_TIMING':'tool call completed',
    'VM_ACTIVE':'guest active', 'VM_PARKED':'guest parked',
    'VM_PARK_SAVE_STARTED':'saving guest state',
    'VM_RESTORE_ATTEMPT_STARTED':'restoring guest state',
    'FORMAT_DIAGNOSTIC':'format repair requested',
    'CUT_OFF_AT_LIMIT':'reply reached output limit',
    'NETWORK_DOWN_WAITING':'network unavailable; retry wait',
    'CREDENTIAL_ATTEMPT':'provider credential attempt',
}


def clock(seconds):
    if seconds is None:return 'unknown'
    seconds=int(max(0,seconds));return f'{seconds//3600:02d}:{seconds%3600//60:02d}:{seconds%60:02d}'


def local_time(value):
    try:return datetime.fromisoformat(value).astimezone(timezone(timedelta(hours=5))).strftime('%H:%M:%S')
    except (ValueError,TypeError):return '?'


def events(path,limit=2*1024*1024):
    """Bounded tail; ignore partial first/last records during concurrent writes."""
    if not path.exists():return []
    with path.open('rb') as f:
        size=f.seek(0,2);start=max(0,size-limit);f.seek(start)
        if start:f.readline()
        lines=f.read().splitlines()
    rows=[]
    for line in lines:
        try:
            row=json.loads(line)
            if isinstance(row,dict):rows.append(row)
        except (ValueError,UnicodeError):pass
    return rows


def seconds_since(row):
    try:return max(0,time.time()-datetime.fromisoformat(row['at']).timestamp())
    except (ValueError,KeyError,TypeError):return None


def activity_lines(rows,eid):
    mine=[r for r in rows if r.get('episode_id')==eid] if eid else rows
    meaningful=[r for r in mine if r.get('event') not in ('HEARTBEAT','MODEL_REQUEST_WAITING')]
    if not meaningful:return ['Activity: waiting for the first detailed event.']
    last=meaningful[-1];action=last.get('event');detail=last.get('detail') or {};age=seconds_since(last)
    lines=[f"Observed activity: {ACTIVITY.get(action,action)} | since event {clock(age)}"]
    started=next((r for r in reversed(mine) if r.get('event')=='EPISODE_STARTED'),None)
    if started:lines.append('Episode segment elapsed (includes guest setup): '+clock(seconds_since(started)))
    starts=[r for r in mine if r.get('event')=='MODEL_REQUEST_STARTED']
    if starts:
        start=starts[-1];index=mine.index(start);request_rows=mine[index:]
        detail_start=start.get('detail') or {};finished=any(r.get('event')=='MODEL_REQUEST_FINISHED' for r in request_rows)
        failed=any(r.get('event') in ('ATTEMPT_FAILED','MODEL_REQUEST_FAILED','REMOTE_DISCONNECT_REJECTED','INCOMPLETE_STREAM_REJECTED','EMPTY_STREAM_REJECTED') for r in request_rows)
        elapsed=seconds_since(start)
        credential=next(((r.get('detail') or {}).get('credential') for r in reversed(mine) if (r.get('detail') or {}).get('credential')),None)
        request_turn=min(24,int(start.get('turn') or 0)+1)
        lines.append(f"Request #{detail_start.get('request','?')} | request turn {request_turn}/24 (checkpoint-derived) | key {credential or '-'} | request elapsed {clock(elapsed)}")
        signals={r.get('event') for r in request_rows}
        if not finished and not failed:
            stage='waiting for first response bytes'
            if 'STREAM_REASONING_STARTED' in signals:stage='reasoning text has arrived; waiting for reply completion'
            if 'STREAM_CONTENT_STARTED' in signals:stage='content text has arrived; waiting for reply completion'
            if 'STREAM_FIRST_BYTE' in signals and not signals&{'STREAM_REASONING_STARTED','STREAM_CONTENT_STARTED'}:stage='response bytes arrived; no text-start event yet'
            lines.append('Provider: '+stage)
        replies=[r for r in mine if r.get('event')=='MODEL_REQUEST_FINISHED']
        if replies:
            d=replies[-1].get('detail') or {}
            lines.append(f"Last completed reply: in={d.get('tokens_in','?')} out={d.get('tokens_out','?')} tokens | {d.get('duration_s','?')}s | finish={d.get('finish_reason','?')}")
    lines.append('Recent events (Pakistan time; turn is completed-turn counter):')
    for row in meaningful[-12:]:
        d=row.get('detail') or {};name=row.get('event','?')
        fields=' '.join(f'{k}={d[k]}' for k in ('request','credential','role','attempt','seconds','backoff_s','tokens_in','tokens_out','finish_reason','tool') if k in d)
        lines.append(f"  {local_time(row.get('at'))} turn={row.get('turn','?')} {name} {fields}".rstrip())
    return lines


class EventConsole:
    """Baseline-style append-only console; no repeated dashboard or duplicate events."""
    def __init__(self):
        self.seen=set();self.order=deque();self.run=None;self.wait_at=-1000

    def update(self,worker,ledger,history,run):
        first=self.run!=str(run)
        if first:self.run=str(run);self.seen.clear();self.order.clear();self.wait_at=-1000
        mapping={}
        path=state.ROOT/'configs/external_study/programs.csv'
        if path.exists():
            with path.open(encoding='utf-8',newline='') as f:mapping={r['slot']:r for r in csv.DictReader(f)}
        positions={eid:i for i,eid in enumerate(ledger['cells'],1)}
        selected=[]
        if first:
            visible=[i for i,r in enumerate(history) if r.get('event') not in ('HEARTBEAT','MODEL_REQUEST_WAITING')]
            selected=visible[-12:]
        selected=set(selected);request=key='-';request_started=request_ended=None;episode=None;lines=[]
        if first:
            c=(history[-1].get('counts') if history else None) or state.summarize(ledger)
            lines=[f"{worker} | completed {c['completed']}/{c['total']} solved {c['solved']} unsolved {c['unsolved']} | scrolling event view",
                'Recent recorded events, then new events only. Turn is checkpoint-derived; reasoning/content labels mean stream text was observed.']
        for i,row in enumerate(history):
            action=row.get('event','?');d=row.get('detail') or {};eid=row.get('episode_id')
            if eid!=episode:episode=eid;request=key='-';request_started=request_ended=None
            if action=='MODEL_REQUEST_STARTED':request=d.get('request','-');request_started=row.get('elapsed_s');request_ended=None
            if action=='MODEL_REQUEST_FINISHED':request_ended=row.get('elapsed_s')
            if d.get('credential'):key=d['credential']
            fingerprint=json.dumps(row,sort_keys=True,separators=(',',':'))
            if fingerprint in self.seen:continue
            self.seen.add(fingerprint);self.order.append(fingerprint)
            while len(self.order)>20000:self.seen.discard(self.order.popleft())
            if first and i not in selected:continue
            elapsed=row.get('elapsed_s',0)
            if action in ('HEARTBEAT','MODEL_REQUEST_WAITING'):
                if elapsed-self.wait_at<30:continue
                self.wait_at=elapsed
            slot=row.get('program_slot') or (eid.split('-')[0] if eid else '-')
            program=mapping.get(slot,{});name=program.get('program','-');tier=program.get('tier','-')
            model=(eid.split('-')[1] if eid and len(eid.split('-'))>=3 else row.get('model_id') or '-')
            turn=min(24,int(row.get('turn') or 0)+1)
            where=f"ep {positions.get(eid,'-')}/{len(ledger['cells'])} [{eid or 'setup'}] {slot} {name} {tier} {model} {row.get('condition') or '-'}"
            request_time=clock((request_ended if request_ended is not None else elapsed)-request_started) if request_started is not None else '-'
            fields=' '.join(f'{k}={d[k]}' for k in ('role','attempt','seconds','backoff_s','tokens_in','tokens_out','duration_s','finish_reason','tool') if k in d)
            counts=row.get('counts') or {}
            if action in ('EPISODE_COMPLETED','RUN_ENDED'):fields+=f" solved={counts.get('solved','?')} unsolved={counts.get('unsolved','?')} completed={counts.get('completed','?')}"
            lines.append(f"{local_time(row.get('at'))} +{clock(elapsed)} | {where} turn {turn}/24 req {request} key {key} req-time {request_time} | {action} {fields}".rstrip())
        return lines


def console_update(worker,console):
    # Do not open producer-replaced JSON snapshots on Windows: a reader can
    # deny os.replace even though it does not write. Append logs are sufficient.
    home=state.HOME/worker
    runs=sorted((home/'runs').glob('*')) if (home/'runs').exists() else []
    if not runs:return []
    run=runs[-1];history=events(run/'PROGRESS.jsonl')
    if not history:return []
    queue=state.ASSIGNMENT/f'queue_{worker}.csv'
    with queue.open(encoding='utf-8',newline='') as f:rows=list(csv.DictReader(f))
    ledger=dict(cells={r['episode_id']:dict(status='pending',outcome=None) for r in rows})
    return console.update(worker,ledger,history,run)


def snapshot_allowed(worker):
    home=state.HOME/worker
    runs=sorted((home/'runs').glob('*')) if (home/'runs').exists() else []
    if not runs:return True
    history=events(runs[-1]/'PROGRESS.jsonl')
    return bool(history and history[-1].get('event')=='RUN_ENDED')


def screen(worker):
    home=state.HOME/worker;path=home/'LEDGER.json'
    if not path.exists():return f'{worker}: no episode ledger yet. Preparation alone does not launch episodes.'
    ledger=state.load(path);counts=state.summarize(ledger)
    lines=[f"{worker} | completed {counts['completed']}/{counts['total']} | SOLVED {counts['solved']} | UNSOLVED {counts['unsolved']}",
        'States: '+', '.join(f'{k}={v}' for k,v in sorted(counts['states'].items()))]
    live=home/'LIVE_STATUS.json'
    if live.exists():
        d=state.load(live);age=max(0,time.time()-live.stat().st_mtime)
        active=d.get('episode_id');entry=ledger['cells'].get(active,{})
        slot=d.get('program_slot') or (active.split('-')[0] if active else None)
        program=tier='unknown'
        mapping=state.ROOT/'configs/external_study/programs.csv'
        if mapping.exists():
            with mapping.open(encoding='utf-8',newline='') as f:
                selected=next((r for r in csv.DictReader(f) if r['slot']==slot),None)
            if selected:program=selected['program'];tier=selected['tier']
        position=list(ledger['cells']).index(active)+1 if active in ledger['cells'] else '-'
        lines += [f"Milestone {d['milestone']} | episode {position}/{counts['total']} [{active or '-'}]",
            f"Program {slot or '-'} {program} | difficulty {tier} | condition {d.get('condition') or '-'}",
            f"Model {d.get('model_id') or '-'} | completed turns {d['turn']}/24",
            f"Event {d['event']} | launch elapsed {clock(d['elapsed_s'])} | last update {age:.0f}s ago"]
        lines.append(f"Current-stage completed {d.get('milestone_completed',0)}/{d.get('milestone_target','?')}; later stages require the global gate.")
        if entry.get('last_run'):run=Path(entry['last_run'])
        else:
            runs=sorted((home/'runs').glob('*')) if (home/'runs').exists() else []
            run=runs[-1] if runs else None
        if run:
            history=events(run/'PROGRESS.jsonl')
            lines+=activity_lines(history,active)
        if entry.get('segments'):
            checkpoint=Path(entry['segments'][-1])/'CHECKPOINT.json'
            if checkpoint.exists():
                cp=state.load(checkpoint);submissions=cp.get('submissions',[])
                lines.append(f"Checkpoint: {cp.get('step_index','?')} completed turns | tokens in/out {cp.get('tokens_in',0)}/{cp.get('tokens_out',0)} | oracle submissions {len(submissions)}/3")
                if submissions:lines.append('Oracle labels: '+', '.join(str(s.get('oracle_class','unknown')) for s in submissions))
        if entry.get('pause_receipt') and len(entry.get('segments',[]))>1:
            saved=Path(entry['pause_receipt'])
            if saved.exists():lines.append('Saved prior episode runtime at resume: '+clock(state.load(saved).get('prior_wall_s'))+' (excludes current segment)')
        if age>45 and d['event']!='RUN_ENDED':lines.append('Stale heartbeat; process liveness is unverified.')
    lines += [f'Results: {home / "RESULTS.csv"}',f'Full per-turn evidence: {home / "runs"}; readable logs: {home / "turn-logs"}',
        'Counts are unique logical episodes, not continuation segments. Completed baseline cells are excluded from this remaining-work ledger.']
    return '\n'.join(lines)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--worker',choices=state.HOSTS,required=True);p.add_argument('--once',action='store_true');p.add_argument('--every',type=float,default=2);p.add_argument('--view',choices=['events','dashboard'],default='events');a=p.parse_args()
    console=EventConsole()
    try:
        while True:
            try:
                if a.view=='events' and not a.once:
                    lines=console_update(a.worker,console)
                    if lines:print('\n'.join(lines),flush=True)
                    time.sleep(max(2,a.every));continue
                view=screen(a.worker) if snapshot_allowed(a.worker) else 'Snapshot mode is disabled until the run ends, to avoid locking producer files. Use -View events for live progress.'
            except (OSError,ValueError,KeyError,TypeError) as error:view=f'Retrying read-only view after concurrent file update ({type(error).__name__}).'
            print(('' if a.once else '\033[2J\033[H')+view,flush=True)
            if a.once:break
            time.sleep(max(2,a.every))
    except KeyboardInterrupt:pass
