"""Bounded public downloads and checksummed report snapshots for diagnostics."""

import hashlib
import json
import random
import time
import urllib.error
import urllib.request
import zipfile
import uuid

from ..orchestration.storage import atomic_json


def sha(path):
    value=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            value.update(block)
    return value.hexdigest()


def download(spec,destination,deadline,event):
    """Resume authenticated public bytes; never print redirect/signed URLs."""
    expected=spec['sha256']
    size=spec['bytes']
    if len(expected)!=64 or type(size) is not int or size<=0:
        raise ValueError('Public artifact must have exact size and checksum')
    destination.parent.mkdir(parents=True,exist_ok=True)
    if destination.exists():
        if destination.stat().st_size==size and sha(destination)==expected:
            return destination
        raise ValueError('Existing artifact checksum mismatch; evidence preserved')
    partial=destination.with_name(destination.name+'.partial')
    slept=0
    for attempt in range(4):
        offset=partial.stat().st_size if partial.exists() else 0
        if offset>size:
            raise ValueError('Oversized partial download')
        if offset==size:
            break
        remaining=deadline-time.monotonic()
        if remaining<=1:
            raise TimeoutError('Artifact deadline; partial retained')
        request=urllib.request.Request(spec['url'],headers={'Range':f'bytes={offset}-'} if offset else {})
        try:
            with urllib.request.urlopen(request,timeout=min(60,remaining)) as response:
                if offset and (response.status!=206 or
                    not response.headers.get('Content-Range','').startswith(f'bytes {offset}-')):
                    raise ValueError('Download resume range not honored; partial retained')
                progress=time.monotonic()
                with partial.open('ab' if offset else 'wb') as stream:
                    total=offset
                    while block:=response.read(1024*1024):
                        total+=len(block)
                        if total>size or time.monotonic()>=deadline:
                            raise TimeoutError('Artifact size/time bound; partial retained')
                        stream.write(block)
                        if time.monotonic()-progress>=10:
                            event('DOWNLOAD_PROGRESS',artifact=destination.name,bytes=total,total=size)
                            progress=time.monotonic()
                    if total!=size:
                        raise OSError('Incomplete artifact response; resume partial')
            break
        except urllib.error.HTTPError as error:
            if error.code not in (429,500,502,503,504) or attempt==3:
                raise RuntimeError('Public artifact HTTP rejection: '+str(error.code)) from None
        except (OSError,TimeoutError):
            if attempt==3:
                raise RuntimeError('Public artifact transfer interrupted; partial retained') from None
        delay=10*2**attempt+random.uniform(0,3)
        if slept+delay>120 or deadline-time.monotonic()<delay+5:
            raise TimeoutError('Download retry bound reached')
        event('DOWNLOAD_RETRY',artifact=destination.name,attempt=attempt+1,backoff_s=round(delay,2))
        time.sleep(delay)
        slept+=delay
    if partial.stat().st_size!=size or sha(partial)!=expected:
        raise ValueError('Public artifact integrity mismatch; partial retained')
    partial.replace(destination)
    return destination


def pack_reports(out,destination):
    """Atomic small-report ZIP, excluding binaries, model weights and VM images."""
    files={}
    for path in out.rglob('*'):
        if (path.is_file() and not path.is_symlink() and path.suffix in ('.json','.jsonl','.log','.gz')
            and not path.name.endswith('.cpio.gz') and 'models' not in path.relative_to(out).parts
            and 'backend' not in path.relative_to(out).parts and path.stat().st_size<=20_000_000):
            files[path.relative_to(out).as_posix()]=path
    if sum(p.stat().st_size for p in files.values())>200_000_000:
        raise ValueError('Report snapshot too large')
    destination.parent.mkdir(parents=True,exist_ok=True)
    temporary=destination.with_name(destination.name+'.'+uuid.uuid4().hex+'.tmp')
    with zipfile.ZipFile(temporary,'w',zipfile.ZIP_DEFLATED) as archive:
        manifest={}
        for name,path in sorted(files.items()):
            content=path.read_bytes()
            manifest[name]=hashlib.sha256(content).hexdigest()
            archive.writestr(name,content)
        archive.writestr('REPORT_CHECKSUMS.json',json.dumps(manifest,sort_keys=True))
    temporary.replace(destination)


def restore_reports(source,out,expected_sha):
    if len(expected_sha)!=64 or sha(source)!=expected_sha:
        raise ValueError('Resume ZIP checksum mismatch')
    with zipfile.ZipFile(source) as archive:
        entries=archive.infolist()
        if len(entries)>10000 or sum(x.file_size for x in entries)>200_000_000:
            raise ValueError('Resume ZIP exceeds limits')
        if len({x.filename for x in entries})!=len(entries):
            raise ValueError('Duplicate resume members')
        manifest=json.loads(archive.read('REPORT_CHECKSUMS.json'))
        if set(manifest)!={x.filename for x in entries}-{'REPORT_CHECKSUMS.json'}:
            raise ValueError('Resume inventory mismatch')
        staged=[]
        for name,digest in manifest.items():
            target=out/name
            if ('\\' in name or ':' in name or not target.resolve().is_relative_to(out.resolve())
                or name.startswith('/') or any(p in ('','..','.') for p in name.split('/'))):
                raise ValueError('Unsafe resume member')
            if (target.suffix not in ('.json','.jsonl','.log','.gz') or name.endswith('.cpio.gz')
                or 'models' in name.split('/') or 'backend' in name.split('/')):
                raise ValueError('Resume contains a non-report artifact')
            content=archive.read(name)
            if hashlib.sha256(content).hexdigest()!=digest:
                raise ValueError('Resume member checksum mismatch')
            if target.exists() and target.read_bytes()!=content:
                raise ValueError('Resume would overwrite different evidence')
            staged.append((target,content))
        for target,content in staged:
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(content)
    atomic_json(out/'RESUME_IMPORT.json',{'archive_sha256':expected_sha,'members':len(staged),
        'mutable_guest_restored':False})
