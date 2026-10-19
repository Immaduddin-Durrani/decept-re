"""Host-private full-state parking. No two QEMU processes may coexist."""
from contextlib import contextmanager
import json
from pathlib import Path
import socket
import subprocess
import time

import candidate_integration as base


class QMP:
    def __init__(self,port,deadline):
        self.deadline=deadline; self.sock=socket.create_connection(('127.0.0.1',port),timeout=max(.1,deadline-time.monotonic()))
        self.stream=self.sock.makefile('rwb',buffering=0)
        if 'QMP' not in self.read(): raise RuntimeError('Missing QMP greeting')
        self.call('qmp_capabilities')
    def read(self):
        if time.monotonic()>=self.deadline:raise TimeoutError('Snapshot control deadline')
        self.sock.settimeout(max(.1,self.deadline-time.monotonic()))
        line=self.stream.readline(131073)
        if not line or len(line)>131072: raise RuntimeError('Invalid bounded QMP response')
        return json.loads(line)
    def call(self,execute,arguments=None):
        if time.monotonic()>=self.deadline: raise TimeoutError('Snapshot control deadline')
        self.stream.write((json.dumps(dict(execute=execute,arguments=arguments or {}))+'\n').encode())
        while True:
            value=self.read()
            if 'error' in value: raise RuntimeError('QMP rejected '+execute+': '+str(value['error']))
            if 'return' in value: return value['return']
    def hmp(self,command):
        value=self.call('human-monitor-command',dict(command_line=command))
        if value.strip(): raise RuntimeError('Snapshot command failed: '+value[:1000])
    def close(self):
        self.stream.close();self.sock.close()


def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));return sock.getsockname()[1]


def parkable_class(parent):
    class Parkable(parent):
        def __init__(self,*args,state_path,**kwargs):
            super().__init__(*args,**kwargs)
            self.state_path=Path(state_path);self.saved=False;self.generation=0;self.absolute_deadline=time.monotonic()+self.lifetime_seconds
            self.original_command=list(self.command);self.original_stderr=self.stderr_path
            img=Path(self.original_command[0]).with_name('qemu-img.exe')
            self.img_sha256=base.SHA(img)
            self.state_path.parent.mkdir(parents=True,exist_ok=True)
            if self.state_path.exists(): raise ValueError('Do not overwrite existing VM state')
            subprocess.run([str(img),'create','-f','qcow2',str(self.state_path),'1M'],check=True,capture_output=True,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
        def __enter__(self):
            self.qmp_port=port();self.generation+=1
            self.command=list(self.original_command)
            if self.original_stderr is not None:
                self.stderr_path=Path(str(self.original_stderr)+f'.epoch{self.generation}')
            for i,value in enumerate(self.command[:-1]):
                if value=='-serial' and self.command[i+1].startswith('file:'):
                    self.command[i+1]+=f'.epoch{self.generation}'
            self.command=[*self.command,'-qmp',f'tcp:127.0.0.1:{self.qmp_port},server=on,wait=off',
                          '-drive',f'file={self.state_path.as_posix()},if=none,id=parkstate,format=qcow2']
            if self.saved:self.command+=['-S']
            self.lifetime_seconds=max(1,self.absolute_deadline-time.monotonic())
            if self.lifetime_seconds<=self.cleanup_seconds: raise TimeoutError('Original guest lifetime exhausted')
            self._restoring=self.saved
            return super().__enter__()
        def _receive(self,deadline):
            if self._restoring:
                self._restoring=False
                control=QMP(self.qmp_port,min(self.absolute_deadline,time.monotonic()+120))
                try:control.hmp('loadvm parked');control.call('cont')
                finally:control.close()
                # The saved startup receipt belongs to this exact full-state VM.
                # Restore serial sequence as well: do not rerun readiness or a tool.
                self.sequence=self.saved_sequence
                return dict(self.saved_ready)
            return super()._receive(deadline)
        def bound_deadline(self,deadline):
            self.absolute_deadline=min(self.absolute_deadline,deadline)
        def park(self):
            if self.pending: raise RuntimeError('Never snapshot with an incomplete RPC response')
            control=QMP(self.qmp_port,min(self.absolute_deadline,time.monotonic()+120))
            try:
                control.call('stop');control.hmp('savevm parked')
                if 'parked' not in control.call('human-monitor-command',dict(command_line='info snapshots')):
                    raise RuntimeError('Snapshot was not recorded')
                self.saved_sequence=self.sequence;self.saved_ready=dict(self.startup_report);self.saved=True
            finally:control.close()
            self.__exit__(None,None,None)
    return Parkable


class OneVM:
    """Swap exact guest state, retaining process, cwd, tmpfs and transport state."""
    def __init__(self,campaign,images,deadline,*,open_vm=None,active_query=None):
        self.c=campaign;self.images=images;self.deadline=deadline;self.sessions={};self.active=None;self.closed=False
        self.open_vm=open_vm or self._open;self.active_query=active_query or base.screen.active_qemu
        self.scratch_paths=[];self.completed_normally=False
    def _open(self,role):
        from decept_re.kaggle.tool_functional import create_vm_sandbox
        from decept_re.harness.windows_vm import WindowsVmSandbox
        cls=parkable_class(WindowsVmSandbox)
        state_path=self.c.out/(self.images[role][1]+'-state.qcow2')
        if not state_path.resolve().is_relative_to(self.c.out.resolve()):raise ValueError('VM state path outside owned output')
        self.scratch_paths.append(state_path)
        def factory(settings,image,log,*,lifetime):
            # Reuse the qualified VM construction/audit wrapper; replace only its transport class.
            import decept_re.kaggle.tool_functional as tf
            old=tf.host_vm_class
            tf.host_vm_class=lambda:lambda *a,**kw:cls(*a,state_path=state_path,**kw)
            try:
                cm=create_vm_sandbox(settings,image,log,root=self.c.root,lifetime=lifetime)
                guest=cm.__enter__()
                return cm,guest
            finally:tf.host_vm_class=old
        image,name=self.images[role]
        settings=self.c.settings(role)
        from budget_calibration_180_campaign import startup_memory_warning
        startup_memory_warning(self.c.out,name,base.screen.system_memory(),self.c.event)
        cm,guest=factory(settings,image,self.c.out/(name+'.log'),lifetime=max(1,min(11700,self.deadline-time.monotonic())))
        return cm,guest
    def activate(self,role):
        if role not in ('analysis','oracle'):raise ValueError('Unknown isolated role')
        if self.closed or time.monotonic()>=self.deadline: raise TimeoutError('Sequential VM deadline reached')
        if self.active==role:return self.sessions[role][1]
        if self.active is not None:
            previous=self.active;cm,guest=self.sessions[previous]
            process=guest.process
            guest.bound_deadline(self.deadline)
            guest.park()
            # park() joins the exact owned process before any other VM may start.
            if process.poll() is None: raise RuntimeError('Parked QEMU still alive')
            self.c.live.clear();self.active=None
            self.c.event('VM_PARKED',role=previous)
        if self.active_query():raise RuntimeError('Another QEMU is active; refusing overlap')
        if role in self.sessions:
            cm,guest=self.sessions[role]
            # AuditedGuest delegates directly to its existing Parkable transport.
            guest.bound_deadline(self.deadline)
            guest.__enter__()
        else:
            self.sessions[role]=self.open_vm(role);cm,guest=self.sessions[role]
        self.active=role;self.c.live[role]=guest.process
        if len(self.active_query())>1: raise RuntimeError('One-VM invariant violated')
        self.c.event('VM_ACTIVE',role=role,pid=guest.process.pid)
        return guest
    def proxy(self,role):
        owner=self
        class Proxy:
            def __getattr__(self,name):return getattr(owner.activate(role),name)
            def shell(self,command,*,timeout):
                started=time.monotonic();guest=owner.activate(role)
                remaining=min(timeout-(time.monotonic()-started),owner.deadline-time.monotonic())
                return guest.shell(command,timeout=remaining)
            def file_reader(self,path,*,timeout):
                started=time.monotonic();guest=owner.activate(role)
                return guest.file_reader(path,timeout=min(timeout-(time.monotonic()-started),owner.deadline-time.monotonic()))
        return Proxy()
    def close(self):
        self.closed=True
        errors=[]
        for role,(cm,guest) in self.sessions.items():
            try:cm.__exit__(None,None,None)
            except Exception as exc:errors.append(str(exc))
        self.c.live.clear();self.active=None
        report=base.screen.guest_cleanup_report(None,query=self.active_query)
        base.SAVE(self.c.out/(self.images['analysis'][1]+'-SEQUENTIAL_CLEANUP.json'),report)
        if errors or not report['passed']:raise RuntimeError('Sequential cleanup failed: '+str(errors))
        if self.completed_normally:
            for path in self.scratch_paths:
                target=path.resolve()
                if not target.is_relative_to(self.c.out.resolve()):raise ValueError('Unsafe snapshot cleanup target')
                if target.exists():
                    base.SAVE(target.with_suffix('.receipt.json'),dict(path=str(target),sha256=base.SHA(target),bytes=target.stat().st_size,disposition='regenerable scratch removed only after all guests exited'))
                    target.unlink()


@contextmanager
def pair(campaign,analysis_image,oracle_image,name,deadline):
    manager=OneVM(campaign,dict(analysis=(analysis_image,name+'-analysis'),oracle=(oracle_image,name+'-oracle')),deadline)
    try:
        yield manager.proxy('analysis'),manager.proxy('oracle'),manager
        manager.completed_normally=True
    finally:manager.close()
