"""Explicit user-run original-PC VM gate. No model requests."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import candidate_integration as base
from tier1_freeze import ROOT,CODE_ROOT
base.dependencies(CODE_ROOT)
sys.path.insert(0,str(ROOT))
from tier1_emh_release import HOME as FREEZE,CAMPAIGN,PREP,load,write,sha
GATE=CAMPAIGN/'PAUSE_HANDOFF_GATE.json'


def binding():
    from portable.tier1_windows.pause_state import binding as value
    return value()


def require_gate():
    d=load(GATE)
    if (not d['passed'] or d['source_sha256']!=binding() or d['config_hash']!=load(FREEZE/'CONFIGURATION.json')['config_hash']
        or sha(Path(d['report']))!=d['report_sha256'] or time.time()-d['completed_epoch']>86400):
        raise ValueError('Current real-VM handoff gate required')
    return d


def publish_pointer(path,value,history):
    """Atomically refresh a receipt pointer;never overwrite historical evidence."""
    import json,tempfile
    path=Path(path);history=Path(history)
    if path.exists() and not history.exists():
        with history.open('xb') as f:f.write(path.read_bytes())
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,prefix=path.name+'.',suffix='.tmp',delete=False) as f:
            temp=Path(f.name);json.dump(value,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if temp is not None and temp.exists():temp.unlink()


def worker(out):
    from portable.tier1_windows.vm_handoff import install
    install()
    from tool600_guest import Tool600Campaign
    import tier1_campaign_runtime as rt
    import sequential_vm_preflight_qmp_v2 as validation
    from portable.tier1_windows.pause_state import qualifying_pair as pair
    validation.pair=pair
    cfg=load(FREEZE/'CONFIGURATION.json')
    plan=dict(cfg['runtime_vm_plan'],config_hash=cfg['config_hash'],config=dict(budget_seconds=7200,export_reserve_seconds=240))
    c=Tool600Campaign(SimpleNamespace(output=out,root=CODE_ROOT,inputs=ROOT),plan)
    c.bases={r:load(rt.BASE_METADATA/f'BASE-{r}.json') for r in ('analysis','oracle')}
    c.thread=threading.Thread(target=c.heartbeat,daemon=True);c.thread.start()
    try:
        validation.preflight(c,PREP/'assets',load(PREP/'assets/BUILD_RECORDS.json'),load(PREP/'assets/PRIVATE_CONTROLS.json'))
        report=load(out/'SINGLE_VM_PREFLIGHT.json')
    finally:
        c.stop.set();c.thread.join(timeout=12)
        for image in list(c.image_paths):c.remove_image(image)
        cleanup=base.screen.guest_cleanup_report(None);write(out/'FINAL_CLEANUP.json',cleanup)
    if not report['passed'] or not cleanup['passed']:raise RuntimeError('VM gate or cleanup failed')
    publish_pointer(GATE,dict(passed=True,source_sha256=binding(),config_hash=cfg['config_hash'],report=str(out/'SINGLE_VM_PREFLIGHT.json'),
        report_sha256=sha(out/'SINGLE_VM_PREFLIGHT.json'),completed_epoch=time.time(),model_calls=0),out/'PREVIOUS_PAUSE_HANDOFF_GATE.json')
    original=CAMPAIGN/'VM_HANDOFF_GATE.json'
    publish_pointer(original,dict(passed=True,source_sha256=hashlib.sha256((ROOT/'portable/tier1_windows/vm_handoff.py').read_bytes().replace(b'\r\n',b'\n')).hexdigest(),config_hash=cfg['config_hash'],report=str(out/'SINGLE_VM_PREFLIGHT.json'),report_sha256=sha(out/'SINGLE_VM_PREFLIGHT.json'),completed_epoch=time.time(),model_calls=0),out/'PREVIOUS_VM_HANDOFF_GATE.json')
    print('PASS: real VM isolation/scoring/full-state pause/resume gate. Zero model calls.',flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',action='store_true');p.add_argument('--worker',type=Path);p.add_argument('--confirm');a=p.parse_args()
    if a.worker:return worker(a.worker)
    if not a.run or a.confirm!='QUALIFY PAUSE RESUME':p.error('Explicit --run --confirm "QUALIFY PAUSE RESUME" required')
    import tier1_campaign as core
    from decept_re.harness.windows_vm import WindowsJob
    with core.exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
        if base.screen.active_qemu():raise RuntimeError('Another guest is active')
        out=CAMPAIGN/'qualification'/('pause-'+time.strftime('%Y%m%d-%H%M%S'));out.mkdir(parents=True,exist_ok=False)
        job=WindowsJob(memory_bytes=12*1024**3,cpu_seconds=21600)
        try:
            print('VM gate logs:',out,flush=True)
            with (out/'WORKER.log').open('ab') as stdout,(out/'WORKER_ERROR.log').open('ab') as stderr:
                process=subprocess.Popen([sys.executable,'-B','-u',str(Path(__file__).resolve()),'--worker',str(out)],
                    cwd=ROOT,creationflags=subprocess.CREATE_NO_WINDOW,stdout=stdout,stderr=stderr)
                job.assign(process)
                code=process.wait(timeout=7200)
            if code:
                detail=(out/'WORKER_ERROR.log').read_text(errors='replace')[-2000:]
                raise RuntimeError('VM gate failed; evidence: '+str(out)+'\n'+detail)
        finally:job.close()
    require_gate()


if __name__=='__main__':main()
