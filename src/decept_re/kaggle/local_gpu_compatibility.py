"""Five-hour T4x2 compatibility diagnostics with the successful offline TCG VM."""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tarfile
import threading
import time
import urllib.request

from ..orchestration.storage import atomic_json
from ..paths import project_root
from .compatibility_artifacts import download, pack_reports, sha
from .llama_compatibility import LlamaCompatibilityClient
from .local_linux import run as run_binary
from .rich_validation import validate_tools
from .vm_diagnostics import install_diagnostics


def extract_backend(archive,destination):
    destination.mkdir(parents=True,exist_ok=True)
    with tarfile.open(archive,'r:gz') as stream:
        members=stream.getmembers()
        if len(members)>1000 or sum(m.size for m in members)>2_000_000_000:
            raise ValueError('Oversized backend archive')
        for member in members:
            target=(destination/member.name).resolve()
            if (not target.is_relative_to(destination.resolve()) or member.name.startswith('/')
                or '\\' in member.name or ':' in member.name or member.isdev() or member.islnk()):
                raise ValueError('Unsafe backend archive member')
            if member.issym():
                link=(target.parent/member.linkname).resolve()
                if not link.is_relative_to(destination.resolve()):
                    raise ValueError('Backend symlink escapes archive')
        stream.extractall(destination,filter='data')


@contextmanager
def server(binary,weights,profile,out,deadline):
    port=LlamaCompatibilityClient.port
    command=[str(binary),'-m',str(weights),'--host','127.0.0.1','--port',str(port),
        '--ctx-size','16384','--parallel','1','--n-gpu-layers','999','--split-mode','layer',
        '--tensor-split','1,1','--threads','4','--jinja','--reasoning-format','auto',
        '--cache-type-k','f16','--cache-type-v','f16','--verbosity','4']
    if profile.get('template_kwargs'):
        command+=['--chat-template-kwargs',json.dumps(profile['template_kwargs'],separators=(',',':'))]
    env={'PATH':os.defpath,'LC_ALL':'C','HOME':str(out), 'CUDA_VISIBLE_DEVICES':'0,1'}
    libraries={str(binary.parent),'/usr/local/nvidia/lib64','/usr/local/cuda/lib64'}
    libraries.update(str(p.parent) for p in binary.parent.parent.rglob('libcudart.so*'))
    libraries.update(str(p.parent) for p in binary.parent.parent.rglob('libcublas.so*'))
    env['LD_LIBRARY_PATH']=':'.join(sorted(libraries))
    log=out/'SERVER.log'
    atomic_json(out/'SERVER_STARTUP.json',{'command':command,'environment':env,'status':'starting'})
    with log.open('ab') as stream:
        process=subprocess.Popen(command,env=env,stdin=subprocess.DEVNULL,
            stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            startup=min(deadline,time.monotonic()+240)
            while time.monotonic()<startup:
                if process.poll() is not None:
                    raise RuntimeError('GPU server exited; inspect SERVER.log')
                try:
                    with urllib.request.urlopen(f'http://127.0.0.1:{port}/health',timeout=2) as response:
                        ready=response.status==200
                    if ready:
                        break
                except OSError:
                    pass
                time.sleep(2)
            else:
                raise TimeoutError('GPU server startup exceeded bound')
            text=log.read_text(errors='replace')
            offload=re.findall(r'offloaded\s+(\d+)/(\d+)\s+layers',text)
            if not offload or int(offload[-1][0])!=int(offload[-1][1]):
                raise RuntimeError('Full GPU offload evidence absent; no CPU fallback')
            atomic_json(out/'SERVER_STARTUP.json',{'command':command,'environment':env,
                'status':'ready','full_offload':True,'offloaded_layers':offload[-1]})
            yield
        finally:
            if process.poll() is None:
                os.killpg(process.pid,signal.SIGTERM)
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid,signal.SIGKILL)
                    process.wait(timeout=5)


class ServerCounter:
    def count(self,wire,*,effort='none',**kwargs):
        return 0  # Admission is performed by LlamaCompatibilityClient's exact server counter.


def profile_fingerprint(settings, spec, model):
    """Completed cells keep their exact task, limits, model and profile on amendments."""
    keys = ('fresh_task','expected_binary_hashes','validated_tools','memory_mb',
        'command_seconds','guest_command_seconds','episode_seconds','episode_steps',
        'context_tokens','generation_tokens','reasoning_tokens','boot_seconds',
        'paper_prompt_version','paper_environment','provider_retry','backend_assets',
        'assets','oracle_assets','ghidra_read_only','streaming_boot')
    return {'profile':spec, 'model':model,
        'environment':{key:settings.get(key) for key in keys}}


def run(config_path, *, accept_source_fix=False):
    root=project_root()
    settings=json.loads(Path(config_path).read_bytes())
    if settings['runtime']!='kaggle' or settings['accelerator']!='tcg' or settings['batch_seconds']>18000:
        raise ValueError('Only the bounded Kaggle TCG compatibility plan is allowed')
    out=(root/settings['output']).resolve()
    if not out.is_relative_to((root/'data').resolve()):
        raise ValueError('Output must stay inside project data')
    out.mkdir(parents=True,exist_ok=True)
    started=time.monotonic()
    state_path=out/'GPU_STATE.json'
    state=json.loads(state_path.read_bytes()) if state_path.exists() else {
        'elapsed_s':0,'completed':{},'pending':{},'attempts':{}}
    prior=state['elapsed_s']+max(0,settings.get('bootstrap_elapsed_s',0))
    if state.get('status') == 'running' and state.get('checkpoint_utc'):
        # An abrupt notebook stop must not erase the interval since the last checkpoint.
        gap=max(0,(datetime.now(timezone.utc)-datetime.fromisoformat(state['checkpoint_utc'])).total_seconds())
        charged=min(30,gap)
        prior+=charged
        state.setdefault('resume_gap_audit',[]).append({'wall_gap_s':round(gap,2),
            'charged_checkpoint_gap_s':round(charged,2),
            'unmeasured_gap_s':round(max(0,gap-charged),2),
            'policy':'at-most-30-seconds-for-15-second-checkpoint-interval'})
    deadline=started+max(0,settings['batch_seconds']-prior)
    useful_deadline=deadline-300
    manifest={key:value for key,value in settings.items() if key not in ('output','bootstrap_elapsed_s')}
    identity=hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()
    active_source={name:sha(root/'src/decept_re/kaggle'/name) for name in
        ('local_gpu_compatibility.py','local_linux.py','llama_compatibility.py','paper_protocol.py',
         'compatibility_artifacts.py','vm_diagnostics.py','ghidra_diagnostics.py','provider_retry.py','candidate_compatibility.py')}
    if settings.get('model_registry'):
        active_source['model_registry']=sha(root/settings['model_registry'])
    history=state.setdefault('source_history',[])
    changed = state.get('plan_sha256',identity)!=identity or (history and history[-1]!=active_source)
    if changed:
        if not accept_source_fix:
            raise ValueError('Resume source/plan changed; explicit source-fix amendment required')
        for name,record in state['completed'].items():
            spec=next((p for p in settings['profiles'] if p['id']==name),None)
            model=next((m for m in settings['models'] if spec and m['id']==spec['model']),None)
            if not spec or not model or record.get('fingerprint')!=profile_fingerprint(settings,spec,model):
                raise ValueError('Source-fix amendment cannot change completed profile fingerprint')
        state.setdefault('source_fix_amendments',[]).append({'original_source':history[-1] if history else {},
            'active_source':active_source,'original_plan_sha256':state.get('plan_sha256'),
            'active_plan_sha256':identity,'completed_fingerprints_preserved':True})
    state['plan_sha256']=identity
    if not history or history[-1]!=active_source:
        history.append(active_source)
    ledger_path=out/'SHARED_API_LEDGER.json'
    if not ledger_path.exists():
        atomic_json(ledger_path,{'requests':0,'tokens':0,'reasoning':0,'unknown_usage_reserved':0})
    stop=threading.Event()
    lock=threading.Lock()

    def event(action,**values):
        record={'action':action,'elapsed_s':round(prior+time.monotonic()-started,2),**values}
        with (out/'PROGRESS.jsonl').open('a') as stream:
            stream.write(json.dumps(record)+'\n')
        print(json.dumps(record),flush=True)

    def persist(status):
        with lock:
            state['elapsed_s']=round(prior+time.monotonic()-started,2)
            state['checkpoint_utc']=datetime.now(timezone.utc).isoformat()
            state['status']=status
            state['api_ledger']=json.loads(ledger_path.read_bytes())
            atomic_json(state_path,state)
            atomic_json(out/'SUMMARY.json',{'status':status,'diagnostic_only':True,
                'compatibility_independent_of_oracle_success':True,**state})

    def snapshots():
        while not stop.wait(15):
            persist('running')
            try:
                pack_reports(out,root/'gpu-compatibility-results.zip')
            except (OSError,ValueError):
                pass

    watcher=threading.Thread(target=snapshots,daemon=True)
    watcher.start()
    restore_diagnostics=install_diagnostics(out,deadline=deadline-60)
    try:
        gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.total','--format=csv,noheader'],text=True,timeout=10)
        atomic_json(out/'GPU_PLATFORM.json',{'inventory':gpu,'accelerator':'tcg',
            'quota_remaining_hours':30,'quota_reset_team_waived':True,'runtime_hard_cap_s':18000})
        if len(gpu.strip().splitlines())!=2 or any('T4' not in line for line in gpu.strip().splitlines()):
            raise ValueError('This notebook requires exactly two T4 GPUs')
        if useful_deadline-time.monotonic()<3600:
            raise TimeoutError('Insufficient time for fresh platform validation')
        gate=out/'fresh-tool-gate'
        gate.mkdir(exist_ok=True)
        validate_tools({**settings,'fresh_tasks':[settings['fresh_task']]},gate)
        backend=out/'backend'
        for spec in settings['backend_assets']:
            archive=download(spec,backend/spec['name'],min(useful_deadline,time.monotonic()+1200),event)
            extract_backend(archive,backend/'runtime')
        binaries=list((backend/'runtime').rglob('llama-server'))
        if len(binaries)!=1:
            raise ValueError('Expected exactly one pinned llama-server')
        binary=binaries[0]
        for model in settings['models']:
            specs=[p for p in settings['profiles'] if p['model']==model['id']]
            remaining=[p for p in specs if p['id'] not in state['completed']]
            if not remaining:
                continue
            if useful_deadline-time.monotonic()<settings['boot_seconds']+settings['episode_seconds']+900:
                for spec in remaining:
                    state['pending'][spec['id']]='Five-hour deadline reserve; not launched'
                continue
            weights=out/'models'/model['file']
            try:
                if shutil.disk_usage(out).free<model['bytes']+4_000_000_000:
                    raise RuntimeError('Insufficient disk for one model plus guest/report reserve')
                event('MODEL_DOWNLOAD_STARTED',model=model['id'],bytes=model['bytes'])
                download(model,weights,min(useful_deadline,time.monotonic()+3600),event)
                for spec in remaining:
                    if useful_deadline-time.monotonic()<settings['boot_seconds']+settings['episode_seconds']+300:
                        state['pending'][spec['id']]='Five-hour deadline reserve; not launched'
                        continue
                    attempt=state['attempts'].get(spec['id'],0)+1
                    state['attempts'][spec['id']]=attempt
                    case=out/'cases'/spec['id']/f'attempt-{attempt}'
                    case.mkdir(parents=True,exist_ok=True)
                    request_fields={**spec.get('sampling_kwargs',{}),
                        'temperature':spec.get('temperature',1.0),'top_p':spec.get('top_p',.95)}
                    if spec.get('template_kwargs'):
                        request_fields['chat_template_kwargs']=spec['template_kwargs']
                    profile_options={**spec.get('profile_options',{}),
                        'request_fields':{**request_fields,**spec.get('profile_options',{}).get('request_fields',{})},
                        'preserve_reasoning':spec.get('profile_options',{}).get('preserve_reasoning',True)}
                    child={**settings,'profiles':[{**spec,'effort':'none', 'require_reasoning_observed':False,
                            'profile_options':profile_options}],
                        'output':str(case),'batch_seconds':int(useful_deadline-time.monotonic()),
                        'skip_serialization_preflight':False,'diagnostic_valid_rounds':3,
                        'fresh_task':settings['fresh_task'], 'max_requests':settings.get('max_requests',400),
                        'max_api_tokens':settings.get('max_api_tokens',4000000),
                        'shared_api_ledger':str(ledger_path),
                        'shared_max_requests':settings.get('max_requests',400),
                        'shared_max_api_tokens':settings.get('max_api_tokens',4000000),
                        'provider_retry':settings.get('provider_retry',{'backoff_cap':120,
                            'max_retries':3,'timeout_retries':1})}
                    child_path=case/'SETTINGS_INPUT.json'
                    atomic_json(child_path,child)
                    try:
                        with server(binary,weights,spec,case,useful_deadline):
                            run_binary(child_path,batch_deadline=useful_deadline,
                                client_class=LlamaCompatibilityClient,
                                counter_factory=lambda *args:ServerCounter(),secret_override='')
                        report=json.loads((case/'SUMMARY.json').read_bytes())
                        from .candidate_compatibility import valid_tool_rounds, classify_report
                        transcripts=list((case/'checkpoints').glob('*.json'))
                        cp=json.loads(transcripts[-1].read_bytes()) if transcripts else {'messages':[]}
                        rounds=valid_tool_rounds(cp['messages'])
                        records=report.get('records',[])
                        classification=classify_report({**report,'valid_tool_rounds':rounds},3)
                        terminal=bool(records) and records[-1].get('termination_reason')!='infra_error'
                        record={'status':'working' if classification['compatibility']=='passed' else classification['compatibility'],
                            'classification':classification,
                            'valid_tool_rounds':rounds,'attempt':attempt,'records':records,
                            'diagnostic_only':True,'oracle_success_not_required':True,
                            'source':active_source,'profile':spec,'weight_sha256':model['sha256'],
                            'actual_model':model,'runtime':'local-llama.cpp-T4x2',
                            'fingerprint':profile_fingerprint(settings,spec,model)}
                        atomic_json(case/'COMPATIBILITY.json',record)
                        if terminal:
                            state['completed'][spec['id']]=record
                            state['pending'].pop(spec['id'],None)
                        else:
                            state['pending'][spec['id']]='Infrastructure or incomplete episode; fresh retry required'
                    except Exception as error:
                        state['pending'][spec['id']]='Retry after fix: '+type(error).__name__
                        atomic_json(case/'FAILURE.json',{'error_type':type(error).__name__})
                    persist('running')
                    pack_reports(out,root/'gpu-compatibility-results.zip')
            except Exception as error:
                for spec in remaining:
                    if spec['id'] not in state['completed']:
                        state['pending'][spec['id']]='Model setup failed: '+type(error).__name__
                event('MODEL_SETUP_STOPPED',model=model['id'],error_type=type(error).__name__)
            finally:
                # Only this exact checksum-verified diagnostic model is disposable.
                if weights.exists() and weights.resolve().is_relative_to((out/'models').resolve()):
                    if sha(weights)==model['sha256']:
                        weights.unlink()
            persist('running')
        persist('partial' if state['pending'] else 'completed')
        return 0
    except Exception as error:
        state['failure_type']=type(error).__name__
        persist('setup_or_run_failed')
        return 1
    finally:
        stop.set()
        watcher.join(timeout=2)
        restore_diagnostics()
        pack_reports(out,root/'gpu-compatibility-results.zip')
        event('GPU_DIAGNOSTIC_FINISHED',reports=str(root/'gpu-compatibility-results.zip'))


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',required=True)
    parser.add_argument('--accept-source-fix',action='store_true')
    args=parser.parse_args()
    return run(args.config,accept_source_fix=args.accept_source_fix)


if __name__=='__main__':
    raise SystemExit(main())
