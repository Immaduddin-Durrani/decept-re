"""Reviewed 8-Nov worker03 interruption; offline preparation, no solver replay."""
import argparse
import json
import math
from datetime import datetime
from pathlib import Path
from .reviewed_interrupt import ROOT, HOME, load, sha, write, body
from .reviewed_mistral_stream import HELD

EPISODE = '07e6ab7cdd10ab89'
RUN = HOME/'runs/20261108-152931'
SOURCE = RUN/'episodes'/EPISODE
DEST = HOME/'recoveries/force-stop-20261109-port-relaunch-v6'
PLAN = DEST/'PLAN.json'
PACING = ROOT/'data/pilot-harder/capability-v1/SHARED_PACING.json'


def inspect():
    cp = load(SOURCE/'CHECKPOINT.json')
    if (cp['step_index'], cp['tokens_in'], cp['tokens_out'], cp['submissions']) != (9, 50709, 40862, []):
        raise ValueError('Checkpoint accounting differs')
    responses = sorted((SOURCE/'api').glob('*-response.json'))
    requests = sorted((SOURCE/'api').glob('*-request.json'))
    if len(responses) != 9 or len(requests) != 10:
        raise ValueError('Request/response history changed')
    values = [body(p) for p in responses]
    if (sum(r['usage']['prompt_tokens'] for r in values), sum(r['usage']['completion_tokens'] for r in values)) != (50709, 40862):
        raise ValueError('Provider usage does not reconcile')
    streams = list((SOURCE/'api').glob('*-stream.json'))
    if len(streams) != 9 or any(not load(p)['done'] for p in streams):
        raise ValueError('Unexpected incomplete earlier stream')
    pending = load(RUN/'API_LEDGER.json')['pending_request']
    if pending != dict(model='nvidia/nemotron-3.5-super-vl-120b-a12b', sequence=10, reserved_tokens=20480):
        raise ValueError('Pending request accounting changed')
    commands = [c['arguments']['command'] for m in cp['messages'] for c in m.get('tool_calls', [])]
    # All five saved shell calls inspect the frozen binary; none writes a file.
    if len(commands) != 5 or any(any(token in c for token in ('/work/', 'open(', 'write(', ' > ')) for c in commands):
        raise ValueError('Workspace history needs another review')
    ledger = load(HOME/'CAMPAIGN_LEDGER.json')
    row = ledger['cells'][EPISODE]
    if row['status'] not in ('claimed','pending_reviewed_continuation','interrupted_unknown'):
        raise ValueError('Interrupted claim changed')
    if row['status']=='interrupted_unknown':
        failed=HOME/'runs/20261108-225340'
        if Path(row['run_folder']).resolve()!=failed.resolve():
            raise ValueError('Unexpected failed window')
        folder=failed/'episodes'/EPISODE
        if (folder/'api').exists() or (folder/'CHECKPOINT.json').exists():
            raise ValueError('New model/checkpoint evidence requires review')
        error=(failed/(EPISODE+'-analysis-qemu-stderr.log.epoch2')).read_text()
        if 'Failed to find an available port' not in error or not load(failed/'FINAL_CLEANUP.json')['passed']:
            raise ValueError('Expected verified pre-model port failure')
    elif Path(row['run_folder']).resolve()!=RUN.resolve():
        raise ValueError('Unexpected source run')
    if row['status']=='pending_reviewed_continuation':
        previous=HOME/'recoveries/force-stop-20261108-turn10-v3/PLAN.json'
        if row.get('recovery_plan')!=str(previous) or row.get('recovery_plan_sha256')!=sha(previous):
            raise ValueError('Previous recovery claim differs')
        if (HOME/'runs/20261108-224525/episodes'/EPISODE).exists():
            raise ValueError('Original recovery already executed;review needed')
    completed = {e:r for e,r in ledger['cells'].items() if r['status'] == 'completed'}
    if len(completed) != 152 or any(ledger['cells'][e]['status'] != 'pending' for e in HELD):
        raise ValueError('Completed/foreign evidence changed')
    return cp, ledger, row, completed


def prepare():
    if PLAN.exists():
        return validate()
    cp, ledger, row, completed = inspect()
    if not load(HOME/'USER_FORCE_STOP.json')['user_authorized']:
        raise ValueError('Missing explicit stop authorization')
    # Timestamp written after verified process exit; includes image preparation.
    stopped = (HOME/'USER_FORCE_STOP.json').stat().st_mtime
    prior = math.ceil(stopped - datetime.fromisoformat(row['claimed_at']).timestamp() + 1)
    if row['status']=='interrupted_unknown':
        failed=HOME/'runs/20261108-225340'
        old_plan=load(HOME/'recoveries/force-stop-20261108-turn10-v4-all300/PLAN.json')
        events=[json.loads(line) for line in (failed/'PROGRESS.jsonl').read_text().splitlines()]
        claimed=next(e['elapsed_s'] for e in events if e.get('event')=='ASSIGNMENT_CLAIMED' and e.get('episode')==EPISODE)
        prior=old_plan['prior_wall_s']+math.ceil(load(failed/'WORKER_SUMMARY.json')['elapsed_s']-claimed+1)
    if not 0 < prior < 10800:
        raise ValueError('Original episode time unavailable')
    files = [p for p in SOURCE.rglob('*') if p.is_file()]
    if row['status']=='interrupted_unknown':
        failed=HOME/'runs/20261108-225340'
        files += [p for p in (failed/'episodes'/EPISODE).rglob('*') if p.is_file()]
        files += [failed/n for n in ('PROGRESS.jsonl','WORKER_SUMMARY.json','FINAL_CLEANUP.json','API_LEDGER.json',EPISODE+'-analysis-qemu-stderr.log.epoch2')]
        files.append(HOME/'recoveries/force-stop-20261108-turn10-v4-all300/PLAN.json')
    files += list((RUN/(EPISODE+'-analysis-commands')).glob('*.json'))
    files += [RUN/n for n in ('API_LEDGER.json', 'PROGRESS.jsonl', 'HOST_BINDING.json', 'TRANSPORT_AMENDMENT.json')]
    files += [HOME/'USER_FORCE_STOP.json', PACING]
    for e, entry in completed.items():
        path = Path(entry['run_folder'])/'episodes'/e/'RESULT_V2.json'
        result = load(path)
        if (result['assignment']['episode_id'] != e or result['assignment']['config_hash'] != cp['config_hash']
                or result['execution']['infra_error'] is not None or not isinstance(result['execution']['outcome'],bool)):
            raise ValueError('Completed result differs')
        files.append(path)
    files += [ROOT/p for p in load(ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json')['code_sha256']]
    files.append(ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json')
    DEST.mkdir(parents=True, exist_ok=False)
    write(DEST/'LEDGER_BEFORE.json', ledger)
    write(DEST/'PACING_BEFORE.json', load(PACING))
    files += [DEST/'LEDGER_BEFORE.json', DEST/'PACING_BEFORE.json']
    # Pacing is separately compared/settled; its original immutable copy is sealed.
    files.remove(PACING)
    plan = dict(episode_id=EPISODE, original_entry=row, completed_entries=completed,
        start_step=9, remaining_turns=15, prior_api_requests=10, prior_unknown_reserved=20480,
        prior_wall_s=prior, prior_wall_method='Claim to post-exit marker upper bound; includes image preparation',
        workspace_files={}, workspace_incomplete=True,
        lost_workspace='Live guest RAM/process state lost; saved commands create no persistent workspace files.',
        checkpoint_path=str(SOURCE/'CHECKPOINT.json'), held_external_ids=HELD,
        exposure_marker='reviewed_user_force_stop', exact_vm_resume=False, requires_amended_analysis=True,
        note='Retry unreturned model turn10;9 completed turns retained;request10 charged with20480 unknown reserve. No tool output fabricated or command replayed.',
        source_sha256={str(p.resolve()):sha(p) for p in files})
    write(PLAN, plan)
    with PLAN.with_suffix('.sha256').open('x') as stream:
        stream.write(sha(PLAN)+'\n')
    return validate()


def validate():
    if sha(PLAN) != PLAN.with_suffix('.sha256').read_text().strip():
        raise ValueError('Plan changed')
    plan = load(PLAN)
    if (plan['episode_id'],plan['start_step'],plan['prior_api_requests'],plan['prior_unknown_reserved']) != (EPISODE,9,10,20480):
        raise ValueError('Recovery scope differs')
    for path,digest in plan['source_sha256'].items():
        if sha(path) != digest:
            raise ValueError('Sealed source/evidence changed: '+path)
    return plan


def settle_locked():
    validate()
    before = load(DEST/'PACING_BEFORE.json')
    current = load(PACING)
    if (DEST/'PACING_SETTLED.json').exists():
        if current.get('in_flight'):
            raise ValueError('Another request is active')
        return
    if current == before and before.get('in_flight') is False and 'reviewed_force_stop_plan' not in before:
        failed=HOME/'runs/20261108-225340'
        if load(failed/'API_LEDGER.json').get('pending_request') or not load(failed/'FINAL_CLEANUP.json')['passed']:
            raise ValueError('Unexpected pending request/cleanup')
        write(DEST/'PACING_SETTLED.json',dict(plan_sha256=sha(PLAN),already_idle=True,new_sha256=sha(PACING)))
        return
    if current == before and before.get('in_flight') is False:
        previous = HOME/'recoveries/force-stop-20261108-turn10-v1'
        receipt = load(previous/'PACING_SETTLED.json')
        if (before.get('reviewed_force_stop_plan') != str(previous/'PLAN.json')
                or before.get('interrupted_request_usage_unknown') is not True
                or sha(PACING) != receipt['new_sha256']
                or sha(previous/'PACING_BEFORE.json') != receipt['old_sha256']
                or sha(previous/'PLAN.json') != receipt['plan_sha256']
                or load(previous/'PLAN.json')['episode_id'] != EPISODE):
            raise ValueError('Previous settlement receipt differs')
        write(DEST/'PACING_SETTLED.json',dict(plan_sha256=sha(PLAN),
            adopted_previous_settlement=str(previous/'PACING_SETTLED.json'),
            previous_receipt_sha256=sha(previous/'PACING_SETTLED.json'),new_sha256=sha(PACING)))
        return
    if current != before or before.get('in_flight') is not True:
        raise ValueError('Pacing no longer matches interrupted request')
    current.update(in_flight=False, reviewed_force_stop_plan=str(PLAN),
                   interrupted_request_usage_unknown=True)
    PACING.write_text(json.dumps(current,indent=2)+'\n')
    write(DEST/'PACING_SETTLED.json',dict(plan_sha256=sha(PLAN),old_sha256=sha(DEST/'PACING_BEFORE.json'),new_sha256=sha(PACING)))


def settle():
    import msvcrt
    with (PACING.parent/'ACTIVE.lock').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        try:
            settle_locked()
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)


def install(runner):
    from .reviewed_mistral_stream import install as common
    common(runner,EPISODE=EPISODE,SOURCE=SOURCE,DEST=DEST,PLAN=PLAN,validate=validate)



def install_reuse(runner):
    """Explicit user waiver for this sealed timeout/recovery amendment only."""
    import copy
    from . import reviewed_interrupt as historical
    validate()
    original = historical.check_reuse_binding
    def checked(old, current):
        # Integrity of every current source file is sealed by this plan.
        # Only the reviewed source/transport amendment is exempted from the
        # historical source comparison; host/runtime/config checks still run.
        validate()
        adjusted = copy.deepcopy(current)
        adjusted['portable_code_sha256'] = old['portable_code_sha256']
        adjusted['transport_policy'] = old['transport_policy']
        original(old, adjusted)
    historical.check_reuse_binding = checked
    try:
        historical.install_reuse(runner, plan_check=validate)
        historical.REUSE_MARKER.update(
            fresh_qualification_waived=True, current_streaming_qualification_passed=False,
            transport_amendment='All three models initial output300s;idle60/absolute900 unchanged',
            recovery_plan=str(PLAN), waiver_scope='User requested no qualification for this reviewed24h relaunch')
    finally:
        historical.check_reuse_binding = original

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare',action='store_true')
    parser.add_argument('--settle-pacing',action='store_true')
    args=parser.parse_args()
    plan=prepare() if args.prepare else validate()
    if args.settle_pacing:
        settle()
    print(f"PASS offline recovery:152 completions retained;retry turn10;10 requests/20480 unknown reserve;prior wall {plan['prior_wall_s']}s;no VM/API calls.")


if __name__=='__main__':
    main()
