"""Bounded offline evaluation build. Never invokes a hosted model or launches Tier 1."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
import candidate_integration as base

ROOT = Path(__file__).resolve().parents[2]
CODE_ROOT = Path('D:/Orca/home/workspaces/Project/Comsec-Project')
OUT = ROOT / 'data/tier1-preparation/evaluation-v1-continuation1'
PRIOR = 206.04700000002049
CAP = 5400
RESERVE = 180


def prepare():
    base.dependencies(CODE_ROOT)
    from qualification_pipeline import historical_inventory, assert_disjoint
    from decept_re.generator.templates import TEMPLATES, generate_program
    if OUT.exists():
        raise FileExistsError('Preserve prior preparation; no automatic rebuild')
    history = historical_inventory([ROOT / 'data', CODE_ROOT / 'data'])
    programs = [dict(program_id=f'eval-main-{batch+1:02d}-{j+1:03d}',
        template=template, seed=210000 + batch*100 + j+1)
        for batch in range(3) for j,template in enumerate(TEMPLATES)]
    assert_disjoint(programs, history, [])
    answers = [hashlib.sha256(generate_program(p['template'],p['seed'],p['program_id'],length=6,rounds=1).answer.encode()).hexdigest() for p in programs]
    if len(set(answers)) != 15 or set(answers) & set(history['answer_hashes']):
        raise ValueError('Prospective answers overlap; review required, no automatic seed selection')
    contract = ROOT / 'data/study-materials/cue-design-resolution-v3/CONTRACT_PRIVATE.json'
    integration = ROOT / 'data/tier0-resolved-cues/integration/runs/1b859c438b414ff1be70672935cfdec1'
    reviewed = base.sealed_plan(integration/'PLAN.json')
    expected = reviewed['protected_sha256'][str(contract)]
    from decept_re.study_v2 import identity
    if base.SHA(contract) != expected or identity(base.load(contract)) != reviewed['contract_sha256']:
        raise ValueError('Reviewed cue contract changed')
    pins = {str(p):base.SHA(p) for p in (Path(__file__).parent).glob('*.py')}
    pins.update(history['files'])
    pins[str(contract)]=expected
    # Pin imported scientific/runtime code as well as the local build bridge.
    for folder in ['src','scripts']:
        pins.update({str(p):base.SHA(p) for p in (CODE_ROOT/folder).rglob('*.py')})
    for p in [ROOT/'data/nim-local-linux/scaffold-transfer-assets-v2/COMPILER_LOCK.json',integration/'SUMMARY.json']:
        pins[str(p)]=base.SHA(p)
    plan=dict(version='tier1-offline-assets-v1',model_api_calls=0,programs=programs,
        code_root=str(CODE_ROOT),inputs=str(ROOT),contract=str(contract),source_and_history_sha256=pins,
        historical_binary_hashes=history['binary_hashes'],historical_answer_hashes=history['answer_hashes'],
        cap_s=CAP,export_reserve_s=RESERVE,automatic_replay=False,main_study_launch_authorized=False)
    OUT.mkdir(parents=True)
    base.SAVE(OUT/'PREPARATION_PLAN.json',plan)
    (OUT/'PREPARATION_PLAN.sha256').write_text(base.SHA(OUT/'PREPARATION_PLAN.json')+'\n')
    return plan


def worker():
    while not (OUT/'OWNED_JOB.json').exists():
        time.sleep(.1)
    plan=base.sealed_plan(OUT/'PREPARATION_PLAN.json')
    base.dependencies(CODE_ROOT)
    from decept_re.kaggle.tier0_preparation import offline_network_guard
    offline_network_guard()
    from tier1_materials import build
    base.verify_files(plan['source_and_history_sha256'])
    start=time.monotonic()-PRIOR
    records,controls=[],{}
    def event(**value):
        with (OUT/'PROGRESS.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps(dict(elapsed_s=time.monotonic()-start,**value))+'\n')
    try:
        for batch in range(3):
            folder=OUT/f'batch-{batch+1}'
            folder.mkdir()
            rows,private=build(CODE_ROOT,folder,ROOT,base.load(plan['contract']),start+CAP-RESERVE,event,
                programs=plan['programs'][batch*5:(batch+1)*5])
            if len(rows)!=90 or any(not r['checks_passed'] for r in rows):
                raise ValueError('Incomplete binary validation')
            for r in rows:
                for field in ['binary_path','presentation_path']:
                    if field in r:
                        r[field]=(folder.relative_to(OUT)/r[field]).as_posix()
                if r['binary_sha256'] in plan['historical_binary_hashes']:
                    raise ValueError('Evaluation binary overlaps historical corpus')
            records.extend(rows)
            controls.update(private)
            base.SAVE(OUT/'BUILD_RECORDS.json',records)
            base.SAVE(OUT/'PRIVATE_CONTROLS.json',controls)
        by_hash={}
        for r in records:
            by_hash.setdefault(r['binary_sha256'],[]).append(r)
        for same in by_hash.values():
            if len(same)>1 and not (len(same)==2 and len({r['program_id'] for r in same})==1
                and {r['variant'] for r in same}=={'A-algorithm-neutral','B-algorithm-neutral'}):
                raise ValueError('Unexpected duplicate evaluation binaries')
        base.verify_files(plan['source_and_history_sha256'])
        base.SAVE(OUT/'SUMMARY.json',dict(status='evaluation_assets_verified',programs=15,binaries=270,
            api_calls=0,model_episodes=0,elapsed_s=time.monotonic()-start,frozen=False,
            historical_evidence_unchanged=True,cleanup_passed=True))
    except BaseException:
        (OUT/'ERROR.log').write_text(traceback.format_exc(),encoding='utf-8')
        base.SAVE(OUT/'SUMMARY.json',dict(status='failed_preserve_partial',frozen=False,
            api_calls=0,model_episodes=0,elapsed_s=time.monotonic()-start))
        raise


def supervise():
    plan=base.sealed_plan(OUT/'PREPARATION_PLAN.json') if OUT.exists() else prepare()
    if (OUT/'ALLOWANCE.json').exists():
        raise ValueError('Prior build claimed; inspect saved progress, no automatic replay')
    base.dependencies(CODE_ROOT)
    from decept_re.harness.windows_vm import WindowsJob
    if base.screen.active_qemu():
        raise RuntimeError('Guest already active; preserve it')
    if shutil.disk_usage(ROOT).free < 8*1024**3:
        raise RuntimeError('Need 8GiB free disk for offline preparation')
    memory=base.screen.system_memory()
    print('Offline build: 15 programs, 270 verified binaries; ONE compiler VM at a time; no model calls.',flush=True)
    print('Below 6GiB is advisory. Critical 256MiB/5s stop and 5400s preparation cap retained.',flush=True)
    started=time.monotonic()-PRIOR
    base.SAVE(OUT/'ALLOWANCE.json',dict(status='claimed',cap_s=CAP,prior_charged_s=PRIOR,original_budget_reset=False,api_calls=0))
    job=WindowsJob(memory_bytes=12*1024**3,cpu_seconds=CAP)
    process=None
    try:
        with (OUT/'WORKER.log').open('wb') as stdout,(OUT/'WORKER_ERROR.log').open('wb') as stderr:
            process=subprocess.Popen([sys.executable,'-B','-u',str(Path(__file__)),'--worker'],
                stdout=stdout,stderr=stderr,creationflags=subprocess.CREATE_NO_WINDOW)
        job.assign(process)
        base.SAVE(OUT/'OWNED_JOB.json',dict(pid=process.pid,cap_s=CAP))
        pressure=None
        while process.poll() is None:
            elapsed=time.monotonic()-started
            memory=base.screen.system_memory()
            low=min(memory['available'],memory['commit_limit']-memory['committed'])<256*1024**2
            pressure=(pressure or time.monotonic()) if low else None
            if elapsed>=CAP or pressure and time.monotonic()-pressure>=5:
                job.close()
                process.wait(timeout=20)
                base.SAVE(OUT/'SUPERVISOR_STOP.json',dict(reason='cap_or_critical_memory',elapsed_s=elapsed))
                raise RuntimeError('Preparation stopped; preserve partials for review')
            time.sleep(1)
        if process.returncode:
            raise RuntimeError('Offline preparation failed; inspect ERROR.log')
    finally:
        job.close()
        if process and process.poll() is None:
            process.wait(timeout=20)
        elapsed=time.monotonic()-started
        base.SAVE(OUT/'ALLOWANCE.json',dict(status=base.load(OUT/'SUMMARY.json')['status'] if (OUT/'SUMMARY.json').exists() else 'supervisor_stopped',
            cap_s=CAP,elapsed_s=elapsed,prior_charged_s=PRIOR,residual_s=max(0,CAP-elapsed),original_budget_reset=False,api_calls=0))
    print('Offline assets ready; Tier1 NOT launched.',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker',action='store_true')
    args=parser.parse_args()
    worker() if args.worker else supervise()
