"""Stopped-host worker03 equal-tail323 adoption and reviewed continuation."""
import argparse,hashlib,json,os,sys
from pathlib import Path
from .common import ROOT,load,save,sha
ALLOCATION='team-host-local-tail-402-176-322-v3'
HOME=ROOT/'portable/tier1_windows/allocations'/ALLOCATION
ASSIGNMENT=HOME/'worker-03.json'
WORK=ROOT/'data/portable-windows/worker'
RECEIPT=ROOT/'data/team-allocation-local/host-local-tail-worker03/ADOPTION.json'
def validate_assignment(value,manifest=None):
    if value!=load(ASSIGNMENT) or value['total_owned']!=322:raise ValueError('Expected exact worker03 host-local322')
    digest=hashlib.sha256(json.dumps({k:v for k,v in value.items() if k!='assignment_sha256'},sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if digest!=value['assignment_sha256'] or load(HOME/'PLAN.json')['assignments']['worker-03']!=digest:raise ValueError('Assignment seal differs')
    if manifest is not None and (not set(value['owned_episode_ids'])<={r['episode_id'] for r in manifest} or value['config_hash']!=manifest[0]['config_hash']):raise ValueError('Frozen identity changed')
    return value
def require_adoption(value):
    validate_assignment(value);marker=load(ROOT/'data/team-allocation-local/ADOPTED.json')
    if marker['assignment_sha256']!=value['assignment_sha256'] or marker['receipt_sha256']!=sha(RECEIPT):raise ValueError('Local adoption differs')
    if load(WORK/'CAMPAIGN_LEDGER.json')['assignment_sha256']!=value['assignment_sha256']:raise ValueError('Ledger not adopted')
    return load(RECEIPT)
def adopt():
    new=validate_assignment(load(ASSIGNMENT))
    if RECEIPT.exists():return require_adoption(new)
    raise ValueError('Stopped-host322 adoption must be prepared and verified first')

def registration():
    from . import team_allocation as allocation
    allocation.validate_assignment=validate_assignment;allocation.require_activation=require_adoption
    allocation.guard_retired=lambda value:require_adoption(value)
def main():
    p=argparse.ArgumentParser();m=p.add_mutually_exclusive_group(required=True);m.add_argument('--prepare',action='store_true');m.add_argument('--run',action='store_true');m.add_argument('--worker',action='store_true')
    p.add_argument('--hours',type=float,default=19);p.add_argument('--confirm');p.add_argument('--nondeferred-nonmuse-first',action='store_true');a=p.parse_args()
    if a.nondeferred_nonmuse_first:
        os.environ['TIER1_WORKER03_DISPATCH_ORDER']='nondeferred-nonmuse-first-v1'
    elif not a.worker:
        os.environ.pop('TIER1_WORKER03_DISPATCH_ORDER',None)
    if not 4<=a.hours<=24:p.error('Hours4..24')
    if a.prepare:
        adopt()
        from . import reviewed_equal_stop as recovery
        recovery.prepare()
        from . import runner
        runner.CTX.verify();recovery.install_reuse(runner)
        from decept_re.schemas import EpisodeCheckpoint
        plan=recovery.validate();EpisodeCheckpoint.model_validate(load(plan['checkpoint_path']))
        print(f"PASS offline:host-local322 adopted;{len(plan['completed_entries'])}local completions;3Muse remain;failed pre-model setup reviewed,turn1retry with14priorseconds;all saved budgets retained;no VM/API calls")
        return
    if a.run and a.confirm!=f'AUTHORIZE TEAM WINDOW {a.hours:.2f}H':p.error('Exact authorization required')
    registration();require_adoption(load(ASSIGNMENT))
    from . import reviewed_equal_stop as recovery
    sys.modules['portable.tier1_windows.reviewed_request23']=recovery
    from . import team_worker as team
    previous=team.configure
    def configure(assignment,original=False):
        runner=previous(assignment,original);old_supervise=runner.supervise
        def supervise(*args,**kwargs):
            kwargs['worker_module']='portable.tier1_windows.equal_tail_worker03'
            return old_supervise(*args,**kwargs)
        runner.supervise=supervise
        return runner
    team.configure=configure
    sys.argv=['equal_tail_worker03','--worker' if a.worker else '--run','--assignment',str(ASSIGNMENT),'--hours',str(a.hours),'--reuse-verified-gates','--reviewed-request23']
    if a.run:sys.argv+=['--confirm',a.confirm]
    team.main()
if __name__=='__main__':main()
