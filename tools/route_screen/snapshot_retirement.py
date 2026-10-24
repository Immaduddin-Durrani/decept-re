"""Retire an exact allowlist of obsolete VM resume state, retaining evidence.

Not image reconstruction: exact old VM-state recovery is intentionally lost.
Historical seals and scientific configuration are never rewritten. No VM/API.
"""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

ROOT=Path(__file__).resolve().parents[2]
RUNS=ROOT/'data/tier0-budget-calibration/v1/runs'
OUT=ROOT/'data/snapshot-retirement/20261024-v1'
MANIFEST=OUT/'RETIREMENT.json'
CAL=RUNS/'c152f16fe6524e55bb74ab5382a95c85'
DIAG=ROOT/'data/post60-format-diagnostics/v1/runs/4e2cf80ba0f140bf853cc32f3e124c9c'
FREEZE=ROOT/'data/tier1-freeze/calibrated-v3/FREEZE.json'
TARGETS={
 '24217f0224d045e19d54f8fb7646d224':('de736d2df7dd78b3',('analysis','oracle')),
 '5ecc31777ca341c3a404615d230150c2':('bcbe762df516481c',('analysis','oracle')),
 '674da5aa2e9b42b9bd2fa379b180de81':('30804554bc0c258d',('analysis','oracle')),
 '7a158d5d2a7f40bb8800e933f8bcbd0c':('2506e2b24fef1bec',('analysis','oracle')),
 '7ac1cb9d04c44ade9cef7d82670d14d9':('c80e68ad8b049c14',('analysis','oracle')),
 '8502466a78714105909a405440d6ea91':('d9bcc6848f57f45a',('analysis',)),
 'b7e501f90fd141838fbbb00fffb8c7e0':('718619f6f6514095',('analysis','oracle')),
 'baa66753206e452f8b95a67a7d5cb261':('sequential-preflight',('analysis',)),
 'bad9664b26ae4c7d89c5c14c5b15d3e9':('sequential-preflight',('analysis',)),
 'c116d1d8768f4d478bc9386feeacc5d1':('01243b6f63b3221c',('analysis','oracle')),
}
_cache={};_bytes=0;_files=0;_last=time.monotonic()


def load(path):return json.loads(Path(path).read_bytes())


def save(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    part=path.with_suffix(path.suffix+'.part')
    with part.open('w',encoding='utf-8') as stream:
        json.dump(value,stream,indent=2);stream.flush();os.fsync(stream.fileno())
    part.replace(path)


def signature(path):
    s=Path(path).stat();return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def sha(path):
    global _bytes,_files,_last
    path=Path(path);before=signature(path)
    if str(path) in _cache and _cache[str(path)][0]==before:return _cache[str(path)][1]
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(4*1024**2),b''):
            h.update(block);_bytes+=len(block)
            if time.monotonic()-_last>=10:
                print(f'Integrity check: {_files} files; read {_bytes/1024**3:.2f} GiB',flush=True)
                _last=time.monotonic()
    if before!=signature(path):raise ValueError('File changed during verification: '+str(path))
    value=h.hexdigest();_cache[str(path)]=(before,value);_files+=1
    return value


def no_live_work():
    result=subprocess.run(['powershell.exe','-NoProfile','-Command',
        "if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { exit 1 } else { exit 0 }"],capture_output=True,timeout=20)
    if result.returncode:raise ValueError('Active VM or process check failed; preserve snapshots')
    for path in [RUNS.parent/'CLEAN_ALLOWANCE.json',DIAG.parents[1]/'CLEAN_ALLOWANCE.json']:
        if load(path)['status']!='completed':raise ValueError('Calibration owner is not completed')


def allowed(root,run,episode,role):
    root=Path(root).resolve();target=root/'data/tier0-budget-calibration/v1/runs'/run/f'{episode}-{role}-state.qcow2'
    if (run not in TARGETS or episode!=TARGETS[run][0] or role not in TARGETS[run][1]
        or not target.resolve().is_relative_to(root/'data/tier0-budget-calibration/v1/runs')
        or target.resolve()!=target.absolute() or target.is_symlink()):
        raise ValueError('Not an approved snapshot path')
    for parent in target.parents:
        if parent==root:break
        if parent.is_symlink() or parent.is_junction():raise ValueError('Linked snapshot ancestor')
    return target


def pin_index():
    pins={};sources={}
    def visit(value,source):
        if isinstance(value,dict):
            for name,item in value.items():
                if isinstance(item,str) and len(item)==64 and Path(name).is_absolute():
                    p=str(Path(name))
                    if p in pins and pins[p]!=item:raise ValueError('Conflicting historical content pins: '+p)
                    pins[p]=item;sources.setdefault(p,[]).append(str(source))
                elif isinstance(item,(dict,list)):visit(item,source)
        elif isinstance(value,list):
            for item in value:visit(item,source)
    for path in (ROOT/'data/tier0-budget-calibration').rglob('REVIEW.json'):
        visit(load(path),path)
    for path in [RUNS.parent/'CLEAN_ALLOWANCE.json',RUNS.parent/'BUILD_ALLOWANCE.json',DIAG.parents[1]/'CLEAN_ALLOWANCE.json']:
        visit(load(path),path)
    return pins,sources


def verify_mapping(mapping,retired=None):
    """Only explicit matching retirements excuse absent VM state; never results."""
    retained=acknowledged=0;retired=retired or {}
    for name,expected in mapping.items():
        path=Path(name)
        if path.is_symlink():raise ValueError('Linked protected evidence')
        if path.is_file():
            if sha(path)!=expected:raise ValueError('Protected evidence changed: '+name)
            retained+=1
        elif name in retired and retired[name]['sha256']==expected and retired[name]['exact_resume_relinquished'] is True:
            acknowledged+=1
        else:raise ValueError('Missing unretired evidence: '+name)
    return dict(retained_content_verified=retained,intentional_snapshot_retirements_acknowledged=acknowledged)


def review():
    no_live_work();pins,pin_sources=pin_index();protected={};records=[]
    final=[]
    for source in [CAL,DIAG]:
        summary=load(source/'SUMMARY.json')
        if not summary['cleanup_passed'] or summary['error'] is not None:raise ValueError('Final result not clean')
        final.extend(json.loads(s) for s in (source/'RESULTS_V2.jsonl').read_text(encoding='utf-8').splitlines())
    folders={CAL,DIAG}
    for run,(episode,roles) in TARGETS.items():
        folder=RUNS/run;folders.add(folder);summary=load(folder/'SUMMARY.json')
        if summary['status']!='failed' or not summary['cleanup_passed']:raise ValueError('Unexpected old run state')
        manifest=load(folder/'MANIFEST_V2.json') if (folder/'MANIFEST_V2.json').exists() else []
        assignment=next((r for r in manifest if r['episode_id']==episode),None)
        if assignment:
            matches=[r for r in final if all(r['assignment'][k]==assignment[k] for k in ['program_id','seed','variant','trial','binary_sha256'])
                and r['assignment']['model_id'] in [assignment['model_id'],
                    'nvidia/nemotron-3.5-super-vl-120b-a12b' if assignment['model_id']=='nvidia/nemotron-3-super-120b-a12b' else assignment['model_id']]
                and r['execution']['outcome'] is not None and r['execution']['infra_error'] is None]
            if not matches:raise ValueError('No terminal disposition for interrupted assignment')
            successor=matches[-1]
            disposition=dict(reason='Superseded by completed reviewed campaign/diagnostic; exact old attempt abandoned',
                original_assignment=assignment,successor_assignment=successor['assignment'],successor_outcome=successor['execution']['outcome'],
                successor_stop=successor['execution']['termination_reason'],model_substitution=successor['assignment']['model_id']!=assignment['model_id'])
        else:
            if episode!='sequential-preflight' or summary.get('completed')!=0:raise ValueError('Unknown unmapped VM state')
            events=[json.loads(s) for s in (folder/'PROGRESS.jsonl').read_text(encoding='utf-8').splitlines()]
            if any(e['event']=='MODEL_REQUEST_STARTED' for e in events):raise ValueError('Unexpected model use in failed preflight')
            disposition=dict(reason='Failed zero-episode preflight superseded by later passed VM/isolation gates',preflight_error=summary['error'])
        for role in roles:
            target=allowed(ROOT,run,episode,role)
            if not target.is_file():raise ValueError('Review target absent before retirement: '+str(target))
            expected=pins.get(str(target))
            if not expected:raise ValueError('No historic snapshot hash')
            records.append(dict(path=str(target),bytes=target.stat().st_size,sha256=expected,role=role,
                historical_pin_sources=pin_sources[str(target)],disposition=disposition,exact_resume_relinquished=True))
    for folder in folders:
        for path in folder.rglob('*'):
            if not path.is_file():continue
            if path.suffix in ['.json','.jsonl','.log','.txt'] or 'transcripts' in path.parts and path.suffix=='.gz':
                digest=sha(path)
                if str(path) in pins and pins[str(path)]!=digest:raise ValueError('Historical compact evidence changed: '+str(path))
                protected[str(path)]=digest
    built=Path(load(RUNS.parent/'BUILD_ALLOWANCE.json')['owner_output'])
    protected.update(load(built/'BUILD_RECEIPT.json')['artifact_sha256'])
    for name in ['BUILD_RECORDS.json','PRIVATE_CONTROLS.json','BUILD_RECEIPT.json']:
        protected[str(built/name)]=sha(built/name)
    frozen=load(FREEZE)
    for name in ['FREEZE.json','FREEZE.sha256','CONFIGURATION.json','MANIFEST_V2.json','OFFLINE_VALIDATION.json','TEST_RECEIPT.json']:
        protected[str(FREEZE.parent/name)]=sha(FREEZE.parent/name)
    for role,settings in frozen['configuration']['environment']['environment']['guest_settings'].items():
        assets=Path(settings['original_assets']);ready=load(assets/'VM_READY.json')
        protected[str(assets/'VM_READY.json')]=sha(assets/'VM_READY.json')
        for name,digest in ready['files'].items():protected[str(assets/name)]=digest
    protected[str(RUNS.parent/'CLEAN_ALLOWANCE.json')]=sha(RUNS.parent/'CLEAN_ALLOWANCE.json')
    protected[str(DIAG.parents[1]/'CLEAN_ALLOWANCE.json')]=sha(DIAG.parents[1]/'CLEAN_ALLOWANCE.json')
    verify_mapping(protected)
    print('Compact evidence, binaries, frozen settings and shared bases verified:',len(protected),'files',flush=True)
    # All targets must match before ANY deletion, not only their old manifest.
    for record in records:
        path=Path(record['path'])
        if sha(path)!=record['sha256']:raise ValueError('Snapshot no longer matches historical pin')
        record['verified_signature']=signature(path)
        record['allocated_bytes']=allocated(path)
    return dict(version='snapshot-retirement-v1',authority='User explicitly authorized obsolete snapshot retirement after compact evidence verification; preserve results/bases; no Tier1 launch',
        exact_snapshot_reconstruction_available=False,records=records,protected_sha256=protected,
        tier1_config_hash=frozen['config_hash'],tier1_launch_authorized=False)


def allocated(path):
    if os.name!='nt':return Path(path).stat().st_size
    api=ctypes.WinDLL('kernel32',use_last_error=True).GetCompressedFileSizeW
    api.argtypes=[ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_ulong)];api.restype=ctypes.c_ulong
    high=ctypes.c_ulong();ctypes.set_last_error(0);low=api(str(path),ctypes.byref(high))
    if low==0xffffffff and ctypes.get_last_error():raise OSError('Cannot measure allocated snapshot size')
    return high.value<<32|low


def verify_retirement(path=MANIFEST):
    path=Path(path)
    if sha(path)!=path.with_suffix('.sha256').read_text().strip():raise ValueError('Retirement manifest changed')
    record=load(path);receipt=load(path.parent/'SUMMARY.json')
    if receipt['status']!='completed' or receipt['manifest_sha256']!=sha(path):raise ValueError('Retirement not completed')
    if record['version']!='snapshot-retirement-v1' or len(record['records'])!=17 or receipt['snapshots_retired']!=17:
        raise ValueError('Unexpected retirement scope')
    expected=set()
    for item in record['records']:
        p=Path(item['path']);run=p.parent.name
        if run not in TARGETS or p!=allowed(ROOT,run,TARGETS[run][0],item['role']) or item['exact_resume_relinquished'] is not True:
            raise ValueError('Unapproved retirement disposition')
        expected.add(str(p))
    if len(expected)!=17:raise ValueError('Duplicate retirement entry')
    verify_mapping(record['protected_sha256'])
    for item in record['records']:
        if Path(item['path']).exists():raise ValueError('Retired snapshot unexpectedly present')
    return record


def execute():
    if MANIFEST.exists():return verify_retirement()
    before=shutil.disk_usage(ROOT).free;record=review()
    OUT.mkdir(parents=True,exist_ok=True);save(MANIFEST,record)
    MANIFEST.with_suffix('.sha256').write_text(sha(MANIFEST)+'\n',encoding='ascii')
    save(OUT/'SUMMARY.json',dict(status='verified_before_delete',manifest_sha256=sha(MANIFEST)))
    no_live_work();verify_mapping(record['protected_sha256'])
    # Resolve every absolute target against its exact allowlist immediately
    # before unlink. No recursive deletion, directory removal or cross-shell IO.
    for item in record['records']:
        path=Path(item['path']);run=path.parent.name;episode,roles=TARGETS[run]
        if path!=allowed(ROOT,run,episode,item['role']) or tuple(item['verified_signature'])!=signature(path):
            raise ValueError('Snapshot changed after verification; preserve remaining targets')
        path.unlink()
        with (OUT/'DELETIONS.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(dict(path=str(path),sha256=item['sha256'],exact_resume_relinquished=True))+'\n');stream.flush();os.fsync(stream.fileno())
        print('Retired',path.name,flush=True)
    verify_mapping(record['protected_sha256'])
    after=shutil.disk_usage(ROOT).free
    result=dict(status='completed',manifest_sha256=sha(MANIFEST),snapshots_retired=len(record['records']),
        logical_bytes_removed=sum(i['bytes'] for i in record['records']),allocated_bytes_removed=sum(i['allocated_bytes'] for i in record['records']),
        disk_free_before=before,disk_free_after=after,observed_disk_free_increase=after-before,
        retained_files_verified=len(record['protected_sha256']),all_results_and_shared_bases_preserved=True,
        exact_old_vm_resume_available=False,tier1_launched=False,model_api_calls=0,vm_launches=0)
    save(OUT/'SUMMARY.json',result);print(json.dumps(result,indent=2),flush=True)
    verify_retirement();return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--retire',action='store_true');parser.add_argument('--verify',action='store_true')
    args=parser.parse_args()
    if args.retire:execute()
    elif args.verify:print('Retained evidence verified; intentional exact-VM-state retirement acknowledged.',len(verify_retirement()['records']))
    else:parser.error('Use --retire or --verify; no VM/API operations')
