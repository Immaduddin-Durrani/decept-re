"""One reviewed rollback to an immutable guest snapshot; retain interrupted costs."""
import copy
import json
import math
import os
from datetime import datetime
from pathlib import Path
from .reviewed_interrupt import ROOT, HOME, load, sha, write

EID='1f93391ac925c1f2'
RUN=HOME/'runs/20261108-224525'
DEST=HOME/'recoveries/deferred-stop-20261108-v2'
STOP=ROOT/'data/portable-windows/diagnostics/force-stop-second-20261108/STOPPED_AT.txt'


def prepare():
    ledger_path=HOME/'CAMPAIGN_LEDGER.json'
    ledger=load(ledger_path)
    if (DEST/'APPLIED.json').exists():
        receipt=load(DEST/'APPLIED.json')
        if ledger['cells'][EID]!=receipt['new_entry'] or sha(Path(receipt['new_entry']['pause_receipt']))!=receipt['pause_sha256']:
            raise ValueError('Already applied continuation has changed')
        return
    row=ledger['cells'][EID]
    if row['status']!='claimed' or Path(row['run_folder']).resolve()!=RUN.resolve():
        raise ValueError('Unexpected interrupted claim')
    source=Path(row['pause_receipt'])
    if sha(source)!=row['pause_receipt_sha256']:
        raise ValueError('Original snapshot receipt changed')
    old=load(source)
    for name,digest in old['files'].items():
        if Path(name).name!=name or sha(source.parent/name)!=digest:
            raise ValueError('Snapshot file changed')
    api=RUN/'episodes'/EID/'api'
    if sorted(p.name for p in api.iterdir())!=[f'001-{EID}-request.json']:
        raise ValueError('Response or additional attempt exists; review required')
    pending=load(RUN/'API_LEDGER.json')['pending_request']
    if pending!=dict(model='mistralai/mistral-large-4-1t-a52b',sequence=1,reserved_tokens=20480):
        raise ValueError('Unknown accounting differs')
    stopped=datetime.fromisoformat(STOP.read_text(encoding='utf-8-sig').strip())
    elapsed=math.ceil(stopped.timestamp()-datetime.fromisoformat(row['claimed_at']).timestamp()+1)
    if not 0<elapsed<10800:
        raise ValueError('Invalid interrupted time')
    derived=copy.deepcopy(old)
    derived['prior_wall_s']+=elapsed
    derived['api_requests']+=1
    derived['client']['scope_unknown_reserved']+=20480
    derived['exposure']=dict(previous=old.get('exposure'),reviewed_interrupted_deferred_resume=dict(
        source_run=str(RUN),original_pause=str(source),original_pause_sha256=sha(source),
        added_requests=1,added_unknown_reserved=20480,added_wall_s=elapsed,
        no_model_response_saved=True,no_solver_replayed=True,exact_saved_guest_state_restored=True,
        requires_amended_analysis=True))
    DEST.mkdir(parents=True,exist_ok=False)
    write(DEST/'LEDGER_BEFORE.json',ledger)
    # A new receipt beside the unchanged immutable images avoids duplicating5GB.
    # The original PAUSE.json and every image byte remain untouched.
    derived_path=source.with_name('PAUSE-reviewed-stop-20261108.json')
    write(derived_path,derived)
    evidence=[source,STOP,RUN/'API_LEDGER.json',RUN/'PROGRESS.jsonl',api/f'001-{EID}-request.json',Path(__file__)]
    write(DEST/'REVIEW.json',dict(episode=EID,original_entry=row,
        source_sha256={str(p):sha(p) for p in evidence},added_wall_s=elapsed,
        note='User explicitly requested second force-stop. Original immutable snapshot retained;unanswered new request charged. No model/tool replay.'))
    newrow=copy.deepcopy(row)
    newrow.update(status='deferred_infrastructure',pause_receipt=str(derived_path),
        pause_receipt_sha256=sha(derived_path),deferred_window=RUN.name)
    ledger['cells'][EID]=newrow
    temp=ledger_path.with_suffix('.reviewed.tmp')
    temp.write_text(json.dumps(ledger,indent=2)+'\n')
    os.replace(temp,ledger_path)
    write(DEST/'APPLIED.json',dict(new_entry=newrow,pause_sha256=sha(derived_path)))
    print(f'PASS offline deferred recovery:prior requests{derived["api_requests"]};unknown reserve{derived["client"]["scope_unknown_reserved"]};added wall{elapsed}s;no VM/API calls.')


if __name__=='__main__':
    import msvcrt
    with (ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        try:
            prepare()
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
