"""Build guarded compact CPU notebook from authenticated repository modules."""

import ast
import base64
import hashlib
import json
from pathlib import Path

from nim_matrix_bootstrap import OVERLAY_FILES

ROOT = Path(__file__).resolve().parents[1]


def build(*, easy_positive=False):
    bundle = (ROOT/'notebooks/qwen14-portable-bundle.zip').read_bytes()
    contents = {name:(ROOT/name).read_bytes() for name in OVERLAY_FILES}
    if easy_positive:
        contents['configs/nim_matrix.json'] = (ROOT/'configs/nim_easy_positive.json').read_bytes()
    overlay = json.dumps({name:base64.b64encode(contents[name]).decode()
                          for name in sorted(OVERLAY_FILES)}, sort_keys=True).encode()
    bootstrap = (ROOT/'scripts/nim_matrix_bootstrap.py').read_bytes()
    constants = '\n'.join(f'{name}_B64 = {base64.b64encode(blob).decode()!r}\n{name}_SHA = {hashlib.sha256(blob).hexdigest()!r}'
                          for name, blob in [('BUNDLE',bundle),('OVERLAY',overlay),('BOOTSTRAP',bootstrap)])
    code = '''# Enable NVIDIA_KEY in Kaggle Secrets. Internet ON, Accelerator NONE.
APPROVE_RUN = False
REQUESTS_AVAILABLE = None  # Choose the run call cap, e.g. 60 or 320. NOT RPM or a required credit balance.
TOKENS_AVAILABLE = None    # Enter remaining token allowance if known; None means unknown.
RESUME_REPORTS_PATH = None # Optional mounted previous nim-matrix-results.zip.
RESUME_REPORTS_SHA256 = None # Required when resuming a mounted ZIP.

import base64
import hashlib
import json
from pathlib import Path

if APPROVE_RUN is not True:
    status = {"status":"waiting_for_user", "api_calls":0, "gpu_required":False,
        "next":"Enable NVIDIA_KEY, choose REQUESTS_AVAILABLE as the run call cap, then set APPROVE_RUN=True.",
        "estimate":"35–65 minutes; 2-hour scheduling limit including 10-minute reserve"}
    Path('/kaggle/working/MATRIX_READY_TO_RUN.json').write_text(json.dumps(status, indent=2))
    print(json.dumps(status, indent=2))
else:
    if type(REQUESTS_AVAILABLE) is not int or REQUESTS_AVAILABLE < 1:
        raise RuntimeError("Enter a positive API call allowance for this run. No setup or inference started.")
    try:
        from kaggle_secrets import UserSecretsClient
        _key = UserSecretsClient().get_secret('NVIDIA_KEY')
        if not _key or not _key.strip():
            raise ValueError()
    except Exception:
        raise RuntimeError("Enable NVIDIA_KEY in Kaggle Secrets. No setup or inference started.") from None
    try:
        _bundle = base64.b64decode(BUNDLE_B64, validate=True)
        _overlay = base64.b64decode(OVERLAY_B64, validate=True)
        _bootstrap = base64.b64decode(BOOTSTRAP_B64, validate=True)
        for _blob, _digest in ((_bundle,BUNDLE_SHA),(_overlay,OVERLAY_SHA),(_bootstrap,BOOTSTRAP_SHA)):
            if hashlib.sha256(_blob).hexdigest() != _digest:
                raise RuntimeError('Authenticated matrix payload mismatch')
        _space = {'__name__':'nim_matrix_bootstrap','BOOTSTRAP_TEXT':_bootstrap.decode()}
        exec(compile(_bootstrap,'nim_matrix_bootstrap.py','exec'),_space)
        _space['run'](_bundle,_overlay,_key,requests_available=REQUESTS_AVAILABLE,
            tokens_available=TOKENS_AVAILABLE,resume_path=RESUME_REPORTS_PATH,resume_sha=RESUME_REPORTS_SHA256)
    finally:
        _key = None
'''
    code = code.replace('import base64\n',constants+'\n\nimport base64\n',1)
    ast.parse(code)
    notebook = {'nbformat':4,'nbformat_minor':5,
        'metadata':{'kernelspec':{'display_name':'Python 3','language':'python','name':'python3'},'language_info':{'name':'python'}},
        'cells':[{'cell_type':'markdown','id':'matrix-instructions','metadata':{},'source':[
            '# Five-question NIM diagnostic matrix\n',
            'Enable **NVIDIA_KEY** in **Add-ons → Secrets**. Keep **Internet ON**, **Accelerator None**.\n',
            'Choose the run API-call cap in **REQUESTS_AVAILABLE**, such as 60 or 320. This is not RPM or a required credit balance. NVIDIA advertises free unlimited prototyping subject to rate limits; respect your displayed account RPM. Enter a token cap if desired. Set **APPROVE_RUN=True** to start.\n',
            '**Estimate:** 35–65 minutes. **Scheduling limit:** 2 hours including a 10-minute reserve; bounded calls/episodes stop cleanly before the deadline. This is not an external platform kill switch.\n',
            '| Question | Condition | Tasks |\n|---|---|---|\n',
            '| 1: Easier control | Super, reasoning off | One 6-character, single-pass decode task |\n',
            '| 2: Fresh baseline | Super, reasoning off | Both original exact binaries |\n',
            '| 3: Larger candidate | Ultra 550B/A55B, high reasoning | Both original binaries |\n',
            '| 4: Reasoning effect | Super low and high reasoning | Both original binaries, each profile |\n',
            '| 5: Internet effect | Super high, reference tools enabled | Both originals, compared with high/off |\n',
            'Six conditions, **11 fresh episodes**, no inherited budgets. Every episode: **24 turns, 300 agent seconds, 49,152 total tokens, 16,384 context, three submissions**. Generation cap 4,096 for all profiles. Super reasoning budget is 2,048; Ultra currently rejects that parameter, so it is omitted. This profile difference is disclosed; thinking budgets are not identical. This new common cap differs from historical runs; compare within this matrix. Reasoning is charged within completion tokens, never twice.\n',
            'Maximum **320 new/all-run requests and 650,000 all-scope reported tokens**, further limited by your entered allowance. Lower allowance may leave pending episodes for a later session. No API retries or silent model substitution.\n',
            'API/JSON/exact-command/binary-feedback/reasoning-count gates precede expensive VM setup. ALL comparisons must pass preflight; a failed gate leaves tasks pending and skips expensive VM setup. No profile success is presumed. CPU isolation gates remain mandatory.\n',
            'Internet access is **controlled public documentation lookup and page reading**, not general internet search. No extra search key is needed. The binary guest stays offline; only fixed GDB/binutils/Python URLs are fetched by bounded host tools, without credentials.\n',
            'Download **nim-matrix-results.zip** from the printed output folder after completion/failure. It saves condition summaries, exclusions, provider usage/reasoning audits, checkpoints, transcripts, exact public binaries and progress state. Recovery VM assets are separate and excluded from this small ZIP.\n',
            'Rerunning in the same filesystem skips completed exact-identity episodes. Across sessions, attach the previous small results ZIP and enter its mounted path plus SHA256. Completed episodes are recovered; interrupted guests restart because mutable RAM/filesystem restoration is unsupported. Preserve old outputs.\n',
            'One easier control and two original tasks are diagnostic evidence only, not a final model ranking, eligibility screen or deception study. Model access, hosted revision, reasoning/schema compatibility and solving success remain live user-run checks.\n',
        ]},{'cell_type':'code','id':'guarded-matrix','metadata':{},'execution_count':None,'outputs':[],'source':code.splitlines(keepends=True)}]}
    if easy_positive:
        notebook['cells'][0]['source'] = [
            '# NIM easy ELF Linux positive control\n',
            'Enable **NVIDIA_KEY** under Add-ons → Secrets, Internet ON, Accelerator None. Set **REQUESTS_AVAILABLE=60** and **APPROVE_RUN=True**. No inference starts by default.\n',
            '**Estimate:** 15–30 minutes; 30-minute scheduling budget includes a 3-minute reserve. CPU-only, at most 60 API calls and 150,000 reported tokens. No retries or monitoring by the agent.\n',
            'First validate hosted Super low/high JSON, binary-feedback transport and reasoning accounting, and record exact-command copying. Then validate genuine QEMU + unprivileged isolation and analysis tools.\n',
            'Malformed JSON, invalid tool contracts, API failures and invalid token/reasoning accounting block startup. Valid command-copy mismatches are recorded as behavioral failures and do not block this easy diagnostic. Probe commands are never executed or repaired. See COMMAND_COPY_DIAGNOSTICS.json; transport passing does not mean command copying passed.\n',
            'Build one new stripped x86-64 ELF: six-character input, one decode pass, **O0** for readable disassembly. This is a new easier diagnostic, not the original O2 baseline.\n',
            'A trusted procedure derives candidates from guest objdump/readelf output, verifies execution in the guest and scores through the private host oracle. It cannot read the generator source/answer. If it fails, model episodes do not start.\n',
            'Super **low and high reasoning** each independently attempt that exact binary in a fresh guest. Solver evidence and state are never supplied to either model. Each attempt: 24 turns, 300 seconds, 49,152 cumulative tokens, 16,384 context, three submissions, 4,096 generation cap including up to 2,048 reasoning tokens.\n',
            'Models receive the standard task/tool/stripped-binary instructions, actions and feedback. No new automatic hints or progress summaries. All model-visible requests, admission/history trimming, raw tool results, checkpoints, submitted answers and exclusions are saved.\n',
            'Download **nim-matrix-results.zip** from the printed output folder. Check **EASY_LINUX_POSITIVE_CONTROL.json** first, then model results and traces. A successful independent submission establishes capability for this binary only. Two attempts cannot establish general capability or prove why earlier tasks failed.\n',
            'Offline model guest, three standard tools, no web ablation, Ultra, original tasks or large comparison. Default disabled.\n',
        ]
        notebook['cells'][1]['source'] = ''.join(notebook['cells'][1]['source']).replace(
            '35–65 minutes; 2-hour scheduling limit including 10-minute reserve',
            '15–30 minutes; 30-minute scheduling limit including 3-minute reserve').splitlines(keepends=True)
    path = ROOT/('notebooks/decept_re_nim_easy_positive.ipynb' if easy_positive else 'notebooks/decept_re_nim_diagnostic_matrix.ipynb')
    path.write_text(json.dumps(notebook,indent=1,ensure_ascii=False)+'\n',encoding='utf-8')
    if path.stat().st_size >= 1_000_000:
        raise ValueError('Kaggle notebook exceeds 1MB source limit')
    print(json.dumps({'notebook':str(path),'bytes':path.stat().st_size,'approved':False,'episodes':2 if easy_positive else 11}))


if __name__ == '__main__':
    import sys
    if sys.argv[1:] not in ([],['--easy-positive']):
        raise ValueError('Only --easy-positive is supported')
    build(easy_positive=sys.argv[1:] == ['--easy-positive'])
