"""Authenticated standard-library bootstrap; no hosted calls without approval."""

import base64
import hashlib
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile


OVERLAY_FILES = {
    'src/decept_re/schemas.py', 'src/decept_re/harness/agent.py',
    'src/decept_re/harness/feedback.py', 'src/decept_re/harness/tools.py',
    'src/decept_re/harness/references.py', 'src/decept_re/llm/local.py',
    'src/decept_re/kaggle/vm_s4_probe.py', 'src/decept_re/kaggle/nim_matrix.py',
    'configs/nim_matrix.json', 'configs/nim_matrix_models.json',
    'configs/kaggle_vm_s4.json', 'scripts/nim_b0_client.py', 'scripts/nim_token_counter.py',
}


def restore_source(bundle_blob, overlay_blob, destination):
    with zipfile.ZipFile(io.BytesIO(bundle_blob)) as bundle:
        baseline = json.loads(bundle.read('baseline_config.json'))
        expected = json.loads(bundle.read('baseline_checksums.json'))
        source_blob = bundle.read('source_snapshot.zip')
    if hashlib.sha256(source_blob).hexdigest() != '4c2fc2cffbd74bd9c7736302c7a17a1ccb9662b68211d0b1adc30586b6307e9b':
        raise ValueError('Pinned source archive mismatch')
    with zipfile.ZipFile(io.BytesIO(source_blob)) as archive:
        checks = json.loads(archive.read('CODE_CHECKSUMS.json'))
        for name in archive.namelist():
            path = destination/name
            if not path.resolve().is_relative_to(destination.resolve()) or '\\' in name or ':' in name:
                raise ValueError('Unsafe source archive member')
            content = archive.read(name)
            if name in checks and hashlib.sha256(content).hexdigest() != checks[name]:
                raise ValueError('Source member checksum mismatch')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
    overlay = json.loads(overlay_blob)
    if set(overlay) != OVERLAY_FILES:
        raise ValueError('Matrix requires exact allowlisted source overlay')
    for name, encoded in overlay.items():
        path = destination/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(encoded, validate=True))
    return baseline, expected


def restore_completed(archive_path, expected_sha, out, identity, manifest):
    """No arbitrary extraction: restore validated rows + bounded original evidence."""
    from decept_re.kaggle.nim_matrix import checked_resume_rows
    from decept_re.orchestration.storage import atomic_bytes
    if not expected_sha or len(expected_sha) != 64:
        raise ValueError('Explicit SHA256 required for previous reports ZIP')
    path = Path(archive_path)
    if path.stat().st_size > 32_000_000:
        raise ValueError('Previous reports archive exceeds limit')
    blob = path.read_bytes()
    if hashlib.sha256(blob).hexdigest() != expected_sha:
        raise ValueError('Previous reports archive checksum mismatch')
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        members = archive.infolist()
        if len(members) > 5000 or sum(member.file_size for member in members) > 100_000_000:
            raise ValueError('Previous reports archive expands beyond limit')
        state = json.loads(archive.read('STATE.json'))
        if state['identity'] != identity:
            raise ValueError('Previous matrix identity mismatch')
        results = archive.read('results.jsonl') if 'results.jsonl' in archive.namelist() else b''
        checked_resume_rows(results, manifest)
    if (out/'results.jsonl').exists():
        raise ValueError('Resume cannot overwrite existing local results')
    atomic_bytes(out/'results.jsonl', results)
    atomic_bytes(out/'preserved-parent-reports.zip', blob)
    return state['ledger']


def run(bundle_blob, overlay_blob, key, *, requests_available, tokens_available=None,
        resume_path=None, resume_sha=None):
    started = time.monotonic()
    identity = {'base_source':hashlib.sha256(bundle_blob).hexdigest(),
                'overlay':hashlib.sha256(overlay_blob).hexdigest(),
                'bootstrap':hashlib.sha256(globals()['BOOTSTRAP_TEXT'].encode()).hexdigest()}
    run_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:16]
    out = Path('/kaggle/working')/('nim-matrix-'+run_id)
    out.mkdir(parents=True, exist_ok=True)
    lock = threading.RLock()

    def save(name, value):
        path = out/name
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name+'.pending')
        with lock:
            temporary.write_text(json.dumps(value, indent=2, default=str)+'\n', encoding='utf-8')
            temporary.replace(path)

    def package():
        with lock:
            target = out/'nim-matrix-results.zip'
            temporary = target.with_suffix('.pending')
            with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED) as archive:
                for path in sorted(out.rglob('*')):
                    relative = path.relative_to(out)
                    if (path.is_file() and not path.is_symlink() and path not in (target, temporary)
                            and not {'_source','_dependencies','recovery'}.intersection(relative.parts)
                            and not path.name.endswith('.pending')):
                        archive.write(path, relative.as_posix())
            temporary.replace(target)
        return target

    def event(action, **fields):
        value = {'elapsed_s':round(time.monotonic()-started, 2),'action':action,**fields}
        with lock:
            with (out/'EVENTS.jsonl').open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(value)+'\n')
            print(json.dumps(value), flush=True)

    stop = threading.Event()
    def heartbeat():
        while not stop.wait(30):
            event('RUN_HEARTBEAT')
    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    try:
        if type(requests_available) is not int or requests_available < 1:
            raise ValueError('Choose a positive API call allowance for this run before starting')
        if tokens_available is not None and (type(tokens_available) is not int or tokens_available < 1):
            raise ValueError('Provider token allowance must be positive or unknown')
        if shutil.disk_usage(out).free < 3_000_000_000:
            raise ValueError('Need 3GB free for fresh isolated VM setup')
        source = out/'_source'
        source.mkdir(exist_ok=True)
        baseline, expected = restore_source(bundle_blob, overlay_blob, source)
        suite_data = json.loads((source/'configs/nim_matrix.json').read_bytes())
        registry = json.loads((source/'configs/nim_matrix_models.json').read_bytes())
        deadline = started+suite_data['budget_seconds']
        save('INPUTS.json', {'identity':identity, 'provider_allowance':{'requests':requests_available,
            'tokens':tokens_available, 'confirmed_at':datetime.now(timezone.utc).isoformat()},
            'requested_suite':suite_data,'models':registry,'no_model_weights':True})
        requirements = ['pydantic==2.13.5','pyelftools==0.33','PyYAML==6.0.3',
            'tokenizers==0.22.2','huggingface-hub==0.36.0','filelock==3.20.0','fsspec==2025.10.0',
            'hf-xet==1.2.0','Jinja2==3.1.6','MarkupSafe==3.0.3']
        dependencies = out/'_dependencies'
        installed = subprocess.run([sys.executable,'-m','pip','install','--quiet','--target',str(dependencies),*requirements],
                                   capture_output=True,text=True,timeout=300)
        (out/'DEPENDENCIES.log').write_text(installed.stdout+installed.stderr, encoding='utf-8')
        if installed.returncode:
            raise RuntimeError('Small pinned dependency installation failed')
        for name in list(sys.modules):
            if any(name == prefix or name.startswith(prefix+'.') for prefix in
                   ('decept_re','pydantic','pydantic_core','elftools','yaml','nim_b0_client','nim_token_counter','tokenizers','jinja2','markupsafe')):
                del sys.modules[name]
        sys.path[:0] = [str(dependencies),str(source/'src'),str(source/'scripts')]
        from nim_token_counter import TokenCounter, download_tokenizer
        from decept_re.kaggle.nim_matrix import Suite, cells_for, condition_config, run_matrix
        suite = Suite.model_validate(suite_data)
        suite.validate_plan(registry)
        tokenizers = {}
        # Cache identical checksummed tokenizer members across model profiles.
        cache = {}
        for model in sorted({condition.model for condition in suite.conditions}):
            profile = registry[model]
            proof = profile['tokenizer']
            base = 'https://huggingface.co/'+proof['repository']+'/resolve/'+proof['revision']+'/'
            def fetch(name):
                digest = proof['files'][name]
                if digest not in cache:
                    with urllib.request.urlopen(base+name, timeout=60) as response:
                        cache[digest] = response.read(20_000_001)
                return cache[digest]
            blob = download_tokenizer(json.dumps(proof).encode(), fetch)
            tokenizers[model] = TokenCounter(blob)
            save('TOKENIZER_'+model+'.json', {'provenance':proof,'archive_sha256':hashlib.sha256(blob).hexdigest()})
        cells = [row for condition in suite.conditions for row in cells_for(
            condition_config(baseline, suite, condition, registry, identity), condition, suite)]
        ledger = {'requests':0,'tokens':0,'reasoning':0}
        if resume_path:
            ledger = restore_completed(resume_path, resume_sha, out, identity, cells)
        elif (out/'API_LEDGER.json').exists():
            ledger = json.loads((out/'API_LEDGER.json').read_bytes())
        if set(ledger) != {'requests','tokens','reasoning'} or any(type(v) is not int or v < 0 for v in ledger.values()):
            raise ValueError('Invalid prior usage ledger')
        # New fresh quota adds to already-spent ledger without changing experimental identity.
        suite_data['max_requests'] = min(suite.max_requests, ledger['requests']+requests_available)
        if tokens_available is not None:
            suite_data['max_api_tokens'] = min(suite.max_api_tokens, ledger['tokens']+tokens_available)
        event('MATRIX_STARTED', episodes=len(cells), provider_requests_cap=suite_data['max_requests'],
              all_scope_token_cap=suite_data['max_api_tokens'], budget_seconds=suite.budget_seconds)
        run_matrix(suite_data, registry, baseline, expected, source, tokenizers, out, key,
                   identity, deadline, save, package, event, ledger)
        event('MATRIX_FINISHED')
    except Exception as error:
        # Persist safe failure class, never upstream provider exception bodies.
        save('FAILURE.json', {'error_type':type(error).__name__, 'error':'Stopped; inspect saved gates and API reports.',
                              'identity':identity})
        summary_path = out/'SUMMARY.json'
        summary = json.loads(summary_path.read_bytes()) if summary_path.exists() else {}
        summary.update(status='run_failed',error_type=type(error).__name__,identity=identity)
        if not any(group.get('episodes',0) for group in summary.get('groups',[])):
            summary.update(status='setup_failed',scored_episodes=0)
        manifest_path, state_path = out/'MANIFEST.json', out/'STATE.json'
        if manifest_path.exists():
            completed = set(json.loads(state_path.read_bytes()).get('completed',[])) if state_path.exists() else set()
            summary['pending'] = [row['episode_id'] for row in json.loads(manifest_path.read_bytes())
                                  if row['episode_id'] not in completed]
        save('SUMMARY.json',summary)
        event('RUN_FAILED', error_type=type(error).__name__)
        raise RuntimeError('Matrix stopped; small reports and checkpoints preserved') from None
    finally:
        stop.set()
        thread.join(timeout=1)
        print('Download:',package(),flush=True)
