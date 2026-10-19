"""Exact storage archives for four closed VM snapshots; never archives run results."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zlib

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT/'data/storage-archive/stopped-calibration-snapshots-20261019'
MANIFEST = FOLDER/'MANIFEST.json'
PACK = FOLDER/'blocks.bin'
BLOCK = 65536
_VERIFIED = set()
RUNS = ROOT/'data/tier0-budget-calibration/v1/runs'
ALLOWED = {str(RUNS/r/(name+'-'+role+'-state.qcow2')) for r,name in [
    ('b7c5cf72ed0641edb8d5f932f4f53604','21a2198773fe54b2'),
    ('2b5b34f8f8824440bdabb9fcf9f1e8b0','8efbaf4835cc66a1')]
    for role in ['analysis','oracle']}


def pack_path():
    if PACK.is_file():return PACK
    raise ValueError('Snapshot archive is unavailable; retain the project archive directory')


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(4*1024**2),b''):h.update(block)
    return h.hexdigest()


def restored_blocks(name,manifest):
    if name not in ALLOWED or name not in manifest['files']:
        raise ValueError('Not a reviewed archived snapshot')
    with pack_path().open('rb') as f:
        for key in manifest['files'][name]['blocks']:
            offset,length=manifest['index'][key]
            f.seek(offset);compressed=f.read(length)
            data=zlib.decompress(compressed)
            if len(data)>BLOCK or hashlib.sha256(data).hexdigest()!=key:
                raise ValueError('Archived snapshot block changed')
            yield data


def verify_archived(name,expected,manifest=None):
    manifest=manifest or json.loads(MANIFEST.read_text())
    record=manifest['files'].get(name,{})
    if record.get('sha256')!=expected:
        raise ValueError('Archive differs from pinned original hash')
    source=pack_path();stat=source.stat()
    signature=(name,expected,sha(MANIFEST),str(source),stat.st_size,stat.st_mtime_ns,stat.st_ino)
    if signature in _VERIFIED:return
    h=hashlib.sha256();size=0
    for block in restored_blocks(name,manifest):h.update(block);size+=len(block)
    if h.hexdigest()!=expected or size!=record['bytes']:
        raise ValueError('Archived full snapshot SHA256 mismatch')
    after=source.stat()
    if (stat.st_size,stat.st_mtime_ns,stat.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):
        raise ValueError('Archive changed during verification')
    _VERIFIED.add(signature)


@contextmanager
def historical_verification():
    """Old sealed validators still demand exact original bytes, read from the archive."""
    import candidate_integration as base
    original=base.verify_files
    def verify(mapping):
        ordinary={}
        for name,expected in mapping.items():
            if Path(name).is_file():ordinary[name]=expected
            elif name in ALLOWED and MANIFEST.is_file():verify_archived(name,expected)
            else:raise ValueError('Missing non-archived protected file: '+name)
        original(ordinary)
    base.verify_files=verify
    try:yield
    finally:base.verify_files=original


def archive():
    import subprocess
    if subprocess.run(['powershell.exe','-NoProfile','-Command',
        "if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { exit 1 }"],capture_output=True,timeout=30).returncode:
        raise RuntimeError('A VM is running; preserve it')
    expected=json.loads((ROOT/'data/tier0-budget-calibration/reviewed-tcg-tool600-v9/REVIEW.json').read_text())['previous_files_sha256']
    expected.update(json.loads((ROOT/'data/tier0-budget-calibration/v1/CLEAN_ALLOWANCE.json').read_text())['terminal_sha256'])
    FOLDER.mkdir(exist_ok=False,parents=True)
    manifest=dict(version=1,block_bytes=BLOCK,index={},files={},status='packing',
        authority='User authorizes archiving stopped snapshots with verified exact restoration; results/checkpoints stay in place',
        disk_before=shutil.disk_usage(ROOT).free,api_calls=0,vm_launches=0)
    with PACK.open('xb') as output:
        for name in sorted(ALLOWED):
            p=Path(name)
            if not p.resolve().is_relative_to(RUNS.resolve()) or p.is_symlink():
                raise ValueError('Unsafe archive source')
            if sha(p)!=expected[name]:raise ValueError('Pinned snapshot changed')
            blocks=[]
            with p.open('rb') as f:
                for block in iter(lambda:f.read(BLOCK),b''):
                    key=hashlib.sha256(block).hexdigest();blocks.append(key)
                    if key not in manifest['index']:
                        encoded=zlib.compress(block,6)
                        manifest['index'][key]=[output.tell(),len(encoded)];output.write(encoded)
            manifest['files'][name]=dict(sha256=expected[name],bytes=p.stat().st_size,blocks=blocks)
            print('Packed',p.name,'pack GiB',round(output.tell()/1024**3,3),flush=True)
    manifest['pack_sha256']=sha(PACK)
    MANIFEST.write_text(json.dumps(manifest))
    # Reconstruct each file fully to disk, then verify, before removing ANY source.
    for name in sorted(ALLOWED):
        temp=FOLDER/'verified-restore.qcow2'
        with temp.open('xb') as f:
            for block in restored_blocks(name,manifest):f.write(block)
        if sha(temp)!=expected[name]:raise ValueError('Restoration differs; preserve every source')
        temp.unlink()
        print('Full disk restoration verified:',Path(name).name,flush=True)
    manifest['status']='all_original_hashes_restored_before_delete'
    MANIFEST.write_text(json.dumps(manifest))
    for name in sorted(ALLOWED):
        p=Path(name)
        if sha(p)!=expected[name]:raise ValueError('Source changed after verification')
        p.unlink()
    manifest.update(status='archived_exact_bytes',disk_after=shutil.disk_usage(ROOT).free)
    MANIFEST.write_text(json.dumps(manifest))
    MANIFEST.with_suffix('.sha256').write_text(sha(MANIFEST)+'\n')
    print('Archive complete; free GiB',round(manifest['disk_after']/1024**3,2),flush=True)


def restore(name):
    p=Path(name).resolve()
    if str(p) not in ALLOWED or p.exists():raise ValueError('Unknown or existing output')
    manifest=json.loads(MANIFEST.read_text())
    if sha(pack_path())!=manifest['pack_sha256']:raise ValueError('Archive changed')
    with p.open('xb') as f:
        for block in restored_blocks(str(p),manifest):f.write(block)
    if sha(p)!=manifest['files'][str(p)]['sha256']:raise ValueError('Restored hash differs')
    print('Exact snapshot restored:',p)


if __name__=='__main__':
    if sys.argv[1:]==['--archive']:archive()
    elif len(sys.argv)==3 and sys.argv[1]=='--restore':restore(sys.argv[2])
    else:raise SystemExit('Use --archive or --restore EXACT_ORIGINAL_PATH; no VM/API work')
