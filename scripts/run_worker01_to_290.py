"""Original-PC completion boundary; user launch only, no study-budget changes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
TARGET = 290
ASSIGNMENT_SHA = 'e668893adb68033ae308c4db6872158cff5b9bc6005393540b968962c1762157'
ASSIGNMENT = ROOT / 'portable/tier1_windows/allocations/team-50-15-35-v1/worker-01.json'
LEDGER = ROOT / 'data/tier1-campaign/emh30x1-v1/CAMPAIGN_LEDGER.json'

def load(p):
    return json.loads(p.read_bytes())

def count(assignment):
    ledger = load(LEDGER)
    if ledger['config_hash'] != assignment['config_hash'] or ledger.get('assignment_sha256') != ASSIGNMENT_SHA:
        raise ValueError('Original worker-01 ledger/assignment binding differs; review required')
    return sum(ledger['cells'][eid]['status'] == 'completed' for eid in assignment['owned_episode_ids'])

def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run', action='store_true')
    mode.add_argument('--worker', action='store_true')
    p.add_argument('--hours', type=float, default=12)
    p.add_argument('--confirm')
    a = p.parse_args()
    if not 4 <= a.hours <= 24:
        p.error('Hours must be 4..24')
    assignment = load(ASSIGNMENT)
    if (assignment['worker'] != 'worker-01' or assignment['allocation_id'] != 'team-50-15-35-v1'
            or assignment['assignment_sha256'] != ASSIGNMENT_SHA or len(assignment['owned_episode_ids']) != 450):
        raise ValueError('Only the registered original worker-01 450 assignment is supported')
    if not a.worker and a.confirm != f'AUTHORIZE WORKER01 TO 290 {a.hours:.2f}H':
        p.error('Exact bounded-window confirmation required')
    if not a.worker:
        done = count(assignment)
        if done >= TARGET:
            print(f'{done} completed; target reached or exceeded. No new window. Preserve actual totals and await coordinated review.')
            return
    # Parent and child both install this wrapper. Only the new child dispatch
    # loop is bounded; an already running process is never patched.
    from portable.tier1_windows import team_worker as team
    previous_configure = team.configure

    def configure(selected, original=False):
        if not original or selected['assignment_sha256'] != ASSIGNMENT_SHA:
            raise ValueError('Completion boundary belongs to original worker-01 only')
        runner = previous_configure(selected, original)
        previous_worker, previous_supervise, previous_save = runner.worker, runner.supervise, runner.save
        start = count(selected)
        policy = dict(version='worker01-completion-boundary-v1', target_completed=TARGET,
                      starting_completed=start, maximum_new_completions=max(0, TARGET-start),
                      assignment_sha256=ASSIGNMENT_SHA, allocation_id=selected['allocation_id'],
                      wrapper_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                      scientific_limits_changed=False, existing_attempt_budgets_reset=False,
                      pending_reallocation_activated=False)

        def save(path, value):
            result = previous_save(path, value)
            if Path(path).name == 'PROCESS.json':
                (Path(path).parent/'COMPLETION_BOUNDARY.json').write_text(json.dumps(policy, indent=2)+'\n', encoding='utf-8')
            return result

        def worker(hours, max_episodes, preflight_only, verify=False):
            remaining = max(0, TARGET-count(selected))
            limit = remaining if max_episodes is None else min(remaining, max_episodes)
            print(f'Boundary: at most {limit} additional completed episodes; original saved budgets retained.', flush=True)
            return previous_worker(hours, limit, preflight_only, verify)

        def supervise(*args, **kwargs):
            kwargs['worker_entry'] = Path(__file__).resolve()
            return previous_supervise(*args, **kwargs)

        runner.save, runner.worker, runner.supervise = save, worker, supervise
        return runner

    team.configure = configure
    sys.argv = [str(Path(__file__).resolve()), '--worker' if a.worker else '--run', '--hours', str(a.hours),
                '--assignment', str(ASSIGNMENT), '--original', '--reuse-verified-gates']
    if not a.worker:
        sys.argv += ['--confirm', f'AUTHORIZE TEAM WINDOW {a.hours:.2f}H']
    team.main()

if __name__ == '__main__':
    main()
