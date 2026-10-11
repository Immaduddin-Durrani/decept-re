"""Publish only the guarded notebook; reuse the existing private dataset."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
STAGING = ROOT / 'data/nim-wrapper-smoke-publication'


def child():
    from kaggle import api
    from kaggle.api.kaggle_api_extended import ApiGetDatasetRequest
    metadata = json.loads((STAGING / 'kernel-metadata.json').read_bytes())
    reference = metadata['dataset_sources'][0]
    request = ApiGetDatasetRequest()
    request.owner_slug, request.dataset_slug = reference.split('/')
    with api.build_kaggle_client() as client:
        dataset = client.datasets.dataset_api_client.get_dataset(request)
    if dataset.is_private is not True:
        raise ValueError('Existing asset dataset must remain private')
    print(json.dumps({'action': 'PUBLISHING_NOTEBOOK', 'dataset': reference,
        'asset_upload': False}), flush=True)
    result = api.kernels_push(str(STAGING), timeout=180)
    if getattr(result, 'error', None):
        raise RuntimeError('Notebook publication rejected')
    url = 'https://www.kaggle.com/code/' + result.ref.removeprefix('/code/').strip('/')
    receipt = {'status': 'deployed', 'url': url, 'inference_enabled': False, 'dataset': reference}
    (ROOT / 'data/nim-wrapper-smoke-deployment.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt), flush=True)


def main():
    if sys.argv[1:] == ['--child']:
        return child()
    import ast
    import shutil
    from decept_re.env import load_credentials
    from decept_re.kaggle.launcher import child_environment, verify_identity
    from publish_nim_rich_assets import safe_progress_line, cleanup_child
    credentials = load_credentials(ROOT / '.env')
    username = verify_identity(credentials, 30)
    notebook = ROOT / 'notebooks/decept_re_nim_wrapper_smoke.ipynb'
    data = json.loads(notebook.read_bytes())
    approvals = [node.value.value for cell in data['cells'] if cell['cell_type'] == 'code'
        for node in ast.parse(''.join(cell['source'])).body if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == 'APPROVE_RUN' for t in node.targets)
        and isinstance(node.value, ast.Constant)]
    if approvals != [False]:
        raise ValueError('Publish with the run guard disabled')
    STAGING.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(notebook, STAGING / notebook.name)
    metadata = {'id': username + '/decept-re-nim-wrapper-and-single-episode',
        'title': 'Decept RE NIM wrapper and single episode', 'code_file': notebook.name,
        'language': 'python', 'kernel_type': 'notebook', 'is_private': True,
        'enable_gpu': False, 'enable_tpu': False, 'enable_internet': True,
        'dataset_sources': [username + '/decept-re-rich-validation-assets-v1'],
        'kernel_sources': [], 'competition_sources': []}
    (STAGING / 'kernel-metadata.json').write_text(json.dumps(metadata, indent=2))
    with tempfile.TemporaryDirectory(prefix='nim-smoke-auth-') as home:
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--child'],
            env=child_environment(credentials, home), cwd=ROOT, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
        try:
            for line in process.stdout:
                print(safe_progress_line(line, credentials.token), end='', flush=True)
            if process.wait():
                raise RuntimeError('Publication failed; see safe status above')
        finally:
            cleanup_child(process)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(json.dumps({'status': 'publication_failed', 'error_type': type(error).__name__,
            'http_status': getattr(getattr(error, 'response', None), 'status_code', None)}), flush=True)
        raise SystemExit(1) from None
