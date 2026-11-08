import hashlib,shlex,subprocess,sys,time
from types import SimpleNamespace
from portable.tier1_windows.workspace_transfer import restore_files

def test_large_file_roundtrip(tmp_path):
    contents={'prog':bytes(range(256))*64,'disasm.txt':b'assembly\n'*3000}
    expected={n:hashlib.sha256(b).hexdigest() for n,b in contents.items()}
    class Guest:
        def shell(self,command,timeout):
            assert len(command.encode())<=4096
            code=shlex.split(command)[2].replace('/work',tmp_path.as_posix())
            p=subprocess.run([sys.executable,'-B','-c',code],capture_output=True,text=True,timeout=timeout)
            return SimpleNamespace(returncode=p.returncode,timed_out=False,output=p.stdout)
    restore_files(Guest(),contents,expected,time.monotonic()+60)
    assert all((tmp_path/n).read_bytes()==b for n,b in contents.items())

def test_bad_source_rejected():
    import pytest
    class Guest:
        def shell(self,*a,**k):raise AssertionError('must not execute')
    with pytest.raises(ValueError,match='hashes changed'):
        restore_files(Guest(),{'file':b'changed'},{'file':'wrong'},time.monotonic()+60)
