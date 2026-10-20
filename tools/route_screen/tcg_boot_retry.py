"""One retry for the observed pre-readiness APIC panic; never replay a live VM."""
import json
from pathlib import Path
import time

PANIC = "Kernel panic - not syncing: IO-APIC + timer doesn't work!"
POLICY = dict(version=1, max_cold_attempts=2, shared_boot_seconds=600,
              wait_seconds=3, exact_panic=PANIC, retry_restores=False,
              retry_after_readiness=False, kernel_command_unchanged=True)


def retryable(guest, error, serial):
    from decept_re.harness.sandbox import SandboxUnavailable
    return (isinstance(error, SandboxUnavailable)
            and not guest.saved and guest.startup_report is None
            and guest.sequence == 0 and guest.process is None
            and guest.channel is None and PANIC in serial
            and 'setup_IO_APIC' in serial)


def boot_retry_class(parent, *, clock=time.monotonic, sleep=time.sleep, active_query=None):
    class BootRetry(parent):
        def __enter__(self):
            import candidate_integration as base
            query = active_query or base.screen.active_qemu
            # Restores are exact-state operations, never eligible for a reboot.
            if self.saved or getattr(self, '_ready_once', False):
                return super().__enter__()
            end = min(self.absolute_deadline, clock() + self.startup_seconds)
            records = []
            initial_boot_seconds = self.startup_seconds
            try:
                for attempt in range(1, POLICY['max_cold_attempts'] + 1):
                    self.startup_seconds = max(.1, end - clock())
                    try:
                        result = super().__enter__()
                        self._ready_once = True
                        records.append(dict(attempt=attempt, generation=self.generation, status='ready'))
                        return result
                    except Exception as error:
                        # WindowsVmSandbox already closed/joined the failed owned child.
                        logs = [self.command[i + 1][5:] for i, x in enumerate(self.command[:-1])
                                if x == '-serial' and self.command[i + 1].startswith('file:')]
                        serial = ''
                        if len(logs) == 1 and Path(logs[0]).is_file():
                            with Path(logs[0]).open(encoding='utf-8', errors='replace') as stream:
                                serial = stream.read(65536)
                        eligible = retryable(self, error, serial)
                        other = query()
                        retry = (eligible and attempt == 1 and not other
                                 and end - clock() > POLICY['wait_seconds'] + self.cleanup_seconds)
                        records.append(dict(attempt=attempt, generation=self.generation,
                            status='retry' if retry else 'failed', exact_apic_panic=eligible,
                            error_type=type(error).__name__, live_pids=other,
                            remaining_boot_s=max(0, end-clock()), serial_log=logs[0] if logs else None,
                            host_memory=base.screen.system_memory()))
                        if not retry:
                            raise
                        sleep(POLICY['wait_seconds'])
                        if query() or end-clock() <= self.cleanup_seconds:
                            raise RuntimeError('Cold retry lost clean ownership or boot headroom') from error
            finally:
                self.startup_seconds = initial_boot_seconds
                target = Path(str(self.original_stderr) + '.boot-retry.json')
                base.SAVE(target, dict(policy=POLICY, attempts=records, shared_deadline=end,
                    elapsed_boot_budget_s=max(0, initial_boot_seconds-(end-clock())),
                    restores_replayed=0, commands_replayed=0))
    return BootRetry
