"""Read-only variant qualification progress. Never starts a VM or model."""
import argparse
import json
from pathlib import Path
import time


def screen(folder):
    path=folder/'PROGRESS.jsonl'; last=None
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            try: last=json.loads(line)
            except ValueError: pass
    if last is None: return 'Waiting for build progress in '+str(folder)
    age=max(0,time.time()-path.stat().st_mtime)
    lines=[f"VARIANT QUALIFICATION | phase: {last.get('phase','legacy')} | {last['completed_programs']}/{last.get('total_programs',30)} programs | {last['completed_variants']}/{last.get('total_variants',300)} checks passed",
           f"Program: {last.get('slot') or '-'} {last.get('program') or '-'} | tier: {last.get('tier') or '-'}",
           f"Condition: {last.get('condition') or '-'} | stage: {last.get('stage') or '-'}",
           f"Elapsed: {last['elapsed_s']/60:.1f} min | last update {age:.0f}s ago | event: {last['event']}"]
    if 'cases' in last: lines.append(f"Last completed variant: {last['cases']} differential cases passed")
    if age>45 and last['event'] not in ('ready','failed','stopped'):
        lines.append('Progress is stale; process state is unverified. Check the launch window.')
    lines.append('CPU build/qualification only. No model requests or research episodes.')
    return '\n'.join(lines)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--run',type=Path,required=True); p.add_argument('--once',action='store_true'); p.add_argument('--every',type=float,default=10)
    a=p.parse_args()
    try:
        while True:
            print(('' if a.once else '\033[2J\033[H')+screen(a.run),flush=True)
            if a.once: break
            time.sleep(max(2,a.every))
    except KeyboardInterrupt: pass
