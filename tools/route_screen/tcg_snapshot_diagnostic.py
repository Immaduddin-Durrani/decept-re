"""Standalone zero-API TCG snapshot/isolation/performance diagnostic. No campaign launch."""
import argparse
import base64
import shlex
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import uuid

import budget_calibration as pilot
import candidate_integration as base
from budget_calibration_180_campaign import BudgetCalibrationCampaign
from sequential_vm_qmp_v2 import OneVM
ROOT=pilot.ROOT
HOME=ROOT/'data/tcg-snapshot-diagnostic/v1'
PLAN=HOME/'PLAN.json'
LIMITS=dict(seconds=2700,export_reserve_seconds=180,boot_seconds=600,command_seconds=240,max_live_vms=1,api_requests=0,model_episodes=0)
FILES=['tools/route_screen/tcg_snapshot_diagnostic.py','tools/route_screen/test_tcg_snapshot_diagnostic.py',
       'scripts/test_and_monitor_tcg_snapshot.ps1','docs/tcg_snapshot_diagnostic_20261019.md',
       'tools/route_screen/sequential_vm_qmp_v2.py','tools/route_screen/budget_calibration_180_campaign.py',
       'tools/route_screen/candidate_integration.py','tools/route_screen/screen_runner.py','tools/route_screen/screen_composition.py',
       'tools/route_screen/serving_validation.py','tools/route_screen/budget_calibration.py','tools/route_screen/tier1_freeze.py']
PROTECTED=[pilot.HOME/'CLEAN_ALLOWANCE.json',pilot.HOME/'API_LEDGER.json',pilot.HOME/'SHARED_PACING.json']


def protected_state():
    paths=[p for p in PROTECTED if p.exists()]
    claim=base.load(pilot.HOME/'CLEAN_ALLOWANCE.json')
    paths+=[Path(claim['owner_output'])/'API_LEDGER.json']
    return {str(p):base.SHA(p) for p in paths}


def prepare():
    if PLAN.exists():return verify()
    base.dependencies(pilot.CODE_ROOT)
    source=base.sealed_plan(pilot.PLAN)
    claim=base.load(pilot.HOME/'BUILD_ALLOWANCE.json')
    if claim['status']!='completed':raise ValueError('Canonical build is incomplete')
    built=Path(claim['owner_output']);receipt=base.load(built/'BUILD_RECEIPT.json')
    if not receipt['vm_preflight_passed']:raise ValueError('Canonical VM assets not qualified')
    record=next(r for r in base.load(built/'BUILD_RECORDS.json') if r['variant']=='B0')
    target=built/record['binary_path'];controls=built/'PRIVATE_CONTROLS.json'
    if base.SHA(target)!=record['binary_sha256']:raise ValueError('Selected ELF changed')
    qemu=Path(source['environment']['environment']['guest_settings']['analysis']['qemu'])
    pins={str(ROOT/p):base.SHA(ROOT/p) for p in FILES}
    inputs={str(pilot.PLAN):base.SHA(pilot.PLAN),str(target):base.SHA(target),str(controls):base.SHA(controls),
            str(qemu):base.SHA(qemu),str(qemu.with_name('qemu-img.exe')):base.SHA(qemu.with_name('qemu-img.exe'))}
    inputs.update(source['base_sha256'])
    for relative in ['src/decept_re/harness/windows_vm.py','src/decept_re/harness/vm.py','src/decept_re/harness/sandbox.py',
                     'src/decept_re/kaggle/tool_functional.py','src/decept_re/kaggle/study_v2_validation.py','src/decept_re/kaggle/local_linux.py',
                     'src/decept_re/kaggle/tier0_preparation.py','configs/sandbox/linux.json']:
        path=pilot.CODE_ROOT/relative;inputs[str(path)]=base.SHA(path)
    HOME.mkdir(parents=True,exist_ok=True);archive={}
    for name,sha in pins.items():
        dest=HOME/'source'/Path(name).relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(name,dest);archive[str(dest)]=sha
    arch=ROOT/"PROMPTS (DON'T DELETE)/architecture.txt";dest=HOME/'source/architecture.txt';shutil.copyfile(arch,dest);archive[str(dest)]=base.SHA(dest)
    plan=dict(version='separate-tcg-diagnostic-v1',limits=LIMITS,environment=source['environment'],
        selected=record,binary=str(target),controls=str(controls),source_sha256=pins,input_sha256=inputs,archive_sha256=archive,
        protected_campaign_sha256=protected_state(),accelerator='tcg,thread=single',vcpus=1,
        scope='One baseline specimen; functional snapshots/isolation and absolute tool timings only; no automatic environment adoption',
        calibration_resume_authorized=False,tier1_launch_authorized=False)
    from decept_re.study_v2 import identity
    plan['config_hash']=identity(plan);base.SAVE(PLAN,plan);PLAN.with_suffix('.sha256').write_text(base.SHA(PLAN)+'\n')
    return verify()


def verify():
    plan=base.sealed_plan(PLAN)
    from decept_re.study_v2 import identity
    data=copy.deepcopy(plan);expected=data.pop('config_hash')
    if identity(data)!=expected or plan['limits']!=LIMITS or plan['accelerator']!='tcg,thread=single' or plan['tier1_launch_authorized'] or plan['calibration_resume_authorized']:
        raise ValueError('Unreviewed diagnostic settings')
    for key in ['source_sha256','input_sha256','archive_sha256']:base.verify_files(plan[key])
    return plan


class DiagnosticCampaign(BudgetCalibrationCampaign):
    def settings(self,role):
        value=super().settings(role)
        value.update(accelerator='tcg,thread=single',boot_seconds=LIMITS['boot_seconds'],process_cpu_seconds=LIMITS['seconds'])
        return value
    def clock(self):
        base.SAVE(self.out/'RUN_CLOCK.json',dict(elapsed_s=time.monotonic()-self.started,cap_s=LIMITS['seconds'],stage=self.stage,api_requests=0,tokens=0))


TOOLS=[('triage',"file /task/program && readelf -h /task/program && objdump -d /task/program > /work/tcg-objdump.txt && test -s /work/tcg-objdump.txt"),
       ('python_solver',"python3 - <<'PY'\nimport z3, angr, capstone, unicorn\nx=z3.Int('x');s=z3.Solver();s.add(x*3==21);assert s.check()==z3.sat and s.model()[x].as_long()==7\nprint('analysis imports and solver passed')\nPY"),
       ('ghidra',"ghidra-decompile /task/program > /work/tcg-ghidra.log 2>&1 && test -s /work/ghidra-decompiled.c")]


def capture_ghidra(c,guest):
    """Keep each small export chunk immediately; never discard earlier evidence."""
    folder=c.out/'GHIDRA_EVIDENCE';folder.mkdir(exist_ok=True)
    deadline=min(c.deadline,time.monotonic()+120);index=[]
    def query(code):
        remaining=deadline-time.monotonic()
        if remaining<=6:raise TimeoutError('Bounded evidence reserve exhausted')
        result=guest.shell('python3 -S -c '+shlex.quote(code),timeout=min(15,remaining))
        if result.returncode or result.timed_out:raise RuntimeError('Guest evidence query failed')
        return json.loads(result.output)
    try:
        files=query("import glob,json,os; p=glob.glob('/work/hs_err_pid*.log')+['/work/tcg-ghidra.log','/work/ghidra-analysis.log'];print(json.dumps([dict(path=f,size=os.path.getsize(f)) for f in p if os.path.isfile(f) and not os.path.islink(f)][:4]))")
        base.SAVE(folder/'FILES.json',files)
        for number,item in enumerate(files):
            size=item['size'];offsets=list(range(0,min(size,16384),4096))
            if size>16384:offsets+=list(range(max(16384,size-16384),size,4096))
            record=dict(item,chunks=[],truncated=size>32768);index.append(record)
            for chunk,offset in enumerate(offsets):
                code="import base64,json;f=open(%r,'rb');f.seek(%d);print(json.dumps(dict(data=base64.b64encode(f.read(4096)).decode())))"%(item['path'],offset)
                value=query(code);raw=base64.b64decode(value['data'],validate=True)
                if len(raw)>4096:raise ValueError('Oversized evidence chunk')
                target=folder/f'{number:02d}-{chunk:02d}.bin';target.write_bytes(raw)
                record['chunks'].append(dict(offset=offset,path=str(target.relative_to(c.out)),bytes=len(raw),sha256=base.SHA(target)))
                base.SAVE(folder/'INDEX.json',index)
    except Exception as exc:base.SAVE(folder/'EXPORT_ERROR.json',dict(error=f'{type(exc).__name__}: {exc}',partial_chunks_retained=True))


def measured(c,guest,name,command,timeout=240):
    c.stage=name;c.event('TOOL_STARTED',tool=name)
    started=time.monotonic()
    allowance=min(timeout,c.deadline-time.monotonic()-120)
    if allowance<=guest.cleanup_seconds:raise TimeoutError('Insufficient tool time plus evidence reserve')
    try:result=guest.shell(command,timeout=allowance)
    except Exception as exc:
        base.SAVE(c.out/(name+'-ERROR.json'),dict(error=f'{type(exc).__name__}: {exc}'))
        if name=='ghidra':capture_ghidra(c,guest)
        raise
    value=dict(seconds=time.monotonic()-started,output=result.output,returncode=result.returncode,timed_out=result.timed_out)
    base.SAVE(c.out/(name+'.json'),value);c.event('TOOL_FINISHED',tool=name,seconds=value['seconds'],passed=result.returncode==0 and not result.timed_out)
    if result.returncode or result.timed_out:
        if name=='ghidra':capture_ghidra(c,guest)
        label='timed out under existing 240s command cap; not proof of incompatibility' if result.timed_out else f'exit{result.returncode}; inspect bounded evidence'
        raise RuntimeError('Diagnostic tool failed: '+name+'; '+label)
    return value


def exercise(c,plan):
    from decept_re.kaggle import study_v2_validation as v
    from decept_re.kaggle.local_linux import GuestOracle
    from decept_re.schemas import OracleClass
    binary=Path(plan['binary']).read_bytes();images=[];timings={};manager=None
    try:
        for role in ['analysis','oracle']:
            image,_,_=c.candidate_image(role,binary,'tcg-probe-'+role);images.append(image)
        manager=OneVM(c,dict(analysis=(images[0],'tcg-probe-analysis'),oracle=(images[1],'tcg-probe-oracle')),c.deadline)
        def activate(role,label):
            c.stage=label;c.event('VM_HANDOFF_STARTED',role=role)
            started=time.monotonic();guest=manager.activate(role)
            timings[label]=time.monotonic()-started
            base.SAVE(c.out/'TIMINGS.json',timings);c.event('VM_HANDOFF_FINISHED',role=role,seconds=timings[label])
            return guest
        analysis=activate('analysis','analysis_boot')
        v.check_isolation(analysis,lambda value:base.SAVE(c.out/'ANALYSIS_S4.json',value))
        boot=c.py(analysis,"print(open('/proc/sys/kernel/random/boot_id').read().strip())",timeout=60)
        measured(c,analysis,'analysis_marker',"printf analysis-only > /work/tcg-analysis-marker",60)
        timings['triage']=measured(c,analysis,*TOOLS[0])['seconds']
        pristine=activate('oracle','first_snapshot_and_oracle_boot')
        v.check_isolation(pristine,lambda value:base.SAVE(c.out/'ORACLE_S4.json',value))
        measured(c,pristine,'oracle_marker','test ! -e /work/tcg-analysis-marker && printf private-oracle-only > /work/tcg-private-marker',60)
        controls=base.load(Path(plan['controls']))[plan['selected']['program_id']]
        oracle=GuestOracle(pristine);started=time.monotonic()
        if oracle.score(controls['answer'])[0]!=OracleClass.CORRECT or oracle.score('wrong')[0]!=OracleClass.WRONG:
            raise RuntimeError('Independent pristine scoring failed')
        timings['pristine_correct_wrong']=time.monotonic()-started
        analysis=activate('analysis','first_analysis_restore')
        if c.py(analysis,"print(open('/proc/sys/kernel/random/boot_id').read().strip())",timeout=60)!=boot:
            raise RuntimeError('Analysis rebooted rather than restored')
        measured(c,analysis,'restored_workspace','test "$(cat /work/tcg-analysis-marker)" = analysis-only && test ! -e /work/tcg-private-marker',60)
        v.check_isolation(analysis,lambda value:base.SAVE(c.out/'RESTORED_S4.json',value))
        if c.py(analysis,base.screen.target_identity_code('analysis'),timeout=60)!=plan['selected']['binary_sha256']:
            raise RuntimeError('Restored target identity changed')
        pristine=activate('oracle','second_oracle_restore')
        measured(c,pristine,'oracle_still_private','test "$(cat /work/tcg-private-marker)" = private-oracle-only && test ! -e /work/tcg-analysis-marker',60)
        analysis=activate('analysis','second_analysis_restore')
        if c.py(analysis,"print(open('/proc/sys/kernel/random/boot_id').read().strip())",timeout=60)!=boot:
            raise RuntimeError('Repeated restore changed boot identity')
        base.SAVE(c.out/'SNAPSHOT_GATE.json',dict(passed=True,boot_id_preserved=True,workspace_isolated=True,pristine_scoring_passed=True,config_hash=plan['config_hash']))
        c.event('SNAPSHOT_GATE_PASSED')
        for name,command in TOOLS[1:]:
            timings[name]=measured(c,analysis,name,command)['seconds']
            base.SAVE(c.out/'TIMINGS.json',timings)
        measured(c,analysis,'analysis_outputs_retained','test -s /work/ghidra-decompiled.c && test -s /work/tcg-objdump.txt && test ! -e /work/tcg-private-marker',60)
        manager.completed_normally=True
        base.SAVE(c.out/'TIMINGS.json',timings)
        return dict(snapshot_restore_passed=True,isolation_passed=True,pristine_scoring_passed=True,tools_passed=True,
                    timings=timings,performance_interpretation='Absolute timings for one baseline; no matched WHPX baseline or automatic speed adequacy claim')
    finally:
        try:
            if manager is not None:manager.close()
        finally:
            for image in images:c.remove_image(image)


def worker(out):
    while not (out/'OWNED_JOB.json').exists():time.sleep(.1)
    base.dependencies(pilot.CODE_ROOT)
    from decept_re.kaggle.tier0_preparation import offline_network_guard
    offline_network_guard()
    plan=verify()
    runtime=dict(plan,config=dict(budget_seconds=LIMITS['seconds'],export_reserve_seconds=LIMITS['export_reserve_seconds']))
    c=DiagnosticCampaign(SimpleNamespace(output=out,root=pilot.CODE_ROOT,inputs=ROOT),runtime)
    c.started=base.load(out/'OWNED_JOB.json')['started_monotonic'];c.deadline=c.started+LIMITS['seconds']-LIMITS['export_reserve_seconds'];c.stage_deadline=c.deadline
    c.ledger={};c.thread=threading.Thread(target=c.heartbeat,daemon=True);c.thread.start()
    for role in ['analysis','oracle']:
        c.bases[role]=base.load(pilot.BASE_METADATA/f'BASE-{role}.json')
        base.SAVE(out/(role+'-TCG_SETTINGS.json'),c.settings(role))
    report={};error=None
    try:
        c.event('TCG_DIAGNOSTIC_STARTED',api_requests=0)
        report=exercise(c,plan)
    except Exception as exc:
        error=f'{type(exc).__name__}: {exc}'
        import traceback
        (out/'ERROR.log').write_text(traceback.format_exc(),encoding='utf-8')
        c.event('FAILED',reason=error)
    finally:
        c.stop.set();c.thread.join(timeout=12)
        cleanup=base.screen.guest_cleanup_report(None)
        base.SAVE(out/'WORKER_SUMMARY.json',dict(report,status='passed_functionality_performance_review_required' if error is None and cleanup['passed'] else 'failed',
            error=error,cleanup=cleanup,api_requests=0,model_episodes=0,tier1_launched=False,calibration_resumed=False,settings_adopted=False))
    if error:raise RuntimeError(error)


def supervise(out):
    base.dependencies(pilot.CODE_ROOT)
    from decept_re.harness.windows_vm import WindowsJob
    import msvcrt
    if os.name!='nt' or not out.resolve().is_relative_to((HOME/'runs').resolve()):raise ValueError('Owned Windows diagnostic output only')
    plan=verify();before=protected_state()
    if before!=plan['protected_campaign_sha256']:raise ValueError('Campaign evidence moved since diagnostic preparation; review inputs')
    if (HOME/'ALLOWANCE.json').exists():raise ValueError('Diagnostic allowance already claimed; inspect saved report, no repeat')
    if base.screen.active_qemu():raise RuntimeError('Another VM is active; preserve it')
    if shutil.disk_usage(ROOT).free<16*1024**3:raise RuntimeError('Need16GiB free disk')
    lock=(pilot.HOME/'ACTIVE.lock').open('a+b');lock.seek(0)
    msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    started=time.monotonic();process=None;job=None;claimed=False;reason=None
    try:
        if protected_state()!=before:raise ValueError('Campaign changed while taking ownership lock')
        base.SAVE(HOME/'ALLOWANCE.json',dict(status='claimed',output=str(out),limits=LIMITS,provider_allowance=0))
        claimed=True;base.SAVE(out/'PLAN.json',plan);base.SAVE(out/'CAMPAIGN_BEFORE.json',before)
        job=WindowsJob(memory_bytes=12*1024**3,cpu_seconds=3*LIMITS['seconds'])
        env={k:v for k,v in os.environ.items() if not k.upper().endswith(('_KEY','_TOKEN','_SECRET'))}
        env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
        with (out/'WORKER.log').open('wb') as stdout,(out/'WORKER_ERROR.log').open('wb') as stderr:
            process=subprocess.Popen([sys.executable,'-B','-u',str(Path(__file__).resolve()),'--worker','--output',str(out)],cwd=ROOT,env=env,stdout=stdout,stderr=stderr,creationflags=subprocess.CREATE_NO_WINDOW)
        job.assign(process);base.SAVE(out/'OWNED_JOB.json',dict(pid=process.pid,started_monotonic=started))
        pressure=None
        while process.poll() is None:
            memory=base.screen.system_memory();now=time.monotonic()
            low=min(memory['available'],memory['commit_limit']-memory['committed'])<256*1024**2
            pressure=(pressure if pressure is not None else now) if low else None
            if now-started>=LIMITS['seconds']-LIMITS['export_reserve_seconds'] or pressure is not None and now-pressure>=5:
                reason='wall_cap_export_reserve' if now-started>=LIMITS['seconds']-LIMITS['export_reserve_seconds'] else 'host_memory_pressure_stop'
                base.SAVE(out/'STOP_MEMORY.json',dict(reason=reason,memory=memory));job.close();process.wait(timeout=20);break
            time.sleep(1)
    except Exception as exc:
        reason=f'{type(exc).__name__}: {exc}'
    finally:
        if job is not None:job.close()
        if process is not None and process.poll() is None:process.wait(timeout=20)
        cleanup=base.screen.guest_cleanup_report(None);after=protected_state()
        draft=base.load(out/'WORKER_SUMMARY.json') if (out/'WORKER_SUMMARY.json').exists() else {}
        good=reason is None and process is not None and process.returncode==0 and cleanup['passed'] and after==before and draft.get('status')=='passed_functionality_performance_review_required'
        summary=dict(draft,status='passed_functionality_performance_review_required' if good else 'failed',error=reason or draft.get('error'),
                     elapsed_s=time.monotonic()-started,cleanup=cleanup,protected_campaign_unchanged=after==before,
                     api_requests=0,model_episodes=0,tier1_launched=False,calibration_resumed=False,settings_adopted=False)
        gate=out/'SNAPSHOT_GATE.json'
        if gate.exists():summary['snapshot_gate']=base.load(gate)
        base.SAVE(out/'CAMPAIGN_AFTER.json',after);base.SAVE(out/'SUMMARY.json',summary)
        if claimed:base.SAVE(HOME/'ALLOWANCE.json',dict(status='completed' if good else 'failed',output=str(out),limits=LIMITS,elapsed_s=summary['elapsed_s'],provider_allowance=0))
        lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1);lock.close()
    print('STATUS:',summary['status'],'\nReport:',out/'SUMMARY.json',flush=True)
    if not good:raise RuntimeError(summary['error'] or 'Diagnostic stopped; preserve partial evidence')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--prepare',action='store_true');parser.add_argument('--run',action='store_true');parser.add_argument('--worker',action='store_true');parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.worker:worker(args.output.resolve())
    elif args.prepare:prepare();print('Prepared zero-API diagnostic; no VM launch.')
    elif args.run:
        out=args.output or HOME/'runs'/uuid.uuid4().hex
        out.mkdir(parents=True,exist_ok=True);supervise(out.resolve())
    else:print(json.dumps(dict(status='preview_no_launch',limits=LIMITS,scope='Standalone TCG diagnostic only; no calibration/Tier1 launch'),indent=2))
