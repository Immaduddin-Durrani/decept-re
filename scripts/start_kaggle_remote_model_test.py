"""User-started private GPU connectivity test. Never retry an ambiguous upload."""

import argparse
import ast
import hashlib
import json
import math
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
REF = 'zalzalakhan/decept-re-remote-t4-message-test'
URL = 'https://www.kaggle.com/code/' + REF


class LogFeed:
    """Read Kaggle's live SSE feed; completed output alone cannot reveal READY in time."""
    def __init__(self, api):
        self.items = queue.SimpleQueue()
        self.stop = threading.Event()
        self.log = ''
        def collect():
            while not self.stop.is_set():
                try:
                    for item in api.kernels_logs_stream(REF):
                        if self.stop.is_set():
                            return
                        data = item.get('data', '')
                        if data:
                            self.items.put(data + ('' if data.endswith('\n') else '\n'))
                except Exception as error:
                    self.items.put(error)
                # A just-published session can initially expose the previous session's completed log.
                self.stop.wait(5)
        threading.Thread(target=collect, daemon=True).start()

    def read(self):
        while True:
            try:
                item = self.items.get_nowait()
            except queue.Empty:
                return self.log
            if isinstance(item, Exception):
                raise item
            self.log += item
            if len(self.log) > 8 * 1024 * 1024:
                raise ValueError('Live log exceeded the bounded test limit')


def prepare_notebook(nb, quota, run_id):
    """Edit only launch constants in a run copy; preserve the guarded original."""
    if not math.isfinite(quota) or quota < 2.5:
        raise ValueError('Need at least 2.5 available GPU hours: 90-minute cap plus one-hour safety.')
    values = {'APPROVE_RUN': True, 'QUOTA_HOURS_REMAINING': quota,
              'RESET_TEAM_CHECKS_WAIVED': True}
    found = set()
    for cell in nb['cells']:
        if cell['cell_type'] != 'code':
            continue
        lines = ''.join(cell['source']).splitlines(keepends=True)
        for node in ast.parse(''.join(lines)).body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                name = node.targets[0].id
                if name in values:
                    if name in found:
                        raise ValueError('Duplicate notebook launch guard')
                    found.add(name)
                    lines[node.lineno - 1:node.end_lineno] = [f'{name} = {values[name]!r}\n']
        # Unique marker prevents a previous run's READY URL being used.
        cell['source'] = [f"print('AUTOMATION_RUN_ID=' + {run_id!r}, flush=True)\n"] + lines
        compile(''.join(cell['source']), '<run-copy>', 'exec')
        cell['outputs'] = []
        cell['execution_count'] = None
    if found != set(values):
        raise ValueError('Notebook launch guards missing')
    return nb


def notebook_lines(log, run_id):
    marker = 'AUTOMATION_RUN_ID=' + run_id
    if marker not in log:
        return []
    return log.split(marker, 1)[1].splitlines()


def check_archive(path, event):
    checksum = path.with_suffix('.zip.sha256')
    if not checksum.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != checksum.read_text().strip():
        raise ValueError('Downloaded result archive checksum missing or mismatched')
    with zipfile.ZipFile(path) as archive:
        summary = json.loads(archive.read('SUMMARY.json'))
        if 'FAILURE.json' in archive.namelist():
            failure = json.loads(archive.read('FAILURE.json'))
            event('KAGGLE_ERROR_DETAIL', error_type=failure.get('error_type'),
                  error=failure.get('traceback', '')[-1500:])
        if summary.get('status') != 'stopped' or summary.get('stop_reason') != 'authenticated_shutdown':
            raise RuntimeError('Notebook did not confirm authenticated shutdown; inspect downloaded SUMMARY/FAILURE.')
    return summary


def workflow(api, out, quota, run_id, event):
    subprocess.run([sys.executable, str(ROOT / 'scripts/build_kaggle_remote_t4_test.py')],
                   cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    nb = prepare_notebook(json.loads((ROOT / 'notebooks/decept_re_remote_t4_message_test.ipynb').read_bytes()), quota, run_id)
    (out / 'run.ipynb').write_text(json.dumps(nb), encoding='utf-8')
    metadata = {'id': REF, 'title': 'Decept RE remote T4 message test', 'code_file': 'run.ipynb',
                'language': 'python', 'kernel_type': 'notebook', 'is_private': True,
                'enable_gpu': True, 'enable_tpu': False, 'enable_internet': True,
                'machine_shape': 'NvidiaTeslaT4', 'dataset_sources': [],
                'competition_sources': [], 'kernel_sources': []}
    (out / 'kernel-metadata.json').write_text(json.dumps(metadata, indent=2))
    event('NOTEBOOK_PREPARED', model='ibm-granite/granite-4.2-8b', accelerator='T4x2',
          quota_hours=quota, runtime_cap_s=5400, reset_team_checks='previous user waiver retained')
    current = api.kernels_status(REF)
    current_state = str(getattr(current, 'status', 'unknown')).lower().rsplit('.', 1)[-1]
    if current_state not in {'complete', 'error', 'cancel_acknowledged'}:
        raise RuntimeError('Notebook already active or status unknown (' + current_state + '); no upload started.')
    event('NOTEBOOK_UPLOADING', url=URL)
    receipt = api.kernels_push(str(out), timeout=5400, acc='NvidiaTeslaT4')
    if getattr(receipt, 'error', None):
        raise RuntimeError('Kaggle rejected upload: ' + str(receipt.error))
    (out / 'DEPLOYMENT.json').write_text(json.dumps({'url': URL, 'run_id': run_id, 'gpu': 'T4x2'}))
    event('NOTEBOOK_UPLOADED', url=URL)
    event('NOTEBOOK_DEPLOYING', note='Waiting for this run; Kaggle may queue GPU allocation.')
    feed = LogFeed(api)
    seen = set()
    remote_url = None
    client_done = False
    passed = False
    deployed = False
    deadline = time.monotonic() + 6600
    failures = 0
    last_wait = 0
    while time.monotonic() < deadline:
        try:
            log = feed.read()
            failures = 0
        except Exception as error:
            failures += 1
            event('LOG_FETCH_RETRY', error_type=type(error).__name__, error=str(error)[:500], attempt=failures)
            if failures >= 6:
                raise RuntimeError('Six log retrieval attempts failed; check the notebook link. GPU caps remain active.') from error
            time.sleep(min(5 * failures, 30))
            continue
        lines = notebook_lines(log, run_id)
        if lines and not deployed:
            deployed = True
            event('NOTEBOOK_DEPLOYED', run_id=run_id)
        for line in lines:
            if line in seen:
                continue
            seen.add(line)
            # Keep console compact; full current-session log is saved separately.
            match = re.search(r'\d+s \| ([A-Z_]+) \| (\{.*\})', line)
            if match:
                stage, raw = match.groups()
                try:
                    details = json.loads(raw)
                except ValueError:
                    continue
                event('KAGGLE_' + stage, **details)
                if stage == 'READY':
                    candidate = details.get('url', '')
                    if re.fullmatch(r'https://[a-z0-9-]+\.trycloudflare\.com', candidate):
                        remote_url = candidate
        (out / 'KAGGLE_LOG.txt').write_text('\n'.join(lines), encoding='utf-8')
        if remote_url and not client_done:
            client_done = True  # Never repeat an uncertain model request with a new ID.
            event('MODEL_READY', url=remote_url, model='ibm-granite/granite-4.2-8b')
            event('WINDOWS_TEST_STARTING', note='One message, then authenticated shutdown.')
            process = subprocess.run([sys.executable, '-u', str(ROOT / 'scripts/test_kaggle_remote_model.py'),
                                      '--url', remote_url, '--env-file', str(ROOT / '.env'),
                                      '--output', str(out / 'client')], cwd=ROOT, timeout=300)
            passed = process.returncode == 0
            event('WINDOWS_TEST_FINISHED', passed=passed, note='Waiting for notebook process cleanup and batch completion.')
        if time.monotonic() - last_wait >= 30:
            status = api.kernels_status(REF)
            state = str(getattr(status, 'status', 'unknown')).lower().rsplit('.', 1)[-1]
            event('NOTEBOOK_STATUS', status=state, this_run_started=deployed,
                  error=getattr(status, 'failure_message', '')[:600])
            last_wait = time.monotonic()
            # Status refers to latest session; act on terminal state only after our marker.
            if deployed and state in {'complete', 'error', 'cancel_acknowledged'}:
                event('NOTEBOOK_STOPPED', status=state)
                event('RESULTS_DOWNLOADING')
                api.kernels_output(REF, str(out / 'kaggle'),
                    file_pattern=r'remote-t4-test-results\.zip(?:\.sha256)?$', force=True, quiet=True)
                archives = list((out / 'kaggle').rglob('remote-t4-test-results.zip'))
                if not archives:
                    raise RuntimeError('Notebook stopped but its results archive was not retrieved; inspect saved Kaggle logs.')
                event('RESULTS_DOWNLOADED', path=str(archives[0]))
                summary = check_archive(archives[0], event)
                if not passed or state != 'complete':
                    raise RuntimeError('Communication/shutdown or notebook completion failed; see client result and Kaggle log.')
                feed.stop.set()
                return {'passed': True, 'notebook_completed': True, 'url': URL, 'run_id': run_id,
                        'remote_summary': summary}
        time.sleep(5)
    raise TimeoutError('Automation deadline reached. Notebook hard/idle shutdown caps remain active; check its link.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--quota-hours', required=True, type=float)
    parser.add_argument('--child', type=Path)
    args = parser.parse_args()
    if not math.isfinite(args.quota_hours) or args.quota_hours < 2.5:
        parser.error('Need at least 2.5 fresh available GPU hours; no upload started.')
    if args.child:
        from kaggle import api
        from dotenv import dotenv_values
        secrets = [v for k, v in dotenv_values(ROOT / '.env', encoding='utf-8-sig', interpolate=False).items()
                   if v and any(word in k.upper() for word in ('TOKEN', 'SECRET', 'PASSWORD', 'API_KEY'))]
        def redact(raw):
            for secret in sorted(secrets, key=len, reverse=True):
                raw = raw.replace(secret, '[REDACTED]')
            return raw
        started = time.monotonic()
        def event(stage, **details):
            row = {'elapsed_s': round(time.monotonic() - started, 1), 'stage': stage, **details}
            raw = redact(json.dumps(row))
            with (args.child / 'PROGRESS.jsonl').open('a', encoding='utf-8') as stream:
                stream.write(raw + '\n')
            safe = json.loads(raw)
            print(f"{safe.pop('elapsed_s'):.0f}s | {safe.pop('stage')} | " + json.dumps(safe), flush=True)
        try:
            result = workflow(api, args.child, args.quota_hours, args.child.name, event)
        except BaseException as error:
            result = {'passed': False, 'error_type': type(error).__name__, 'error': str(error)[:1000]}
            event('ERROR', **result, notebook_url=URL,
                  fallback='If serving started, idle shutdown is 15min; total runtime cap is 90min. Do not blindly retry upload.')
        (args.child / 'RESULT.json').write_text(redact(json.dumps(result, indent=2)))
        event('RESULTS_SAVED', path=str(args.child), passed=result['passed'])
        return 0 if result['passed'] else 1
    from decept_re.env import load_credentials
    from decept_re.kaggle.launcher import child_environment, verify_identity
    from publish_nim_rich_assets import cleanup_child, safe_progress_line
    credentials = load_credentials(ROOT / '.env')
    print('0s | VERIFYING_ACCOUNT | {}', flush=True)
    if verify_identity(credentials, 30) != 'zalzalakhan':
        raise ValueError('Project account mismatch')
    out = ROOT / 'data/remote-t4-automation' / uuid.uuid4().hex
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix='remote-t4-auth-') as auth_dir:
        process = subprocess.Popen([sys.executable, '-u', str(Path(__file__).resolve()),
                                   '--quota-hours', str(args.quota_hours), '--child', str(out)],
                                  cwd=ROOT, env=child_environment(credentials, auth_dir),
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding='utf-8', errors='replace')
        try:
            for line in process.stdout:
                print(safe_progress_line(line, credentials.token), end='', flush=True)
            return process.wait()
        finally:
            cleanup_child(process)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt) as error:
        # Authentication errors are sanitized by the shared identity helper.
        print('ERROR | ' + json.dumps({'error_type': type(error).__name__,
              'error': str(error)[:500] if isinstance(error, (ValueError, KeyboardInterrupt)) else 'Launcher failed; inspect saved progress and notebook.'}), flush=True)
        raise SystemExit(1) from None
