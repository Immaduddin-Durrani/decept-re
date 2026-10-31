"""Bounded multi-slice window runner for Tier1 (user-launched; never started by an assistant).

One typed window authorization (e.g. "AUTHORIZE WINDOW 5.50H") lets this driver run authorized slices back to back
for at most that much wall-clock time. At the deadline it asks the running slice to stop GRACEFULLY (the current
episode finishes and is saved, no new one starts). Between launches it
  * reopens harmless failures (zero-model-response infrastructure NA, known pre-start harness fault) up to the cap,
  * waits out provider outages (cool-down) and gives up after repeated no-progress halts,
  * removes big VM images (recorded with size+sha256) so storage does not pile up,
  * writes WINDOW_LOG.jsonl (every decision) and WINDOW_REPORT.md/json (what finished, what needs attention).
It never changes frozen settings, never replays a completed episode, never touches anything unknown.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

import tier1_campaign as core
import tier1_storage as storage

START_MARGIN_S=45*60          # do not begin another slice when less than this is left
COOLDOWN_S=10*60             # wait after a provider-outage halt before retrying
MAX_STALLS=3                 # consecutive launches with no progress before giving up
MIN_FREE_BYTES=20*1024**3
SLICE_AUTH=dict(seconds=16*3600,requests=1400,tokens=8_000_000)   # generous caps; the window deadline is the real bound
FINAL=(core.COMPLETED,core.REVIEWED)


def counted_attempts(record):return sum(1 for a in record.get('attempts',[]) if not a.get('harness_fault'))


def classify(record,prestart_faults):
    """Return 'done', 'na' (reopenable), 'fault' (reopenable harness fault), 'blocked' or 'todo'."""
    s=record['status'] if record else None
    if s in FINAL:return 'done'
    if s==core.COMPLETED_NA:
        if record.get('termination')=='infra_error' and record.get('steps') in (0,None) and counted_attempts(record)+1<core.MAX_ATTEMPTS:return 'na'
        return 'done'                      # real NA (model turns happened, or attempt cap reached): final, reported
    if s==core.INTERRUPTED:
        return 'fault' if str(record.get('error','')).startswith(prestart_faults) else 'blocked'
    if s==core.CLAIMED:return 'blocked'
    return 'todo'                          # unstarted or pending_retry


def plan(camp,prestart_faults):
    """Next slice with work + the reopenable / blocked assignments in the whole campaign."""
    led=camp.ledger['assignments'];reopen,blocked=[],[]
    for eid,rec in led.items():
        k=classify(rec,prestart_faults)
        if k in ('na','fault'):reopen.append((eid,k))
        elif k=='blocked':blocked.append(eid)
    nxt=None
    for n in range(1,camp.limits['slices']+1):
        if any(classify(led.get(i),prestart_faults)!='done' for i in camp.slice_ids(n)):nxt=n;break
    return dict(next_slice=nxt,reopen=reopen,blocked=blocked)


class Window:
    def __init__(self,*,hours,ports,clock=time.time,sleep=time.sleep,out=None,margin=START_MARGIN_S,cooldown=COOLDOWN_S,max_stalls=MAX_STALLS,echo=print):
        self.hours=hours;self.ports=ports;self.clock=clock;self.sleep=sleep;self.margin=margin;self.cooldown=cooldown;self.max_stalls=max_stalls
        self.out=Path(out) if out else None;self.echo=echo;self.started=clock();self.deadline=self.started+hours*3600
        self.events=[];self.recoveries={};self.freed=0;self.slices=[];self.reason=None

    def log(self,event,**kw):
        row=dict(at=time.strftime('%Y-%m-%dT%H:%M:%S%z',time.localtime(self.clock())),event=event,**kw);self.events.append(row)
        if self.out:
            self.out.mkdir(parents=True,exist_ok=True)
            with (self.out/'WINDOW_LOG.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(row)+'\n')
        left=(self.deadline-self.clock())/3600
        self.echo(f"{time.strftime('%H:%M:%S',time.localtime(self.clock()))} | window | {event} "+' '.join(f'{k}={v}' for k,v in kw.items())+f' | left {left:.2f} h',flush=True)

    def wait(self,seconds):
        end=self.clock()+seconds
        while self.clock()<end and self.clock()<self.deadline-self.margin:self.sleep(min(30,max(1,end-self.clock())))

    def finished_ids(self):
        return {i for i,r in self.ports.campaign().ledger['assignments'].items() if r['status'] in FINAL}

    def recover(self,items):
        for eid,kind in items:
            n=self.recoveries.get(eid,0)
            if n>=2:self.log('RECOVERY_SKIPPED',episode=eid,reason='already recovered twice in this window');continue
            self.recoveries[eid]=n+1
            try:self.ports.reopen(eid,kind);self.log('REOPENED',episode=eid,kind=kind)
            except Exception as e:self.log('REOPEN_FAILED',episode=eid,kind=kind,error=f'{type(e).__name__}: {e}'[:300]);self.reason='reopen_failed'

    def prune(self,why):
        try:r=self.ports.prune()
        except Exception as e:self.log('PRUNE_FAILED',error=f'{type(e).__name__}: {e}'[:300]);return
        if r['files']:self.freed+=r['bytes'];self.log('PRUNED',files=r['files'],gib=round(r['bytes']/1024**3,2),why=why)

    def run(self):
        before=self.finished_ids();stalls=0
        self.log('WINDOW_START',hours=self.hours)
        while self.reason is None:
            left=self.deadline-self.clock()
            if left<self.margin:self.reason='window_time_used';break
            if self.ports.disk_free()<MIN_FREE_BYTES:
                self.prune('low disk')
                if self.ports.disk_free()<MIN_FREE_BYTES:self.reason='low_disk';break
            p=plan(self.ports.campaign(),self.ports.prestart_faults)
            if p['blocked']:self.log('NEEDS_REVIEW',episodes=','.join(p['blocked']));self.reason='needs_review';break
            if p['reopen']:self.recover(p['reopen']);
            if self.reason:break
            if p['next_slice'] is None:self.reason='campaign_complete';break
            n=p['next_slice'];self.ports.ensure_authorization(n)
            done0=len(self.finished_ids());self.log('SLICE_LAUNCH',slice=n)
            s=self.ports.launch(n,self.deadline)
            self.prune(f'after slice {n}')
            done1=len(self.finished_ids());stop=(s or {}).get('slice_stop_reason') or (s or {}).get('status')
            self.slices.append(dict(slice=n,stop=stop,new_finished=done1-done0))
            self.log('SLICE_END',slice=n,stop=stop,new_finished=done1-done0,error=((s or {}).get('error') or '')[:200])
            if stop=='slice_complete':
                stalls=0 if done1>done0 else stalls+1
                if stalls>=self.max_stalls:self.reason='no_progress';break
                continue
            if stop=='stop_requested':self.reason='window_time_used';break
            if stop in ('insufficient_slice_seconds','insufficient_slice_requests','insufficient_slice_tokens'):self.reason='slice_budget_exhausted';break
            stalls=0 if done1>done0 else stalls+1
            if stalls>=self.max_stalls:self.reason='no_progress';break
            if stop=='infrastructure_na_halt':self.log('COOLDOWN',seconds=self.cooldown);self.wait(self.cooldown)
            elif stop in ('runner_exception_halt','unknown_interruption_halt'):pass     # recovery decided at the top of the loop
            else:self.reason='worker_failed';break
        self.finish(before)
        return self.reason

    def finish(self,before):
        camp=self.ports.campaign();led=camp.ledger['assignments']
        now={i for i,r in led.items() if r['status'] in FINAL};new=sorted(now-before)
        attention=[dict(episode=i,status=r['status'],note=str(r.get('error') or r.get('note') or '')[:160]) for i,r in led.items()
                   if r['status'] in (core.COMPLETED_NA,core.INTERRUPTED,core.PENDING_RETRY,core.CLAIMED)]
        rep=dict(stop_reason=self.reason,hours_used=round((self.clock()-self.started)/3600,3),window_hours=self.hours,
                 finished_in_window=new,slices=self.slices,needs_attention=attention,freed_gib=round(self.freed/1024**3,2),
                 finished_total=len(now),next=plan(camp,self.ports.prestart_faults)['next_slice'])
        self.log('WINDOW_END',reason=self.reason,finished=len(new),total=len(now),attention=len(attention),freed_gib=rep['freed_gib'])
        if self.out:
            (self.out/'WINDOW_REPORT.json').write_text(json.dumps(rep,indent=2),encoding='utf-8')
            lines=[f"# Tier1 window report",'',f"Stop reason: **{self.reason}** | used {rep['hours_used']} h of {self.hours} h | finished this window: {len(new)} | total finished: {len(now)} of 900",
                   f"Next slice: {rep['next']} | storage freed: {rep['freed_gib']} GiB",'','## Slices']
            lines+= [f"- slice {s['slice']}: {s['stop']} (+{s['new_finished']} finished)" for s in self.slices] or ['- none']
            lines+=['','## Needs attention / retry']+([f"- {a['episode']}: {a['status']} {a['note']}" for a in attention] or ['- nothing'])
            (self.out/'WINDOW_REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
        self.rep=rep


# ------------------------------------------------------------------ real ports (user-launched only)
class RealPorts:
    def __init__(self):
        import tier1_campaign_runtime as rt
        self.rt=rt;self.prestart_faults=rt.PRESTART_FAULTS;self.root=rt.ROOT
    def campaign(self):return self.rt.light_campaign()
    def disk_free(self):
        import shutil;return shutil.disk_usage(self.root).free
    def ensure_authorization(self,n):
        if self.rt.auth_path(n).exists():return
        a=SLICE_AUTH;self.rt.authorize(SimpleNamespace(slice=n,seconds=a['seconds'],requests=a['requests'],tokens=a['tokens'],
            confirm=self.rt.phrase(n,a['seconds'],a['requests'],a['tokens'])))
    def reopen(self,eid,kind):
        self.rt.reopen_zero_turn(SimpleNamespace(episode=eid,confirm=f'REOPEN {eid}',note=f'auto-recovery in window ({kind})'))
    def qemu_active(self):
        r=subprocess.run(['tasklist','/FI','IMAGENAME eq qemu-system-x86_64.exe','/NH'],capture_output=True,text=True)
        return 'qemu-system' in r.stdout
    def prune(self):
        if self.qemu_active():return dict(files=0,bytes=0)
        total=dict(files=0,bytes=0)
        for d in sorted((self.rt.HOME/'runs').glob('*')):
            if d.is_dir():
                r=storage.prune_images(d,manifest=self.rt.HOME/'PRUNE_MANIFEST.jsonl',reason='window cleanup')
                total['files']+=r['files'];total['bytes']+=r['bytes']
        return total
    def _alive(self,pid):
        r=subprocess.run(['tasklist','/FI',f'PID eq {pid}','/NH'],capture_output=True,text=True);return str(pid) in r.stdout
    def launch(self,n,stop_at):
        rt=self.rt;out=rt.slice_dir(n);launches=out/'LAUNCHES.jsonl'
        count=lambda:sum(1 for _ in launches.open()) if launches.exists() else 0
        c0=count();script=self.root/'scripts'/'run_and_monitor_tier1_slice.ps1'
        subprocess.run(['powershell','-NoProfile','-ExecutionPolicy','Bypass','-File',str(script),'-Slice',str(n),'-NoWatch'],cwd=self.root,check=True)
        meta=json.loads((out/'PROCESS.json').read_text(encoding='utf-8-sig'))
        view=subprocess.Popen([sys.executable,'-B','-u',str(Path(__file__).with_name('tier1_view.py')),'--slice',str(n),'--since',meta['launch_started']],cwd=self.root)
        stop_sent=False
        try:
            while self._alive(meta['pid']):
                if not stop_sent and time.time()>=stop_at:
                    (out/'STOP_REQUESTED').write_text('window deadline',encoding='utf-8');stop_sent=True
                time.sleep(10)
            for _ in range(24):
                if count()>c0:break
                time.sleep(5)
        finally:
            view.terminate()
        return json.loads(launches.read_text(encoding='utf-8').splitlines()[-1]) if count()>c0 else dict(status='failed',error='supervisor ended without a summary')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--hours',type=float);p.add_argument('--confirm');p.add_argument('--dry-run',action='store_true');p.add_argument('--prune',action='store_true')
    a=p.parse_args()
    ports=RealPorts()
    if a.prune:
        if a.confirm!='PRUNE IMAGES':raise SystemExit('Typed confirmation must be exactly: PRUNE IMAGES')
        if ports.qemu_active():raise SystemExit('A guest is active; nothing pruned')
        r=ports.prune();print(f"Pruned {r['files']} image file(s), {r['bytes']/1024**3:.2f} GiB. Manifest: {ports.rt.HOME/'PRUNE_MANIFEST.jsonl'}");return 0
    if a.hours is None:p.error('--hours is required')
    camp=ports.campaign();pl=plan(camp,ports.prestart_faults)
    if a.dry_run:
        print(json.dumps(dict(plan=pl,disk_free_gib=round(ports.disk_free()/1024**3,1),window_hours=a.hours),indent=1));return 0
    expected=f'AUTHORIZE WINDOW {a.hours:.2f}H'
    if a.confirm!=expected:raise SystemExit(f'Typed confirmation must be exactly: {expected}')
    stamp=time.strftime('%Y%m%d-%H%M%S');out=ports.rt.HOME/'windows'/stamp;out.mkdir(parents=True,exist_ok=True)
    (out/'WINDOW_AUTHORIZATION.json').write_text(json.dumps(dict(authorized_by='user',phrase=a.confirm,hours=a.hours,at=stamp)),encoding='utf-8')
    w=Window(hours=a.hours,ports=ports,out=out);reason=w.run()
    print(f'\nWindow ended: {reason}. Report: {out/"WINDOW_REPORT.md"}')
    return 0 if reason in ('window_time_used','campaign_complete') else 2


if __name__=='__main__':sys.exit(main())
