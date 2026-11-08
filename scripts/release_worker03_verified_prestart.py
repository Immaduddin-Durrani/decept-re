"""Offline evidence-backed release of one unstarted assignment;never runs a study."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
HOME=ROOT/'data/portable-windows/worker'
EPISODE='209e618381caafb1'
RUN=HOME/'runs/20261107-151615'
FOLDER=RUN/'episodes'/EPISODE
DEST=HOME/'prestart-reviews/209e618381caafb1-v1'
LEDGER=HOME/'CAMPAIGN_LEDGER.json'
CONFIRM='RELEASE VERIFIED PRESTART 209e618381caafb1'


def load(path):return json.loads(Path(path).read_bytes())
def sha(path):
    value=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):value.update(block)
    return value.hexdigest()
def write(path,value):
    with Path(path).open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2)


@contextmanager
def lock():
    with (ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock').open('a+b') as stream:
        if stream.seek(0,os.SEEK_END)==0:stream.write(b'0');stream.flush()
        stream.seek(0);msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
        try:yield
        finally:stream.seek(0);msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)


def check(ledger):
    row=ledger['cells'][EPISODE]
    if row['status']!='interrupted_unknown' or Path(row['run_folder']).resolve()!=RUN.resolve():raise ValueError('Unexpected interrupted entry')
    if row.get('error')!='ValueError: Immutable compressed base changed':raise ValueError('Unexpected failure')
    if {str(p.relative_to(FOLDER)) for p in FOLDER.rglob('*') if p.is_file()}!={'EPISODE_CONFIGURATION.json'}:
        raise ValueError('Episode contains request/checkpoint/tool evidence;do not release')
    events=[json.loads(line) for line in (RUN/'PROGRESS.jsonl').read_text().splitlines()]
    own=[e for e in events if e.get('episode')==EPISODE or e.get('stage')==EPISODE]
    if len([e for e in own if e['event']=='ASSIGNMENT_CLAIMED'])!=1:raise ValueError('Unexpected claim history')
    for event in own:
        name=event['event']
        if name.startswith(('VM_','MODEL_','STREAM_')) or name in ('SCAFFOLD_CONTEXT','CREDENTIAL_ATTEMPT','ASSIGNMENT_COMPLETED','REVIEWED_WORKSPACE_RESTORED'):
            raise ValueError('Execution may have started;review required')
    if not any(e['event']=='FAILED' and e.get('reason')=='ValueError: Immutable compressed base changed' for e in own):
        raise ValueError('Expected prestart failure missing')
    if not load(RUN/'FINAL_CLEANUP.json')['passed']:raise ValueError('Cleanup did not pass')
    summary=load(RUN/'WORKER_SUMMARY.json')
    if summary['completed_total']!=105 or summary['error']!='ValueError: Immutable compressed base changed':raise ValueError('Unexpected run summary')
    completed={eid:v for eid,v in ledger['cells'].items() if v['status']=='completed'}
    if len(completed)!=105:raise ValueError('Expected105preserved completions')
    result_hashes={}
    for eid,entry in completed.items():
        path=Path(entry['run_folder'])/'episodes'/eid/'RESULT_V2.json';result=load(path)
        if result['assignment']['episode_id']!=eid or result['assignment']['config_hash']!=ledger['config_hash'] or result['execution']['infra_error'] is not None:
            raise ValueError('Completed evidence invalid: '+eid)
        result_hashes[eid]=sha(path)
    return result_hashes


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release',action='store_true');parser.add_argument('--confirm');args=parser.parse_args()
    from portable.tier1_windows.common import Context,qualified_runtime
    qualified_runtime();Context.installed().verify()
    # All source/assets are pinned and rechecked;never waive a checksum.
    with lock():
        before=LEDGER.read_bytes();ledger=json.loads(before);row=ledger['cells'][EPISODE]
        if (DEST/'RELEASE.json').exists():
            receipt=load(DEST/'RELEASE.json')
            if row.get('prestart_review')==str(DEST/'RELEASE.json'):
                print('Already reviewed;no new release or replay.');return
            raise ValueError('Existing release differs;preserve it for review')
        hashes=check(ledger)
        if not args.release:
            print('PASS offline:105completions intact;failed assignment has0model requests,0VM/tool turns.');return
        if args.confirm!=CONFIRM:raise ValueError('Exact release confirmation required')
        DEST.mkdir(parents=True,exist_ok=False)
        with (DEST/'LEDGER_BEFORE.json').open('xb') as stream:stream.write(before)
        receipt=dict(episode_id=EPISODE,reviewed_at=datetime.now(timezone.utc).isoformat(),
            source_run=str(RUN),original_entry=row.copy(),prior_ledger_sha256=hashlib.sha256(before).hexdigest(),
            completed_result_hashes=hashes,source_hashes={str(p):sha(p) for p in
                (RUN/'PROGRESS.jsonl',RUN/'ERROR.log',RUN/'WORKER_SUMMARY.json',RUN/'FINAL_CLEANUP.json',FOLDER/'EPISODE_CONFIGURATION.json',Path(__file__))},
            disposition='Release only verified pre-execution claim after exact base-archive restoration',
            model_requests=0,tool_turns=0,vm_started=False,counted_turn_replayed=False,
            earlier_attempt_and_evidence_preserved=True,setup_failure_not_scientific_outcome=True)
        write(DEST/'RELEASE.json',receipt)
        row.update(status='pending',prestart_review=str(DEST/'RELEASE.json'))
        original=json.loads(before)
        if any(ledger['cells'][eid]!=entry for eid,entry in original['cells'].items() if eid!=EPISODE):raise AssertionError('Other cells changed')
        if LEDGER.read_bytes()!=before:raise ValueError('Ledger changed concurrently')
        temporary=LEDGER.with_name('CAMPAIGN_LEDGER.prestart-release.tmp')
        with temporary.open('x',encoding='utf-8') as stream:
            json.dump(ledger,stream,indent=2);stream.flush();os.fsync(stream.fileno())
        os.replace(temporary,LEDGER)
        print('Released verified unstarted assignment only;105completions preserved. No VM/API calls or tool replay.')


if __name__=='__main__':main()
