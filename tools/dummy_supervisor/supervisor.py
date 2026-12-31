"""Finite Windows process simulation. Only built-in sleep jobs can run."""
import argparse
import ctypes as ct
import multiprocessing as mp
import os
import shutil
import time
from collections import Counter
from dataclasses import dataclass, field


class Memory(ct.Structure):
    _fields_ = [('length', ct.c_uint32), ('load', ct.c_uint32),
                ('counters', ct.c_uint64 * 7)]


class Monitor:
    def __init__(self):
        self.kernel = ct.WinDLL('kernel32', use_last_error=True)
        self.previous = self.times()

    def times(self):
        values = [ct.c_uint64() for _ in range(3)]
        if not self.kernel.GetSystemTimes(*(ct.byref(v) for v in values)):
            raise ct.WinError(ct.get_last_error())
        return tuple(v.value for v in values)

    def sample(self):
        current = self.times()
        idle, kernel, user = (a-b for a, b in zip(current, self.previous))
        self.previous = current
        total = kernel + user
        cpu = 100 * (1 - idle/total) if total else None
        mem = Memory()
        mem.length = ct.sizeof(mem)
        if not self.kernel.GlobalMemoryStatusEx(ct.byref(mem)):
            raise ct.WinError(ct.get_last_error())
        return cpu, mem.load, shutil.disk_usage(os.getcwd()).free / 2**30


def pressure(paused, ram, free):
    if paused:
        return ram > 80 or free < 2
    return ram >= 85 or free < 1


def dummy(seconds, crash):
    time.sleep(seconds)
    if crash:
        os._exit(7)


@dataclass
class Result:
    attempts: Counter = field(default_factory=Counter)
    completed: set = field(default_factory=set)
    held: set = field(default_factory=set)
    peak: int = 0
    samples: int = 0
    pauses: int = 0
    stopped: bool = False


def simulate(workers=10, jobs=10, seconds=0.25, failures=None, retries=3,
             backoff=0.1, sample_interval=0.5, max_pause=5, log=print):
    if not (1 <= workers <= 10 and 1 <= jobs <= 100 and 0 < seconds <= 5
            and 0 <= retries <= 3 and 0 < backoff <= 2
            and 0 < sample_interval <= 5 and 0 < max_pause <= 30):
        raise ValueError('Invalid simulation limits')
    failures = failures or {}
    if any(j not in range(1, jobs+1) or n < 0 for j, n in failures.items()):
        raise ValueError('Invalid simulated failure')
    monitor = Monitor()
    ctx = mp.get_context('spawn')
    result = Result()
    ready = {j: 0 for j in range(1, jobs+1)}
    active = {}
    pause_since = None
    next_sample = 0
    try:
        while active or ready:
            now = time.monotonic()
            for slot, (job, proc, started) in list(active.items()):
                if proc.is_alive():
                    if now - started < seconds + 10:
                        continue
                    proc.terminate()
                proc.join()
                code = proc.exitcode
                proc.close()
                del active[slot]
                if code == 0:
                    result.completed.add(job)
                    log(f'W{slot:02} job={job} completed')
                elif result.attempts[job] <= retries:
                    delay = backoff * 2 ** (result.attempts[job]-1)
                    ready[job] = now + delay
                    log(f'W{slot:02} job={job} exit={code} retry_in={delay:.2f}s')
                else:
                    result.held.add(job)
                    log(f'W{slot:02} job={job} exit={code} held')
            if now >= next_sample:
                cpu, ram, free = monitor.sample()
                result.samples += 1
                next_sample = now + sample_interval
                if pressure(pause_since is not None, ram, free):
                    if pause_since is None:
                        pause_since = now
                        result.pauses += 1
                    if now - pause_since >= max_pause and ready:
                        result.stopped = True
                else:
                    pause_since = None
                cpu_text = 'warming' if cpu is None else f'{cpu:.1f}%'
                log(f'CPU={cpu_text} RAM={ram}% disk_free={free:.2f}GiB '
                    f'active={len(active)} pending={len(ready)} paused={pause_since is not None}')
            if result.stopped and not active:
                break
            if pause_since is None and not result.stopped:
                for slot in range(1, workers+1):
                    if slot in active:
                        continue
                    job = next((j for j, due in ready.items() if due <= now), None)
                    if job is None:
                        break
                    del ready[job]
                    result.attempts[job] += 1
                    crash = result.attempts[job] <= failures.get(job, 0)
                    proc = ctx.Process(target=dummy, args=(seconds, crash))
                    proc.start()
                    active[slot] = (job, proc, time.monotonic())
                    result.peak = max(result.peak, len(active))
                    log(f'W{slot:02} job={job} attempt={result.attempts[job]} pid={proc.pid}')
            time.sleep(0.02)
    finally:
        for _, proc, _ in active.values():
            if proc.is_alive():
                proc.terminate()
            proc.join()
            proc.close()
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, choices=range(1, 11), default=10)
    parser.add_argument('--jobs', type=int, default=10)
    parser.add_argument('--demo', action='store_true', help='Crash the first job once')
    args = parser.parse_args()
    r = simulate(args.workers, args.jobs, failures={1: 1} if args.demo else {})
    print(f'completed={len(r.completed)} held={sorted(r.held)} peak_slots={r.peak} '
          f'retries={sum(r.attempts.values())-len(r.attempts)} '
          f'pending={args.jobs-len(r.completed)-len(r.held)} samples={r.samples}')
    raise SystemExit(1 if r.held or r.stopped else 0)
