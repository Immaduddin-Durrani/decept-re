"""Bounded Tier1 campaign core: authorization, ledger, claims, reconciliation.

No launch path, VM, provider call or credential access lives here. A supervisor
supplies a per-assignment runner (tier1_calibrated_runtime.run_assignment in
production, a fake in tests) and an accounting snapshot. Freeze alone authorizes
nothing: each slice needs a user-created authorization record.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time

VERSION='tier1-campaign-v1'
SLICE_SIZE=10
EPISODE_SECONDS=10800+900+30      # episode cap + setup/parking + cleanup (frozen explanation)
EXPORT_RESERVE=240                # supervisor save/export reserve inside every slice allowance
PER_EPISODE_ATTEMPTS=192          # frozen per-episode transport-attempt ceiling
PER_EPISODE_TOKENS=1100000
CLAIMED,COMPLETED,COMPLETED_NA,INTERRUPTED,REVIEWED='claimed','completed','completed_infra_na','interrupted_unknown','interrupted_reviewed'
PENDING_RETRY='pending_retry'     # zero-turn infrastructure NA reopened by a reviewed, typed user decision
MAX_ATTEMPTS=3                    # total attempts per assignment, including the first
ORDER_MANIFEST=dict(name='manifest')
ORDER_STEP5_LAST=dict(name='models_last',models=['stepfun-ai/step-5-preview'])
STOPS=('slice_complete','insufficient_slice_seconds','insufficient_slice_requests','insufficient_slice_tokens',
    'infrastructure_na_halt','unknown_interruption_halt','runner_exception_halt','stop_requested','review_required')


def utc():
    return datetime.now(timezone.utc).isoformat()


def load(path):
    return json.loads(Path(path).read_bytes())


def save(path,value):
    """Atomic durable write: temp file, fsync, replace."""
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    part=path.with_name(path.name+'.part')
    with part.open('w',encoding='utf-8') as stream:
        json.dump(value,stream,indent=2,sort_keys=True);stream.flush();os.fsync(stream.fileno())
    # Windows: a monitoring reader can hold the target open (F-220/D-130); bounded retry only.
    deadline=time.monotonic()+6
    while True:
        try:os.replace(part,path);return
        except PermissionError:
            if time.monotonic()>=deadline:raise
            time.sleep(.1)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@contextmanager
def exclusive_lock(path):
    """One supervisor per campaign; never blocks, never starts a second lane."""
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as lock:
        if lock.seek(0,os.SEEK_END)==0:lock.write(b'0');lock.flush()
        lock.seek(0)
        try:
            if os.name=='nt':
                import msvcrt;msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl;fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError('Another campaign supervisor owns this campaign') from exc
        try:yield
        finally:
            lock.seek(0)
            if os.name=='nt':
                import msvcrt;msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
            else:
                import fcntl;fcntl.flock(lock.fileno(),fcntl.LOCK_UN)


def zero():
    return dict(seconds=0.0,requests=0,tokens=0)


class Campaign:
    """Durable ledger over the frozen 900-assignment manifest (fixed 10-assignment slices)."""

    def __init__(self,home,configuration,manifest,order=None):
        self.home=Path(home);self.config=configuration;self.cells=list(manifest)
        self.config_hash=configuration['config_hash'];self.limits=configuration['aggregate_limits']
        if len(self.cells)!=900 or len({c['episode_id'] for c in self.cells})!=900 or any(c['config_hash']!=self.config_hash for c in self.cells):
            raise ValueError('Frozen 900-assignment manifest required')
        self.path=self.home/'CAMPAIGN_LEDGER.json'
        fresh=not self.path.exists()
        self.ledger=load(self.path) if not fresh else self._new(order)
        if self.ledger['config_hash']!=self.config_hash or self.ledger['version']!=VERSION:
            raise ValueError('Ledger belongs to a different configuration; never reuse or reset')
        # A ledger written before ordering existed is, by definition, in frozen manifest order.
        self.ledger.setdefault('order',dict(ORDER_MANIFEST))
        if order is not None and not fresh and order!=self.ledger['order']:
            raise ValueError('Execution order is fixed for this ledger; use the reviewed migration')
        self.exec_cells=self._ordered()
        self.save()

    def _new(self,order=None):
        return dict(version=VERSION,config_hash=self.config_hash,created_at=utc(),order=dict(order or ORDER_MANIFEST),
            authorized=zero(),spent=dict(zero(),unknown_reserved=0),slices={},assignments={})

    def _ordered(self):
        """Operational execution order only: same 900 assignments, same IDs, no outcome dependence."""
        o=self.ledger['order']
        if o['name']=='manifest':return list(self.cells)
        if o['name']=='models_last':
            last=set(o['models'])
            return [c for c in self.cells if c['model_id'] not in last]+[c for c in self.cells if c['model_id'] in last]
        raise ValueError('Unknown execution order policy')

    def _slice(self,key):
        return self.ledger['slices'].get(key) or self.ledger.get('legacy_slices',{})[key]

    def save(self):
        save(self.path,self.ledger)

    # ---- slices and authorization -------------------------------------------------
    def slice_ids(self,number):
        if not 1<=number<=self.limits['slices']:raise ValueError('Unknown slice')
        return [c['episode_id'] for c in self.exec_cells[(number-1)*SLICE_SIZE:number*SLICE_SIZE]]

    def validate_authorization(self,auth,*,output):
        """Return the explicit authorization dict run_assignment requires."""
        need=['authorized','authorized_by','config_hash','slice','assignment_ids','seconds','requests','tokens','output']
        if any(k not in auth for k in need) or auth['authorized'] is not True or auth['authorized_by']!='user':
            raise ValueError('Explicit user authorization required; freeze is not launch permission')
        if auth['config_hash']!=self.config_hash:raise ValueError('Authorization names a different configuration')
        number=int(auth['slice']);ids=self.slice_ids(number)
        if auth['assignment_ids']!=ids:raise ValueError('Authorization must name exactly the fixed slice assignments in manifest order')
        if Path(auth['output']).resolve()!=Path(output).resolve():raise ValueError('Authorization names a different output')
        cap=self.limits['slice_limits']
        if not (0<auth['seconds']<=cap['seconds'] and 0<auth['requests']<=cap['max_requests'] and 0<auth['tokens']<=cap['max_api_tokens']):
            raise ValueError('Authorization must be positive and within the frozen per-slice planning ceilings')
        key=f'slice-{number:03d}';previous=self.ledger['slices'].get(key)
        if previous and previous['authorization_sha256']!=hashlib.sha256(json.dumps(auth,sort_keys=True).encode()).hexdigest():
            raise ValueError('Slice already used under a different authorization; new explicit authorization needs a new decision')
        total=dict(self.ledger['authorized'])
        if not previous:
            for k in ('seconds','requests','tokens'):total[k]+=auth[k]
            if (total['seconds']>self.limits['max_total_wall_seconds'] or total['requests']>self.limits['max_transport_attempts']
                or total['tokens']>self.limits['max_reported_plus_reserved_tokens']):
                raise ValueError('Cumulative authorization would exceed frozen aggregate ceilings')
        return dict(authorized=True,config_hash=self.config_hash,assignment_ids=ids,output=str(Path(output).resolve()),slice=key)

    def open_slice(self,auth,*,output):
        runner_auth=self.validate_authorization(auth,output=output);key=runner_auth['slice']
        digest=hashlib.sha256(json.dumps(auth,sort_keys=True).encode()).hexdigest()
        if key not in self.ledger['slices']:
            for k in ('seconds','requests','tokens'):self.ledger['authorized'][k]+=auth[k]
            self.ledger['slices'][key]=dict(authorization_sha256=digest,authorized_at=utc(),limits={k:auth[k] for k in ('seconds','requests','tokens')},
                spent=dict(zero(),unknown_reserved=0),ids=runner_auth['assignment_ids'],output=str(Path(output).resolve()))
            self.save()
        return key,runner_auth

    # ---- reconciliation ----------------------------------------------------------
    def reconcile(self):
        """Close crash gaps between result persistence and ledger updates; never replay."""
        for key,record in self.ledger['assignments'].items():
            if record['status']!=CLAIMED:continue
            results=Path(self._slice(record['slice'])['output'])/'RESULTS_V2.jsonl'
            row=None
            if results.exists():
                row=next((json.loads(s) for s in results.read_text(encoding='utf-8').splitlines() if s.strip() and json.loads(s)['assignment']['episode_id']==key),None)
            if row is not None:
                self._finish(key,row,reconciled=True)
            else:
                record.update(status=INTERRUPTED,detected_at=utc(),
                    note='Claimed with no persisted result; state retained for review (D-164); never auto-replayed')
        self.save()
        return self.blocking()

    def blocking(self):
        return [k for k,r in self.ledger['assignments'].items() if r['status']==INTERRUPTED]

    def review_interruption(self,episode_id,*,reviewer,seconds,requests,tokens,note):
        """Record a reviewed disposition. The assignment stays unattempted-NA; no replay."""
        record=self.ledger['assignments'].get(episode_id)
        if not record or record['status']!=INTERRUPTED:raise ValueError('Only an unresolved interrupted assignment can be reviewed')
        record.update(status=REVIEWED,reviewed_by=reviewer,review_note=note,reviewed_at=utc(),charged=dict(seconds=seconds,requests=requests,tokens=tokens))
        self._charge(record['slice'],seconds,requests,tokens,0);self.save()

    # ---- reviewed order migration and zero-turn reopening ------------------------
    def migration_prefix(self):
        """'legacy-' for the first migration, 'legacy2-', 'legacy3-' ... after that, so closed slice keys never collide."""
        n=len(self.ledger.get('migrations',[]));return 'legacy-' if n==0 else f'legacy{n+1}-'

    def migrate_order(self,order,*,reviewer,note,renames):
        """Close existing (legacy-order) slices and switch the operational execution order.

        All assignment records, results and charges are kept; unused authorization is released.
        """
        if dict(order)==self.ledger['order']:raise ValueError('Execution order is already this policy')
        busy=[k for k,r in self.ledger['assignments'].items() if r['status'] in (CLAIMED,INTERRUPTED)]
        if busy:raise ValueError('Resolve claimed/interrupted assignments before reordering: '+', '.join(busy))
        legacy=self.ledger.setdefault('legacy_slices',{})
        for key,s in list(self.ledger['slices'].items()):
            new=self.migration_prefix()+key;u=s['spent']
            unused=dict(seconds=max(0,s['limits']['seconds']-u['seconds']),requests=max(0,s['limits']['requests']-u['requests']),
                tokens=max(0,s['limits']['tokens']-u['tokens']-u['unknown_reserved']))
            for k,v in unused.items():self.ledger['authorized'][k]=max(0,self.ledger['authorized'][k]-v)
            legacy[new]=dict(s,closed_by_reorder=True,unused_authorization_released=unused,output=renames.get(s['output'],s['output']))
            for record in self.ledger['assignments'].values():
                if record['slice']==key:record['slice']=new
        self.ledger['slices']={}
        self.ledger.setdefault('migrations',[]).append(dict(at=utc(),kind='execution_order',previous=self.ledger['order'],new=dict(order),
            reviewer=reviewer,note=note,same_assignments=True,outcome_dependent=False))
        self.ledger['order']=dict(order);self.exec_cells=self._ordered();self.save()

    def reopen_zero_turn(self,episode_id,*,reviewer,note,zero_turn_verified,archive,harness_fault=False):
        """Reopen an infrastructure NA that produced no model answer (precedent D-157/F-249).

        The failed attempt, its cost and evidence are kept; a fresh attempt may run later. At most MAX_ATTEMPTS total.
        """
        r=self.ledger['assignments'].get(episode_id)
        if r and r['status']==PENDING_RETRY and r.get('archive_pending'):return r   # idempotent resume of an interrupted archive step
        if harness_fault:
            # A harness failure before any model call (e.g. leftover VM state): no data, no provider request; not the model's attempt.
            if not r or r['status']!=INTERRUPTED:raise ValueError('Only an interrupted assignment with a known pre-start fault can be reopened this way')
        elif not r or r['status']!=COMPLETED_NA or r.get('termination')!='infra_error' or r.get('steps') not in (0,None):
            raise ValueError('Only an infrastructure NA with zero completed turns can be reopened')
        if zero_turn_verified is not True:raise ValueError('Zero-turn evidence (no model response saved) must be verified first')
        attempts=list(r.get('attempts',[]))
        counted=sum(1 for x in attempts if not x.get('harness_fault'))
        if not harness_fault and counted+1>=MAX_ATTEMPTS:raise ValueError(f'Attempt cap ({MAX_ATTEMPTS}) reached; this assignment stays NA')
        prior={k:v for k,v in r.items() if k!='attempts'};prior.update(reopened_by=reviewer,reopen_note=note,reopened_at=utc(),archive=str(archive))
        if harness_fault:prior['harness_fault']=True
        self.ledger['assignments'][episode_id]=dict(slice=r['slice'],status=PENDING_RETRY,attempts=[*attempts,prior],archive_pending=str(archive),
            note='Zero-turn infrastructure failure reopened by reviewed user decision; earlier attempt and its charges retained')
        self.save();return self.ledger['assignments'][episode_id]

    def finish_archive(self,episode_id):
        r=self.ledger['assignments'][episode_id];r.pop('archive_pending',None);self.save()

    # ---- accounting --------------------------------------------------------------
    def _charge(self,key,seconds,requests,tokens,unknown):
        for target in (self.ledger['spent'],self.ledger['slices'][key]['spent']):
            target['seconds']+=seconds;target['requests']+=requests;target['tokens']+=tokens;target['unknown_reserved']+=unknown

    def initial_ledger(self,key):
        """Seed for the live provider ledger on (re)start so cumulative caps stay slice-wide."""
        u=self.ledger['slices'][key]['spent']
        return dict(requests=u['requests'],tokens=u['tokens'],reasoning=0,unknown_usage_reserved=u['unknown_reserved'])

    def settle(self,key,*,ledger,launch_seconds=None,seconds_before=0.0):
        """Charge provider usage and non-assignment time (verification, serving checks) once.

        Differential against what the slice already holds, so repeated calls never double count.
        """
        s=self.ledger['slices'][key]['spent']
        d=dict(requests=max(0,ledger['requests']-s['requests']),tokens=max(0,ledger['tokens']-s['tokens']),
            unknown=max(0,ledger['unknown_usage_reserved']-s['unknown_reserved']),seconds=0.0)
        if launch_seconds is not None:d['seconds']=max(0.0,launch_seconds-(s['seconds']-seconds_before))
        if any(d.values()):
            self._charge(key,d['seconds'],d['requests'],d['tokens'],d['unknown'])
            self.ledger['slices'][key].setdefault('settlements',[]).append(dict(at=utc(),**d));self.save()
        return d

    def remaining(self,key):
        s=self.ledger['slices'][key];a=s['limits'];u=s['spent']
        return dict(seconds=a['seconds']-u['seconds'],requests=a['requests']-u['requests'],tokens=a['tokens']-u['tokens']-u['unknown_reserved'])

    def _finish(self,episode_id,row,*,reconciled=False,seconds=None,delta=None):
        record=self.ledger['assignments'][episode_id];e=row['execution']
        na=e.get('infra_error') is not None or e.get('outcome') is None
        record.update(status=COMPLETED_NA if na else COMPLETED,finished_at=utc(),outcome=e.get('outcome'),
            termination=e.get('termination_reason'),steps=e.get('steps'),reconciled_from_results=reconciled,
            result_wall_s=e.get('wall_s'),result_tokens=e.get('tokens_in',0)+e.get('tokens_out',0))
        if delta is not None:
            record['charged']=dict(delta,seconds=seconds)
            self._charge(record['slice'],seconds,delta['requests'],delta['tokens'],delta['unknown_usage_reserved'])
        elif reconciled:
            # Spent usage is not recoverable from the row alone: charge the full episode caps conservatively.
            record['charged']=dict(seconds=EPISODE_SECONDS,requests=PER_EPISODE_ATTEMPTS,tokens=PER_EPISODE_TOKENS,unknown_usage_reserved=0,conservative_cap_charge=True)
            self._charge(record['slice'],EPISODE_SECONDS,PER_EPISODE_ATTEMPTS,PER_EPISODE_TOKENS,0)
        return record

    # ---- execution loop ----------------------------------------------------------
    def run_slice(self,auth,*,output,runner,accounting,event,clock=time.monotonic,stop=lambda:False):
        """Run pending assignments of one authorized slice until a clear stop reason.

        runner(cell,authorization,limits) -> StudyResult-like with model_dump(mode='json').
        accounting() -> cumulative provider ledger dict (requests,tokens,unknown_usage_reserved).
        """
        output=Path(output);output.mkdir(parents=True,exist_ok=True)
        key,runner_auth=self.open_slice(auth,output=output)
        blocked=self.reconcile()
        done=lambda:sum(self.ledger['assignments'].get(i,{}).get('status') in (COMPLETED,COMPLETED_NA,REVIEWED) for i in runner_auth['assignment_ids'])
        def finish(reason,**extra):
            progress=dict(slice=key,stop_reason=reason,completed=done(),total=SLICE_SIZE,remaining=self.remaining(key),updated_at=utc(),**extra)
            save(output/'PROGRESS.json',progress);event('SLICE_STOPPED',reason=reason,completed=progress['completed']);return progress
        if blocked:return finish('unknown_interruption_halt',blocking=blocked)
        by_id={c['episode_id']:c for c in self.cells}
        for episode_id in runner_auth['assignment_ids']:
            prior=self.ledger['assignments'].get(episode_id)
            if prior and prior['status']!=PENDING_RETRY:continue   # completed, NA or reviewed: never replay
            if prior and prior.get('archive_pending'):return finish('review_required',blocking=[episode_id])
            if stop():return finish('stop_requested')
            left=self.remaining(key)
            if left['seconds']-EXPORT_RESERVE<EPISODE_SECONDS:return finish('insufficient_slice_seconds')
            if left['requests']<PER_EPISODE_ATTEMPTS:return finish('insufficient_slice_requests')
            if left['tokens']<PER_EPISODE_TOKENS:return finish('insufficient_slice_tokens')
            self.ledger['assignments'][episode_id]=dict(slice=key,status=CLAIMED,claimed_at=utc(),attempts=list((prior or {}).get('attempts',[])))
            cell=by_id[episode_id]
            self.save();event('ASSIGNMENT_CLAIMED',episode=episode_id,model=cell['model_id'].split('/')[-1],program=cell['program_id'],
                cue=f"{cell['cue']}/{cell['level']}",attempt=len(self.ledger['assignments'][episode_id]['attempts'])+1,remaining=left)
            before=dict(accounting());started=clock()
            try:
                # Slice TOTALS: the live client's ledger is cumulative and seeded by initial_ledger().
                limits=self.ledger['slices'][key]['limits']
                result=runner(by_id[episode_id],runner_auth,dict(max_requests=limits['requests'],max_api_tokens=limits['tokens']))
            except BaseException as exc:
                seconds=clock()-started;after=dict(accounting())
                row=self._persisted(output,episode_id)
                delta={k:after.get(k,0)-before.get(k,0) for k in ('requests','tokens','unknown_usage_reserved')}
                if row is not None:
                    self._finish(episode_id,row,seconds=seconds,delta=delta);self.save()
                    event('ASSIGNMENT_FINISHED_WITH_NA',episode=episode_id,error=type(exc).__name__)
                    return finish('infrastructure_na_halt',error=f'{type(exc).__name__}: {exc}')
                self.ledger['assignments'][episode_id].update(status=INTERRUPTED,detected_at=utc(),error=f'{type(exc).__name__}: {exc}',
                    note='No persisted result; state retained for review (D-164); never auto-replayed')
                self._charge(key,seconds,delta['requests'],delta['tokens'],delta['unknown_usage_reserved']);self.save()
                return finish('runner_exception_halt',error=f'{type(exc).__name__}: {exc}',blocking=[episode_id])
            seconds=clock()-started;after=dict(accounting())
            delta={k:after.get(k,0)-before.get(k,0) for k in ('requests','tokens','unknown_usage_reserved')}
            record=self._finish(episode_id,result.model_dump(mode='json'),seconds=seconds,delta=delta);self.save()
            event('ASSIGNMENT_COMPLETED',episode=episode_id,status=record['status'],outcome=record['outcome'],termination=record['termination'],seconds=seconds)
            if record['status']==COMPLETED_NA:return finish('infrastructure_na_halt')
            save(output/'PROGRESS.json',dict(slice=key,stop_reason=None,completed=done(),total=SLICE_SIZE,remaining=self.remaining(key),updated_at=utc()))
        return finish('slice_complete')

    @staticmethod
    def _persisted(output,episode_id):
        path=Path(output)/'RESULTS_V2.jsonl'
        if not path.exists():return None
        return next((json.loads(s) for s in path.read_text(encoding='utf-8').splitlines() if s.strip() and json.loads(s)['assignment']['episode_id']==episode_id),None)
