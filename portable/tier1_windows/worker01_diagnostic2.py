"""One authorized fresh diagnostic; original attempt remains held and immutable."""
import argparse,ast,inspect,json,sys,time
from pathlib import Path
from . import worker01_tail402_review1 as review
from . import worker01_tail402 as eq
DEST=eq.ROOT/'data/team-allocation-local/worker01-mistral-diagnostic2'
PLAN=DEST/'PLAN.json'
ENTRY=eq.ROOT/'scripts/run_worker01_diagnostic2.py'

def validate():
    review.validate()
    p=eq.load(PLAN)
    for name,digest in p['source_bindings'].items():
        if eq.sha(eq.ROOT/name)!=digest:raise ValueError('Diagnostic source changed: '+name)
    return p

def diagnostic(c,configuration,auth,key,ledger,limits,save_ledger,pacer,git_sha,identities):
    validate()
    if time.monotonic()>=c.pause_cutoff:raise RuntimeError('No time for authorized diagnostic')
    from decept_re.study_v2 import StudyCell
    import pilot_roster
    from portable.tier1_windows.pause_runtime import run_assignment
    from portable.tier1_windows.pause_state import Deferred,Paused
    import tier1_emh_episode as episode
    cell=StudyCell.model_validate(next(x for x in eq.load(eq.ROOT/'data/tier1-freeze/emh30x1-v2/MANIFEST_V2.json') if x['episode_id']==review.EP))
    model=next(m for m in configuration['model_profiles'] if m['model_id']==cell.model_id)
    counter=pilot_roster.counter_for(eq.ROOT,model['profile'],model['registry'])
    # Claim only at actual dispatch, inside the worker's existing host lock.
    claim=dict(attempt=2,episode_id=review.EP,kind='diagnostic_fresh_start',primary_analysis_eligibility='unadjudicated',original_result_sha256=eq.sha(review.SOURCE/'episodes'/review.EP/'RESULT_V2.json'),window=str(c.out),plan_sha256=eq.sha(PLAN))
    eq.write(DEST/'CLAIM.json',claim)
    old_out=c.out;target=old_out/'diagnostics'/(review.EP+'-attempt2');target.mkdir(parents=True,exist_ok=False)
    eq.write(target/'ATTEMPT_LINK.json',claim)
    (target/'TIER1_RUNTIME_PREFLIGHT.json').write_bytes((old_out/'TIER1_RUNTIME_PREFLIGHT.json').read_bytes())
    c.out=target;old_persist=episode.persist_episode
    def persist(output,result,messages):
        result=result.model_copy(update={'exposure':dict(result.exposure or {},diagnostic_attempt=claim,exclude_from_primary_until_adjudicated=True)})
        return old_persist(output,result,messages)
    episode.persist_episode=persist
    try:
        try:
            result=run_assignment(c,configuration,cell,authorization=dict(auth,assignment_ids=[review.EP],output=str(target)),key=key,counter=counter,ledger=ledger,limits=limits,save_ledger=save_ledger,pacer=pacer,git_sha=git_sha)
            from post60_format_runtime import response_diagnostics
            seen=response_diagnostics(target/'episodes'/review.EP)
            if {k:seen[k] for k in ['reported_models','reported_versions']}!=identities[cell.model_id]:
                raise RuntimeError('Provider identity changed during diagnostic; preserve and review')
            state=dict(status='ended',outcome=result.execution.outcome,termination=result.execution.termination_reason)
        except Deferred as exc:
            state=dict(status='deferred',pause_receipt=exc.path)
        except Paused as exc:
            eq.write(target/'DIAGNOSTIC_STATE.json',dict(status='paused',pause_receipt=exc.path))
            raise RuntimeError('Diagnostic paused with saved state; review before reuse') from exc
        except RuntimeError as exc:
            if str(exc)!='Infrastructure NA retained; halt for review, no automatic replay':raise
            state=dict(status='infrastructure_na',outcome=None)
        eq.write(target/'DIAGNOSTIC_STATE.json',dict(state,original_attempt_unchanged=True,canonical_completed_count_changed=False))
        if eq.load(eq.LEDGER)['cells'][review.EP]!=eq.load(review.PLAN)['held_entry']:raise ValueError('Original attempt changed')
        # Only the expected per-episode NA/defer can continue. Resource failures remain fatal.
        import candidate_integration as base
        if base.screen.active_qemu():raise RuntimeError('Guest remained after diagnostic')
    finally:
        episode.persist_episode=old_persist;c.out=old_out

def configure():
    team=review.configure();previous=team.configure
    def configured(a,original=False):
        validate();runner=previous(a,original)
        text=(eq.ROOT/'tools/route_screen/tier1_emh_handoff_assigned_run.py').read_text(encoding='utf8')
        node=next(n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef) and n.name=='worker');source=ast.get_source_segment(text,node)
        anchor="        c.stage = 'tier1-emh30x1'\n        for cell in cells:"
        if source.count(anchor)!=1:raise ValueError('Worker layout changed')
        source=source.replace(eq.SORT_LINE,review.NEW_SORT).replace('total=len(cells)','total=402').replace("else 'campaign_complete'","else 'reviewed_infrastructure_hold'")
        source=source.replace(anchor,"        c.stage = 'tier1-emh30x1'\n        from portable.tier1_windows.worker01_diagnostic2 import diagnostic\n        diagnostic(c,configuration,auth,key,ledger,limits,save_ledger,pacer,git_sha,identities)\n        for cell in cells:")
        ns={};exec(compile(source,str(Path(__file__))+'::diagnostic-first','exec'),runner.worker.__globals__,ns);runner.worker=ns['worker']
        old=inspect.getclosurevars(runner.supervise).nonlocals['original_supervise']
        def supervise(*args,**kw):kw['worker_entry']=ENTRY;return old(*args,**kw)
        runner.supervise=supervise
        return runner
    team.configure=configured;return team

def main():
    p=argparse.ArgumentParser();p.add_argument('--worker',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--hours',type=float,default=12);p.add_argument('--confirm');a=p.parse_args()
    sys.path.insert(0,str(eq.ROOT/'tools/route_screen'))
    validate()
    if (DEST/'CLAIM.json').exists():raise ValueError('Diagnostic already claimed; preserve and review, no automatic repeat')
    team=configure()
    if a.check:
        runner=team.configure(eq.assignment(),True);review.install_reuse(runner)
        from tier1_emh_release import verify
        verify();eq.verify_receipts(eq.load(eq.LEDGER))
        print('Offline checks passed: isolated fresh diagnostic first; retained queue9 nonMuse/12 Muse/1 deferred Muse; original hold unchanged; no workload launched.');return
    if not 4<=a.hours<=24:p.error('Hours4..24')
    if not a.worker and a.confirm!=f'AUTHORIZE WORKER01 DIAGNOSTIC2 {a.hours:.2f}H':p.error('Exact confirmation required')
    sys.argv=[str(ENTRY),'--worker' if a.worker else '--run','--assignment',str(eq.HOME/'worker-01.json'),'--hours',str(a.hours),'--original','--reuse-verified-gates']
    if not a.worker:sys.argv+=['--confirm',f'AUTHORIZE TEAM WINDOW {a.hours:.2f}H']
    team.main()

if __name__=='__main__':main()
