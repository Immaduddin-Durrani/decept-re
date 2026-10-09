"""Upload the private CPU notebook with its inference gate disabled; no polling."""
import ast
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))


def upload_child(staging):
    from kaggle import api
    result = api.kernels_push(str(staging), timeout=180)
    if getattr(result, 'error', None):
        raise RuntimeError('Kaggle rejected notebook deployment')
    reference = result.ref.removeprefix('/code/').strip('/')
    print(json.dumps({'kernel': reference, 'url': 'https://www.kaggle.com/code/'+reference,
                      'gpu':False, 'inference_enabled':False, 'monitoring':False}))


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--upload-child':
        upload_child(Path(sys.argv[2]))
        return
    from decept_re.env import load_credentials
    from decept_re.kaggle.launcher import child_environment, verify_identity
    credentials = load_credentials(ROOT / '.env')
    username = verify_identity(credentials, 30)
    notebook_path = ROOT / 'notebooks/decept_re_nim_super_b0.ipynb'
    notebook = json.loads(notebook_path.read_bytes())
    code = ''.join(next(c for c in notebook['cells'] if c['cell_type']=='code')['source'])
    assignments = [n for n in ast.parse(code).body if isinstance(n,ast.Assign)
                   and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='APPROVE_RUN']
    if len(assignments)!=1 or not isinstance(assignments[0].value,ast.Constant) or assignments[0].value.value is not False:
        raise RuntimeError('Deployment requires APPROVE_RUN=False; no inference launch allowed')
    staging = ROOT / 'data/nim-super-b0-deployment'
    staging.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(notebook_path, staging / notebook_path.name)
    metadata = {'id':username+'/decept-re-nemotron-super-b0-capability-check', 'title':'Decept RE Nemotron Super B0 capability check',
                'code_file':notebook_path.name, 'language':'python', 'kernel_type':'notebook',
                'is_private':True, 'enable_gpu':False, 'enable_tpu':False, 'enable_internet':True,
                'dataset_sources':[], 'kernel_sources':[], 'competition_sources':[]}
    (staging / 'kernel-metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
    with tempfile.TemporaryDirectory(prefix='nim-kaggle-credential-home-') as empty_home:
        result = subprocess.run([sys.executable,str(Path(__file__).resolve()),'--upload-child',str(staging)],
                                env=child_environment(credentials,empty_home),capture_output=True,text=True,timeout=120)
    for value in (result.stdout,result.stderr):
        print(value.replace(credentials.token,'[REDACTED]'),end='')
    if result.returncode:
        raise RuntimeError('Deployment failed; no monitoring performed')
    (staging/'DEPLOYMENT_RESPONSE.txt').write_text(result.stdout.replace(credentials.token,'[REDACTED]'))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # Avoid upstream exceptions that can contain authentication material.
        print(json.dumps({'status':'failed','error_type':type(error).__name__,
                          'error':'Notebook deployment failed; safe child output above, no polling performed.'}))
        raise SystemExit(1) from None
