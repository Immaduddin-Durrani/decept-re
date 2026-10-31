"""Storage hygiene for the Tier1 campaign: keep small research evidence, drop big VM images that can be rebuilt.

Only per-run VM state images (qcow2/img/raw/vmstate) of at least MIN_BYTES inside a runs/<slice> folder are ever
removed. Each removal is first written to PRUNE_MANIFEST.jsonl (path, size, sha256, when, why), so the image can be
recognised and regenerated later from the pinned base images + the saved episode configuration. Nothing outside
runs/, no evidence JSON/logs/transcripts, and nothing while a guest or supervisor is active is touched.
"""
import hashlib
import json
import os
from pathlib import Path
import time

IMAGE_SUFFIXES=('.qcow2','.img','.raw','.vmstate')
MIN_BYTES=50*1024**2


def sha256_file(path,chunk=8*1024**2):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(chunk),b''):h.update(block)
    return h.hexdigest()


def is_big_image(path,min_bytes=MIN_BYTES):
    p=Path(path)
    return p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES and p.stat().st_size>=min_bytes


def _record(manifest,row):
    manifest=Path(manifest);manifest.parent.mkdir(parents=True,exist_ok=True)
    with manifest.open('a',encoding='utf-8') as f:f.write(json.dumps(row,sort_keys=True)+'\n');f.flush();os.fsync(f.fileno())


def prune_images(root,*,manifest,reason,min_bytes=MIN_BYTES,hash_files=True,keep=()):
    """Delete big VM images under `root` after recording them. Returns dict(files,bytes)."""
    root=Path(root);files=freed=0
    if not root.exists():return dict(files=0,bytes=0)
    keep={str(Path(k)) for k in keep}
    for p in sorted(root.rglob('*')):
        if str(p) in keep or not is_big_image(p,min_bytes):continue
        size=p.stat().st_size
        _record(manifest,dict(path=str(p),bytes=size,sha256=sha256_file(p) if hash_files else None,
            pruned_at=time.strftime('%Y-%m-%dT%H:%M:%S%z'),reason=reason,recreate='pinned base image + episode EPISODE_CONFIGURATION.json'))
        p.unlink();files+=1;freed+=size
    return dict(files=files,bytes=freed)


def archive_episode_vm_files(slice_dir,episode,archive,min_bytes=MIN_BYTES):
    """After a failed attempt: move the episode's small VM bookkeeping files into the archive, prune its big images."""
    slice_dir=Path(slice_dir);archive=Path(archive);moved=0;pruned=dict(files=0,bytes=0)
    for p in sorted(slice_dir.glob(f'{episode}-*')):
        if is_big_image(p,min_bytes):
            size=p.stat().st_size
            _record(archive/'VM_STATE_PRUNED.jsonl',dict(path=str(p),bytes=size,sha256=sha256_file(p),pruned_at=time.strftime('%Y-%m-%dT%H:%M:%S%z'),
                reason=f'failed attempt {episode}',recreate='pinned base image + episode EPISODE_CONFIGURATION.json'))
            p.unlink();pruned['files']+=1;pruned['bytes']+=size
        else:
            target=archive/'vm-files';target.mkdir(parents=True,exist_ok=True)
            os.replace(p,target/p.name);moved+=1
    return dict(moved=moved,pruned=pruned)


def folder_bytes(root):
    return sum(p.stat().st_size for p in Path(root).rglob('*') if p.is_file()) if Path(root).exists() else 0
