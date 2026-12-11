"""User-launched TCG build + exact-artifact TCG compatibility. No import-time VM activity."""
import argparse
import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import threading
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
import external_build as eb
import variant_corpus as corpus
from variant_pipeline import file_sha, tree_hashes, verify_files, extract_verified, verify_program, download_verified


def bound(path, value):
    if path.exists():
        if json.loads(path.read_bytes())!=value: raise ValueError('Resume binding changed: '+path.name+'; use a new run')
    else: eb.save(path,value)


def bind_run(output, prepared, binding):
    path=output/'RUN_BINDING.json'
    if not path.exists(): return bound(path,binding)
    old=json.loads(path.read_bytes())
    if old==binding: return
    # Narrow recovery for d6a7c2f's configuration-reader bug. Keep the original
    # binding and all build evidence intact; do not bless arbitrary code changes.
    parent='bf0f1c3d83112fb2a032e58e134227fab8d1b9dba60cd8fa4261fea22c9b282d'
    if old.get('driver_sha256')!=parent or {k:v for k,v in old.items() if k!='driver_sha256'}!={k:v for k,v in binding.items() if k!='driver_sha256'}:
        raise ValueError('Resume binding changed; no reviewed recovery applies')
    if (output/'READY.json').exists() or any((output/f'PHASE_tcg-{role}.json').exists() for role in ('analysis','oracle')) or any((output/'tcg').glob('*/*/TCG_*.json')):
        raise ValueError('Reviewed recovery requires no successful evaluation checks')
    verify_build_marker(prepared,output,binding['script_sha256'])
    rows=json.loads((prepared/'PREPARED.json').read_bytes())['programs']
    if len(rows)!=30: raise ValueError('Recovery requires all 30 completed programs')
    for row in rows:
        slot=row['slot']; private=prepared/slot/'private.json'
        verify_program(output/slot,json.loads(private.read_bytes()),binding['script_sha256'],file_sha(private))
    bound(output/f'RECOVERY_{binding["driver_sha256"]}.json',dict(
        reason='Correct freeze identity reader and compose bootable evaluation images; no build/generator changes',
        original_binding_sha256=file_sha(path),previous_driver_sha256=parent,
        resumed_binding=binding,verified_programs=30,verified_variants=300))


def phase_verified(output,label):
    p=output/f'PHASE_{label}.json'
    if not p.exists(): return False
    d=json.loads(p.read_bytes())
    cleanup=output/d['cleanup_path']
    if output.resolve() not in cleanup.resolve().parents: raise ValueError('Invalid cleanup path')
    environment=output/d.get('environment_path',f'ENV_{label}.json')
    if output.resolve() not in environment.resolve().parents: raise ValueError('Invalid environment path')
    if d['environment_sha256']!=file_sha(environment) or d['cleanup_sha256']!=file_sha(cleanup) or not json.loads(cleanup.read_bytes()).get('passed'):
        raise ValueError('Phase environment/cleanup evidence changed')
    return True


def environment_record(output,label):
    suffix='-composed-v1' if label in ('tcg-analysis','tcg-oracle') else ''
    return output/f'ENV_{label}{suffix}.json'


def program_files(meta=None):
    names=['QUALIFIED.json','REFERENCE_PRIVATE.json',*[f'REPORT_C{i:02}.json' for i in range(1,11)],*[f'qualified/C{i:02}/program' for i in range(1,11)]]
    if meta: names+=['EVIDENCE_PRIVATE.jsonl']
    if meta and meta['group']=='crebench':
        count=sum(x.startswith('../src/') and x.endswith('.c') for x in meta['steps'][0][1])
        names+=['objects/OBJECTS_PRIVATE.json',*[f'objects/core-{i:03}.o' for i in range(count)]]
    return names


def verify_build_marker(prepared, output, script_sha):
    d=json.loads((output/'BUILD_QUALIFIED.json').read_bytes())
    if d.get('status')!='passed' or d.get('programs')!=30 or d.get('variants')!=300 or d.get('prepared_sha256')!=file_sha(prepared/'PREPARED.json') or d.get('public_manifest_sha256')!=file_sha(output/'PUBLIC_MANIFEST.json') or d.get('build_script_sha256')!=script_sha:
        raise ValueError('TCG build marker binding changed')
    if not phase_verified(output,'tcg-build'): raise ValueError('TCG cleanup evidence missing')


def validate_transfer(folder, meta, input_binding, script_sha):
    q=json.loads((folder/'QUALIFIED.json').read_bytes())
    expected={f'C{i:02}':name for i,name in enumerate(corpus.CONDITIONS,1)}
    if q['status']!='passed' or q['slot']!=meta['slot'] or q['program']!=meta['program'] or not q['runtime_pair_text_equal'] or len(q['conditions'])!=10 or {c['condition']:c['name'] for c in q['conditions']}!=expected:
        raise ValueError('Transferred qualification incomplete')
    for c in q['conditions']:
        if c['build_script_sha256']!=script_sha or c['input_binding']!=input_binding or c['equivalence_cases']!=len(corpus.cases(meta)) or not c['cue_present']:
            raise ValueError('Transferred code/input/case binding changed')
        if file_sha(folder/'qualified'/c['condition']/'program')!=c['binary_sha256']: raise ValueError('Transferred binary mismatch')
    return q


def evaluation_config(freeze):
    config_path=freeze/'CONFIGURATION.json'
    if file_sha(freeze/'FREEZE.json')!=(freeze/'FREEZE.sha256').read_text().strip(): raise ValueError('Historical freeze changed')
    record=json.loads((freeze/'FREEZE.json').read_bytes())
    config=json.loads(config_path.read_bytes())
    payload=record['identity_payload']
    actual=corpus.sha(json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode())
    hashes=[v for k,v in record['artifact_sha256'].items() if k.replace('\\','/').split('/')[-1]=='CONFIGURATION.json']
    if actual!=record['config_hash'] or actual!=config['config_hash'] or record['configuration']!=config or payload['configuration']!={k:v for k,v in config.items() if k!='config_hash'} or hashes!=[file_sha(config_path)]:
        raise ValueError('Evaluation configuration identity changed')
    return config


def evaluation_environment(role):
    freeze=ROOT/'data/tier1-freeze/calibrated-v3'; config_path=freeze/'CONFIGURATION.json'
    config=evaluation_config(freeze)
    settings=dict(config['runtime_vm_plan']['environment']['environment']['guest_settings'][role])
    if not settings['accelerator'].startswith('tcg'): raise ValueError('Actual evaluation role must remain TCG')
    mp=ROOT/'data/tier0-high-qualification/diagnostics/recovered-metadata-v1'/f'BASE-{role}.json'
    metadata=json.loads(mp.read_bytes()); image=Path(metadata['base_path'])
    if file_sha(image)!=metadata['base_sha256']: raise ValueError('Evaluation base image hash mismatch')
    return settings,image,dict(config_sha256=file_sha(config_path),metadata_sha256=file_sha(mp))


def compose_evaluation_image(role, base, environment, prepared, output):
    sys.path.insert(0,str(ROOT/'tools/route_screen'))
    import screen_composition as composition
    mp=ROOT/'data/tier0-high-qualification/diagnostics/recovered-metadata-v1'/f'BASE-{role}.json'
    if file_sha(mp)!=environment['metadata_sha256']: raise ValueError('Base metadata changed')
    plan=json.loads(mp.read_bytes())
    if plan['role']!=role or file_sha(base)!=plan['base_sha256']: raise ValueError('Base identity changed')
    first=json.loads((prepared/'PREPARED.json').read_bytes())['programs'][0]['slot']
    binary=(output/first/'qualified/C01/program').read_bytes()
    meta=json.loads((prepared/first/'private.json').read_bytes())
    if corpus.sha(binary)!=meta['baseline_sha256']: raise ValueError('Bootstrap pristine changed')
    payload,_=composition.payload_bytes(plan,binary)
    composition.validate_payload(payload,plan,binary)
    folder=output/'evaluation-images'/role; folder.mkdir(parents=True,exist_ok=True)
    image=folder/'composed.cpio.gz'; receipt=folder/'COMPOSITION_PRIVATE.json'
    identity=dict(role=role,base_sha256=plan['base_sha256'],metadata_sha256=file_sha(mp),
        bootstrap_sha256=corpus.sha(binary),payload_sha256=corpus.sha(payload),composer_sha256=file_sha(Path(composition.__file__)))
    if receipt.exists():
        saved=json.loads(receipt.read_bytes())
        if saved['identity']!=identity or file_sha(image)!=saved['image_sha256']: raise ValueError('Composed image cache changed')
    else:
        if image.exists(): raise ValueError('Unsealed composed image; preserve evidence before recovery')
        composition.compose(base,image,plan,binary)
        eb.save(receipt,dict(identity=identity,image_sha256=file_sha(image)))
    return image,dict(**environment,composition_sha256=file_sha(receipt),base_image_sha256=plan['base_sha256'])


def verify_compat_receipt(path, prepared, output, slot, role, ci):
    d=json.loads(path.read_bytes()); meta=json.loads((prepared/slot/'private.json').read_bytes())
    c=next(c for c in json.loads((output/slot/'QUALIFIED.json').read_bytes())['conditions'] if c['condition']==f'C{ci:02}')
    if d.get('status')!='passed' or d.get('slot')!=slot or d.get('role')!=role or d.get('condition')!=f'C{ci:02}' or d.get('binary_sha256')!=c['binary_sha256'] or d.get('input_binding')!=file_sha(prepared/slot/'private.json') or d.get('reference_sha256')!=file_sha(output/slot/'REFERENCE_PRIVATE.json') or d.get('scope')!='full':
        raise ValueError('TCG receipt artifact/input/scope mismatch')
    xs=corpus.cases(meta)
    count=len(xs)
    if d.get('cases')!=count: raise ValueError('TCG case coverage mismatch')


def build(prepared, out, resume=False, phase='all', max_minutes=180):
    prepared=prepared.resolve(); out=out.resolve()
    if not 10<=max_minutes<=360: raise ValueError('MaxMinutes must be 10–360')
    plan=json.loads((prepared/'PREPARED.json').read_bytes())
    if len(plan['programs'])!=30 or tuple(plan['conditions'])!=corpus.CONDITIONS: raise ValueError('Unexpected corpus plan')
    if out.exists() and not resume: raise ValueError('Output exists; use -Resume for verified continuation')
    out.mkdir(parents=True,exist_ok=True)
    lockpath=out/'ACTIVE.lock'
    with lockpath.open('x',encoding='utf-8') as f: f.write(str(__import__('os').getpid()))
    attempt=out/'attempts'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'); attempt.mkdir(parents=True)
    started=time.monotonic(); state=dict(stage='validating inputs',phase='setup',slot=None,program=None,tier=None,condition=None,completed_variants=0,total_variants=300,completed_programs=0,total_programs=30)
    mutex=threading.Lock(); stop=threading.Event()
    def event(kind,**kw):
        with mutex:
            state.update(kw)
            row=dict(time_utc=datetime.now(timezone.utc).isoformat(),event=kind,attempt=attempt.name,elapsed_s=round(time.monotonic()-started,1),**state)
            with (out/'PROGRESS.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps(row)+'\n')
    def heartbeat():
        while not stop.wait(10): event('heartbeat')
    event('started'); threading.Thread(target=heartbeat,daemon=True).start()
    try:
        script=Path(corpus.__file__).read_bytes(); script_sha=corpus.sha(script)
        binding=dict(schema=2,prepared=tree_hashes(prepared),script_sha256=script_sha,
            driver_sha256=file_sha(Path(__file__)),helpers_sha256=file_sha(Path(eb.__file__)),
            pipeline_sha256=file_sha(Path(__file__).with_name('variant_pipeline.py')),
            mapping_sha256=file_sha(ROOT/'configs/external_study/programs.csv'),
            interfaces_sha256=file_sha(Path(__file__).with_name('interfaces.json')))
        if resume and not (out/'RUN_BINDING.json').exists(): raise ValueError('Legacy output cannot be resumed with changed generator; preserve it and use a new run')
        bind_run(out,prepared,binding)
        if not (out/'BUILD_SCRIPT_PRIVATE.py').exists(): (out/'BUILD_SCRIPT_PRIVATE.py').write_bytes(script)
        if file_sha(out/'BUILD_SCRIPT_PRIVATE.py')!=script_sha: raise ValueError('Saved generator changed')
        metas={r['slot']:json.loads((prepared/r['slot']/'private.json').read_bytes()) for r in plan['programs']}
        sys.path.insert(0,str(ROOT/'tools/route_screen')); sys.path[:0]=[str(eb.CODE_ROOT/'src'),str(eb.CODE_ROOT)]
        from decept_re.kaggle.study_v2_validation import check_isolation, compiler_dependency_probe, settings
        from decept_re.kaggle.tool_functional import create_vm_sandbox, prepare_compiler_cache
        from decept_re.kaggle.control_gate import compiler_image
        import screen_runner as screen

        def execute_vm(label, vmsettings, image, environment, action):
            vmout=attempt/label; vmout.mkdir()
            env=dict(settings=vmsettings,image_sha256=file_sha(image),qemu_sha256=file_sha(vmsettings['qemu']),kernel_sha256=file_sha(Path(vmsettings['original_assets'])/'kernel'),**environment)
            envpath=environment_record(out,label)
            bound(envpath,env)
            owned=None; primary=None
            try:
                event('vm_start',phase=label,stage='booting '+label)
                with create_vm_sandbox(vmsettings,image,vmout/'VM.log',root=eb.CODE_ROOT,lifetime=max_minutes*60) as guest:
                    owned=guest.process; check_isolation(guest,lambda x:eb.save(vmout/'ISOLATION.json',x))
                    def cmd(command,timeout=65):
                        r=guest.shell(command,timeout=timeout)
                        logdir=vmout/'commands'; logdir.mkdir(exist_ok=True)
                        eb.save(logdir/(uuid.uuid4().hex+'.json'),dict(command=command,returncode=r.returncode,timed_out=r.timed_out,output=r.output))
                        if r.returncode or r.timed_out: raise RuntimeError('Guest command failed; retained attempt log: '+label)
                        return r.output.strip()
                    action(cmd,vmout)
            except BaseException as error: primary=error; raise
            finally:
                cleanup=screen.guest_cleanup_report(owned); eb.save(vmout/'CLEANUP.json',cleanup); screen.enforce_guest_cleanup(cleanup,primary)
            phase_record=dict(environment_path=envpath.relative_to(out).as_posix(),environment_sha256=file_sha(envpath),cleanup_path=(vmout/'CLEANUP.json').relative_to(out).as_posix(),cleanup_sha256=file_sha(vmout/'CLEANUP.json'))
            eb.save(vmout/'PHASE_SUCCESS.json',phase_record)
            pointer=out/f'PHASE_{label}.json'
            if pointer.exists(): (vmout/'PRIOR_PHASE_POINTER.json').write_bytes(pointer.read_bytes())
            eb.save(pointer,phase_record)

        def upload(cmd, files):
            eb.UP_CHUNK=12000; event('upload_started',stage='batch input transfer')
            for command in eb.upload_commands(eb.pack(files)): cmd(command)

        def worker(cmd, slot, args, vmout):
            script_code=(f"import subprocess,os\nos.environ['QUALIFICATION_EVIDENCE']=os.path.abspath('pkg/{slot}/EVIDENCE_PRIVATE.jsonl')\nopen(os.environ['QUALIFICATION_EVIDENCE'],'w').close()\nf=open('pkg/worker.log','w')\n"
                f"try:\n r=subprocess.run(['python3','-S','pkg/build.py',{args!r}[0],'pkg/{slot}',*{args!r}[1:]],stdout=f,stderr=f,timeout=570)\n code=r.returncode\n"
                "except subprocess.TimeoutExpired:\n code=124\nfinally:\n f.close()\nprint(code)")
            code=int(cmd(eb.pyexec(script_code),timeout=595))
            capture_evidence(cmd,slot,vmout)
            if code:
                raw=base64.b64decode(cmd(eb.pycmd("import base64; print(base64.b64encode(open('pkg/worker.log','rb').read()).decode())")))
                (vmout/f'{slot}-{uuid.uuid4().hex}-FAILURE_PRIVATE.log').write_bytes(raw)
                raise ValueError('Gate failed for '+slot+'; see private attempt log')

        def capture_evidence(cmd,slot,vmout):
            info=json.loads(cmd(eb.pycmd(f"import pathlib,gzip,hashlib,json; p=pathlib.Path('pkg/{slot}/EVIDENCE_PRIVATE.jsonl'); b=gzip.compress(p.read_bytes() if p.exists() else b''); pathlib.Path('pkg/evidence.gz').write_bytes(b); print(json.dumps(dict(size=len(b),sha256=hashlib.sha256(b).hexdigest())))")))
            blob=download_verified(lambda offset,n:cmd(eb.pycmd(f"import base64; f=open('pkg/evidence.gz','rb'); f.seek({offset}); print(base64.b64encode(f.read({n})).decode())")),info['size'],info['sha256'])
            if corpus.sha(blob)!=info['sha256']: raise ValueError('Evidence transfer hash mismatch')
            (vmout/f'{slot}-{uuid.uuid4().hex}-EVIDENCE_PRIVATE.jsonl.gz').write_bytes(blob)

        def download(cmd, slot, destination, vmout):
            allowed=program_files(metas[slot])
            script_code=("import tarfile,json,hashlib\nwith tarfile.open('pkg/export.tgz','w:gz') as t:\n"
                f" for name in {allowed!r}: t.add('pkg/{slot}/'+name,arcname=name,recursive=False)\n"
                "b=open('pkg/export.tgz','rb').read(); print(json.dumps(dict(size=len(b),sha256=hashlib.sha256(b).hexdigest())))")
            info=json.loads(cmd(eb.pyexec(script_code)))
            if not 0<info['size']<=16*1024*1024: raise ValueError('Unexpected archive size')
            blob=download_verified(lambda offset,n:cmd(eb.pycmd(f"import base64; f=open('pkg/export.tgz','rb'); f.seek({offset}); print(base64.b64encode(f.read({n})).decode())")),info['size'],info['sha256'])
            (vmout/f'{slot}-export.tgz').write_bytes(blob)
            extract_verified(blob,info['sha256'],destination,allowed)

        if phase in ('all','build'):
            done=[]
            for r in plan['programs']:
                if (out/r['slot']).exists(): verify_program(out/r['slot'],metas[r['slot']],script_sha,file_sha(prepared/r['slot']/'private.json')); done.append(r['slot'])
            event('resume_verified',phase='tcg-build',completed_programs=len(done),completed_variants=10*len(done),total_variants=300)
            todo=[r for r in plan['programs'] if r['slot'] not in done]
            if todo or not phase_verified(out,'tcg-build'):
                imageout=out/'compiler-assets'; image=imageout/'compiler.cpio.gz'
                if not image.exists():
                    imageout.mkdir(exist_ok=True); prepare_compiler_cache(ROOT,imageout/'compiler-cache'); image=compiler_image(ROOT,imageout,time.monotonic()+eb.IMAGE_DEADLINE)
                vmsettings=settings(ROOT,compiler=True); vmsettings.update(accelerator='tcg,thread=single',boot_seconds=420,command_seconds=600,process_cpu_seconds=max_minutes*60)
                def build_action(cmd, vmout):
                    if json.loads(cmd(compiler_dependency_probe())).get('status')!='passed': raise ValueError('Compiler preflight failed')
                    toolchain=dict(gcc=cmd('gcc --version').splitlines()[0],triple=cmd('gcc -dumpmachine'),objcopy=cmd('objcopy --version').splitlines()[0])
                    if toolchain['triple']!='x86_64-linux-gnu': raise ValueError('Wrong compiler target')
                    bound(out/'TOOLCHAIN.json',toolchain)
                    files={'build.py':script}
                    for r in todo:
                        folder=prepared/r['slot']; files.update({r['slot']+'/'+p.relative_to(folder).as_posix():p.read_bytes() for p in folder.rglob('*') if p.is_file()})
                    upload(cmd,files)
                    for r in todo:
                        slot=r['slot']; event('program_started',stage='TCG full qualification',slot=slot,program=r['program'],tier=r['tier'])
                        for ci,condition in enumerate(corpus.CONDITIONS,1):
                            event('variant_started',condition=f'C{ci:02} '+condition); worker(cmd,slot,['build-one','--condition',condition],vmout)
                            c=json.loads(cmd(eb.pycmd(f"print(open('pkg/{slot}/REPORT_C{ci:02}.json').read())")))
                            eb.save(vmout/slot/f'REPORT_C{ci:02}.json',c)
                            event('variant_passed',completed_variants=state['completed_variants']+1,cases=c['equivalence_cases'])
                            print(f'TCG {state["completed_variants"]}/300 | {slot} C{ci:02} passed',flush=True)
                        staging=vmout/('transfer-'+slot); download(cmd,slot,staging,vmout)
                        validate_transfer(staging,metas[slot],file_sha(prepared/slot/'private.json'),script_sha)
                        eb.save(staging/'FILES.json',dict(files=tree_hashes(staging),input_binding=corpus.sha(json.dumps(metas[slot],sort_keys=True).encode()),private_json_sha256=file_sha(prepared/slot/'private.json'),script_sha256=script_sha))
                        if (out/slot).exists(): raise ValueError('Refuse to overwrite completed program')
                        shutil.copytree(staging,out/slot); event('program_passed',completed_programs=state['completed_programs']+1)
                execute_vm('tcg-build',vmsettings,image,{},build_action)
            else:
                vmsettings=settings(ROOT,compiler=True); vmsettings.update(accelerator='tcg,thread=single',boot_seconds=420,command_seconds=600,process_cpu_seconds=max_minutes*60)
                image=out/'compiler-assets/compiler.cpio.gz'
                bound(out/'ENV_tcg-build.json',dict(settings=vmsettings,image_sha256=file_sha(image),qemu_sha256=file_sha(vmsettings['qemu']),kernel_sha256=file_sha(Path(vmsettings['original_assets'])/'kernel')))
            corpus.seal(prepared,out,build_only=True)
            event('build_qualified',phase='tcg-build',stage='TCG passed; TCG compatibility still required',completed_programs=30,completed_variants=300)
        if phase in ('all','tcg'):
            verify_build_marker(prepared,out,script_sha)
            for r in plan['programs']: verify_program(out/r['slot'],metas[r['slot']],script_sha,file_sha(prepared/r['slot']/'private.json'))
            for role in ('analysis','oracle'):
                vmsettings,image,environment=evaluation_environment(role)
                event('compose_image',phase='tcg-'+role,stage='verifying bootable role image')
                image,environment=compose_evaluation_image(role,image,environment,prepared,out)
                requests=[]; done=0; per_program={r['slot']:0 for r in plan['programs']}
                for r in plan['programs']:
                    for ci,condition in enumerate(corpus.CONDITIONS if role=='analysis' else ('baseline',),1):
                        receipt=out/'tcg'/role/r['slot']/f'TCG_{role}_C{ci:02}.json'
                        if receipt.exists(): verify_compat_receipt(receipt,prepared,out,r['slot'],role,ci); done+=1; per_program[r['slot']]+=1
                        else: requests.append((r,ci,condition))
                total=300 if role=='analysis' else 30
                per_count=10 if role=='analysis' else 1
                event('resume_verified',phase='tcg-'+role,completed_programs=sum(n==per_count for n in per_program.values()),completed_variants=done,total_variants=total)
                def compat_action(cmd,vmout):
                    files={'build.py':script}
                    for slot in {r['slot'] for r,_,_ in requests}:
                        files[slot+'/private.json']=(prepared/slot/'private.json').read_bytes(); files[slot+'/pristine']=(prepared/slot/'pristine').read_bytes()
                        for rel in program_files(): files[slot+'/'+rel]=(out/slot/rel).read_bytes()
                    upload(cmd,files)
                    for r,ci,condition in requests:
                        slot=r['slot']; event('variant_started',stage='TCG exact-artifact compatibility',slot=slot,program=r['program'],tier=r['tier'],condition=f'C{ci:02} '+condition)
                        worker(cmd,slot,['compat-one','--role',role,'--condition',condition],vmout)
                        report=json.loads(cmd(eb.pycmd(f"print(open('pkg/{slot}/TCG_{role}_C{ci:02}.json').read())")))
                        receipt=out/'tcg'/role/slot/f'TCG_{role}_C{ci:02}.json'; eb.save(receipt,report)
                        verify_compat_receipt(receipt,prepared,out,slot,role,ci)
                        per_program[slot]+=1
                        event('variant_passed',completed_variants=state['completed_variants']+1,completed_programs=sum(n==per_count for n in per_program.values()),cases=report['cases'])
                        print(f'TCG {role} {state["completed_variants"]}/{total} | {slot} C{ci:02} passed',flush=True)
                # Verify environment bindings even when every receipt is reusable.
                if requests or not phase_verified(out,'tcg-'+role): execute_vm('tcg-'+role,vmsettings,image,environment,compat_action)
                else:
                    env=dict(settings=vmsettings,image_sha256=file_sha(image),qemu_sha256=file_sha(vmsettings['qemu']),kernel_sha256=file_sha(Path(vmsettings['original_assets'])/'kernel'),**environment)
                    bound(environment_record(out,'tcg-'+role),env)
            corpus.seal(prepared,out)
            event('ready',stage='TCG qualification + TCG compatibility passed',phase='complete',completed_programs=30,completed_variants=300,total_variants=300)
    except BaseException as error:
        eb.save(attempt/'FAILED.json',dict(status='interrupted' if isinstance(error,KeyboardInterrupt) else 'not-qualified',error_type=type(error).__name__))
        event('stopped' if isinstance(error,KeyboardInterrupt) else 'failed',stage=type(error).__name__); raise
    finally:
        stop.set(); lockpath.unlink(missing_ok=True)


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--prepared',type=Path,required=True); p.add_argument('--out',type=Path,required=True)
    p.add_argument('--resume',action='store_true'); p.add_argument('--phase',choices=['all','build','tcg'],default='all'); p.add_argument('--max-minutes',type=int,default=180)
    a=p.parse_args(); build(a.prepared,a.out,a.resume,a.phase,a.max_minutes)


if __name__=='__main__': main()
