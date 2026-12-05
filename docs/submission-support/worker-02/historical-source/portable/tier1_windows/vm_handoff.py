"""Process-local, bounded parking amendment. No automatic snapshot retry."""
import time

POLICY='park600-no-replay-v1'


def parking_class(parent,*,control_factory,clock=time.monotonic,save=lambda *a:None):
    class BoundedPark(parent):
        def park(self):
            if self.pending:raise RuntimeError('Never snapshot incomplete RPC')
            started=clock();deadline=min(self.absolute_deadline,started+600)
            control=None;stage='connect';saved=False
            def event(action,**fields):
                self._record(action,park_stage=stage,park_elapsed_s=round(clock()-started,3),
                             remaining_s=max(0,deadline-clock()),**fields)
            try:
                event('VM_PARK_CONTROL_STARTED',snapshot_replayed=False)
                control=control_factory(self.qmp_port,min(deadline,started+120))
                control.deadline=deadline
                stage='stop';event('VM_PARK_STOP_STARTED');control.call('stop')
                stage='save';event('VM_PARK_SAVE_STARTED');control.hmp('savevm parked')
                stage='verify';event('VM_PARK_VERIFY_STARTED')
                if 'parked' not in control.call('human-monitor-command',{'command-line':'info snapshots'}):
                    raise RuntimeError('Snapshot not recorded')
                self.saved_sequence=self.sequence;self.saved_ready=dict(self.startup_report);self.saved=True;saved=True
                event('VM_PARK_SAVE_FINISHED',rpc_sequence=self.sequence)
            except BaseException as error:
                event('VM_PARK_FAILED',error_type=type(error).__name__,snapshot_replayed=False)
                raise
            finally:
                try:
                    if control is not None:control.close()
                finally:
                    save(self.state_path.with_suffix('.park-receipt.json'),dict(policy=POLICY,stage=stage,
                        passed=saved,elapsed_s=round(clock()-started,3),snapshot_replayed=False,
                        rpc_sequence=self.sequence if saved else None))
            # OneVM will not activate the next guest until this owned process exits.
            self.__exit__(None,None,None)
    return BoundedPark


def install():
    import sequential_vm_restore_retry as runtime
    if getattr(runtime,'_parking_amendment',None)==POLICY:return
    original=runtime.parkable_class
    def amended(parent,**kwargs):
        return parking_class(original(parent,**kwargs),control_factory=runtime.QMP,save=runtime.base.SAVE)
    runtime.parkable_class=amended
    runtime._parking_amendment=POLICY
