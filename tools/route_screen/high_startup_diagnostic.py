"""One bounded zero-API boot with a private copy of the startup response."""

import argparse
from pathlib import Path
import sys
import threading
import time
import high_pipeline as h
from high_campaign import critical_memory_low


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--role", choices=["analysis", "oracle"], default="analysis")
    args = parser.parse_args()
    inputs = Path(__file__).resolve().parents[2]
    plan = h.sealed_plan(inputs / "data/tier0-high-qualification/plans/high-v1/PLAN.json")
    h.dependencies(Path(plan["code_root"]))
    from decept_re.kaggle.tool_functional import create_vm_sandbox
    from decept_re.kaggle.study_v2_validation import settings, check_isolation
    from decept_re.harness.windows_vm import WindowsVmSandbox

    if h.screen.active_qemu():
        raise RuntimeError("Guest already active; preserve it")
    args.output.mkdir(parents=True, exist_ok=False)
    original_evidence = WindowsVmSandbox._startup_evidence
    original_enter = WindowsVmSandbox.__enter__

    def evidence(self, attempts):
        h.SAVE(
            args.output / "GUEST_STARTUP.json",
            dict(report=getattr(self, "startup_report", None), attempts=attempts),
        )
        return original_evidence(self, attempts)

    def enter(self):
        stop = threading.Event()

        def monitor():
            since = None
            while not stop.wait(1):
                memory = h.screen.system_memory()
                since = (since or time.monotonic()) if critical_memory_low(memory) else None
                if since and time.monotonic() - since >= 5:
                    h.SAVE(args.output / "MEMORY_STOP.json", memory)
                    if self.job:
                        self.job.close()
                    return

        thread = threading.Thread(target=monitor, daemon=True)
        thread.start()
        try:
            return original_enter(self)
        finally:
            stop.set()
            thread.join(timeout=2)

    WindowsVmSandbox._startup_evidence = evidence
    WindowsVmSandbox.__enter__ = enter
    s = settings(inputs, rich=args.role == "analysis")
    s["boot_seconds"] = 120
    started = time.monotonic()
    try:
        with create_vm_sandbox(
            s, args.image, args.output / "guest.log", root=Path(plan["code_root"]), lifetime=150
        ) as guest:
            check_isolation(guest, lambda report: h.SAVE(args.output / "S4.json", report))
            h.SAVE(
                args.output / "RESULT.json",
                dict(status="passed", elapsed_s=time.monotonic() - started, model_api_calls=0),
            )
    except Exception as error:
        h.SAVE(
            args.output / "RESULT.json",
            dict(
                status="failed",
                error=str(error),
                elapsed_s=time.monotonic() - started,
                model_api_calls=0,
            ),
        )
    finally:
        live = h.screen.active_qemu()
        h.SAVE(args.output / "CLEANUP.json", dict(live_pids=live, passed=not live))
    print((args.output / "RESULT.json").read_text())
    if (args.output / "GUEST_STARTUP.json").exists():
        print((args.output / "GUEST_STARTUP.json").read_text())


if __name__ == "__main__":
    sys.exit(main())
