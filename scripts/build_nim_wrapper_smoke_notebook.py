"""Build a guarded, single-episode notebook using the existing private assets."""
import ast
import base64
import hashlib
import io
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def build():
    original = json.loads((ROOT / 'notebooks/decept_re_nim_rich_validation.ipynb').read_bytes())
    payload = {}
    for cell in original['cells']:
        if cell['cell_type'] == 'code':
            for node in ast.parse(''.join(cell['source'])).body:
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name) and target.id in ('SOURCE_B64', 'ASSET_MANIFEST'):
                            payload[target.id] = ast.literal_eval(node.value)
    old = base64.b64decode(payload['SOURCE_B64'], validate=True)
    settings = json.loads((ROOT / 'configs/nim_kaggle_rich_validation.json').read_bytes())
    settings.update(version='nim-kaggle-wrapper-smoke-v1', batch_seconds=7200,
        max_requests=40, max_api_tokens=400000, runner='decept_re.kaggle.wrapper_smoke',
        output='data/nim-kaggle-wrapper-smoke-v1')
    settings['profiles'] = [p for p in settings['profiles'] if p['id'] == 'ultra-high']
    settings['fresh_tasks'] = settings['fresh_tasks'][:1]
    replacements = {
        'src/decept_re/kaggle/wrapper_smoke.py': (ROOT / 'src/decept_re/kaggle/wrapper_smoke.py').read_bytes(),
        'src/decept_re/kaggle/rich_validation.py': (ROOT / 'src/decept_re/kaggle/rich_validation.py').read_bytes(),
        'src/decept_re/harness/linux_vm.py': (ROOT / 'src/decept_re/harness/linux_vm.py').read_bytes(),
        'configs/nim_kaggle_wrapper_smoke.json': json.dumps(settings, indent=2).encode(),
    }
    blob = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(old)) as prior, zipfile.ZipFile(blob, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name in prior.namelist():
            if name not in replacements:
                archive.writestr(name, prior.read(name))
        for name, content in replacements.items():
            archive.writestr(name, content)
        archive.writestr('SMOKE_BUILD_PROVENANCE.json', json.dumps({
            'original_source_sha256': hashlib.sha256(old).hexdigest(),
            'overlays': {name: hashlib.sha256(data).hexdigest() for name, data in replacements.items()}}))
    source = blob.getvalue()
    bootstrap = (ROOT / 'scripts/nim_rich_kaggle_bootstrap.py').read_text()
    bootstrap = bootstrap.replace('configs/nim_kaggle_rich_validation.json', 'configs/nim_kaggle_wrapper_smoke.json')
    bootstrap = bootstrap.replace('from decept_re.kaggle.rich_validation import run as validate',
        'from decept_re.kaggle.wrapper_smoke import run as validate')
    bootstrap = bootstrap.replace('"episodes": 12', '"episodes": 1')
    bootstrap = bootstrap.replace('out = root / settings["output"]', '''# Fresh invocation identity prevents incompatible checkpoint reuse.
    from datetime import datetime, timezone
    settings["output"] += "-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    config.write_text(json.dumps(settings, indent=2))
    out = root / settings["output"]''')
    bootstrap = bootstrap.replace('nim-rich-validation-results.zip', 'nim-wrapper-smoke-results.zip')
    bootstrap_bytes = bootstrap.encode()
    values = {'SOURCE_B64': base64.b64encode(source).decode(), 'SOURCE_SHA': hashlib.sha256(source).hexdigest(),
        'BOOTSTRAP_B64': base64.b64encode(bootstrap_bytes).decode(),
        'BOOTSTRAP_SHA': hashlib.sha256(bootstrap_bytes).hexdigest(), 'ASSET_MANIFEST': payload['ASSET_MANIFEST']}
    code = '''APPROVE_RUN = False
REQUESTS_AVAILABLE = 40  # Whole smoke run cap; not RPM or verified account entitlement.
'''+ '\n'.join(f'{key} = {value!r}' for key, value in values.items()) + '''
import base64, hashlib, json
if not APPROVE_RUN:
    print('Ready: enable NVIDIA_KEY in Kaggle Secrets, set APPROVE_RUN=True, then Save Version / Run All. One Ultra high episode after the fresh actual-wrapper gate.', flush=True)
else:
    if type(REQUESTS_AVAILABLE) is not int or REQUESTS_AVAILABLE < 1:
        raise ValueError('Enter a positive request cap')
    from kaggle_secrets import UserSecretsClient
    _key = UserSecretsClient().get_secret('NVIDIA_KEY')
    if not _key or not _key.strip():
        raise RuntimeError('Enable NVIDIA_KEY; no setup or inference started')
    _key = None  # Runner reads the secret directly; never embed it in source or guest.
    source = base64.b64decode(SOURCE_B64, validate=True)
    bootstrap = base64.b64decode(BOOTSTRAP_B64, validate=True)
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA or hashlib.sha256(bootstrap).hexdigest() != BOOTSTRAP_SHA:
        raise ValueError('Authenticated payload mismatch')
    namespace = {'__name__': 'nim_wrapper_smoke_bootstrap'}
    exec(compile(bootstrap, 'nim_wrapper_smoke_bootstrap.py', 'exec'), namespace)
    namespace['run'](source, ASSET_MANIFEST, requests_available=REQUESTS_AVAILABLE)
'''
    compile(code, '<smoke notebook>', 'exec')
    compile(bootstrap, '<smoke bootstrap>', 'exec')
    notebook = {'nbformat': 4, 'nbformat_minor': 5, 'metadata': {
        'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'}}, 'cells': [
        {'id': 'instructions', 'cell_type': 'markdown', 'metadata': {}, 'source': [
            '# Fresh wrapper gate and one private-scored model episode\n',
            'Existing private dataset attached. Internet ON for setup and NIM; accelerator None.\n',
            'Ultra high, easy-fresh-001; richer prompt v2 and offline fresh Linux guests.\n',
            'No Java downgrade or memory increase. Gate executes the actual ghidra-decompile wrapper.\n',
            'Gate failure stops before provider calls. Independent oracle and positive controls remain mandatory.\n',
            'Logs show startup, tool completion, compact model/tool previews, usage, termination and score.\n',
            'Allow about 45–100 minutes; overall allowance 2 hours excluding package setup.\n',
            'Set APPROVE_RUN=True and enable NVIDIA_KEY, then Save Version / Run All.\n']},
        {'id': 'run', 'cell_type': 'code', 'metadata': {}, 'source': code.splitlines(keepends=True),
            'outputs': [], 'execution_count': None}]}
    path = ROOT / 'notebooks/decept_re_nim_wrapper_smoke.ipynb'
    path.write_text(json.dumps(notebook, indent=1), encoding='utf-8')
    print(json.dumps({'notebook': str(path), 'episodes': 1, 'profile': 'ultra-high', 'guarded': True}))


if __name__ == '__main__':
    build()
