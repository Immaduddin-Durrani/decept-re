"""Pure integrity/transfer helpers. Importing this module never starts a VM."""
import hashlib
import base64
import io
import json
from pathlib import Path, PurePosixPath
import tarfile


def download_verified(fetch, size, expected_sha):
    # 6000 raw bytes encode to 8000 chars, below the guest's 8192-byte head.
    chunks=[]
    for offset in range(0,size,6000):
        chunk=base64.b64decode(fetch(offset,6000).strip(),validate=True)
        if len(chunk)!=min(6000,size-offset): raise ValueError('Download chunk length mismatch')
        chunks.append(chunk)
    blob=b''.join(chunks)
    if hashlib.sha256(blob).hexdigest()!=expected_sha: raise ValueError('Download hash mismatch')
    return blob


def file_sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()


def tree_hashes(root):
    return {p.relative_to(root).as_posix():file_sha(p) for p in sorted(Path(root).rglob('*')) if p.is_file()}


def verify_files(root, hashes):
    for relative, expected in hashes.items():
        p=PurePosixPath(relative)
        if p.is_absolute() or '..' in p.parts or '\\' in relative or ':' in relative:
            raise ValueError('Unsafe manifest path')
        target=Path(root)/relative
        if target.is_symlink() or not target.is_file() or file_sha(target)!=expected:
            raise ValueError('Retained file missing or modified: '+relative)


def extract_verified(blob, expected_sha, destination, allowed):
    if hashlib.sha256(blob).hexdigest()!=expected_sha: raise ValueError('Archive transfer hash mismatch')
    if Path(destination).exists(): raise ValueError('Never overwrite prior transfer evidence')
    with tarfile.open(fileobj=io.BytesIO(blob),mode='r:gz') as archive:
        members=archive.getmembers(); names=[m.name for m in members]
        if len(names)!=len(set(names)) or set(names)!=set(allowed): raise ValueError('Archive member set mismatch')
        for m in members:
            p=PurePosixPath(m.name)
            if p.is_absolute() or '..' in p.parts or '\\' in m.name or ':' in m.name or not m.isfile() or m.size>8*1024*1024:
                raise ValueError('Unsafe archive member')
        Path(destination).mkdir(parents=True)
        for m in members:
            path=Path(destination)/m.name; path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(archive.extractfile(m).read())


def verify_program(folder, meta, script_sha, input_binding):
    from variant_corpus import CONDITIONS, cases
    receipt=Path(folder)/'FILES.json'
    if not receipt.exists(): raise ValueError('Completed program has no sealed file inventory')
    d=json.loads(receipt.read_bytes()); verify_files(folder,d['files'])
    if d['input_binding']!=hashlib.sha256(json.dumps(meta,sort_keys=True).encode()).hexdigest() or d['script_sha256']!=script_sha:
        raise ValueError('Completed program input/code version changed')
    q=json.loads((Path(folder)/'QUALIFIED.json').read_bytes())
    if q['status']!='passed' or q.get('slot')!=meta['slot'] or q.get('program')!=meta['program'] or len(q['conditions'])!=10 or not q.get('runtime_pair_text_equal') or {c['condition']:c['name'] for c in q['conditions']}!={f'C{i:02}':n for i,n in enumerate(CONDITIONS,1)}:
        raise ValueError('Incomplete qualification')
    if d.get('private_json_sha256')!=input_binding: raise ValueError('Private input byte binding changed')
    for c in q['conditions']:
        if c.get('input_binding')!=input_binding or c.get('build_script_sha256')!=script_sha or c.get('equivalence_cases')!=len(cases(meta)) or not c.get('cue_present'):
            raise ValueError('Retained qualification coverage/code/input mismatch')
        if file_sha(Path(folder)/'qualified'/c['condition']/'program')!=c['binary_sha256']:
            raise ValueError('Qualified binary changed')
    if file_sha(Path(folder)/'qualified/C01/program')!=meta['baseline_sha256']: raise ValueError('Pristine baseline changed')
    return q
