"""Bounded local scaffold campaign; user owns monitoring and result review."""

import argparse
import json
import os
from pathlib import Path
import threading
import time

from ..orchestration.storage import atomic_json, read_results
from ..paths import project_root
from .local_linux import run as run_local


def metrics(out):
    result = []
    writes=[json.loads(line) for line in (out/'PROGRESS.jsonl').read_text().splitlines()
        if line] if (out/'PROGRESS.jsonl').exists() else []
    for row in read_results(out / 'results.jsonl'):
        folder = out / 'episodes' / row.slice_id
        snapshots = [json.loads(p.read_bytes()) for p in sorted((folder/'context-snapshots').glob('*.json'))]
        admissions = [json.loads(p.read_bytes()) for p in sorted((folder/'admission').glob('*.json'))]
        commands = []
        for step in sorted(folder.glob('step-*.json')):
            for message in json.loads(step.read_bytes())['messages']:
                if message['role'] == 'assistant':
                    try:
                        command = json.loads(message['content']).get('command')
                        if command:
                            commands.append(command)
                    except (ValueError, AttributeError):
                        pass
        result.append({'case':row.slice_id,'trial':row.trial,'outcome':row.outcome,
            'termination':row.termination_reason,'turns':row.steps,'active_wall_s':row.wall_s,
            'reported_tokens':row.tokens_in+row.tokens_out,'submissions':len(row.submissions),
            'first_submission_class':row.first_submission_class,
            'repeated_exact_commands':len(commands)-len(set(commands)),
            'notes_present_requests':sum(s['notes']['status']=='present' for s in snapshots),
            'notes_truncated_requests':sum(s['notes'].get('truncated',False) for s in snapshots),
            'notes_unique_records':len({s['notes'].get('sha256') for s in snapshots if s['notes']['status']=='present'}),
            'notes_update_requests_due':sum(s.get('notes_update_due',False) for s in snapshots),
            'context_snapshot_overhead_s':sum(s['overhead_s'] for s in snapshots),
            'note_records_written':sum(w.get('action')=='STRUCTURED_NOTE_WRITE' and
                w.get('case')==row.slice_id and w.get('returncode')==0 and not w.get('timed_out') for w in writes),
            'note_writer_overhead_s':sum(w.get('overhead_s',0) for w in writes
                if w.get('action')=='STRUCTURED_NOTE_WRITE' and w.get('case')==row.slice_id),
            'oldest_rounds_removed_per_admission':[a['dropped_oldest_rounds'] for a in admissions],
            'local_acceptance_without_submission':'requires manual transcript verification'})
    atomic_json(out/'COMPARISON_METRICS.json',{'purpose':'descriptive-screen-not-paper','records':result})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',required=True)
    path=Path(parser.parse_args().config).resolve()
    root=project_root()
    if not path.is_relative_to(root/'configs'):
        raise ValueError('Scaffold config must be inside project configs')
    settings=json.loads(path.read_bytes())
    out=(root/settings['output']).resolve()
    if not out.is_relative_to(root/'data'):
        raise ValueError('Scaffold output outside project data')
    transfer = settings.get('transfer_mode') in ('five-family-notes-v1','five-family-structured-notes-v1')
    if settings['batch_seconds']!=10800 or (not transfer and len(settings['profiles'])!=8):
        raise ValueError('Unexpected approved scaffold workload/cap')
    out.mkdir(parents=True,exist_ok=True)
    clock_path=out/'RUN_CLOCK.json'
    old_clock=json.loads(clock_path.read_bytes()) if clock_path.exists() else {}
    summary_path=out/'SUMMARY.json'
    old_summary=json.loads(summary_path.read_bytes()) if summary_path.exists() else {}
    prior=max(old_clock.get('elapsed_s',0),old_summary.get('elapsed_s',0))
    if old_summary:
        atomic_json(summary_path,{**old_summary,'elapsed_s':prior})
    started=time.monotonic()
    deadline=started+max(0,settings['batch_seconds']-prior)
    stop=threading.Event()

    def clock():
        while not stop.is_set():
            elapsed=prior+time.monotonic()-started
            atomic_json(clock_path,{'elapsed_s':round(elapsed,2),'hard_cap_s':settings['batch_seconds']})
            if time.monotonic()>=deadline:
                # Process exit closes this supervisor's Windows Job handles and
                # kills only its own QEMU children. Preserve every checkpoint.
                atomic_json(out/'HARD_STOP.json',{'error_class':'interrupted','elapsed_s':elapsed})
                try:
                    current=json.loads(summary_path.read_bytes())
                except (OSError,ValueError):
                    current={}
                atomic_json(summary_path,{**current,'status':'pending','elapsed_s':elapsed,
                    'reason':'Whole campaign hard cap; interrupted work is not a model failure'})
                os._exit(2)
            stop.wait(min(15,max(0.1,deadline-time.monotonic())))

    watcher=threading.Thread(target=clock,daemon=True)
    watcher.start()
    try:
        if transfer:
            from .scaffold_transfer import run
            run(path,batch_deadline=deadline-180)
        else:
            run_local(path,batch_deadline=deadline-180)
    finally:
        stop.set()
        watcher.join(timeout=2)
        final_elapsed = round(prior+time.monotonic()-started,2)
        atomic_json(clock_path,{'elapsed_s':final_elapsed,'hard_cap_s':settings['batch_seconds']})
        if transfer:
            if summary_path.exists():
                atomic_json(summary_path,{**json.loads(summary_path.read_bytes()),'elapsed_s':final_elapsed})
            combined = []
            for task in settings['binary_tasks']:
                child = out/task['program_id']
                metrics(child)
                combined.extend({**r,'template':task['template']} for r in
                    json.loads((child/'COMPARISON_METRICS.json').read_bytes())['records'])
            atomic_json(out/'COMPARISON_METRICS.json',dict(purpose='matched-family-calibration-not-paper',records=combined))
        else:
            metrics(out)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
