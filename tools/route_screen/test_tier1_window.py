from types import SimpleNamespace as NS
import tier1_campaign as core
import tier1_window as w

FAULTS=('ValueError: Do not overwrite existing VM state',)


class Clock:
    def __init__(self):self.t=1_000_000.0
    def now(self):return self.t
    def sleep(self,s):self.t+=s


class Camp:
    def __init__(self,slices=3,per=2):
        self.limits={'slices':slices};self.ids={n:[f's{n}e{i}' for i in range(per)] for n in range(1,slices+1)}
        self.ledger={'assignments':{}}
    def slice_ids(self,n):return self.ids[n]


class Ports:
    prestart_faults=FAULTS
    def __init__(self,clock,script,free=100*1024**3):
        self.clock=clock;self.camp=Camp();self.script=list(script);self.launches=[];self.reopened=[];self.free=free;self.pruned=0
    def campaign(self):return self.camp
    def disk_free(self):return self.free
    def ensure_authorization(self,n):pass
    def reopen(self,eid,kind):
        self.reopened.append((eid,kind));self.camp.ledger['assignments'][eid]=dict(status=core.PENDING_RETRY,attempts=[{}])
    def prune(self):self.pruned+=1;return dict(files=0,bytes=0)
    def launch(self,n,stop_at):
        self.launches.append(n);self.clock.t+=3600
        step=self.script.pop(0) if self.script else 'complete'
        led=self.camp.ledger['assignments']
        for i in self.camp.ids[n]:
            if led.get(i,{}).get('status') in w.FINAL:continue
            if step=='na' and i==self.camp.ids[n][0] and not led.get(i):led[i]=dict(status=core.COMPLETED_NA,termination='infra_error',steps=0,attempts=[]);continue
            if step in ('fault','crash') and i==self.camp.ids[n][0]:
                led[i]=dict(status=core.INTERRUPTED,error=FAULTS[0] if step=='fault' else 'RuntimeError: boom',attempts=[]);continue
            led[i]=dict(status=core.COMPLETED,attempts=led.get(i,{}).get('attempts',[]))
        stop={'complete':'slice_complete','na':'infrastructure_na_halt','fault':'runner_exception_halt','crash':'runner_exception_halt'}[step]
        return dict(status='x',slice_stop_reason=stop)


def run(script,hours=10,**kw):
    c=Clock();ports=Ports(c,script,**kw);win=w.Window(hours=hours,ports=ports,clock=c.now,sleep=c.sleep,echo=lambda *a,**k:None,cooldown=600)
    return win,ports,win.run()


def test_runs_slices_back_to_back_until_window_time_is_used():
    win,ports,reason=run([],hours=2.5)
    assert reason=='window_time_used' and ports.launches==[1,2]          # 3rd would start with <45 min left
    assert win.rep['finished_in_window']==['s1e0','s1e1','s2e0','s2e1'] and win.rep['next']==3


def test_stops_when_all_done_and_reports():
    win,ports,reason=run([],hours=20)
    assert reason=='campaign_complete' and ports.launches==[1,2,3] and win.rep['finished_total']==6


def test_infrastructure_na_waits_then_reopens_and_retries_without_losing_progress():
    win,ports,reason=run(['na','complete'],hours=20)
    assert ports.reopened==[('s1e0','na')] and ports.launches[:3]==[1,1,2] and reason=='campaign_complete'


def test_pre_start_harness_fault_is_reopened_but_unknown_interruption_needs_review():
    win,ports,reason=run(['fault','complete'],hours=20)
    assert ports.reopened==[('s1e0','fault')] and reason=='campaign_complete'
    win,ports,reason=run(['crash'],hours=20)
    assert reason=='needs_review' and ports.launches==[1] and win.rep['needs_attention'][0]['episode']=='s1e0'


def test_repeated_no_progress_gives_up_and_low_disk_stops_before_launching():
    win,ports,reason=run(['na']*10,hours=40)
    assert reason in ('no_progress','reopen_failed') or ports.launches.count(1)<=4
    win,ports,reason=run([],hours=5,free=1*1024**3)
    assert reason=='low_disk' and ports.launches==[]
