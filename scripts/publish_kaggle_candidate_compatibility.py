"""Publish a guarded notebook only; never create or upload a dataset."""
import ast
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
STAGING = ROOT / 'data/kaggle-candidate-publication'
NOTEBOOK = ROOT / 'notebooks/decept_re_local_gpu_candidate_compatibility.ipynb'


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
    expected = {p.name: p.stat().st_size for p in
                (ROOT / 'data/nim-rich-kaggle-publication/assets').iterdir()
                if p.name != 'dataset-metadata.json'}
    inventory = api.dataset_list_files(reference, page_size=100)
    if (inventory.next_page_token or inventory.error_message or
            {f.name: f.total_bytes for f in inventory.dataset_files} != expected):
        raise ValueError('Existing dataset inventory mismatch; no upload attempted')
    print(json.dumps({'action': 'PUBLISHING_GUARDED_NOTEBOOK', 'asset_upload': False}), flush=True)
    result = api.kernels_push(str(STAGING), timeout=180)
    if getattr(result, 'error', None):
        raise RuntimeError('Guarded notebook publication rejected')
    receipt = {'status': 'deployed', 'url': 'https://www.kaggle.com/code/' +
               result.ref.removeprefix('/code/').strip('/'), 'asset_upload': False,
               'inference_enabled': False, 'publication_gpu': False,
               'run_gpu': 'T4x2 selected by user', 'maximum_runtime_seconds': 18000}
    (STAGING / 'DEPLOYMENT.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt), flush=True)


def main():
    if sys.argv[1:] == ['--child']:
        return child()
    from decept_re.env import load_credentials
    from decept_re.kaggle.launcher import child_environment, verify_identity
    from publish_nim_rich_assets import safe_progress_line, cleanup_child
    cells = json.loads(NOTEBOOK.read_bytes())['cells']
    guards = [node.value.value for cell in cells if cell['cell_type'] == 'code'
              for node in ast.parse(''.join(cell['source'])).body
              if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
              and any(isinstance(t, ast.Name) and t.id == 'APPROVE_RUN' for t in node.targets)]
    if guards != [False] or NOTEBOOK.stat().st_size > 1_000_000:
        raise ValueError('Notebook requires one disabled guard and a bounded source payload')
    credentials = load_credentials(ROOT / '.env')
    username = verify_identity(credentials, 30)
    if username != 'zalzalakhan':
        raise ValueError('Existing dataset mount is pinned to the project account')
    STAGING.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(NOTEBOOK, STAGING / NOTEBOOK.name)
    metadata = {'id': username + '/decept-re-local-candidate-compatibility',
                'title': 'Decept RE local candidate compatibility', 'code_file': NOTEBOOK.name,
                'language': 'python', 'kernel_type': 'notebook', 'is_private': True,
                'enable_gpu': False, 'enable_tpu': False, 'enable_internet': True,
                'dataset_sources': [username + '/decept-re-rich-validation-assets-v1'],
                'kernel_sources': [], 'competition_sources': []}
    (STAGING / 'kernel-metadata.json').write_text(json.dumps(metadata, indent=2))
    with tempfile.TemporaryDirectory(prefix='candidate-publish-auth-') as temporary_home:
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--child'],
                                   env=child_environment(credentials, temporary_home), cwd=ROOT,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding='utf-8', errors='replace')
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
                          'http_status': getattr(getattr(error, 'response', None), 'status_code', None)}),
              flush=True)
        raise SystemExit(1) from None
