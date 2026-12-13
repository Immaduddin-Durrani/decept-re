"""Read-only episode progress; no process control or provider/VM calls."""
import argparse
import json
from pathlib import Path
import time
import episode_state as state


def screen(worker):
    home=state.HOME/worker;path=home/'LEDGER.json'
    if not path.exists():return f'{worker}: no episode ledger yet. Preparation alone does not launch episodes.'
    ledger=state.load(path);counts=state.summarize(ledger)
    lines=[f"{worker} | completed {counts['completed']}/{counts['total']} | SOLVED {counts['solved']} | UNSOLVED {counts['unsolved']}",
        'States: '+', '.join(f'{k}={v}' for k,v in sorted(counts['states'].items()))]
    live=home/'LIVE_STATUS.json'
    if live.exists():
        d=state.load(live);age=max(0,time.time()-live.stat().st_mtime)
        lines += [f"Milestone {d['milestone']} | {d['episode_id'] or '-'} | {d['model_id'] or '-'} | {d['condition'] or '-'} | turn {d['turn']}/24",
            f"Event {d['event']} | elapsed {d['elapsed_s']/60:.1f} min | last update {age:.0f}s ago"]
        lines.append(f"Current-stage completed {d.get('milestone_completed',0)}/{d.get('milestone_target','?')}; later stages require the global gate.")
        if age>45 and d['event']!='RUN_ENDED':lines.append('Stale heartbeat; process liveness is unverified.')
    lines += [f'Results: {home / "RESULTS.csv"}',f'Full per-turn evidence: {home / "runs"}; readable logs: {home / "turn-logs"}',
        'Counts are unique logical episodes, not continuation segments. Completed baseline cells are excluded from this remaining-work ledger.']
    return '\n'.join(lines)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--worker',choices=state.HOSTS,required=True);p.add_argument('--once',action='store_true');p.add_argument('--every',type=float,default=10);a=p.parse_args()
    try:
        while True:
            print(('' if a.once else '\033[2J\033[H')+screen(a.worker),flush=True)
            if a.once:break
            time.sleep(max(2,a.every))
    except KeyboardInterrupt:pass
