"""Create a self-contained, guarded CPU-only Kaggle notebook; no API calls."""
import base64
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build():
    bundle = (ROOT / 'notebooks/qwen14-portable-bundle.zip').read_bytes()
    adapter = (ROOT / 'scripts/nim_b0_client.py').read_bytes()
    runner = (ROOT / 'scripts/nim_b0_runner.py').read_bytes()
    overlay = json.dumps({
        name: base64.b64encode((ROOT / name).read_bytes()).decode()
        for name in ('src/decept_re/harness/agent.py', 'src/decept_re/harness/feedback.py',
                     'src/decept_re/llm/local.py')
    }, sort_keys=True).encode()
    public = (ROOT / 'notebooks/nim-public-baselines.zip').read_bytes()
    code = '''# Add and enable the Kaggle Secret NVIDIA_KEY, then set this True.
# Settings: Internet ON, Accelerator NONE. No input datasets required.
APPROVE_RUN = False

import base64
import hashlib
import json
from pathlib import Path

if APPROVE_RUN is not True:
    status = {"status": "waiting_for_user", "next": "Add NVIDIA_KEY in Add-ons > Secrets, enable it, set APPROVE_RUN=True and run this cell.", "gpu_required": False, "estimate": "15–25 minutes, 30-minute diagnostic budget", "api_calls": 0}
    Path("/kaggle/working/READY_TO_RUN.json").write_text(json.dumps(status, indent=2))
    print(json.dumps(status, indent=2))
else:
    try:
        from kaggle_secrets import UserSecretsClient
        _nim_key = UserSecretsClient().get_secret("NVIDIA_KEY")
        if not _nim_key or not _nim_key.strip():
            raise ValueError()
    except Exception:
        raise RuntimeError("Add and enable NVIDIA_KEY in this notebook's Kaggle Secrets, then rerun. No API calls or setup started.") from None
    _bundle = base64.b64decode(BUNDLE_B64, validate=True)
    _adapter = base64.b64decode(ADAPTER_B64, validate=True)
    _runner = base64.b64decode(RUNNER_B64, validate=True)
    _overlay = base64.b64decode(OVERLAY_B64, validate=True)
    _public = base64.b64decode(PUBLIC_B64, validate=True)
    for _blob, _expected in ((_bundle, BUNDLE_SHA), (_adapter, ADAPTER_SHA), (_runner, RUNNER_SHA), (_overlay, OVERLAY_SHA), (_public, PUBLIC_SHA)):
        if hashlib.sha256(_blob).hexdigest() != _expected:
            raise RuntimeError("Embedded notebook payload checksum mismatch")
    _space = {"__name__": "nim_b0_runner", "RUNNER_TEXT": _runner.decode()}
    exec(compile(_runner, "nim_b0_runner.py", "exec"), _space)
    try:
        _space["run"](_bundle, _adapter.decode(), _nim_key, _overlay, _public)
    finally:
        _nim_key = None
'''
    constants = '\n'.join(
        f'{name}_B64 = {base64.b64encode(blob).decode()!r}\n{name}_SHA = {hashlib.sha256(blob).hexdigest()!r}'
        for name, blob in [('BUNDLE', bundle), ('ADAPTER', adapter), ('RUNNER', runner), ('OVERLAY', overlay), ('PUBLIC', public)]
    )
    # Put payload definitions before execution, leaving approval at the top.
    code = code.replace('import base64\n', constants + '\n\nimport base64\n', 1)
    notebook = {
        'nbformat': 4, 'nbformat_minor': 5,
        'metadata': {'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'},
                     'language_info': {'name': 'python', 'version': '3.13.0'}},
        'cells': [
            {'cell_type': 'markdown', 'id': 'instructions', 'metadata': {}, 'source': [
                '# Nemotron Super: two isolated baseline programs\n',
                'Add and enable **NVIDIA_KEY** in **Add-ons → Secrets**. Keep **Internet ON**, **Accelerator None**.\n',
                'Set **APPROVE_RUN = True** at the top of the code cell and run it. No datasets or model downloads are needed.\n',
                '**Estimate:** 15–25 minutes; 30-minute diagnostic budget. Endpoint delays can stop the test early.\n',
                'The notebook first checks API format/feedback and token accounting, then fresh QEMU isolation and exact binary hashes.\n',
                'It attempts the same two B0 targets, with 24 turns, 300 seconds and 49,152 cumulative tokens per episode.\n',
                'This is a non-thinking profile with at most 1,024 generated tokens per request. A failed test does not rule out thinking profiles or other models.\n',
                'Version 2 explicitly withholds binary/control-byte tool output from text history. Original tool evidence and exact public binaries are saved.\n',
                'Offline binary-feedback checks and a real two-turn API probe run before tasks. Complete oldest turns may be removed to fit the byte-based admission estimate; every removal and original history is saved.\n',
                'Exact remote tokenization remains unavailable. Estimates are labelled separately from provider usage; adapter/guard stops are excluded from model failure scoring.\n',
                'Progress and raw request/response records are saved throughout. Download **nim-b0-results.zip** from the printed output folder after completion or failure.\n',
                'Two targets give diagnostic evidence only; the study remains unfrozen.\n',
                'Provider documentation: https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-super-120b-a12b-infer\n',
            ]},
            {'cell_type': 'code', 'id': 'guarded-test', 'metadata': {}, 'execution_count': None, 'outputs': [], 'source': code.splitlines(keepends=True)},
        ],
    }
    path = ROOT / 'notebooks/decept_re_nim_super_b0.ipynb'
    path.write_text(json.dumps(notebook, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'notebook': str(path), 'bytes': path.stat().st_size, 'cpu_only': True, 'default': 'waiting_for_user'}))
    return path


if __name__ == '__main__':
    build()
