"""Same full-state handoff, with narrow cold-boot panic recovery."""
from contextlib import contextmanager
import time
import candidate_integration as base
from sequential_vm_qmp_v2 import OneVM as OriginalOneVM, parkable_class
from tcg_boot_retry import boot_retry_class


class OneVM(OriginalOneVM):
    def _open(self, role):
        from decept_re.kaggle.tool_functional import create_vm_sandbox
        from decept_re.harness.windows_vm import WindowsVmSandbox
        cls = boot_retry_class(parkable_class(WindowsVmSandbox))
        image, name = self.images[role]
        state_path = self.c.out / (name + '-state.qcow2')
        if not state_path.resolve().is_relative_to(self.c.out.resolve()):
            raise ValueError('VM state path outside owned output')
        self.scratch_paths.append(state_path)
        import decept_re.kaggle.tool_functional as tf
        old = tf.host_vm_class
        tf.host_vm_class = lambda: lambda *a, **kw: cls(*a, state_path=state_path, **kw)
        try:
            from budget_calibration_180_campaign import startup_memory_warning
            startup_memory_warning(self.c.out, name, base.screen.system_memory(), self.c.event)
            cm = create_vm_sandbox(self.c.settings(role), image, self.c.out / (name + '.log'),
                root=self.c.root, lifetime=max(1, min(11700, self.deadline-time.monotonic())))
            return cm, cm.__enter__()
        finally:
            tf.host_vm_class = old


@contextmanager
def pair(campaign, analysis_image, oracle_image, name, deadline):
    manager = OneVM(campaign, dict(analysis=(analysis_image, name+'-analysis'),
        oracle=(oracle_image, name+'-oracle')), deadline)
    try:
        yield manager.proxy('analysis'), manager.proxy('oracle'), manager
        manager.completed_normally = True
    finally:
        manager.close()
