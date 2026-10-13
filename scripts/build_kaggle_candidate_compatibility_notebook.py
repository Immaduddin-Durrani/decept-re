"""Build a disabled, five-hour local-GPU smoke notebook; never publish assets."""

import ast
import base64
import hashlib
import io
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'configs/local_gpu_candidate_compatibility.json'
REGISTRY = ROOT / 'configs/local_gpu_candidate_models.json'
NOTEBOOK = ROOT / 'notebooks/decept_re_local_gpu_candidate_compatibility.ipynb'


def configuration():
    settings = json.loads((ROOT / 'configs/nim_kaggle_rich_validation.json').read_bytes())
    artifacts = json.loads((ROOT / 'docs/local_16gb_artifacts.json').read_bytes())
    settings.update(version='local-gpu-candidate-compatibility-v1',
        runner='decept_re.kaggle.local_gpu_compatibility', runtime='kaggle', accelerator='tcg',
        output='data/local-gpu-candidate-compatibility-v1', batch_seconds=18000,
        whole_notebook_seconds=18000, shutdown_reserve_seconds=300,
        model_registry='configs/local_gpu_candidate_models.json',
        fresh_task={'program_id':'easy-fresh-001','seed':90601},
        fresh_tasks=[{'program_id':'easy-fresh-001','seed':90601}],
        expected_binary_hashes={'easy-fresh-001':settings['expected_binary_hashes']['easy-fresh-001']},
        diagnostic_valid_rounds=3, diagnostic_only=True, max_requests=400,
        max_api_tokens=4000000, skip_serialization_preflight=False, tokenizers={},
        excluded_tiers=['24GB'], require_local_format_debug_pass=True,
        compatibility_independent_of_oracle_success=True,
        ghidra_fresh_cache=True, campaign_elapsed_floor_s=1469.85,
        checkpoint_policy='Completed exact profiles only; fresh guest for every new attempt')
    settings.pop('child_batch_seconds', None)
    settings['models'] = []
    settings['profiles'] = []
    registry = {}
    for model in artifacts['models']:
        settings['models'].append({'id':model['id'], 'file':model['filename'],
            'url':model['download_url'], 'bytes':model['size_bytes'], 'sha256':model['sha256'],
            'repository':model['repo_id'], 'revision':model['revision'], 'upstream':model['upstream']})
        registry[model['id']] = {'model_id':model['upstream'], 'license':'Apache-2.0',
            'schema_transport':'response_format', 'reasoning_budget_supported':False,
            'efforts':['none'], 'actual_provider':'local', 'actual_backend':'llama.cpp-b11557',
            'quantization_repository':model['repo_id'], 'quantization_revision':model['revision'],
            'weights_sha256':model['sha256'], 'source':'docs/local_16gb_modes_research.md'}
        for mode in model['profiles']:
            template = mode['chat_template_kwargs']
            sampling = {key:value for key,value in mode.items()
                if key in ('temperature','top_p','top_k','min_p','presence_penalty','repeat_penalty')}
            fields = {**sampling, 'chat_template_kwargs':template}
            settings['profiles'].append({'id':model['id']+'-'+mode['id'], 'model':model['id'],
                'effort':'none', 'budget':200000, 'schema':'prompt',
                'schema_transport':'response_format', 'require_reasoning_usage':False,
                'require_reasoning_observed':False, 'reasoning_budget':None,
                'temperature':sampling.get('temperature',1), 'top_p':sampling.get('top_p',0.95),
                'template_kwargs':template, 'sampling_kwargs':sampling,
                'profile_options':{'request_fields':fields,
                    'preserve_reasoning':bool(template.get('enable_thinking',False))}})
    base = 'https://github.com/ggml-org/llama.cpp/releases/download/b11557/'
    names = [
        ('llama-b11557-bin-ubuntu-cuda-12.8-x64.tar.gz',171565046,
         '7f7bc3128c4975a8e0e5e8463d352c27f0629a3e554d84624e3b88b060b3c3d4'),
        ('cudart-llama-b11557-bin-ubuntu-cuda-12.8-x64.tar.gz',594377810,
         '5450b9bda62297566c315ba3add07ddcdf6cb332070d44dbb04c540881dd3f1c')]
    settings['backend_assets'] = [{'name':name,'url':base+name,'bytes':size,'sha256':sha}
        for name,size,sha in names]
    settings['backend_tag'] = 'b11557'
    CONFIG.write_text(json.dumps(settings,indent=2)+'\n')
    REGISTRY.write_text(json.dumps(registry,indent=2)+'\n')
    return settings


def original_payload():
    notebook = json.loads((ROOT / 'notebooks/decept_re_nim_rich_validation.ipynb').read_bytes())
    found = {}
    for cell in notebook['cells']:
        if cell['cell_type'] != 'code':
            continue
        for node in ast.parse(''.join(cell['source'])).body:
            if isinstance(node,ast.Assign):
                for target in node.targets:
                    if isinstance(target,ast.Name) and target.id in ('SOURCE_B64','SOURCE_SHA','ASSET_MANIFEST'):
                        found[target.id] = ast.literal_eval(node.value)
    payload = base64.b64decode(found['SOURCE_B64'],validate=True)
    if hashlib.sha256(payload).hexdigest() != found['SOURCE_SHA']:
        raise ValueError('Successful baseline source payload checksum changed')
    return payload, found['ASSET_MANIFEST']


def source_overlay(original):
    with zipfile.ZipFile(io.BytesIO(original)) as archive:
        contents = {name:archive.read(name) for name in archive.namelist()}
    # Retain the successful baseline bundle; overlay current audited source and configs.
    for directory in ('src','configs'):
        for path in sorted((ROOT / directory).rglob('*')):
            if path.is_file() and path.suffix in ('.py','.json','.yaml'):
                contents[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    for name in ('scripts/nim_b0_client.py','scripts/nim_token_counter.py',
                 'scripts/view_nim_local_linux.py','scripts/kaggle_compact_logs.py',
                 'docs/local_16gb_artifacts.json','docs/local_16gb_modes_research.md'):
        contents[name] = (ROOT / name).read_bytes()
    checksums = {name:hashlib.sha256(content).hexdigest() for name,content in sorted(contents.items())}
    contents['SOURCE_CHECKSUMS.json'] = json.dumps(checksums,sort_keys=True).encode()
    blob = io.BytesIO()
    with zipfile.ZipFile(blob,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for name,content in sorted(contents.items()):
            entry = zipfile.ZipInfo(name,date_time=(2026,10,11,0,0,0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry,content)
    return blob.getvalue()


BOOTSTRAP = r'''
import base64, hashlib, io, json, os, shutil, signal, subprocess, sys, threading, time, zipfile
from datetime import datetime, timezone
from pathlib import Path

def restore_source(blob,root):
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        entries=archive.infolist()
        if len(entries)>3000 or sum(x.file_size for x in entries)>25000000:
            raise ValueError('Oversized source')
        checksums=json.loads(archive.read('SOURCE_CHECKSUMS.json'))
        if set(checksums)!={x.filename for x in entries}-{'SOURCE_CHECKSUMS.json'}:
            raise ValueError('Source inventory mismatch')
        for entry in entries:
            target=root/entry.filename
            if '\\' in entry.filename or ':' in entry.filename or not target.resolve().is_relative_to(root.resolve()):
                raise ValueError('Unsafe source path')
            content=archive.read(entry)
            if entry.filename in checksums and hashlib.sha256(content).hexdigest()!=checksums[entry.filename]:
                raise ValueError('Source member checksum mismatch')
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(content)

def restore_checkpoint(source,out,expected):
    if len(expected)!=64 or hashlib.sha256(source.read_bytes()).hexdigest()!=expected:
        raise ValueError('Recovery ZIP checksum mismatch')
    with zipfile.ZipFile(source) as archive:
        entries=archive.infolist()
        if len(entries)>10000 or sum(x.file_size for x in entries)>200000000:
            raise ValueError('Oversized recovery ZIP')
        names=[x.filename for x in entries]
        if len(set(names))!=len(names):
            raise ValueError('Duplicate recovery names')
        manifest=json.loads(archive.read('REPORT_CHECKSUMS.json'))
        if set(manifest)!=set(names)-{'REPORT_CHECKSUMS.json'}:
            raise ValueError('Recovery inventory mismatch')
        staged=[]
        for name,digest in manifest.items():
            target=out/name
            if '\\' in name or ':' in name or not target.resolve().is_relative_to(out.resolve()):
                raise ValueError('Unsafe recovery path')
            content=archive.read(name)
            if hashlib.sha256(content).hexdigest()!=digest:
                raise ValueError('Recovery member checksum mismatch')
            if target.exists() and target.read_bytes()!=content:
                raise ValueError('Recovery would overwrite different evidence')
            staged.append((target,content))
        for target,content in staged:
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(content)

def export_checkpoint(out,destination):
    files={}
    for path in out.rglob('*'):
        if (path.is_file() and not path.is_symlink() and path.suffix in ('.json','.jsonl','.log','.gz')
            and not path.name.endswith('.cpio.gz') and path.stat().st_size<=20000000
            and not {'models','backend'} & set(path.relative_to(out).parts)):
            files[path.relative_to(out).as_posix()]=path
    if sum(path.stat().st_size for path in files.values())>200000000:
        raise ValueError('Oversized report export')
    temporary=destination.with_suffix('.bootstrap.tmp')
    with zipfile.ZipFile(temporary,'w',zipfile.ZIP_DEFLATED) as archive:
        manifest={}
        for name,path in sorted(files.items()):
            content=path.read_bytes()
            manifest[name]=hashlib.sha256(content).hexdigest()
            archive.writestr(name,content)
        archive.writestr('REPORT_CHECKSUMS.json',json.dumps(manifest,sort_keys=True))
    temporary.replace(destination)
    digest=hashlib.sha256(destination.read_bytes()).hexdigest()
    destination.with_name(destination.name+'.sha256').write_text(digest+'\n')
    return digest

def run(blob,manifest,*,started,resume_zip='',resume_sha='',accept_source_fix=False):
    work=Path('/kaggle/working')
    root=work/'gpu-candidate-repo'
    hard_deadline=started+18000
    active_deadline=hard_deadline-300
    child=None
    out=root/'data/local-gpu-candidate-compatibility-v1'
    sys.path.insert(0,str(root/'src'))
    restore_source(blob,root)
    sys.path.insert(0,str(root/'scripts'))
    from kaggle_compact_logs import CompactNotebookStream,display_event
    out.mkdir(parents=True,exist_ok=True)
    if bool(resume_zip)!=bool(resume_sha):
        raise ValueError('Supply both approved recovery ZIP path and SHA256')
    if resume_zip:
        resume=Path(resume_zip).resolve()
        if not any(resume.is_relative_to(p) for p in (Path('/kaggle/input'),work)):
            raise ValueError('Recovery path must be attached input or working output')
        restore_checkpoint(resume,out,resume_sha)
    state_path=out/'GPU_STATE.json'
    state=json.loads(state_path.read_bytes()) if state_path.exists() else {
        'elapsed_s':0,'completed':{},'pending':{},'attempts':{}}
    settings_floor=json.loads((root/'configs/local_gpu_candidate_compatibility.json').read_bytes()).get('campaign_elapsed_floor_s',0)
    prior=max(state.get('elapsed_s',0),settings_floor)
    state['campaign_elapsed_floor_s']=settings_floor
    if state.get('status')=='running' and state.get('checkpoint_utc'):
        gap=max(0,(datetime.now(timezone.utc)-datetime.fromisoformat(state['checkpoint_utc'])).total_seconds())
        # A stopped kernel consumes no GPU time while the user fixes it offline.
        uncertainty=min(gap,30)
        prior+=uncertainty
        state.setdefault('interruption_gaps',[]).append({'wall_gap_s':round(gap,2),
            'charged_checkpoint_uncertainty_s':round(uncertainty,2),
            'offline_gap_not_charged_s':round(max(0,gap-uncertainty),2)})
    # One campaign has five total hours across all sessions; setup is charged too.
    hard_deadline=started+max(0,18000-prior)
    active_deadline=hard_deadline-300
    setup_stop=threading.Event()
    def charge_setup(status='running'):
        state['elapsed_s']=round(prior+time.monotonic()-started,2)
        state['checkpoint_utc']=datetime.now(timezone.utc).isoformat()
        state['status']=status
        temporary=state_path.with_suffix('.setup.tmp')
        temporary.write_text(json.dumps(state,indent=2))
        temporary.replace(state_path)
    def setup_snapshots():
        while not setup_stop.wait(15):
            charge_setup()
            try:
                export_checkpoint(out,work/'gpu-compatibility-results.zip')
            except (OSError,ValueError):
                pass
    charge_setup()
    setup_watcher=threading.Thread(target=setup_snapshots,daemon=True)
    setup_watcher.start()
    def remaining(bound):
        value=min(bound,active_deadline-time.monotonic())
        if value<=0:
            raise TimeoutError('Whole-notebook five-hour bound reached')
        return value
    def event(action,**values):
        record={'action':action,'elapsed_s':round(time.monotonic()-started,2),**values}
        with (out/'NOTEBOOK_PROGRESS.jsonl').open('a') as stream:
            stream.write(json.dumps(record)+'\n')
        display_event(record,out)
    try:
        slug='decept-re-rich-validation-assets-v1'
        options=[Path('/kaggle/input/datasets/zalzalakhan')/slug,Path('/kaggle/input')/slug]
        assets=next((p for p in options if p.is_dir()),None)
        if assets is None:
            raise RuntimeError('Attach existing private zalzalakhan/decept-re-rich-validation-assets-v1; no asset upload is automatic')
        event('VERIFYING_IMMUTABLE_GUEST_ASSETS')
        for name,expected in manifest.items():
            path=assets/name
            if path.stat().st_size!=expected['bytes']:
                raise ValueError('Input asset size mismatch')
            digest=hashlib.sha256()
            with path.open('rb') as stream:
                for block in iter(lambda:stream.read(1024*1024),b''):
                    remaining(1)
                    digest.update(block)
            if digest.hexdigest()!=expected['sha256']:
                raise ValueError('Input asset checksum mismatch')
        asset_root=root/'data/kaggle-rich-assets'
        mapping={'rich/kernel':'rich-kernel','rich/base.cpio.gz':'rich-base.bin',
            'rich/VM_READY.json':'rich-VM_READY.json','oracle/kernel':'oracle-kernel',
            'oracle/base.cpio.gz':'oracle-base.bin','oracle/VM_READY.json':'oracle-VM_READY.json',
            'base-elf.zip':'base-elf.bin'}
        for target,name in mapping.items():
            destination=asset_root/target
            destination.parent.mkdir(parents=True,exist_ok=True)
            if destination.exists() or destination.is_symlink():
                if not destination.is_symlink() or destination.resolve()!=(assets/name).resolve():
                    raise ValueError('Existing guest path differs from immutable input')
            else:
                destination.symlink_to(assets/name)
        deps=['pydantic==2.13.5','python-dotenv==1.2.4','requests==2.34.2',
              'pyelftools==0.33','tokenizers==0.22.2','Jinja2==3.1.6','PyYAML==6.0.3','psutil==7.2.2']
        subprocess.run([sys.executable,'-m','pip','install','--quiet',*deps],check=True,timeout=remaining(300))
        if not shutil.which('qemu-system-x86_64'):
            subprocess.run(['apt-get','update','-qq'],check=True,timeout=remaining(180))
            subprocess.run(['apt-get','install','-y','-qq','--no-install-recommends','qemu-system-x86'],
                check=True,timeout=remaining(300))
        settings=json.loads((root/'configs/local_gpu_candidate_compatibility.json').read_bytes())
        for key in ('assets','oracle_assets','archive'):
            settings[key]=settings[key].replace('ASSET_ROOT',str(asset_root))
        settings['qemu']=shutil.which('qemu-system-x86_64')
        # TCG is required here, even when a Kaggle host unexpectedly exposes KVM.
        settings['accelerator']='tcg'
        settings['batch_seconds']=18000
        settings['bootstrap_elapsed_s']=0  # Already charged into GPU_STATE by setup watcher.
        config=root/'configs/local_gpu_candidate_runtime.json'
        config.write_text(json.dumps(settings,indent=2))
        receipt={'source_sha256':hashlib.sha256(blob).hexdigest(),'assets':manifest,
            'whole_notebook_cap_seconds':18000,'shutdown_reserve_seconds':300,
            'setup_elapsed_s':round(time.monotonic()-started,2),'diagnostic_only':True,
            'profiles':len(settings['profiles']),'academic_results':False}
        (out/'NOTEBOOK_RECEIPT.json').write_text(json.dumps(receipt,indent=2))
        event('GPU_COMPATIBILITY_START',profiles=len(settings['profiles']),remaining_s=int(remaining(18000)))
        setup_stop.set()
        setup_watcher.join(timeout=2)
        charge_setup('bootstrap_complete')
        command=[sys.executable,'-u','-m','decept_re.kaggle.local_gpu_compatibility','--config',str(config)]
        if accept_source_fix:
            command.append('--accept-source-fix')
        child=subprocess.Popen(command,cwd=root,env={**os.environ,'PYTHONPATH':str(root/'src')},
            start_new_session=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            text=True,encoding='utf-8',errors='replace')
        console=CompactNotebookStream(child.stdout,out)
        console.start()
        while child.poll() is None:
            try:
                child.wait(timeout=min(15,remaining(15)))
            except subprocess.TimeoutExpired:
                pass
            snapshot=root/'gpu-compatibility-results.zip'
            if snapshot.exists():
                temporary=work/'gpu-compatibility-results.worker.tmp'
                shutil.copyfile(snapshot,temporary)
                temporary.replace(work/'gpu-compatibility-results.zip')
                digest=hashlib.sha256((work/'gpu-compatibility-results.zip').read_bytes()).hexdigest()
                (work/'gpu-compatibility-results.zip.sha256').write_text(digest+'\n')
        console.join()
        event('GPU_COMPATIBILITY_EXIT',exit_code=child.returncode)
    except Exception as error:
        (out/'NOTEBOOK_FAILURE.json').write_text(json.dumps({'error_type':type(error).__name__,
            'diagnostic_only':True,'elapsed_s':round(time.monotonic()-started,2)}))
        event('NOTEBOOK_STOPPED',error_type=type(error).__name__)
        raise
    finally:
        setup_stop.set()
        setup_watcher.join(timeout=2)
        if child is None:
            charge_setup('setup_failed')
        if child is not None and child.poll() is None:
            import psutil
            try:
                descendants=psutil.Process(child.pid).children(recursive=True)
            except psutil.NoSuchProcess:
                descendants=[]
            for process in reversed(descendants):
                try: process.terminate()
                except psutil.NoSuchProcess: pass
            child.terminate()
            _,alive=psutil.wait_procs(descendants,timeout=10)
            for process in alive:
                try: process.kill()
                except psutil.NoSuchProcess: pass
            try: child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)
        try:
            result=work/'gpu-compatibility-results.zip'
            checksum=export_checkpoint(out,result)
            event('RECOVERY_EXPORT_READY',path=str(result),sha256=checksum)
        except Exception as export_error:
            event('RECOVERY_EXPORT_FAILED',error_type=type(export_error).__name__,
                preserved_output=str(out))
'''


def build():
    settings=configuration()
    original,manifest=original_payload()
    payload=source_overlay(original)
    source_sha=hashlib.sha256(payload).hexdigest()
    code=f'''import time
NOTEBOOK_STARTED=time.monotonic()
APPROVE_RUN=False
RESUME_ZIP=''  # Optional attached prior gpu-compatibility-results.zip absolute path.
RESUME_SHA256=''  # Its downloaded companion SHA256; required when RESUME_ZIP is set.
ACCEPT_SOURCE_FIX=False  # Explicit amendment: runner verifies all completed profile fingerprints.
SOURCE_B64={base64.b64encode(payload).decode()!r}
SOURCE_SHA256={source_sha!r}
ASSET_MANIFEST={manifest!r}
BOOTSTRAP={BOOTSTRAP!r}
if APPROVE_RUN is not True:
    print('Ready. Attach existing rich assets; Internet ON; select T4 x2; set APPROVE_RUN=True. No setup, GPU inference or hosted requests started.')
else:
    import base64,hashlib
    source=base64.b64decode(SOURCE_B64,validate=True)
    if hashlib.sha256(source).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Embedded source checksum mismatch')
    namespace={{'__name__':'gpu_candidate_bootstrap'}}
    exec(compile(BOOTSTRAP,'gpu_candidate_bootstrap','exec'),namespace)
    namespace['run'](source,ASSET_MANIFEST,started=NOTEBOOK_STARTED,
        resume_zip=RESUME_ZIP,resume_sha=RESUME_SHA256,accept_source_fix=ACCEPT_SOURCE_FIX)
'''
    ast.parse(code)
    description='''# Local GPU model/profile compatibility smoke tests

Disabled by default. Attach the existing private **zalzalakhan/decept-re-rich-validation-assets-v1** dataset; Internet ON; select **T4 x2** before approving. No NVIDIA key is needed. Publishing this disabled notebook with Accelerator None spends no GPU quota.

Four 16GB-tier models only, ten documented profiles. Every profile gets the same easy-fresh-001 ELF, isolated Linux guest, rich tools, current v2 project prompt and existing 16K-context/4096-generation/24-turn/2400-second episode caps. Three valid tool rounds stop the compatibility diagnostic early. Correctness is recorded separately. These are excluded from paper results.

Five hours covers the entire approved cell, including setup, asset checks, model downloads, VM/tool validation, boots, retries and final export. A five-minute shutdown/export reserve is enforced. Ten profiles are scheduled candidates, not a completion promise. Time-limited profiles remain explicitly pending. Actual T4 memory/offload and tokenizer/template gates precede diagnostic inference. Each model is downloaded, checksum-verified, served across both devices, then its verified cache is discarded before the next model.

Results/checkpoints export continuously and finally as `/kaggle/working/gpu-compatibility-results.zip`; download its `.sha256` companion too. For a fresh Kaggle session, attach that ZIP in a dataset **you upload**, set RESUME_ZIP and RESUME_SHA256, and rerun. Prior time spent is subtracted from the same five-hour campaign cap; interrupted setup is charged by periodic checkpoints. Completed matching profiles skip; an interrupted profile restarts in a fresh guest. Set ACCEPT_SOURCE_FIX=True only for a reviewed source fix; completed profile fingerprints must stay identical. Mutable VM state and private oracle values are never restored. No dataset is uploaded by this builder.

Intermittent Java/Ghidra crashes remain a platform limitation: a fresh rich-tool gate must pass before model runs. Infrastructure failure and deadline deferral are separate from model compatibility. Model/mode research and immutable artifact pins are included in the embedded source.
'''
    nb={'nbformat':4,'nbformat_minor':5,'metadata':{'kernelspec':{
        'display_name':'Python 3','language':'python','name':'python3'}},'cells':[
        {'cell_type':'markdown','id':'instructions','metadata':{},'source':description.splitlines(keepends=True)},
        {'cell_type':'code','id':'guarded-gpu-compatibility','metadata':{},
         'execution_count':None,'outputs':[],'source':code.splitlines(keepends=True)}]}
    NOTEBOOK.write_text(json.dumps(nb,indent=1)+'\n')
    if NOTEBOOK.stat().st_size>=1000000:
        raise ValueError('Kaggle source exceeds1MB; do not publish')
    print(json.dumps({'notebook':str(NOTEBOOK),'bytes':NOTEBOOK.stat().st_size,
        'source_sha256':source_sha,'profiles':len(settings['profiles']),
        'models':len(settings['models']),'approved':False,'dataset_uploads':0}))


if __name__=='__main__':
    build()
