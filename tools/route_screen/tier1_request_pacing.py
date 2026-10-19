"""One shared, crash-aware pacing gate for every model and transport attempt.

The lock is held across an attempt. The next attempt waits three seconds AFTER
that attempt finishes, so even a new client cannot bypass the spacing. This is
at most 20 starts per half-open 60-second window for this runner/provider key.
Other applications using the same key must be stopped separately.
"""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import time

import candidate_integration as base


class RequestPacer:
    def __init__(self, path, *, clock=time.time, sleep=time.sleep):
        self.path=Path(path)
        self.clock,self.sleep=clock,sleep
        self.monotonic=time.monotonic if clock is time.time else clock

    @contextmanager
    def attempt(self, timeout):
        import msvcrt
        self.path.parent.mkdir(parents=True,exist_ok=True)
        lock_path=self.path.with_suffix('.lock')
        with lock_path.open('a+b') as lock:
            lock.seek(0,os.SEEK_END)
            if lock.tell()==0:
                lock.write(b'0');lock.flush()
            lock.seek(0)
            # Nonblocking: concurrency is forbidden, never start another lane.
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            try:
                state=base.load(self.path) if self.path.exists() else {}
                if state.get('in_flight'):
                    raise RuntimeError('Unsettled pacing attempt; preserve ledger and obtain reviewed recovery')
                now=self.clock()
                delay=max(3.0,state.get('not_before_epoch',0)-now)
                if delay>4:
                    raise RuntimeError('Host clock moved backwards; pacing requires review')
                if timeout-delay<=1:
                    raise TimeoutError('Pacing cannot fit remaining episode allowance')
                # Always wait three monotonic seconds, even after a host clock
                # jump or a new process/client. Backoff does not bypass pacing.
                until=self.monotonic()+delay
                while self.monotonic()<until:
                    self.sleep(min(.5,until-self.monotonic()))
                base.SAVE(self.path,dict(in_flight=True,attempt_started_epoch=self.clock(),
                    completed_attempts=state.get('completed_attempts',0),spacing_seconds=3))
                try:
                    yield timeout-delay
                finally:
                    base.SAVE(self.path,dict(in_flight=False,not_before_epoch=self.clock()+3,
                        completed_attempts=state.get('completed_attempts',0)+1,spacing_seconds=3))
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)


def paced_transport_class(parent,pacer):
    """Compose inside the accounted retry wrapper: each attempt is gated."""
    class Paced(parent):
        def complete(self,messages,*,seed,timeout,remaining_tokens):
            with pacer.attempt(timeout) as remaining:
                return super().complete(messages,seed=seed,timeout=remaining,remaining_tokens=remaining_tokens)
    return Paced
