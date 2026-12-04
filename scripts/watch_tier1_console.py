"""Read-only original-style progress viewer. Ctrl+C closes only this viewer."""
import argparse,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools/route_screen')]
from portable.tier1_windows.console import fmt_event,QUIET,tail_lines

def read(path):
 try:return json.loads(Path(path).read_bytes())
 except (OSError,ValueError):return {}

def estimate_elapsed(folder,clock,event_elapsed,anchor,now):
 from datetime import datetime
 elapsed=float(clock.get('elapsed_s',0))
 if event_elapsed is not None:elapsed=max(elapsed,event_elapsed)
 if anchor is not None:elapsed=max(elapsed,anchor[0]+now-anchor[1])
 process=read(folder/'PROCESS.json')
 try:
  wall=max(0,time.time()-datetime.fromisoformat(process['launch_started']).timestamp())
  elapsed=max(elapsed,wall)
 except (KeyError,ValueError,TypeError):pass
 cap=clock.get('cap_s',float(process.get('hours',0))*3600)
 return elapsed,cap

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dir',type=Path,required=True);a=p.parse_args()
 folder=a.dir.resolve();offset=0;last_alive=0;first=True;event_elapsed=None;anchor=None
 print('Read-only viewer. Ctrl+C closes this viewer only;keep the original runner tab open.',flush=True)
 while True:
  lines,offset=tail_lines(folder/'PROGRESS.jsonl',offset)
  shown=[];event_before=event_elapsed
  for line in lines:
   try:
    row=json.loads(line)
    value=row.get('elapsed_s')
    if isinstance(value,(int,float)):event_elapsed=max(event_elapsed or 0,value)
    if row.get('event') not in QUIET:shown.append(fmt_event(row))
   except (ValueError,KeyError,TypeError):continue
  for line in shown[-20:] if first else shown:print(line,flush=True)
  if first or event_elapsed!=event_before:
   clock=read(folder/'RUN_CLOCK.json');now=time.monotonic()
   elapsed,cap=estimate_elapsed(folder,clock,event_elapsed,anchor,now);anchor=(elapsed,now)
  first=False
  if time.monotonic()-last_alive>=60:
   last_alive=time.monotonic();clock=read(folder/'RUN_CLOCK.json');ledger=read(folder.parent.parent/'CAMPAIGN_LEDGER.json').get('cells',{})
   assignment=read(ROOT/'portable/tier1_windows/allocations/team-50-15-35-v1/worker-01.json')
   owned=assignment.get('owned_episode_ids',list(ledger));done=sum(ledger.get(e,{}).get('status')=='completed' for e in owned)
   elapsed,cap=estimate_elapsed(folder,clock,event_elapsed,anchor,time.monotonic())
   remaining=max(0,cap-elapsed)/3600
   print(f'Alive: {done}/{len(owned)} done; {remaining:.2f} h left',flush=True)
  summary=read(folder/'SUMMARY.json')
  if summary:
   print(f"STATUS: {summary.get('status')} | stop: {summary.get('slice_stop_reason')} | done {summary.get('completed_in_slice')} / {summary.get('total')}",flush=True);return
  time.sleep(1)
if __name__=='__main__':
 try:main()
 except KeyboardInterrupt:print('Viewer closed;runner unaffected.')
