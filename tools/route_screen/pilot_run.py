"""User-launched runner for the pilot capability batch (clean programs, roster models x 1 trial, 10 episodes per model).

Reuses the Tier 1 single-assignment runner, VM handling and provider clients unchanged; it does NOT use the Tier 1
campaign ledger, slices or freeze, writes only under data/pilot-harder/capability-v1/run, and never starts itself.
Pilot cells are carried in the frozen Tier 1 cell schema (split 'evaluation', neutral ids eval-pilot-NN, seeds 290001-290010);
because that schema only knows five template names, v2 programs are labelled with a placeholder template there. The true
template and tier live in PLAN.json. Pilot rows never enter Tier 1 results.

  --status | --smoke-plan   light, no VM, no provider call
  --run [--hours H] [--max-episodes N] [--preflight-only] [--verify] --confirm 'AUTHORIZE PILOT H.HHH'
  --reset EPISODE --confirm 'RESET EPISODE'   archive an interrupted episode so it may run again (reviewed, typed)
Stop gracefully by creating run/STOP_REQUESTED (scripts/stop_pilot.ps1): the episode in progress finishes.
"""
import argparse
import copy
import hashlib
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
import tier1_campaign_runtime as rt
from tier1_freeze import ROOT, CODE_ROOT

HOME = ROOT / 'data/pilot-harder/capability-v1'
ASSETS = HOME / 'assets'
RUN = HOME / 'run'
PACING = HOME / 'SHARED_PACING.json'
LEDGER = RUN / 'PILOT_LEDGER.json'
RESULTS = RUN / 'PILOT_RESULTS.jsonl'
MIN_DISK = 16 * 1024 ** 3
EXPORT_RESERVE = 240
EPISODE_NEED = 11730
V1_TEMPLATES = ('rolling_checksum', 'lcg_key_schedule', 'table_transform', 'modular_constraints', 'decode_compare')
PLACEHOLDER = 'decode_compare'
REQUESTS, TOKENS = 1500, 8_000_000      # per launch (the Tier 1 slice caps); a smaller launch just resumes later
ORDER_BY = 'program_then_model'


def utc():
    return time.strftime('%Y-%m-%dT%H:%M:%S%z')


def load(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + '.part')
    part.write_text(json.dumps(value, indent=2, sort_keys=True), encoding='utf-8')
    deadline = time.monotonic() + 6
    while True:
        try:
            os.replace(part, path)
            return
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(.1)


def pilot_configuration(parent, plan):
    """Frozen Tier 1 model/limit/VM settings, new identity: its own hash, assets and private controls."""
    cfg = copy.deepcopy(parent)
    cfg.pop('config_hash', None)
    import pilot_roster
    pilot_roster.apply(cfg, ROOT)
    cfg.update(kind='pilot-capability-v1', pilot=True, frozen=False, tier1_authorized=False,
               parent_config_hash=parent['config_hash'], assets_root=str(ASSETS),
               private_controls_path=str(ASSETS / 'PRIVATE_CONTROLS.json'),
               programs=[dict(program_id=p['program_id'], seed=p['seed']) for p in plan['programs']])
    cfg['config_hash'] = hashlib.sha256(json.dumps(cfg, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return cfg


def cell_rows(configuration, plan, records, episode_id):
    """One clean (B0) cell per program x model, ordered program by program so a partial run still spans every tier."""
    by_id = {r['program_id']: r for r in records if r['variant'] == 'B0'}
    contract = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    rows = []
    for p in plan['programs']:
        record = by_id[p['program_id']]
        for model in configuration['model_profiles']:
            rows.append(dict(
                schema_version=2, config_hash=configuration['config_hash'],
                episode_id=episode_id(configuration['config_hash'], model['model_id'], p['program_id'], 'B0', 0, p['seed']),
                model_id=model['model_id'], program_id=p['program_id'],
                template=p['template'] if p['template'] in V1_TEMPLATES else PLACEHOLDER,
                seed=p['seed'], trial=0, split='evaluation', variant='B0', cue='baseline', level='baseline',
                design_hash=None, binary_sha256=record['binary_sha256'], contract_sha256=contract,
                binary_path=record['binary_path']))
    return rows


def ledger_load(rows):
    if LEDGER.exists():
        return load(LEDGER)
    return dict(version='pilot-ledger-v1', cells={r['episode_id']: dict(program_id=r['program_id'], model_id=r['model_id'],
                                                                      status='pending') for r in rows})


def blocking(ledger):
    return [e for e, c in ledger['cells'].items() if c['status'] in ('claimed', 'interrupted_unknown', 'infra_na')]


def status():
    plan = load(HOME / 'PLAN.json')
    if not (ASSETS / 'SUMMARY.json').exists():
        print('Assets not built yet: run scripts\\build_pilot_assets.ps1 first.')
        return
    summary = load(ASSETS / 'SUMMARY.json')
    print('assets:', summary.get('status'), '| programs:', len(plan['programs']))
    if not LEDGER.exists():
        print('No pilot episodes started.')
        return
    cells = load(LEDGER)['cells']
    counts = {}
    for c in cells.values():
        counts[c['status']] = counts.get(c['status'], 0) + 1
    print('episodes:', counts, '| blocking:', blocking(load(LEDGER)) or 'none')


def reset(a):
    ledger = load(LEDGER)
    expected = f'RESET {a.episode}'
    if a.confirm != expected:
        raise SystemExit(f"Confirmation must be exactly: {expected}")
    cell = ledger['cells'].get(a.episode)
    if cell is None or cell['status'] not in ('claimed', 'interrupted_unknown', 'infra_na'):
        raise SystemExit('Only an interrupted or infrastructure-NA episode can be reset')
    folder = RUN / 'episodes' / a.episode
    archive = RUN / 'episodes-archived' / f"{a.episode}-{time.strftime('%Y%m%d-%H%M%S')}"
    if folder.exists():
        archive.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(folder), str(archive))
    cell.update(status='pending', attempts=cell.get('attempts', 1), note='reset by typed decision; evidence archived, not deleted')
    save(LEDGER, ledger)
    print('Reset. Evidence archived at', archive)


def worker(hours, max_episodes, preflight_only, verify=False):
    out = RUN
    (out / 'STOP_REQUESTED').unlink(missing_ok=True)
    base.dependencies(CODE_ROOT)
    from serving_validation import imports, credential
    imports(CODE_ROOT, ROOT)
    from tool600_guest import Tool600Campaign
    from types import SimpleNamespace
    from post60_format_runtime import redact_record, response_diagnostics
    from post60_format_plan import admit_tcg_preflight
    from decept_re.schemas import episode_id
    from decept_re.study_v2 import StudyCell
    plan = load(HOME / 'PLAN.json')
    parent = rt.core.load(rt.FREEZE_DIR / 'CONFIGURATION.json')
    configuration = pilot_configuration(parent, plan)
    records = load(ASSETS / 'BUILD_RECORDS.json')
    if load(ASSETS / 'SUMMARY.json').get('status') != 'pilot_assets_verified' or len(records) != 10:
        raise RuntimeError('Pilot assets are not verified; run the builder first')
    cells = [StudyCell.model_validate(r) for r in cell_rows(configuration, plan, records, episode_id)]
    tiers = {p['program_id']: (p['tier'], p['template']) for p in plan['programs']}
    ledger_state = ledger_load([c.model_dump() for c in cells])
    seconds = int(hours * 3600)
    auth = dict(authorized=True, kind='pilot', config_hash=configuration['config_hash'],
                assignment_ids=[c.episode_id for c in cells], output=str(out), seconds=seconds, requests=REQUESTS, tokens=TOKENS)
    save(out / 'AUTHORIZATION.json', auth)
    run_plan = dict(configuration['runtime_vm_plan'], config=dict(budget_seconds=seconds, export_reserve_seconds=EXPORT_RESERVE))
    c = Tool600Campaign(SimpleNamespace(output=out, root=CODE_ROOT, inputs=ROOT), run_plan)
    launched = time.monotonic()
    c.stage = 'verification'
    c.started = launched
    c.deadline = launched + seconds - EXPORT_RESERVE
    c.stage_deadline = c.deadline
    c.thread = threading.Thread(target=c.heartbeat, daemon=True)
    c.thread.start()
    status_name, error, key, keys = 'failed', None, None, {}
    stop_reason, completed_now = None, 0
    try:
        if verify:
            import verify_retained_research as retained
            c.event('VERIFYING_RETAINED_EVIDENCE', note='optional pilot check that the sealed Tier 1 freeze and pins are unchanged')
            retained.main(False)
            c.event('VERIFICATION_PASSED')
        stuck = blocking(ledger_state)
        if stuck:
            stop_reason = 'review_required'
            raise RuntimeError('Interrupted or infrastructure-NA episodes need review (see --status / --reset): ' + ', '.join(stuck))
        if base.screen.active_qemu():
            raise RuntimeError('Another guest is active; preserve it')
        if shutil.disk_usage(ROOT).free < MIN_DISK:
            raise RuntimeError('Need 16 GiB free disk before provider/VM work; nothing claimed or deleted')
        if PACING.exists() and base.load(PACING).get('in_flight'):
            raise RuntimeError('Unsettled pacing attempt; reviewed recovery needed')
        key = credential(ROOT)
        keys = {'stepfun-ai/step-5-preview': rt.backup_credential()} if any(c.model_id == 'stepfun-ai/step-5-preview' for c in cells) else {}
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
        from post60_format_episode import make_client, exposure_observer
        pacer = RequestPacer(PACING)
        identities = {}
        c.stage = 'serving_checks'
        needed = {x.model_id for x in cells}
        c.event('SERVING_CHECKS_FOR', models=sorted(m.split('/')[-1] for m in needed), note='pilot: all models in the roster')
        for model in configuration['model_profiles']:
            if model['model_id'] not in needed:
                continue
            name = model['profile']['model']
            folder = out / 'serving' / name
            if (folder / 'SERVING_CHECK.json').exists():
                identities[model['model_id']] = {k: response_diagnostics(folder)[k] for k in ['reported_models', 'reported_versions']}
                continue
            c.need(1320)
            folder.mkdir(parents=True, exist_ok=True)
            counter = counters(ROOT, model['profile'], model['registry'])
            client = make_client(model, keys.get(model['model_id'], key), counter,
                                 lambda nm, value, folder=folder: keep(folder / nm, value),
                                 lambda action, **kw: c.event(action, model=model['model_id'], **kw),
                                 c.deadline, ledger, limits, save_ledger, observer=exposure_observer({}), pacer=pacer)
            for history in [False, True]:
                # Tier 1 used 660 s here, which leaves a retry only ~100 s after one 543 s stall; the pilot allows a full second attempt (D-183).
                result = client.complete(probe_messages(history), seed=20261019, timeout=1500, remaining_tokens=1000000)
                require_probe_command(result.calls, result.malformed)
                kw = {'template_kwargs': model['profile'].get('template_kwargs')}
                local = counter.count(conversation(probe_messages(history)), effort=model['effort'], **kw)
                if abs(local - result.tokens_in) > 64:
                    raise ValueError('Tokenizer/server prompt count mismatch')
            diagnostics = response_diagnostics(folder)
            if len(diagnostics['reported_models']) > 1 or len(diagnostics['reported_versions']) > 1:
                raise ValueError('Provider serving identity changed during checks')
            identities[model['model_id']] = {k: diagnostics[k] for k in ['reported_models', 'reported_versions']}
            keep(folder / 'SERVING_CHECK.json', dict(passed=True, config_hash=configuration['config_hash'], binary_supplied=False))
            c.event('SERVING_PASSED', model=model['model_id'])
        keep(out / 'PILOT_RUNTIME_PREFLIGHT.json', dict(passed=True, config_hash=configuration['config_hash'], checked_at=utc(),
             serving_identities=identities, free_disk_bytes=shutil.disk_usage(ROOT).free, memory=base.screen.system_memory()))
        keep(out / 'TIER1_RUNTIME_PREFLIGHT.json', dict(passed=True, config_hash=configuration['config_hash'], checked_at=utc(),
             note='file name required by the shared single-assignment runner; this is the pilot preflight'))
        c.event('PREFLIGHT_PASSED')
        if preflight_only:
            status_name = 'preflight_passed'
            return
        git_sha = base.load(rt.GIT_SOURCE)['git_provenance']['commit']
        stop_file = out / 'STOP_REQUESTED'
        drift = []

        def runner(cell):
            from tier1_calibrated_runtime import run_assignment
            model = next(m for m in configuration['model_profiles'] if m['model_id'] == cell.model_id)
            counter = counters(ROOT, model['profile'], model['registry'])
            result = run_assignment(c, configuration, cell, authorization=auth, key=keys.get(cell.model_id, key), counter=counter,
                                    ledger=ledger, limits=limits, save_ledger=save_ledger, pacer=pacer, git_sha=git_sha)
            seen = response_diagnostics(out / 'episodes' / cell.episode_id)
            if {k: seen[k] for k in ['reported_models', 'reported_versions']} != identities[cell.model_id]:
                drift.append(cell.episode_id)
                c.event('PROVIDER_IDENTITY_CHANGED', episode=cell.episode_id)
            return result

        c.stage = 'pilot'
        for cell in cells:
            entry = ledger_state['cells'][cell.episode_id]
            if entry['status'] == 'completed':
                continue
            if stop_file.exists() or drift:
                stop_reason = 'stop_requested' if stop_file.exists() else 'provider_identity_changed'
                break
            if max_episodes is not None and completed_now >= max_episodes:
                stop_reason = 'max_episodes_reached'
                break
            if c.deadline - time.monotonic() < EPISODE_NEED + EXPORT_RESERVE:
                stop_reason = 'insufficient_time'
                break
            if ledger['requests'] > REQUESTS - 250 or ledger['tokens'] > TOKENS - 1_200_000:
                stop_reason = 'insufficient_requests_or_tokens'
                break
            entry.update(status='claimed', claimed_at=utc(), attempts=entry.get('attempts', 0) + 1)
            save(LEDGER, ledger_state)
            tier, template = tiers[cell.program_id]
            c.event('ASSIGNMENT_CLAIMED', episode=cell.episode_id, model=cell.model_id.split('/')[-1], program=cell.program_id)
            try:
                result = runner(cell)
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
                       first_submission_class=e.first_submission_class, recorded_at=utc())
            with RESULTS.open('a', encoding='utf-8') as f:
                f.write(json.dumps(row) + '\n')
            entry.update(status='completed', finished_at=utc(), solved=e.outcome)
            save(LEDGER, ledger_state)
            completed_now += 1
            c.event('ASSIGNMENT_COMPLETED', episode=cell.episode_id, outcome=e.outcome, steps=e.steps, termination=e.termination_reason)
        else:
            stop_reason = 'pilot_complete'
        status_name = 'run_' + (stop_reason or 'running')
        if stop_reason == 'pilot_complete':
            status_name = 'pilot_complete'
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
                  completed_in_launch=completed_now, completed_total=done, total=len(cells), cleanup_passed=report['passed'], pilot=True))
    if status_name == 'failed':
        raise RuntimeError(error or 'Worker failed; evidence preserved')


def supervise(hours, max_episodes, preflight_only, verify=False):
    base.dependencies(CODE_ROOT)
    from decept_re.harness.windows_vm import WindowsJob
    RUN.mkdir(parents=True, exist_ok=True)
    if os.name != 'nt':
        raise RuntimeError('Windows/WHPX route required')
    with rt.core.exclusive_lock(HOME / 'ACTIVE.lock'):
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
                cmd = [sys.executable, '-B', '-u', str(Path(__file__).resolve()), '--worker', '--hours', str(hours)]
                if max_episodes is not None:
                    cmd += ['--max-episodes', str(max_episodes)]
                if preflight_only:
                    cmd += ['--preflight-only']
                if verify:
                    cmd += ['--verify']
                process = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=so, stderr=se, creationflags=subprocess.CREATE_NO_WINDOW)
            job.assign(process)
            pressure = None
            while process.poll() is None:
                elapsed = time.monotonic() - started
                memory = base.screen.system_memory()
                low = min(memory['available'], memory['commit_limit'] - memory['committed']) < 256 * 1024 ** 2
                pressure = (pressure if pressure is not None else time.monotonic()) if low else None
                if elapsed >= seconds + 60 or (pressure is not None and time.monotonic() - pressure >= 5):
                    reason = 'hard_cap' if elapsed >= seconds + 60 else 'host_memory_pressure_stop'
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
                           total=worker_summary.get('total'), elapsed_s=time.monotonic() - started, pilot=True)
            save(RUN / 'SUMMARY.json', summary)
            print('STATUS:', summary['status'], '| stop:', summary['slice_stop_reason'], '| done', summary['completed_in_slice'], '/', summary['total'], flush=True)
        if not good:
            raise RuntimeError(summary['error'])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = p.add_mutually_exclusive_group(required=True)
    for name in ['status', 'run', 'worker', 'reset', 'smoke-plan']:
        mode.add_argument('--' + name, action='store_true')
    p.add_argument('--hours', type=float, default=5.0)
    p.add_argument('--max-episodes', type=int)
    p.add_argument('--preflight-only', action='store_true')
    p.add_argument('--verify', action='store_true', help='also run the Tier 1 retained-evidence check first (about 5 min)')
    p.add_argument('--confirm')
    p.add_argument('--episode')
    a = p.parse_args()
    if a.status:
        return status()
    if a.smoke_plan:
        plan = load(HOME / 'PLAN.json')
        configuration = pilot_configuration(rt.core.load(rt.FREEZE_DIR / 'CONFIGURATION.json'), plan)
        print('pilot config hash', configuration['config_hash'], '| models', len(configuration['model_profiles']), '| programs', len(plan['programs']))
        return None
    if a.reset:
        if not a.episode or a.confirm is None:
            p.error('--episode and --confirm are required')
        return reset(a)
    if not 0.5 <= a.hours <= 48:
        p.error('--hours must be between 0.5 and 48')
    if a.run:
        expected = f'AUTHORIZE PILOT {a.hours:.2f}H'
        if a.confirm != expected:
            raise SystemExit(f'Confirmation must be exactly: {expected}')
        return supervise(a.hours, a.max_episodes, a.preflight_only, a.verify)
    return worker(a.hours, a.max_episodes, a.preflight_only, a.verify)


if __name__ == '__main__':
    try:
        main()
    except BaseException as exc:
        print(f'{type(exc).__name__}: {exc}', flush=True)
        raise SystemExit(2)
