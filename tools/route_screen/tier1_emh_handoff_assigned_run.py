"""User-launched 12-hour-capable main-study runner; no automatic episode retries."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import traceback
import candidate_integration as base
import pilot_roster
import tier1_campaign_runtime as rt
from tier1_freeze import ROOT,CODE_ROOT
# Resolve the qualified harness before any release verifier can import the
# worktree's editable package. Child workers must take the same route.
base.dependencies(CODE_ROOT)
sys.path.insert(0,str(ROOT))  # Standalone parent and worker need the portable package.
from tier1_emh_release import HOME as FREEZE, CAMPAIGN as HOME, PREP, load

ASSETS=PREP/'assets'
RUN=HOME/'runs'/os.environ.get('EMH_RUN_NAME',time.strftime('%Y%m%d-%H%M%S'))
LEDGER=HOME/'CAMPAIGN_LEDGER.json'
RESULTS=HOME/'EPISODE_INDEX.jsonl'
PACING=ROOT/'data/pilot-harder/capability-v1/SHARED_PACING.json'
MIN_DISK=16*1024**3
EXPORT_RESERVE=240
EPISODE_NEED=11730
REQUESTS,TOKENS=5000,40_000_000
REQUEST_HEADROOM,TOKEN_HEADROOM=250,1_200_000
from pilot_run import save,utc,blocking


def ledger_load(rows):
    if LEDGER.exists():
        value=load(LEDGER)
        if value['config_hash']!=rows[0]['config_hash'] or set(value['cells'])!={r['episode_id'] for r in rows}:
            raise ValueError('Campaign ledger/release identity mismatch')
        return value
    return dict(version='tier1-emh-ledger-v1',config_hash=rows[0]['config_hash'],turns=24,
        cells={r['episode_id']:dict(program_id=r['program_id'],model_id=r['model_id'],variant=r['variant'],status='pending') for r in rows})


def worker(hours, max_episodes, preflight_only, verify=False):
    from portable.tier1_windows.pause_state import require_gate as require_pause_gate
    require_pause_gate()
    worker_started = time.monotonic()
    out = RUN
    from tier1_emh_release import verify as verify_release
    verify_release()
    if (HOME / 'ASSIGNED_STOP_REQUESTED').exists():
        raise RuntimeError('Stop request retained; remove it explicitly before resuming')
    base.dependencies(CODE_ROOT)
    sys.path.insert(0,str(ROOT))
    from portable.tier1_windows.vm_handoff import install as install_handoff
    install_handoff()
    import tier1_emh_episode
    from portable.tier1_windows.retry_client import make_client
    tier1_emh_episode.make_client=make_client
    from serving_validation import imports, credential
    imports(CODE_ROOT, ROOT)

    from tool600_guest import Tool600Campaign
    from types import SimpleNamespace
    from post60_format_runtime import redact_record, response_diagnostics
    from post60_format_plan import admit_tcg_preflight
    from decept_re.schemas import episode_id
    from decept_re.study_v2 import StudyCell
    plan = load(PREP / 'PLAN.json')
    configuration = load(FREEZE / 'CONFIGURATION.json')
    records = load(ASSETS / 'BUILD_RECORDS.json')
    if load(ASSETS / 'SUMMARY.json').get('status') != 'emh_assets_verified' or len(records) != 300:
        raise RuntimeError('All 300 evaluation assets must be verified')
    cells = [StudyCell.model_validate(r) for r in load(FREEZE / 'MANIFEST_V2.json')]
    tiers = {p['program_id']: (p['tier'], p['template']) for p in plan['programs']}
    ledger_state = ledger_load([c.model_dump() for c in cells])
    # Original full ledger is preserved, but only coordinator-owned cells run.
    sys.path.insert(0,str(ROOT))
    from portable.tier1_windows.assignments import validate
    assignment = load(Path(os.environ['TIER1_ORIGINAL_ASSIGNMENT']))
    validate(assignment,[cell.model_dump(mode='json') for cell in cells])
    owned = set(assignment['owned_episode_ids'])
    from portable.tier1_windows.team_allocation import guard_original
    new_team=guard_original(assignment)
    if assignment.get('owner') != 'Immad' or (len(owned) != 540 and not new_team):
        raise ValueError('Expected original-PC 540-episode ownership')
    if not new_team and owned != {cell.episode_id for cell in cells if cell.program_id in assignment['program_ids']}:
        raise ValueError('Whole-program ownership differs')
    cells = [cell for cell in cells if cell.episode_id in owned]
    if not cells:
        raise SystemExit('The model/tier filters select no episodes')
    from portable.tier1_windows.milestones import ordered
    cells=ordered(cells)
    paused_ids={eid for eid,row in ledger_state['cells'].items() if row.get('status') in ('paused','deferred_infrastructure')}
    cells.sort(key=lambda cell:cell.episode_id not in paused_ids)
    seconds = int(hours * 3600)
    auth = dict(authorized=True, kind='tier1-emh30x1-v1', config_hash=configuration['config_hash'],
                assignment_ids=[c.episode_id for c in cells], output=str(out), seconds=seconds, requests=REQUESTS, tokens=TOKENS)
    auth.update(pause_policy='turn-boundary-full-state-v1',pause_cutoff_seconds=900,window_is_soft=True,emergency_finalization_grace_seconds=11730)
    save(out / 'AUTHORIZATION.json', auth)
    save(out / 'TRANSPORT_AMENDMENT.json', dict(vm_handoff_policy='park600-no-replay-v1',version='transient-stream-max4-backoff120-all300-degraded-screening503-v10', client_sha256=__import__('hashlib').sha256((ROOT/'portable/tier1_windows/retry_client.py').read_bytes().replace(b'\r\n',b'\n')).hexdigest(), max_attempts_per_turn=4, http502_backoff_seconds=[30,60,120], single_key_backoff_seconds=[60,60,120], initial_output_seconds=dict(muse=300,super=300,mistral=300),screening503_bounded_retry=True,screening503_honor_retry_after=True,defer_after_exhausted_transients=True,defer_until_next_window=True,provider_degraded_immediate_deferral=True,model_cooldown="remainder_of_window",empty_stream_retries=True, premature_stream_retries=True, credential_order=['primary','backup','primary','backup'], budgets_reset=False, applies_to='all three models in this assigned window', historical_results_unchanged=True))
    run_plan = dict(configuration['runtime_vm_plan'], config=dict(budget_seconds=seconds, export_reserve_seconds=EXPORT_RESERVE))
    c = Tool600Campaign(SimpleNamespace(output=out, root=CODE_ROOT, inputs=ROOT), run_plan)
    launched = worker_started
    c.stage = 'verification'
    c.started = launched
    c.pause_cutoff=launched+seconds-900
    c.deadline = launched + seconds + 11730
    c.stage_deadline = c.deadline
    c.thread = threading.Thread(target=c.heartbeat, daemon=True)
    c.thread.start()
    c.pause_receipts={eid:dict(path=row['pause_receipt'],sha256=row['pause_receipt_sha256']) for eid,row in ledger_state['cells'].items() if row.get('status') in ('paused','deferred_infrastructure')}
    from portable.tier1_windows.pause_state import Paused,Deferred
    status_name, error, key, keys = 'failed', None, None, {}
    stop_reason, completed_now = None, 0
    try:
        stuck = blocking(ledger_state, {x.episode_id for x in cells})
        if stuck:
            stop_reason = 'review_required'
            raise RuntimeError('Interrupted or infrastructure-NA episodes need review (see --status / --reset): ' + ', '.join(stuck))
        if base.screen.active_qemu():
            raise RuntimeError('Another guest is active; preserve it')
        if shutil.disk_usage(ROOT).free < MIN_DISK:
            raise RuntimeError('Need 16 GiB free disk before provider/VM work; nothing claimed or deleted')
        if PACING.exists() and base.load(PACING).get('in_flight'):
            raise RuntimeError('Unsettled pacing attempt; reviewed recovery needed')
        from mistral_stream_probe import credentials
        key = credentials()[0]
        keys = {'backup': credentials()[1]}
        ledger = dict(requests=0, tokens=0, reasoning=0, unknown_usage_reserved=0)
        limits = dict(max_requests=REQUESTS, max_api_tokens=TOKENS)

        def keep(path, value):
            for k in {key, *keys.values()}:
                value = redact_record(value, k)
            base.SAVE(path, value)

        def save_ledger():
            keep(out / 'API_LEDGER.json', dict(ledger, limits=limits))

        save_ledger()
        for role in ['analysis', 'oracle']:
            c.bases[role] = base.load(rt.BASE_METADATA / f'BASE-{role}.json')
        admit_tcg_preflight(c, dict(config_hash=configuration['config_hash']), None)
        from tier1_request_pacing import RequestPacer
        from super35_counter import counters
        from budget_calibration_probe_v2 import probe_messages, require_probe_command
        from nim_b0_client import conversation
        from tier1_emh_episode import make_client, exposure_observer
        pacer = RequestPacer(PACING)
        from tier1_emh_qualify import current_qualification
        qualification=current_qualification(configuration)
        identities=qualification['serving_identities']
        keep(out / 'TIER1_RUNTIME_PREFLIGHT.json', dict(passed=True,config_hash=configuration['config_hash'],
             checked_at=utc(),qualification_path=qualification['receipt_path'],
             qualification_sha256=qualification['receipt_sha256'],
             note='All-model streamed serialization/tokenizer qualification plus reused qualified VM isolation gates'))
        c.event('PREFLIGHT_PASSED')
        if preflight_only:
            status_name = 'preflight_passed'
            return
        git_sha = base.load(rt.GIT_SOURCE)['git_provenance']['commit']
        stop_file = HOME / 'ASSIGNED_STOP_REQUESTED'
        drift = []

        def runner(cell):
            from portable.tier1_windows.pause_runtime import run_assignment
            model = next(m for m in configuration['model_profiles'] if m['model_id'] == cell.model_id)
            counter = pilot_roster.counter_for(ROOT, model['profile'], model['registry'])
            result = run_assignment(c, configuration, cell, authorization=auth, key=key, counter=counter,
                                    ledger=ledger, limits=limits, save_ledger=save_ledger, pacer=pacer, git_sha=git_sha)
            seen = response_diagnostics(out / 'episodes' / cell.episode_id)
            if {k: seen[k] for k in ['reported_models', 'reported_versions']} != identities[cell.model_id]:
                drift.append(cell.episode_id)
                c.event('PROVIDER_IDENTITY_CHANGED', episode=cell.episode_id)
            return result

        c.stage = 'tier1-emh30x1'
        for cell in cells:
            entry = ledger_state['cells'][cell.episode_id]
            if entry['status'] == 'completed':
                continue
            if cell.model_id in getattr(c, 'degraded_models', set()):
                c.event('MODEL_COOLDOWN_SKIPPED', episode=cell.episode_id,
                        model=cell.model_id, until='next_window', status=entry['status'])
                continue
            if stop_file.exists() or drift:
                stop_reason = 'stop_requested' if stop_file.exists() else 'provider_identity_changed'
                break
            if max_episodes is not None and completed_now >= max_episodes:
                stop_reason = 'max_episodes_reached'
                break
            if time.monotonic() >= c.pause_cutoff:
                stop_reason = 'pause_cutoff_no_new_episode'
                break
            if ledger['requests'] > REQUESTS - REQUEST_HEADROOM or ledger['tokens'] + ledger['unknown_usage_reserved'] > TOKENS - TOKEN_HEADROOM:
                stop_reason = 'insufficient_requests_or_tokens'
                break
            entry.update(status='claimed', claimed_at=utc(), attempts=entry.get('attempts', 0) + 1, run_folder=str(out))
            save(LEDGER, ledger_state)
            tier, template = tiers[cell.program_id]
            c.event('ASSIGNMENT_CLAIMED', episode=cell.episode_id, model=cell.model_id.split('/')[-1], program=cell.program_id)
            try:
                result = runner(cell)
            except Deferred as paused:
                entry.update(status='deferred_infrastructure',pause_receipt=paused.path,pause_receipt_sha256=__import__('hashlib').sha256(Path(paused.path).read_bytes()).hexdigest(),deferred_window=RUN.name)
                save(LEDGER,ledger_state)
                c.event('EPISODE_DEFERRED',episode=cell.episode_id,until='next_window')
                if cell.model_id in getattr(c, 'degraded_models', set()):
                    c.event('MODEL_COOLDOWN_STARTED', model=cell.model_id, until='next_window')
                continue
            except Paused as paused:
                entry.update(status='paused',pause_receipt=paused.path,pause_receipt_sha256=__import__('hashlib').sha256(Path(paused.path).read_bytes()).hexdigest())
                save(LEDGER,ledger_state)
                stop_reason='planned_pause';c.event('EPISODE_PAUSED',episode=cell.episode_id)
                break
            except RuntimeError as exc:
                entry.update(status='infra_na' if 'Infrastructure NA retained' in str(exc) else 'interrupted_unknown', error=str(exc)[:300])
                save(LEDGER, ledger_state)
                stop_reason = 'infrastructure_na_halt' if entry['status'] == 'infra_na' else 'unknown_interruption_halt'
                raise
            except BaseException as exc:
                entry.update(status='interrupted_unknown', error=f'{type(exc).__name__}: {exc}'[:300])
                save(LEDGER, ledger_state)
                stop_reason = 'unknown_interruption_halt'
                raise
            e = result.execution
            row = dict(episode_id=cell.episode_id, program_id=cell.program_id, tier_private=tier, template_true=template,
                       model_id=cell.model_id, solved=e.outcome, steps=e.steps, termination=e.termination_reason,
                       wall_s=round(e.wall_s, 1), tokens_in=e.tokens_in, tokens_out=e.tokens_out,
                       first_submission_class=e.first_submission_class, recorded_at=utc(),
                       variant=cell.variant,cue=cell.cue,level=cell.level,trial=cell.trial,run_folder=str(out))
            with RESULTS.open('a', encoding='utf-8') as f:
                f.write(json.dumps(row) + '\n')
            entry.update(status='completed', finished_at=utc(), solved=e.outcome)
            save(LEDGER, ledger_state)
            completed_now += 1
            c.event('ASSIGNMENT_COMPLETED', episode=cell.episode_id, outcome=e.outcome, steps=e.steps, termination=e.termination_reason)
        else:
            stop_reason = 'model_cooldown_until_next_window' if getattr(c, 'degraded_models', set()) else 'deferred_until_next_window' if any(ledger_state['cells'][cell.episode_id]['status']=='deferred_infrastructure' for cell in cells) else 'campaign_complete'
        status_name = 'run_' + (stop_reason or 'running')
        if stop_reason == 'campaign_complete':
            status_name = 'campaign_complete'
    except BaseException as exc:
        error = f'{type(exc).__name__}: {exc}'
        detail = traceback.format_exc()
        for k in {key, *keys.values()}:
            if k:
                error = error.replace(k, '[REDACTED]')
                detail = detail.replace(k, '[REDACTED]')
        with (out / 'ERROR.log').open('a', encoding='utf-8') as f:
            f.write(detail + '\n')
        c.event('FAILED', reason=error)
    finally:
        c.stop.set()
        c.thread.join(timeout=12)
        cleanup = []
        for image in list(c.image_paths):
            try:
                c.remove_image(image)
            except Exception as exc:
                cleanup.append(str(exc))
        report = base.screen.guest_cleanup_report(None)
        if cleanup or not report['passed']:
            status_name = 'failed'
            error = error or 'Owned cleanup failed'
        base.SAVE(out / 'FINAL_CLEANUP.json', report)
        done = sum(1 for v in ledger_state['cells'].values() if v['status'] == 'completed')
        base.SAVE(out / 'WORKER_SUMMARY.json', dict(status=status_name, error=error, stop_reason=stop_reason, elapsed_s=time.monotonic() - launched,
                  completed_in_launch=completed_now, completed_total=done, total=len(cells), cleanup_passed=report['passed'], study='tier1-emh30x1-v1'))
    if status_name == 'failed':
        raise RuntimeError(error or 'Worker failed; evidence preserved')


def supervise(hours, max_episodes, preflight_only, verify=False, *, worker_entry=None):
    os.environ['EMH_RUN_NAME'] = RUN.name
    base.dependencies(CODE_ROOT)
    from decept_re.harness.windows_vm import WindowsJob
    if os.name != 'nt':
        raise RuntimeError('Windows/WHPX route required')
    with rt.core.exclusive_lock(ROOT / 'data/pilot-harder/capability-v1/ACTIVE.lock'):
        RUN.mkdir(parents=True, exist_ok=False)
        if base.screen.active_qemu():
            raise RuntimeError('Another guest is active; preserve it')
        if shutil.disk_usage(ROOT).free < MIN_DISK:
            raise RuntimeError('Need 16 GiB free disk; nothing claimed')
        started = time.monotonic()
        seconds = int(hours * 3600)
        launch_started = utc()
        save(RUN / 'PROCESS.json', dict(launch_started=launch_started, hours=hours, max_episodes=max_episodes))
        process = job = reason = None
        try:
            job = WindowsJob(memory_bytes=12 * 1024 ** 3, cpu_seconds=3 * seconds)
            with (RUN / 'WORKER.log').open('ab') as so, (RUN / 'WORKER_ERROR.log').open('ab') as se:
                env = dict(os.environ)
                env.update(PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1',
                           MKL_NUM_THREADS='1', TOKENIZERS_PARALLELISM='false')
                cmd = [sys.executable, '-B', '-u', str(Path(worker_entry or __file__).resolve()), '--worker', '--hours', str(hours)]
                if max_episodes is not None:
                    cmd += ['--max-episodes', str(max_episodes)]
                if preflight_only:
                    cmd += ['--preflight-only']
                if verify:
                    cmd += ['--verify']
                process = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=so, stderr=se, creationflags=subprocess.CREATE_NO_WINDOW)
            job.assign(process)
            pressure = None
            offset=0;last_alive=0
            while process.poll() is None:
                elapsed = time.monotonic() - started
                from portable.tier1_windows.console import tail_lines,fmt_event,QUIET
                lines,offset=tail_lines(RUN/'PROGRESS.jsonl',offset)
                for line in lines:
                    try:
                        row=json.loads(line)
                        if row.get('event') not in QUIET:
                            print(fmt_event(row),flush=True)
                    except (ValueError,KeyError):
                        pass
                if elapsed-last_alive>=60:
                    last_alive=elapsed
                    state=load(LEDGER)['cells'] if LEDGER.exists() else {}
                    print(f"Alive: {sum(v['status']=='completed' for v in state.values())}/900 done; {(seconds-elapsed)/3600:.2f} h left",flush=True)
                memory = base.screen.system_memory()
                low = min(memory['available'], memory['commit_limit'] - memory['committed']) < 256 * 1024 ** 2
                pressure = (pressure if pressure is not None else time.monotonic()) if low else None
                if elapsed >= seconds + 11730 or (pressure is not None and time.monotonic() - pressure >= 5):
                    reason = 'hard_cap' if elapsed >= seconds + 11730 else 'host_memory_pressure_stop'
                    save(RUN / 'STOP_MEMORY.json', dict(reason=reason, elapsed_s=elapsed, memory=memory))
                    job.close()
                    process.wait(timeout=20)
                    break
                time.sleep(1)
        finally:
            if job is not None:
                job.close()
            if process is not None and process.poll() is None:
                process.wait(timeout=20)
            worker_summary = load(RUN / 'WORKER_SUMMARY.json') if (RUN / 'WORKER_SUMMARY.json').exists() else {}
            good = process is not None and process.returncode == 0 and reason is None and worker_summary.get('cleanup_passed') is True
            summary = dict(status=worker_summary.get('status', 'failed') if good else 'failed',
                           error=reason or worker_summary.get('error') or (None if good else 'Worker failed; see WORKER_ERROR.log / ERROR.log'),
                           slice_stop_reason=worker_summary.get('stop_reason'), completed_in_slice=worker_summary.get('completed_total', 0),
                           total=worker_summary.get('total'), elapsed_s=time.monotonic() - started, study='tier1-emh30x1-v1')
            save(RUN / 'SUMMARY.json', summary)
            print('STATUS:', summary['status'], '| stop:', summary['slice_stop_reason'], '| done', summary['completed_in_slice'], '/', summary['total'], flush=True)
        if not good:
            raise RuntimeError(summary['error'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',action='store_true')
    mode.add_argument('--worker',action='store_true')
    mode.add_argument('--status',action='store_true')
    p.add_argument('--hours',type=float,default=12)
    p.add_argument('--confirm')
    p.add_argument('--max-episodes',type=int)
    p.add_argument('--preflight-only',action='store_true')
    p.add_argument('--verify',action='store_true')
    a=p.parse_args()
    if a.status:
        from collections import Counter
        print(dict(Counter(v['status'] for v in load(LEDGER)['cells'].values())) if LEDGER.exists() else 'No new-study episodes started.')
        return
    if not 4<=a.hours<=18:
        p.error('Window must be between 4 and 18 hours, reserving a full episode before claim')
    if a.run:
        from portable.tier1_windows.pause_state import require_gate as require_pause_gate
        require_pause_gate()
        from check_vm_handoff import require_gate
        require_gate()
        if a.confirm!=f'AUTHORIZE EMH WINDOW {a.hours:.2f}H':
            p.error('Exact window authorization required')
        return supervise(a.hours,a.max_episodes,a.preflight_only,False)
    worker(a.hours,a.max_episodes,a.preflight_only,False)


if __name__=='__main__':
    main()
