"""Versioned, bounded pre-load QMP recovery. Never replay loadvm or guest work."""
from contextlib import contextmanager
import socket
import time
from pathlib import Path
import candidate_integration as base
import sequential_vm_qmp_v2 as prior

POLICY=dict(max_restore_starts=2,shared_startup_seconds=600,greeting_seconds=120,
            retry_wait_seconds=3,retry_after_loadvm=False,retry_tool_commands=False)


class GreetingFailure(TimeoutError):
    def __init__(self,stage,error):
        super().__init__('QMP '+stage+' failed before snapshot loading')
        self.stage=stage;self.original_error_type=type(error).__name__


class QMP(prior.QMP):
    def __init__(self,port,deadline):
        self.deadline=deadline;self.sock=self.stream=None
        stage='connect'
        try:
            self.sock=socket.create_connection(('127.0.0.1',port),timeout=max(.1,deadline-time.monotonic()))
            self.stream=self.sock.makefile('rwb',buffering=0)
            stage='greeting'
            if 'QMP' not in self.read():raise RuntimeError('Missing QMP greeting')
        except BaseException as exc:
            self.close()
            if isinstance(exc,(TimeoutError,ConnectionError)):
                raise GreetingFailure(stage,exc) from exc
            raise
        try:self.call('qmp_capabilities')
        except BaseException:
            self.close();raise
    def close(self):
        try:
            if self.stream is not None:self.stream.close()
        finally:
            if self.sock is not None:self.sock.close()
            self.stream=self.sock=None


def parkable_class(parent,*,clock=time.monotonic,sleep=time.sleep,active_query=None,memory_query=None):
    Base=prior.parkable_class(parent)
    class SafeRestore(Base):
        def __init__(self,*args,restore_event=None,**kwargs):
            self.restore_event=restore_event or (lambda *a,**kw:None)
            super().__init__(*args,**kwargs)
        def _record(self,action,**fields):
            memory=memory_query or base.screen.system_memory
            try:host_memory=memory()
            except Exception as exc:host_memory={'diagnostic_error_type':type(exc).__name__}
            event_fields=dict(generation=self.generation,snapshot=str(self.state_path),
                snapshot_bytes=self.state_path.stat().st_size if self.state_path.exists() else None,host_memory=host_memory)
            event_fields.update(fields)
            self.restore_event(action,**event_fields)
        def _receive(self,deadline):
            if not self._restoring:return super()._receive(deadline)
            self._restoring=False
            self._restore_owned_process=self.process
            control_deadline=min(deadline,self.absolute_deadline,clock()+POLICY['greeting_seconds'])
            self._record('VM_RESTORE_QMP_WAIT',pid=self.process.pid,qmp_port=self.qmp_port,
                control_seconds=max(0,control_deadline-clock()),loadvm_sent=False)
            control=QMP(self.qmp_port,control_deadline)
            try:
                self._record('VM_RESTORE_QMP_READY',pid=self.process.pid,qmp_port=self.qmp_port)
                # Mark BEFORE sending. Any uncertain send/load/resume outcome forbids retry.
                self._restore_mutation_started=True
                self._record('VM_RESTORE_LOAD_STARTED',pid=self.process.pid,loadvm_sent=True)
                control.hmp('loadvm parked')
                self._record('VM_RESTORE_LOAD_FINISHED',pid=self.process.pid)
                control.call('cont')
                result=control.call('query-status')
                if not isinstance(result,dict) or result.get('running') is not True:
                    raise RuntimeError('Restored guest did not report running')
            finally:control.close()
            self.sequence=self.saved_sequence
            self._record('VM_RESTORE_READY',pid=self.process.pid,rpc_sequence=self.sequence)
            return dict(self.saved_ready)
        def __enter__(self):
            if not self.saved:return super().__enter__()
            if self.pending:raise RuntimeError('Do not restore with an incomplete RPC response')
            if not self.state_path.is_file():raise RuntimeError('Saved VM state missing; never cold-start a restore')
            query=active_query or base.screen.active_qemu
            if query():raise RuntimeError('Another QEMU is active; do not start a restore')
            end=min(self.absolute_deadline,clock()+self.startup_seconds,POLICY['shared_startup_seconds']+clock())
            original_startup=self.startup_seconds
            first_generation=self.generation+1
            records=[]
            try:
                for attempt in range(1,POLICY['max_restore_starts']+1):
                    if end-clock()<=self.cleanup_seconds:raise TimeoutError('Restore startup deadline exhausted')
                    self.startup_seconds=end-clock()
                    self._restore_mutation_started=False;self._restore_owned_process=None
                    self._record('VM_RESTORE_ATTEMPT_STARTED',attempt=attempt,remaining_startup_s=self.startup_seconds)
                    try:
                        result=super().__enter__()
                        records.append(dict(attempt=attempt,status='ready',generation=self.generation))
                        return result
                    except BaseException as exc:
                        owned=self._restore_owned_process
                        joined=owned is not None and owned.poll() is not None
                        live=query()
                        eligible=(isinstance(exc,GreetingFailure) and not self._restore_mutation_started
                            and joined and self.process is None and self.channel is None and not live
                            and self.saved and self.state_path.is_file())
                        retry=(eligible and attempt<POLICY['max_restore_starts']
                            and end-clock()>POLICY['retry_wait_seconds']+self.cleanup_seconds)
                        record=dict(attempt=attempt,status='retry' if retry else 'failed',generation=self.generation,
                            error_type=type(exc).__name__,handshake_stage=getattr(exc,'stage',None),
                            original_error_type=getattr(exc,'original_error_type',None),
                            loadvm_sent=self._restore_mutation_started,owned_process_joined=joined,
                            owned_pid=owned.pid if owned is not None else None,live_qemu_pids=live,
                            remaining_startup_s=max(0,end-clock()),commands_replayed=0)
                        records.append(record)
                        self._record('VM_RESTORE_RETRY' if retry else 'VM_RESTORE_FAILED',**record)
                        if not retry:raise
                        sleep(POLICY['retry_wait_seconds'])
                        if query() or end-clock()<=self.cleanup_seconds:
                            raise RuntimeError('Restore retry lost clean ownership or startup headroom')
            finally:
                self.startup_seconds=original_startup
                target=Path(str(self.original_stderr)+f'.restore-epoch{first_generation}.json')
                base.SAVE(target,dict(policy=POLICY,attempts=records,shared_deadline=end,
                    loadvm_replayed=False,tool_commands_replayed=0))
    return SafeRestore


class OneVM(prior.OneVM):
    def _open(self,role):
        from decept_re.kaggle.tool_functional import create_vm_sandbox
        from decept_re.harness.windows_vm import WindowsVmSandbox
        from tcg_boot_retry import boot_retry_class
        cls=boot_retry_class(parkable_class(WindowsVmSandbox))
        image,name=self.images[role]
        state_path=self.c.out/(name+'-state.qcow2')
        if not state_path.resolve().is_relative_to(self.c.out.resolve()):raise ValueError('VM state outside owned output')
        self.scratch_paths.append(state_path)
        import decept_re.kaggle.tool_functional as tf
        old=tf.host_vm_class
        tf.host_vm_class=lambda:lambda *a,**kw:cls(*a,state_path=state_path,
            restore_event=lambda action,**fields:self.c.event(action,role=role,name=name,**fields),**kw)
        try:
            from budget_calibration_180_campaign import startup_memory_warning
            startup_memory_warning(self.c.out,name,base.screen.system_memory(),self.c.event)
            cm=create_vm_sandbox(self.c.settings(role),image,self.c.out/(name+'.log'),root=self.c.root,
                lifetime=max(1,min(11700,self.deadline-time.monotonic())))
            return cm,cm.__enter__()
        finally:tf.host_vm_class=old


@contextmanager
def pair(campaign,analysis_image,oracle_image,name,deadline):
    manager=OneVM(campaign,dict(analysis=(analysis_image,name+'-analysis'),oracle=(oracle_image,name+'-oracle')),deadline)
    try:
        yield manager.proxy('analysis'),manager.proxy('oracle'),manager
        manager.completed_normally=True
    finally:manager.close()
