"""Opt-in bounded guest crash export before VM cleanup, with integrity records."""

import base64
import hashlib
import json
from pathlib import Path
import time

from ..orchestration.storage import atomic_json


def memory_snapshot():
    result = {}
    for name in ('memory.events','memory.current','memory.max'):
        try:
            result[name] = (Path('/sys/fs/cgroup')/name).read_text()[:2000]
        except OSError:
            result[name] = None
    return result


def export_guest(vm, directory, *, deadline=None):
    directory.mkdir(parents=True, exist_ok=True)
    stop = min(time.monotonic()+120, deadline if deadline is not None else float('inf'))
    records = []
    if stop-time.monotonic() <= 1:
        atomic_json(directory/'EXPORT.json', {'files':[], 'time_cap_seconds':120,
            'stop_reason':'diagnostic_deadline'})
        return
    listing = vm.shell("python3 -c 'import glob,json,os; print(json.dumps([p for p in "
        "[\"/work/ghidra-analysis.log\"]+sorted(glob.glob(\"/work/ghidra-invocations/run.*/*.log\"))+glob.glob(\"/work/hs_err_pid*.log\") "
        "if os.path.isfile(p)]))'", timeout=min(15,max(.1,stop-time.monotonic())))
    if listing.returncode or listing.timed_out:
        raise RuntimeError('Guest diagnostic listing failed')
    paths = json.loads(listing.output)
    if not isinstance(paths,list) or any(not isinstance(path,str) for path in paths):
        raise ValueError('Guest diagnostic listing contract invalid')
    exported_bytes = 0
    for path in paths[:40]:
        invocation_path = (path.startswith('/work/ghidra-invocations/run.')
            and len(Path(path).parts) == 5 and Path(path).suffix == '.log'
            and '..' not in Path(path).parts)
        if path != '/work/ghidra-analysis.log' and not invocation_path and not (
            path.startswith('/work/hs_err_pid') and path.endswith('.log') and Path(path).name == path[6:]):
            continue
        content = bytearray()
        complete = False
        try:
            for offset in range(0,min(524288, max(0,4194304-exported_bytes)),4096):
                remaining = stop-time.monotonic()
                if remaining <= 1:
                    break
                code = ('import base64; f=open('+repr(path)+',"rb"); f.seek('+str(offset)+
                        '); print(base64.b64encode(f.read(4096)).decode())')
                import shlex
                response = vm.shell('python3 -c '+shlex.quote(code),timeout=min(10,remaining))
                if response.returncode or response.timed_out:
                    break
                block = base64.b64decode(response.output.strip(),validate=True)
                if len(block)>4096:
                    raise ValueError('Diagnostic chunk too large')
                content.extend(block)
                exported_bytes += len(block)
                if len(block)<4096:
                    complete=True
                    break
        except (OSError,ValueError,RuntimeError):
            pass
        relative = Path(path).relative_to('/work') if invocation_path else Path(path).name
        target = directory/relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        records.append({'guest_path':path,'bytes':len(content),'complete':complete,
                        'sha256':hashlib.sha256(content).hexdigest()})
    atomic_json(directory/'EXPORT.json', {'files':records,'time_cap_seconds':120,
        'file_cap_bytes':524288,'total_cap_bytes':4194304,'file_count_cap':40,
        'listing_truncated':len(paths)>40})


def install_diagnostics(out, *, deadline=None):
    """Apply only to this invocation; existing VM defaults remain unchanged."""
    from ..harness.linux_vm import LinuxVmSandbox
    if getattr(LinuxVmSandbox,'_diagnostic_export_installed',False):
        raise RuntimeError('Diagnostic export hook already installed')
    prior = LinuxVmSandbox.__exit__

    def close(vm,*args):
        tag = Path(vm.stderr_path).stem if vm.stderr_path else 'guest'
        directory = out/'diagnostics'/(tag+'-'+str(time.time_ns()))
        before = memory_snapshot()
        try:
            if vm.process is not None and vm.process.poll() is None and vm.phase == 'guest_ready':
                export_guest(vm,directory,deadline=deadline)
        except Exception as error:
            directory.mkdir(parents=True,exist_ok=True)
            atomic_json(directory/'EXPORT_ERROR.json',{'error_type':type(error).__name__})
        try:
            return prior(vm,*args)
        finally:
            directory.mkdir(parents=True,exist_ok=True)
            atomic_json(directory/'MEMORY.json',{'before_cleanup':before,'after_cleanup':memory_snapshot()})
            print(json.dumps({'action':'VM_EXIT_DIAGNOSTIC','path':str(directory)}),flush=True)

    LinuxVmSandbox.__exit__=close
    LinuxVmSandbox._diagnostic_export_installed=True
    def restore():
        if LinuxVmSandbox.__exit__ is close:
            LinuxVmSandbox.__exit__ = prior
            LinuxVmSandbox._diagnostic_export_installed = False
    return restore
