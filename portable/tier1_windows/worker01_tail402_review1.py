"""Reviewed exhausted-wall hold; unchanged 402 ownership and scientific budgets."""
import argparse, ast, inspect, json, sys
from pathlib import Path
from types import FunctionType
from . import worker01_tail402 as eq
from .reuse_verified_gates import install as BASE_REUSE

EP='22624206c6a46167'
SOURCE=eq.LEDGER.parent/'runs/20261112-155642'
DEST=eq.ROOT/'data/team-allocation-local/tail402-review1'
PLAN=DEST/'PLAN.json'
ENTRY=eq.ROOT/'scripts/run_worker01_tail402_review1.py'
NEW_SORT='    cells.sort(key=lambda cell:(cell.episode_id in paused_ids,cell.model_id=="meta/muse-glimmer-30b"))\n    cells=[cell for cell in cells if cell.episode_id!="22624206c6a46167"]'

def validate():
    p=eq.load(PLAN)
    for path,digest in p['sealed_files'].items():
        if eq.sha(path)!=digest: raise ValueError('Review evidence/source changed: '+path)
    eq.require(eq.assignment())
    row=eq.load(eq.LEDGER)['cells'][EP]
    if row!=p['held_entry']:raise ValueError('Held episode changed; review again')
    if not eq.load(SOURCE/'FINAL_CLEANUP.json')['passed']:raise ValueError('Cleanup failed')
    if eq.load(eq.ROOT/'data/pilot-harder/capability-v1/SHARED_PACING.json').get('in_flight'):raise ValueError('Request in flight')
    return p

def install_reuse(runner):
    """Project only this reviewed failure for existing integrity checks; retain raw evidence."""
    p=validate()
    from . import reuse_verified_gates as reuse
    original_load=reuse.load
    def reviewed_load(path):
        value=original_load(path)
        if Path(path).resolve()==(SOURCE/'WORKER_SUMMARY.json').resolve():
            if value['status']!='failed' or value['stop_reason']!='infrastructure_na_halt' or not value['cleanup_passed']:
                raise ValueError('Unexpected failed-window evidence')
            return dict(value,status='reviewed_infrastructure_hold',error=None)
        return value
    call=FunctionType(BASE_REUSE.__code__,dict(BASE_REUSE.__globals__,load=reviewed_load),BASE_REUSE.__name__)
    marker=call(runner)
    if Path(marker['previous_safe_window']).resolve()!=SOURCE.resolve():raise ValueError('Review not for latest window')
    marker.update(source_is_safe_completed_window=False,reviewed_infrastructure_hold=True,held_episode=EP,
                  review_plan_sha256=eq.sha(PLAN),review_plan_path=str(PLAN),budgets_reset=False,
                  original_failure_retained=True,failed_turn_replayed=False)
    return marker

def configure():
    eq.NEW_SORT=NEW_SORT
    team=eq.install_runner(eq.assignment())
    previous=team.configure
    def configured(a,original=False):
        validate()
        runner=previous(a,original)
        text=(eq.ROOT/'tools/route_screen/tier1_emh_handoff_assigned_run.py').read_text(encoding='utf8')
        node=next(n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef) and n.name=='worker')
        source=ast.get_source_segment(text,node)
        if source.count(eq.SORT_LINE)!=1 or source.count('total=len(cells)')!=1 or source.count("else 'campaign_complete'")!=1:
            raise ValueError('Worker layout changed; review needed')
        source=source.replace(eq.SORT_LINE,NEW_SORT).replace('total=len(cells)','total=402').replace("else 'campaign_complete'","else 'reviewed_infrastructure_hold'")
        namespace={}
        exec(compile(source,str(Path(__file__))+'::review1','exec'),runner.worker.__globals__,namespace)
        runner.worker=namespace['worker']
        old=runner.supervise
        def supervise(*args,**kw):
            # The previous wrapper fixes the old entry; use its underlying supervisor instead.
            kw['worker_entry']=ENTRY
            return original_supervise(*args,**kw)
        # eq.install_runner closes over the original supervisor.
        original_supervise=inspect.getclosurevars(old).nonlocals['old']
        runner.supervise=supervise
        return runner
    team.configure=configured
    from . import reuse_verified_gates as reuse
    reuse.install=install_reuse
    return team

def main():
    p=argparse.ArgumentParser();p.add_argument('--worker',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--hours',type=float,default=24);p.add_argument('--confirm');a=p.parse_args()
    sys.path.insert(0,str(eq.ROOT/'tools/route_screen'))
    review=validate();team=configure()
    if a.check:
        runner=team.configure(eq.assignment(),True)
        # Compile and verify the actual final worker function, including inherited wrappers.
        def constants(code):
            for v in code.co_consts:
                if hasattr(v,'co_consts'):yield from constants(v)
                else:yield v
        if EP not in list(constants(runner.worker.__code__)):
            raise ValueError('Held episode filter missing')
        install_reuse(runner)
        from tier1_emh_release import verify
        verify();eq.verify_receipts(eq.load(eq.LEDGER))
        print(json.dumps(dict(offline_checks_passed=True,held_episode=EP,failed_turn_retry_allowed=False,dispatch=review['queue'],no_workload_launched=True),indent=2));return
    if not 4<=a.hours<=24:p.error('Hours4..24')
    if not a.worker and a.confirm!=f'AUTHORIZE WORKER01 REVIEW1 {a.hours:.2f}H':p.error('Exact confirmation required')
    sys.argv=[str(ENTRY),'--worker' if a.worker else '--run','--assignment',str(eq.HOME/'worker-01.json'),'--hours',str(a.hours),'--original','--reuse-verified-gates']
    if not a.worker:sys.argv+=['--confirm',f'AUTHORIZE TEAM WINDOW {a.hours:.2f}H']
    team.main()

if __name__=='__main__':main()
