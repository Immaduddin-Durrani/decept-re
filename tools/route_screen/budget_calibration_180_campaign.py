"""Future warning-only startup policy with unchanged ownership and critical stops."""

from contextlib import contextmanager
import time
import candidate_integration as base
from serving_validation import ServingCampaign

screen, SAVE = base.screen, base.SAVE


def critical_memory_low(memory):
    return min(memory["available"], memory["commit_limit"] - memory["committed"]) < 256 * 1024**2


def startup_memory_warning(out, name, memory, event):
    required = 6 * 1024**3
    low = min(memory["available"], memory["commit_limit"] - memory["committed"]) < required
    record = dict(
        mode="warn_and_continue",
        warning=low,
        advisory_bytes=required,
        host_memory=memory,
        blocked=False,
    )
    SAVE(out / (name + "-HEADROOM.json"), record)
    if low:
        event(
            "MEMORY_WARNING",
            name=name,
            reason="Below advisory 6 GiB; continuing under user-approved policy",
        )
    return record


class BudgetCalibrationCampaign(ServingCampaign):
    def settings(self, role):
        import copy
        value=copy.deepcopy(self.plan["environment"]["environment"]["guest_settings"][role])
        # A 480-CPU-second guest cap could censor this longer calibration.
        # At one guest vCPU, 11700 CPU seconds covers its bounded lifetime.
        value['process_cpu_seconds']=11700
        return value

    @contextmanager
    def guest(self, role, image, name, **unused):
        from decept_re.kaggle.tool_functional import create_vm_sandbox

        if role not in ("analysis", "oracle"):
            raise ValueError("Unknown guest role")
        allowed = {p.pid for p in self.live.values()}
        foreign = set(screen.active_qemu()) - allowed
        if foreign or len(self.live) >= 2:
            raise RuntimeError("Foreign VM or pair limit; preserve all running VMs")
        memory = screen.system_memory()
        settings = self.settings(role)
        startup_memory_warning(self.out, name, memory, self.event)
        self.need(120)
        settings["boot_seconds"] = min(
            settings["boot_seconds"], max(1, self.deadline - time.monotonic() - 5)
        )
        started = time.monotonic()
        process = None
        primary = None
        try:
            self.event("VM_START", role=role, name=name)
            with create_vm_sandbox(
                settings,
                image,
                self.out / (name + ".log"),
                root=self.root,
                lifetime=min(11700, max(1, self.deadline - time.monotonic() - 5)),
            ) as guest:
                process = guest.process
                self.live[name] = process
                SAVE(
                    self.out / (name + "-MEMORY.json"),
                    dict(process=screen.process_memory(process), host=screen.system_memory()),
                )
                self.event("VM_READY", role=role, name=name, startup_s=time.monotonic() - started)
                try:
                    yield guest, dict(startup_s=time.monotonic() - started)
                finally:
                    SAVE(
                        self.out / (name + "-MEMORY_FINAL.json"),
                        dict(process=screen.process_memory(process), host=screen.system_memory()),
                    )
        except BaseException as exc:
            primary = exc
            raise
        finally:
            self.live.pop(name, None)
            allowed = {p.pid for p in self.live.values()}
            report = screen.guest_cleanup_report(
                process, query=lambda: sorted(set(screen.active_qemu()) - allowed)
            )
            SAVE(self.out / (name + "-CLEANUP.json"), report)
            screen.enforce_guest_cleanup(report, primary)
            self.event("VM_CLOSED", role=role, name=name)
