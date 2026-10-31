"""Read-only, compact live viewer for a Tier1 slice. Ctrl+C closes only the viewer.

Reads append-only logs by byte offset and closes every file at once, so it cannot block
the supervisor's atomic replaces on Windows (F-220). It starts and stops nothing.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import time

ROOT=Path(__file__).resolve().parents[2]
HOME=ROOT/'data/tier1-campaign/calibrated-v3'
QUIET={'HEARTBEAT','MODEL_REQUEST_STARTED','MODEL_HTTP_HEADERS'}


def clean(text,limit):
    text=re.sub(r'[\x00-\x08\x0b-\x1f\x7f]',' ',str(text)).encode('ascii','replace').decode()
    text=' '.join(text.split())
    return text if len(text)<=limit else text[:limit-12]+' [..] '+text[-6:]


def read_json(path):
    try:return json.loads(Path(path).read_bytes())
    except (OSError,ValueError):return None


def tail_lines(path,offset):
    try:
        with open(path,'rb') as stream:
            stream.seek(offset);data=stream.read()
    except OSError:return [],offset
    cut=data.rfind(b'\n')
    if cut<0:return [],offset
    return data[:cut+1].decode('utf-8','replace').splitlines(),offset+cut+1


def fmt_event(row):
    skip={'event','stage','elapsed_s','remaining'}
    detail=' '.join(f'{k}={clean(v,48)}' for k,v in row.items() if k not in skip and v is not None)
    return f"{row.get('elapsed_s',0):>8.0f}s | {clean(row.get('stage',''),16):<16} | {row['event']} {detail}"[:230]


def preview(message,limit):
    if message['role']=='tool':
        try:
            body=json.loads(message['content']);return f"exit={body.get('returncode')} | "+clean(body.get('output',''),limit)
        except (ValueError,TypeError,AttributeError):pass
    return clean(message['content'],limit)


def turn_lines(episode,cp):
    m=cp.get('messages',[]);step=cp.get('step_index')
    lines=[f"  turn {step}/48 | {episode[:8]} | tokens {cp.get('tokens_in',0)+cp.get('tokens_out',0):,} (in {cp.get('tokens_in',0):,} / out {cp.get('tokens_out',0):,})"]
    if not m:return lines
    last=m[-1]['role']
    assistant=m[-2] if last=='tool' and len(m)>1 else (m[-1] if last=='assistant' else None)
    asked=m[-3] if last=='tool' and len(m)>2 else (m[-2] if len(m)>1 else None)
    if asked:lines.append('  asked  : '+preview(asked,170))
    if assistant:
        try:
            body=json.loads(assistant['content'])
            command=body.get('command') or json.dumps(body.get('calls',body))
            lines.append('  answer : '+clean(command,230));lines.append('  reason : '+clean(body.get('reason',''),120))
        except (ValueError,TypeError,AttributeError):
            lines.append('  answer : [format problem] '+clean(assistant['content'],200))
    if last=='tool':
        try:
            body=json.loads(m[-1]['content']);lines.append(f"  result : exit={body.get('returncode')} timeout={body.get('timed_out')} | "+clean(body.get('output',''),200))
        except (ValueError,TypeError,AttributeError):
            lines.append('  result : '+clean(m[-1]['content'],120))
    subs=cp.get('submissions') or []
    if subs:lines.append('  submissions: '+', '.join(clean(s.get('oracle_class',s),20) for s in subs))
    return lines


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--slice',type=int);p.add_argument('--dir',help='watch the pilot run folder instead of a slice')
    p.add_argument('--since',help='ISO time of the launch being watched');a=p.parse_args()
    if a.slice is None and not a.dir:p.error('--slice or --dir required')
    pilot=bool(a.dir)
    out=Path(a.dir) if pilot else HOME/'runs'/f'slice-{a.slice:03d}';since=datetime.fromisoformat(a.since).timestamp() if a.since else time.time()
    print(f"{'Pilot run' if pilot else f'Tier1 slice {a.slice}'}: {out}\nCtrl+C closes this viewer only. It does not stop the run.",flush=True)
    offset=0;seen={};last_alive=0;last_hash=0;last_wait=0
    while True:
        lines,offset=tail_lines(out/'PROGRESS.jsonl',offset)
        for raw in lines:
            try:row=json.loads(raw)
            except ValueError:continue
            name=row.get('event','')
            if name in QUIET:continue
            if name=='HASH_PROGRESS':
                if time.time()-last_hash<30:continue
                last_hash=time.time();print(f"{row.get('elapsed_s',0):>8.0f}s | integrity check | {row.get('bytes_read',0)/2**30:.1f} GiB read, {row.get('files_verified')} files (no exact percentage)",flush=True);continue
            print(fmt_event(row),flush=True)
        for folder in sorted((out/'episodes').glob('*')) if (out/'episodes').exists() else []:
            cp=read_json(folder/'CHECKPOINT.json')
            if cp and cp.get('step_index',0)>seen.get(folder.name,0):
                seen[folder.name]=cp['step_index']
                for line in turn_lines(folder.name,cp):print(line,flush=True)
            if (folder/'RESULT_V2.json').exists() and folder.name+'#done' not in seen:
                seen[folder.name+'#done']=1;r=read_json(folder/'RESULT_V2.json') or {};e=r.get('execution',{})
                print(f"  RESULT {folder.name[:8]}: solved={e.get('outcome')} turns={e.get('steps')} stop={e.get('termination_reason')} wall={e.get('wall_s',0):.0f}s tokens={e.get('tokens_in',0)+e.get('tokens_out',0):,}",flush=True)
        if time.time()-last_alive>=60:
            last_alive=time.time()
            if pilot:
                cells=((read_json(out/'PILOT_LEDGER.json') or {}).get('cells',{}))
                if cells:print(f"{datetime.now():%H:%M:%S} | alive | pilot episodes done {sum(c['status']=='completed' for c in cells.values())}/{len(cells)} | running {sum(c['status']=='claimed' for c in cells.values())}",flush=True)
                else:print(f"{datetime.now():%H:%M:%S} | waiting for the worker",flush=True)
                ledger=slice_state=None
            else:ledger=read_json(HOME/'CAMPAIGN_LEDGER.json');slice_state=(ledger or {}).get('slices',{}).get(f'slice-{a.slice:03d}')
            if pilot:pass
            elif slice_state:
                u=slice_state['spent'];l=slice_state['limits']
                done=sum(r['status'] in ('completed','completed_infra_na','interrupted_reviewed') for r in ledger['assignments'].values() if r['slice']==f'slice-{a.slice:03d}')
                print(f"{datetime.now():%H:%M:%S} | alive | assignments done {done}/10 | time {u['seconds']/3600:.2f}/{l['seconds']/3600:.2f} h | attempts {u['requests']}/{l['requests']} | tokens {u['tokens']+u['unknown_reserved']:,}/{l['tokens']:,}",flush=True)
            else:print(f"{datetime.now():%H:%M:%S} | waiting for the worker to open the slice",flush=True)
        summary=out/'SUMMARY.json'
        if summary.exists() and summary.stat().st_mtime>=since:
            r=read_json(summary) or {}
            print(f"\nSTATUS: {r.get('status')} | stop: {r.get('slice_stop_reason')} | completed {r.get('completed_in_slice')}/{r.get('total',10)}")
            if r.get('error'):print('Reason:',clean(r['error'],300))
            if r.get('blocking'):print('REVIEW REQUIRED before more work:',r['blocking'])
            print('Remaining:',r.get('remaining'),'\nSummary:',summary,flush=True);break
        time.sleep(2)


if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('\nViewer closed; the run is unaffected.')
