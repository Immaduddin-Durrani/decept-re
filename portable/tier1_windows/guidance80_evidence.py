"""Private artifact inventory; never exposes raw messages in progress exports."""
import hashlib
from pathlib import Path
from .guidance80 import save


def file_sha(path):
    value=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):value.update(block)
    return value.hexdigest()


def inventory(folder):
    folder=Path(folder);files=[p for p in folder.rglob('*') if p.is_file() and p.name!='EVIDENCE_MANIFEST.json']
    requests=sorted((folder/'api').glob('*-request.json'));dispositions=[]
    for request in requests:
        stem=request.name[:-len('-request.json')]
        present=[kind for kind in ('response','error','stream','transport') if (request.parent/(stem+'-'+kind+'.json')).exists()]
        dispositions.append(dict(request=request.relative_to(folder).as_posix(),retained=present,
            coverage='response_or_error_retained' if 'response' in present or 'error' in present else 'partial_or_unclassified'))
    value=dict(files={p.relative_to(folder).as_posix():file_sha(p) for p in sorted(files)},
               request_count=len(requests),dispositions=dispositions,
               scope='Exact retained artifact bytes; partial streams and unknown usage remain explicit')
    save(folder/'EVIDENCE_MANIFEST.json',value)
    return value
