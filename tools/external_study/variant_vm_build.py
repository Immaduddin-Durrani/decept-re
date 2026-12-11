"""Run offline variant qualification in the pinned isolated Linux compiler VM.

No model/API calls. Keeps every generated source, report and failure; no corpus
is approved unless all 30 programs / 300 variants pass. This does not launch
research episodes. User can run this directly from PowerShell.
"""
import argparse
import base64
import json
from pathlib import Path
import sys
import time
from datetime import datetime, timezone
import threading

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
import external_build as eb


def build(prepared, out):
    sys.path.insert(0,str(ROOT/'tools/route_screen'))
    sys.path[:0]=[str(eb.CODE_ROOT/'src'),str(eb.CODE_ROOT)]
    from decept_re.kaggle.study_v2_validation import check_isolation, compiler_dependency_probe, settings
    from tier1_materials import compiler_image, create_vm_sandbox, prepare_compiler_cache
    import screen_runner as screen
    plan=json.loads((prepared/'PREPARED.json').read_bytes())
    if len(plan['programs'])!=30: raise ValueError('Expected 30 programs')
    if out.exists(): raise ValueError('Build output must be new')
    out.mkdir(parents=True)
    started=time.monotonic(); completed=0; finished_programs=0
    state=dict(stage='preparing compiler',slot=None,program=None,tier=None,condition=None)
    lock=threading.Lock(); stop=threading.Event()
    def event(kind, **kw):
        with lock:
            state.update(kw)
            row=dict(time_utc=datetime.now(timezone.utc).isoformat(),event=kind,
                     elapsed_s=round(time.monotonic()-started,1),completed_variants=completed,
                     total_variants=300,completed_programs=finished_programs,total_programs=30,**state)
            with (out/'PROGRESS.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps(row)+'\n')
    def heartbeat():
        while not stop.wait(10): event('heartbeat')
    event('started'); threading.Thread(target=heartbeat,daemon=True).start()
    prepare_compiler_cache(ROOT,out/'compiler-cache')
    image=compiler_image(ROOT,out,time.monotonic()+eb.IMAGE_DEADLINE)
    owned=None; primary=None
    try:
        vm_settings=settings(ROOT,compiler=True)
        vm_settings.update(accelerator='tcg',boot_seconds=420,process_cpu_seconds=7200,command_seconds=600)
        with create_vm_sandbox(vm_settings,image,out/'COMPILER.log',root=eb.CODE_ROOT,lifetime=3600) as guest:
            owned=guest.process
            check_isolation(guest,lambda x:eb.save(out/'ISOLATION.json',x))
            def cmd(command,timeout=65):
                r=guest.shell(command,timeout=timeout)
                if r.returncode or r.timed_out:
                    raise RuntimeError('Compiler VM command failed; retained in private logs')
                return r.output.strip()
            if json.loads(cmd(compiler_dependency_probe())).get('status')!='passed': raise ValueError('Compiler preflight failed')
            eb.save(out/'TOOLCHAIN.json',dict(gcc=cmd('gcc --version').splitlines()[0],triple=cmd('gcc -dumpmachine'),objcopy=cmd('objcopy --version').splitlines()[0]))
            files={p.relative_to(prepared).as_posix():p.read_bytes() for p in prepared.rglob('*') if p.is_file()}
            files['build.py']=(Path(__file__).with_name('variant_corpus.py')).read_bytes()
            (out/'BUILD_SCRIPT_PRIVATE.py').write_bytes(files['build.py'])
            eb.save(out/'INPUT_HASHES_PRIVATE.json',{n:eb.sha256(b) for n,b in files.items()})
            eb.UP_CHUNK=12000
            event('upload_started',stage='transferring private inputs')
            for command in eb.upload_commands(eb.pack(files)): cmd(command)
            # Run each program separately; no generated input or answer printed.
            for row in plan['programs']:
                slot=row['slot']; print('QUALIFY',slot,row['program'],flush=True)
                event('program_started',stage='qualifying',slot=slot,program=row['program'],tier=row['tier'])
                for ci,condition in enumerate(plan['conditions'],1):
                    event('variant_started',condition=f'C{ci:02} '+condition)
                    script=("import subprocess; f=open('pkg/worker.log','w'); "
                            f"r=subprocess.run(['python3','-S','pkg/build.py','build-one','pkg/{slot}','--condition','{condition}'],stdout=f,stderr=f,timeout=570); "
                            "print(r.returncode)")
                    code=int(cmd(eb.pycmd(script),timeout=595))
                    if code:
                        data=base64.b64decode(cmd(eb.pycmd("import base64; print(base64.b64encode(open('pkg/worker.log','rb').read()).decode())")))
                        (out/f'{slot}-C{ci:02}-FAILURE_PRIVATE.log').write_bytes(data)
                        raise ValueError('Qualification failed: '+slot+f'/C{ci:02}; see private failure log')
                    c=json.loads(cmd(eb.pycmd(f"print(open('pkg/{slot}/REPORT_C{ci:02}.json').read())")))
                    eb.save(out/slot/f'REPORT_C{ci:02}.json',c)
                    completed+=1
                    event('variant_passed',cases=c['equivalence_cases'])
                    print(f'  {completed}/300 variants | {slot} C{ci:02} passed | {c["equivalence_cases"]} cases',flush=True)
                report=json.loads(cmd(eb.pycmd(f"print(open('pkg/{slot}/QUALIFIED.json').read())")))
                eb.save(out/slot/'QUALIFIED.json',report)
                for c in report['conditions']:
                    rel=f'{slot}/qualified/{c["condition"]}/program'
                    size=int(cmd(eb.pycmd(f"import os; print(os.path.getsize('pkg/{rel}'))")))
                    data=b''.join(base64.b64decode(cmd(eb.pycmd(
                        f"import base64; f=open('pkg/{rel}','rb'); f.seek({i}); print(base64.b64encode(f.read({eb.DOWN_CHUNK})).decode())"))) for i in range(0,size,eb.DOWN_CHUNK))
                    if eb.sha256(data)!=c['binary_sha256']: raise ValueError('Transfer hash mismatch')
                    path=out/rel; path.parent.mkdir(parents=True,exist_ok=True); path.write_bytes(data)
                print('PASSED',slot,'10 variants',report['cases'],'cases each',flush=True)
                finished_programs+=1; event('program_passed')
    except BaseException as error:
        primary=error
        eb.save(out/'FAILED.json',dict(status='interrupted' if isinstance(error,KeyboardInterrupt) else 'not-qualified',error_type=type(error).__name__))
        event('stopped' if isinstance(error,KeyboardInterrupt) else 'failed',stage=type(error).__name__)
        raise
    finally:
        report=screen.guest_cleanup_report(owned)
        eb.save(out/'COMPILER-CLEANUP.json',report)
        screen.enforce_guest_cleanup(report,primary)
        stop.set()
        # Compiler images/cache/evidence intentionally retained; no host file deletion.
    # Approval follows successful VM exit/cleanup, never precedes it.
    try:
        from variant_corpus import seal
        seal(prepared,out)
        event('ready',stage='all 300 variants qualified; compiler cleanup passed')
    except BaseException as error:
        eb.save(out/'FAILED.json',dict(status='not-qualified',error_type=type(error).__name__))
        event('failed',stage='final corpus seal failed')
        raise


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--prepared',type=Path,required=True); p.add_argument('--out',type=Path,required=True)
    a=p.parse_args(); build(a.prepared.resolve(),a.out.resolve())
