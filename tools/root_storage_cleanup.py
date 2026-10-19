"""Retire reviewed old copies only after proving exact local reconstruction."""
import base64
import gzip
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parents[4 if Path(__file__).name=='restore.py' else 1]
sys.path.insert(0,str(ROOT/'tools'))
import retire_legacy_nim_base as delta
AUDIT=ROOT/'data/storage-audit/root-20261020'
OUT=AUDIT/'retirement'
CLAIM=ROOT/'data/tier0-budget-calibration/v1/CLEAN_ALLOWANCE.json'
CANONICAL=ROOT/'data/nim-local-linux/paper-rich-v3'


def save(path,value):
    path.write_text(json.dumps(value,indent=2),encoding='utf-8')


def norm(path):
    return os.path.normcase(os.path.abspath(path))


def recipe_for(old,source,allow_additional_members=False):
    record=dict(old_sha256=delta.sha(old),current_sha256=delta.sha(source),
        gzip_header_hex=delta.gzip_header(old).hex(),old_order=[],patches={},prefixes={})
    with gzip.open(old,'rb') as a,gzip.open(source,'rb') as b:
        new=delta.head(b)
        while True:
            prior=delta.head(a);name=prior[0];record['old_order'].append(name)
            while new[0]!=name and new[0]!='TRAILER!!!' and (name=='TRAILER!!!' or new[0]<name):
                delta.body(b,new[2]);new=delta.head(b)
            small=[] if prior[2]<=4*delta.BLOCK else None
            old_hash=delta.body(a,prior[2],small.append if small is not None else None)
            if new[0]==name:
                changed=delta.body(b,new[2])!=old_hash
                if not changed and new[1]!=prior[1]:record['prefixes'][name]=base64.b64encode(prior[1]).decode()
                if name!='TRAILER!!!':new=delta.head(b)
            else:changed=True
            if changed:
                if small is None:raise ValueError('Large changed member; preserve original')
                record['patches'][name]=base64.b64encode(prior[1]+b''.join(small)).decode()
            if name=='TRAILER!!!':
                if a.read(1) and not allow_additional_members:raise ValueError('Additional archive members; preserve original')
                break
    return record


def execute():
    claim=json.loads(CLAIM.read_text());active=Path(claim['owner_output']).resolve()
    pins={norm(p) for p in json.loads((AUDIT/'REVIEW_CHAIN_PIN_PATHS.json').read_text())}
    def guard(path):
        target=path.resolve()
        if (not target.is_relative_to(ROOT.resolve()) or target.is_relative_to(active)
            or path.is_symlink() or norm(target) in pins):raise ValueError('Protected/active/linked path: '+str(path))
        if json.loads(CLAIM.read_text())['owner_output']!=str(active):raise ValueError('Campaign owner changed; preserve remaining files')
        return target
    OUT.mkdir(exist_ok=False)
    shutil.copyfile(ROOT/'tools/retire_legacy_nim_base.py',OUT/'image_delta_builder.py')
    shutil.copyfile(__file__,OUT/'restore.py')
    before=shutil.disk_usage(ROOT).free;records=[];kept=[]
    copies=[('rich-base.bin','assets/base.cpio.gz'),('oracle-base.bin','current-assets/base.cpio.gz'),
        ('rich-kernel','assets/kernel'),('oracle-kernel','current-assets/kernel')]
    candidates=[(ROOT/'data/nim-rich-kaggle-publication/assets'/a,CANONICAL/b,'copy') for a,b in copies]
    for path in ['data/tier0-route-screen-role-diagnostics-20261017/candidate-oracle-check.cpio.gz',
        'data/tier0-route-screen-role-diagnostics-20261017/canonical-oracle-check.cpio.gz',
        'data/tier0-route-screen-role-diagnostics-20261017/task-free-oracle-check.cpio.gz',
        'data/qemu-connection-repair-20261017/real-guest/transport-check.cpio.gz',
        'data/qemu-connection-repair-20261017/probe-4/real-guest/transport-check.cpio.gz']:
        candidates.append((ROOT/path,CANONICAL/'current-assets/base.cpio.gz','cpio_delta'))
    initial={str(p):delta.sha(p) for p in [CANONICAL/'assets/base.cpio.gz',CANONICAL/'current-assets/base.cpio.gz',active/'EFFECTIVE_PLAN.json',active/'MANIFEST_V2.json']}
    for old,source,kind in candidates:
        try:
            guard(old);expected=delta.sha(old);source_hash=delta.sha(source)
            record=dict(original=str(old.relative_to(ROOT)),bytes=old.stat().st_size,sha256=expected,
                source=str(source.relative_to(ROOT)),source_sha256=source_hash,kind=kind,state='verified_before_delete')
            if kind=='copy':
                if expected!=source_hash:raise ValueError('Copy differs; preserve original')
            else:
                record['delta']=recipe_for(old,source)
                record['builder_sha256']=delta.sha(OUT/'image_delta_builder.py')
                record['python']=sys.version;record['zlib']=delta.zlib.ZLIB_VERSION
                delta.CURRENT=source
                temp=OUT/'verified-reconstruction.cpio.gz'
                delta.reconstruct(record['delta'],temp)
                if delta.sha(temp)!=expected:raise ValueError('Full reconstruction differs')
                temp.unlink()
            if delta.sha(old)!=expected or delta.sha(source)!=source_hash:raise ValueError('Reconstruction input changed')
            record_path=OUT/f'{len(records)+1:03d}.json';save(record_path,record)
            guard(old).unlink();record['state']='retired';save(record_path,record);records.append(record)
            print('Retired exact-reconstructable copy:',record['original'],flush=True)
        except ValueError as exc:
            kept.append(dict(path=str(old),reason=str(exc)))
            temp=OUT/'verified-reconstruction.cpio.gz'
            if temp.exists():temp.unlink()
            print('Preserved:',old.name,str(exc),flush=True)
    for name,expected in initial.items():
        if delta.sha(Path(name))!=expected:raise RuntimeError('Protected canonical/live static input changed')
    summary=dict(status='completed_canonical_and_active_static_inputs_verified',retired_files=len(records),
        bytes_removed=sum(r['bytes'] for r in records),retained_reasons=kept,canonical_and_active_static_sha256=initial,
        protected_review_chain_paths=len(pins),active_output=str(active),disk_free_before=before,
        disk_free_after=shutil.disk_usage(ROOT).free,vm_launches=0,model_api_requests=0,
        current_allowance_and_ledger_unmodified=True,
        retained='all active owner files, pinned historical images, exact canonical environments/downloads, archives, results/transcripts/API/checkpoints/reviews/ledgers/sources/ELFs/seeds')
    save(OUT/'SUMMARY.json',summary)
    print(json.dumps(summary,indent=2),flush=True)


def restore(record_path):
    global ROOT
    ROOT=Path(__file__).resolve().parents[4]
    record=json.loads(record_path.read_text());target=(ROOT/record['original']).resolve();source=(ROOT/record['source']).resolve()
    if not target.is_relative_to(ROOT) or not source.is_relative_to(ROOT) or target.exists():raise ValueError('Unsafe or existing output')
    if delta.sha(source)!=record['source_sha256']:raise ValueError('Retained reconstruction source changed')
    target.parent.mkdir(parents=True,exist_ok=True)
    if record['kind']=='copy':
        with source.open('rb') as a,target.open('xb') as b:shutil.copyfileobj(a,b,delta.BLOCK)
    else:
        builder=Path(__file__).with_name('image_delta_builder.py')
        if delta.sha(builder)!=record['builder_sha256']:raise ValueError('Archived builder changed')
        spec=importlib.util.spec_from_file_location('saved_delta_builder',builder);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        module.CURRENT=source;module.reconstruct(record['delta'],target)
    if record.get('trailing_blob'):
        blob=(ROOT/record['trailing_blob']).resolve()
        if not blob.is_relative_to(ROOT) or delta.sha(blob)!=record['trailing_blob_sha256']:raise ValueError('Preserved overlay changed')
        with blob.open('rb') as a,target.open('ab') as b:shutil.copyfileobj(a,b,delta.BLOCK)
    if delta.sha(target)!=record['sha256']:raise ValueError('Restored file differs')
    print('Restored exact original:',target)


if __name__=='__main__':
    if sys.argv[1:]==['--execute']:execute()
    elif len(sys.argv)==3 and sys.argv[1]=='--restore':restore(Path(sys.argv[2]))
    else:raise SystemExit('Explicit --execute or --restore RECORD.json required; no VM/API launches')
