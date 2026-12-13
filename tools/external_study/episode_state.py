"""Persistent dispatch identity, outcomes and gates; no runtime imports or execution."""
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
ASSIGNMENT=ROOT/'docs/external-study-milestones870-20261211'
CORPUS=ROOT/'data/external-study-assets/qualified-v1'
HOME=ROOT/'data/external-episodes/qualified-v1'
HOSTS=('immad','hamza','rtx5080')


def load(path):return json.loads(Path(path).read_bytes())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def identity(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def save(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    # A reader/antivirus can temporarily deny Windows replace access. Separate
    # temporary files also prevent competing writers from sharing one .part.
    fd,name=tempfile.mkstemp(prefix=path.name+'.',suffix='.part',dir=path.parent);part=Path(name)
    with os.fdopen(fd,'w',encoding='utf-8',newline='\n') as f:
        json.dump(value,f,indent=2,ensure_ascii=True);f.write('\n');f.flush();os.fsync(f.fileno())
    for attempt in range(9):
        try:os.replace(part,path);return
        except PermissionError:
            if attempt==8:raise
            time.sleep(min(.025*2**attempt,.4))


def publish_event(log,snapshot,record):
    """Append the event before updating its optional dashboard projection.

    Snapshot contention must never interrupt an in-flight provider stream.
    Failures to append the original event remain fatal evidence-write errors.
    """
    with Path(log).open('a',encoding='utf-8') as f:
        f.write(json.dumps(record,default=str)+'\n');f.flush()
    try:save(snapshot,record)
    except PermissionError as error:
        diagnostic=dict(at=now(),event='MONITOR_SNAPSHOT_DELAYED',worker=record.get('worker'),
                        episode_id=record.get('episode_id'),turn=record.get('turn'),
                        detail=dict(error_type=type(error).__name__,winerror=getattr(error,'winerror',None),
                                    retained_event=record['event'],scientific_state_changed=False))
        with Path(log).open('a',encoding='utf-8') as f:
            f.write(json.dumps(diagnostic)+'\n');f.flush()


def assignment(folder=ASSIGNMENT):
    meta=load(folder/'ASSIGNMENT.json')
    for name,digest in meta['file_sha256'].items():
        p=folder/name
        if not p.resolve().is_relative_to(folder.resolve()) or p.is_symlink() or sha(p)!=digest:raise ValueError('Queue binding changed: '+name)
    with (folder/'schedule_full_design.csv').open(encoding='utf-8',newline='') as f:rows=list(csv.DictReader(f))
    if len(rows)!=900 or len({r['episode_id'] for r in rows})!=900:raise ValueError('Invalid assignment')
    return meta,rows


def initial(worker,rows,binding):
    if worker not in HOSTS:raise ValueError('Unknown worker')
    jobs=[r for r in rows if r['host']==worker and r['dispatch_status']=='scheduled']
    jobs.sort(key=lambda r:int(r['queue_index']))
    expected={'immad':348,'hamza':261,'rtx5080':261}[worker]
    if len(jobs)!=expected:raise ValueError('Wrong worker allocation')
    return dict(schema=1,worker=worker,binding=binding,cells={r['episode_id']:dict(status='pending',outcome=None,segments=[],milestone=r['milestone']) for r in jobs})


def summarize(ledger):
    states=Counter(v['status'] for v in ledger['cells'].values())
    solved=sum(v['status']=='completed' and v['outcome'] is True for v in ledger['cells'].values())
    unsolved=sum(v['status']=='completed' and v['outcome'] is False for v in ledger['cells'].values())
    return dict(total=len(ledger['cells']),completed=solved+unsolved,solved=solved,unsolved=unsolved,states=dict(states))


def completed_result(result):
    execution=result['execution']
    if execution['infra_error'] is not None or type(execution['outcome']) is not bool:raise ValueError('Infrastructure failure is not a scored completion')
    if execution['outcome'] and not any(s['oracle_class']=='correct' for s in execution['submissions']):raise ValueError('Solved without positive oracle evidence')
    return execution['outcome']


def record_completion(entry,result,folder,receipt):
    if entry['status']=='completed':raise ValueError('Never rerun/count a completed episode')
    if result['assignment']['episode_id']!=entry['runtime_id']:raise ValueError('Runtime episode identity changed')
    outcome=completed_result(result)
    entry.update(status='completed',outcome=outcome,receipt=receipt,turns=result['execution']['steps'],tokens_in=result['execution']['tokens_in'],tokens_out=result['execution']['tokens_out'],termination=result['execution']['termination_reason'],result_sha256=sha(folder/'RESULT_V2.json'),resumed=len(entry['segments'])>1,completed_utc=now())


def export_snapshot(ledger,rows,assignment_sha):
    mapping={r['episode_id']:r for r in rows}
    records={}
    for eid,cell in ledger['cells'].items():
        row=mapping[eid]
        records[eid]={k:cell.get(k) for k in ('status','outcome','turns','tokens_in','tokens_out','termination','result_sha256','resumed','exact_vm_resume','requires_amended_analysis')}
        if cell.get('recovery'):
            records[eid].update(exact_vm_resume=False,requires_amended_analysis=True,recovery_plan_sha256=cell['recovery']['sha256'])
        records[eid].update(binary_sha256=row['analysis_sha256'],milestone=row['milestone'])
    value=dict(schema=1,worker=ledger['worker'],assignment_sha256=assignment_sha,protocol_sha256=ledger['binding'].get('protocol_sha256'),exported_utc=now(),ledger_sha256=identity(ledger),records=records,counts=summarize(ledger),capture='Raw per-turn evidence retained privately on originating host; per-episode coverage in private receipts.')
    value['snapshot_sha256']=identity(value);return value


def gate(stage,worker,rows,ledger,peers,assignment_sha):
    if stage not in ('M1','M2','M3','M4'):raise ValueError('Unknown milestone')
    expected={h:{r['episode_id']:r for r in rows if r['host']==h and r['dispatch_status']=='scheduled'} for h in HOSTS}
    done={r['episode_id'] for r in rows if r['dispatch_status']=='completed_baseline'}
    for eid,c in ledger['cells'].items():
        if c['status']=='completed' and type(c.get('outcome')) is bool:done.add(eid)
    seen=set()
    for peer in peers:
        h=peer.get('worker')
        if h not in HOSTS or h==worker or h in seen:raise ValueError('Duplicate/wrong peer ownership')
        seen.add(h)
        if peer.get('protocol_sha256')!=ledger['binding'].get('protocol_sha256'):raise ValueError('Peer scientific protocol differs')
        if peer.get('assignment_sha256')!=assignment_sha or peer.get('snapshot_sha256')!=identity({k:v for k,v in peer.items() if k!='snapshot_sha256'}) or set(peer['records'])!=set(expected[h]):raise ValueError('Invalid peer snapshot binding/coverage')
        for eid,c in peer['records'].items():
            if c['binary_sha256']!=expected[h][eid]['analysis_sha256']:raise ValueError('Peer binary mismatch')
            if c['status']=='completed':
                if type(c.get('outcome')) is not bool or not c.get('result_sha256'):raise ValueError('Peer completion lacks outcome/evidence identity')
                done.add(eid)
    missing=[r['episode_id'] for r in rows if int(r['milestone'][1:])<int(stage[1:]) and r['episode_id'] not in done]
    if missing:raise ValueError(f'Global milestone gate closed: {len(missing)} preceding-stage episodes not accounted for; import current peer progress snapshots')
    return dict(stage=stage,passed=True,completed_prior_ids=sorted(done),peer_snapshot_sha256=[p['snapshot_sha256'] for p in peers])
