"""Offline packaging tests; no VM, compiler or ELF execution."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import qualified_assets as q


def fixture_release(tmp_path):
    variants=[]; oracles=[]; files={}; binary=b'\x7fELF\x02\x01test'; digest=hashlib.sha256(binary).hexdigest()
    for n in range(30):
        slot=f'E{n:02}'
        for ci in range(1,11):
            path=f'analysis/{slot}/C{ci:02}/program'; files[path]=binary
            variants.append(dict(slot=slot,condition=f'C{ci:02}',path=path,sha256=digest))
        path=f'oracle/{slot}/program';files[path]=binary;oracles.append(dict(slot=slot,path=path,sha256=digest))
    manifest=dict(variants=variants,oracles=oracles,support_sha256={})
    files['CORPUS.json']=q.encoded(manifest); archive=tmp_path/'assets.zip'
    with zipfile.ZipFile(archive,'w') as z:
        for p,b in files.items(): z.writestr(p,b)
    release=tmp_path/'release.json';release.write_bytes(q.encoded(dict(archive_sha256=q.file_sha(archive),corpus_sha256=hashlib.sha256(files['CORPUS.json']).hexdigest())))
    return archive,release


def test_install_checks_all_binaries_and_preserves_existing_files(tmp_path):
    archive,release=fixture_release(tmp_path); destination=tmp_path/'installed'
    q.install(archive,release,destination);q.verify_folder(destination)
    with pytest.raises(ValueError,match='exists'):q.install(archive,release,destination)
    target=destination/'analysis/E00/C05/program'; target.chmod(0o700); target.write_bytes(b'changed')
    with pytest.raises(ValueError,match='Binary mismatch'):q.verify_folder(destination)


def test_modified_archive_rejected_before_extracting(tmp_path):
    archive,release=fixture_release(tmp_path);archive.write_bytes(archive.read_bytes()+b'changed')
    with pytest.raises(ValueError,match='archive hash'):q.install(archive,release,tmp_path/'installed')
    assert not (tmp_path/'installed').exists()


def test_unsafe_payload_path_rejected_before_extracting(tmp_path):
    archive,release=fixture_release(tmp_path)
    with zipfile.ZipFile(archive) as z: files={n:z.read(n) for n in z.namelist()}
    manifest=json.loads(files['CORPUS.json']); manifest['variants'][0]['path']='../escape'
    files['CORPUS.json']=q.encoded(manifest)
    with zipfile.ZipFile(archive,'w') as z:
        for p,b in files.items():z.writestr(p,b)
    release.write_bytes(q.encoded(dict(archive_sha256=q.file_sha(archive),corpus_sha256=hashlib.sha256(files['CORPUS.json']).hexdigest())))
    with pytest.raises(ValueError,match='Unsafe'):q.install(archive,release,tmp_path/'installed')
    assert not (tmp_path/'installed').exists()
