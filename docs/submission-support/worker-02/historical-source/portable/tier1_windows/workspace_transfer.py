"""Bounded recovery byte transfer; never replays analysis commands."""

def restoration_commands(contents):
    """Bounded byte transfer only; no analysis commands replayed."""
    import base64,shlex
    for name,blob in contents.items():
        if __import__('pathlib').Path(name).name!=name:raise ValueError('Unsafe restoration name')
        path='/work/'+name
        code="from pathlib import Path;Path("+repr(path)+").write_bytes(b'')"
        yield 'python3 -c '+shlex.quote(code)
        for offset in range(0,len(blob),2048):
            encoded=base64.b64encode(blob[offset:offset+2048]).decode()
            code="import base64;open("+repr(path)+",'ab').write(base64.b64decode("+repr(encoded)+"))"
            yield 'python3 -c '+shlex.quote(code)
    code="import json,hashlib;from pathlib import Path;names="+repr(list(contents))+";result={}\nfor name in names:\n p=Path('/work')/name;p.chmod(0o755 if name=='prog' else 0o644);result[name]=hashlib.sha256(p.read_bytes()).hexdigest()\nprint(json.dumps(result,sort_keys=True))"
    yield 'python3 -c '+shlex.quote(code)

def restore_files(guest,contents,expected,deadline):
    import time,json,hashlib
    if {n:hashlib.sha256(b).hexdigest() for n,b in contents.items()}!=expected:raise ValueError("Workspace source hashes changed")
    result=None
    for command in restoration_commands(contents):
        if len(command.encode())>4096:raise ValueError('Restoration command exceeds bounded transfer size')
        remaining=min(60,deadline-time.monotonic())
        if remaining<=0:raise RuntimeError('Workspace restoration deadline expired')
        result=guest.shell(command,timeout=remaining)
        if result.returncode or result.timed_out:raise RuntimeError('Workspace transfer failed')
    if result is None or json.loads(result.output)!=expected:raise RuntimeError('Workspace restoration hash verification failed')
