"""Stopped-host worker03 equal-tail323 adoption and reviewed continuation."""
import argparse,hashlib,json,os,sys
from pathlib import Path
from .common import ROOT,load,save,sha
ALLOCATION='team-equal-tail-290-135-245-v2'
HOME=ROOT/'portable/tier1_windows/allocations'/ALLOCATION
ASSIGNMENT=HOME/'worker-03.json'
WORK=ROOT/'data/portable-windows/worker'
RECEIPT=ROOT/'data/team-allocation-local/equal-tail-worker03/ADOPTION.json'
def validate_assignment(value,manifest=None):
    if value!=load(ASSIGNMENT) or value['total_owned']!=323:raise ValueError('Expected exact worker03 equal-tail323')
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
    from .reviewed_mistral_stream import HELD
    from .team_allocation import identity
    new=validate_assignment(load(ASSIGNMENT));old=load(ROOT/'portable/tier1_windows/allocations/team-50-15-35-v1/worker-03.json')
    incoming=set(new['owned_episode_ids'])-set(old['owned_episode_ids'])
    donor=load(ROOT/'data/worker01-equal-adoption-source.json')
    if len(incoming)!=8 or not incoming<=set(donor['outgoing_ids']) or not donor['outgoing_all_untouched'] or donor['allocation_id']!=ALLOCATION:raise ValueError('Donor release evidence differs')
    if RECEIPT.exists():return require_adoption(new)
    ledger=load(WORK/'CAMPAIGN_LEDGER.json')
    if ledger['assignment_sha256']!=old['assignment_sha256']:raise ValueError('Original ledger differs')
    if not set(old['owned_episode_ids'])<=set(new['owned_episode_ids']):raise ValueError('Original ownership lost')
    for eid in incoming:
        row=ledger['cells'][eid]
        if row['status']!='pending' or row.get('attempts',0) or row.get('run_folder'):raise ValueError('Incoming ID has local evidence')
    if any(ledger['cells'][e]['status']!='pending' for e in HELD):raise ValueError('Foreign hold changed')
    RECEIPT.parent.mkdir(parents=True,exist_ok=False)
    for name,path in [('LEDGER_BEFORE.json',WORK/'CAMPAIGN_LEDGER.json'),('ADOPTED_BEFORE.json',ROOT/'data/team-allocation-local/ADOPTED.json')]:
        (RECEIPT.parent/name).write_bytes(path.read_bytes())
    ledger['assignment_sha256']=new['assignment_sha256'];ledger['allocation_id']=ALLOCATION
    save(WORK/'CAMPAIGN_LEDGER.json',ledger)
    receipt=dict(allocation_id=ALLOCATION,worker='worker-03',assignment_sha256=new['assignment_sha256'],total_owned=323,
       incoming_ids=sorted(incoming),donor_adoption_source_sha256=sha(ROOT/'data/worker01-equal-adoption-source.json'),
       user_authorized_incoming_adoption=True,remote_activation_claimed=False,original315retained=True,
       ledger_before_sha256=sha(RECEIPT.parent/'LEDGER_BEFORE.json'),ledger_after_sha256=sha(WORK/'CAMPAIGN_LEDGER.json'),
       all900ledger_cells_retained_as_history=True,held_ids=HELD,budgets_reset=False)
    save(RECEIPT,receipt);save(ROOT/'data/team-allocation-local/ADOPTED.json',dict(allocation_id=ALLOCATION,worker='worker-03',assignment_sha256=new['assignment_sha256'],receipt=str(RECEIPT),receipt_sha256=sha(RECEIPT)))
    return require_adoption(new)
def registration():
    from . import team_allocation as allocation
    allocation.validate_assignment=validate_assignment;allocation.require_activation=require_adoption
    allocation.guard_retired=lambda value:require_adoption(value)
def main():
    p=argparse.ArgumentParser();m=p.add_mutually_exclusive_group(required=True);m.add_argument('--prepare',action='store_true');m.add_argument('--run',action='store_true');m.add_argument('--worker',action='store_true')
    p.add_argument('--hours',type=float,default=19);p.add_argument('--confirm');a=p.parse_args()
    if not 4<=a.hours<=24:p.error('Hours4..24')
    if a.prepare:
        adopt()
        from . import reviewed_equal_stop as recovery
        recovery.prepare()
        from . import runner
        runner.CTX.verify();recovery.install_reuse(runner)
        from decept_re.schemas import EpisodeCheckpoint
        plan=recovery.validate();EpisodeCheckpoint.model_validate(load(plan['checkpoint_path']))
        print(f"PASS offline:equal-tail323 adopted;{len(plan['completed_entries'])}completions;turn{plan['start_step']+1}next;{plan['prior_api_requests']}prior requests;{plan['prior_unknown_reserved']}unknown;{plan['prior_wall_s']}prior seconds;no VM/API calls")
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
