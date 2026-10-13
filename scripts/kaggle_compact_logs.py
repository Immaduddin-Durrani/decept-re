"""Render Kaggle worker events with the existing local compact trace viewer."""
import json
from pathlib import Path
import threading

from view_nim_local_linux import clean, render


def display_event(record, out):
    out = Path(out).resolve()
    base = out
    if record.get('file'):
        relative = Path(record['file'])
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Unsafe trace path')
        roots = [out, *sorted((out / 'cases').glob('*/attempt-*'))]
        matches = [root for root in roots if (root / relative).is_file()
                   and (root / relative).resolve().is_relative_to(out)]
        if not matches:
            print('  Trace evidence not yet available; full event saved.', flush=True)
            return
        # A resumed profile has earlier attempts with the same relative step name.
        base = max(matches, key=lambda root: (root / relative).stat().st_mtime_ns)
    render(record, base, False, compact=True)


class CompactNotebookStream:
    def __init__(self, pipe, out):
        self.pipe, self.out = pipe, Path(out)
        self.thread = threading.Thread(target=self.pump, daemon=True)

    def start(self):
        self.thread.start()

    def pump(self):
        with (self.out / 'NOTEBOOK_CONSOLE.log').open('a', encoding='utf-8') as saved:
            while True:
                line = self.pipe.readline(1_048_577)
                if not line:
                    break
                saved.write(line)
                saved.flush()
                try:
                    record = json.loads(line)
                    if not isinstance(record, dict) or 'action' not in record:
                        raise ValueError('Not an event')
                    display_event(record, self.out)
                except (ValueError, KeyError, TypeError, OSError):
                    print(clean(line).strip()[:800], flush=True)

    def join(self):
        self.thread.join(timeout=2)
