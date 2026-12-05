"""Versioned stopped-host v3 adoption; no VM,provider or scientific launch here."""
import argparse,copy,datetime,json,subprocess
from pathlib import Path
from .common import ROOT,HERE,Context,load,sha,code_sha,member,save,bootstrap

ALLOCATION='team-host-local-tail-402-176-322-v3'
HOME=HERE/'allocations'/ALLOCATION
LOCAL=ROOT/'data/team-allocation-local/hamza176-v3'
PLAN=LOCAL/'TRANSITION_PLAN.json'
ASSIGNMENT='3206ce0989fc233e315d352e983aec3a20625ce7f8f4e8c807ce5687a9c1c0c8'
RETURNED='8db41d07616257fe'
PUBLIC='docs/team-progress/allocations/host-local-tail-402-176-322-v3'
RELEASE_PATH=PUBLIC+'/worker-02-DONOR_RETIREMENT.json'
ADOPTION_PATH=PUBLIC+'/worker-02-ADOPTION.json'
PEER_PATH=PUBLIC+'/worker-01-ADOPTION.json'


def active_plan_path():
    marker=load(ROOT/'data/team-allocation-local/ADOPTED.json')
    path=Path(marker.get('transition_plan',str(PLAN))).resolve()
    if path!=PLAN.resolve() and not path.is_relative_to((LOCAL/'source-bindings').resolve()):raise ValueError('Unreviewed176source-binding child location')
    return path


def sealed(path=None):
    path=Path(path) if path is not None else active_plan_path()
    if sha(path)!=path.with_suffix('.sha256').read_text().strip():raise ValueError('176 migration seal changed')
    p=load(path)
    if path.resolve()!=PLAN.resolve():
        root=load(PLAN)
        if (sha(PLAN)!=PLAN.with_suffix('.sha256').read_text().strip() or p.get('parent_transition_plan_sha256')!=sha(PLAN)
            or p['source_cells']!=root['source_cells'] or p['protected_completed_entries']!=root['protected_completed_entries']
            or p['retired_outgoing_ids']!=root['retired_outgoing_ids']
            or any(p['immutable_sha256'].get(n)!=h for n,h in root['immutable_sha256'].items())):
            raise ValueError('176source migration must retain parent evidence,cells and retired IDs')
    return p


def identity(value):
    from .team_allocation import identity as digest
    return digest({k:v for k,v in value.items() if k!='assignment_sha256'})


def registered_assignment(worker):
    auth=load(HOME/'ACTIVATION.json');plan=load(HOME/'PLAN.json');flat=[]
    if auth['allocation_id']!=ALLOCATION or auth['status']!='ownership_authorized_local_adoption_pending' or auth['user_authorized'] is not True:
        raise ValueError('Exact shared v3 ownership authorization required')
    values={}
    for w,total in (('worker-01',402),('worker-02',176),('worker-03',322)):
        a=load(HOME/(w+'.json'));values[w]=a
        if (a['worker']!=w or a['allocation_id']!=ALLOCATION or a['total_owned']!=total or len(a['owned_episode_ids'])!=total
            or set(a['episode_ids'])!=set(a['owned_episode_ids']) or identity(a)!=a['assignment_sha256']
            or a['assignment_sha256']!=auth['assignments'][w] or a['assignment_sha256']!=plan['assignments'][w]):
            raise ValueError('Registered v3 assignment identity/order changed')
        flat.extend(a['owned_episode_ids'])
    if len(flat)!=len(set(flat)) or len(flat)!=900:raise ValueError('Registered v3 overlap/missing IDs')
    if values['worker-02']['assignment_sha256']!=ASSIGNMENT or RETURNED not in values['worker-02']['owned_episode_ids']:
        raise ValueError('Exact Hamza176/returned-state ownership differs')
    return values[worker]


def require_local_activation(a):
    if a!=registered_assignment('worker-02'):raise ValueError('Hamza176 host-specific adoption only')
    p=sealed();m=load(ROOT/'data/team-allocation-local/ADOPTED.json');r=load(LOCAL/'ADOPTION.json')
    if (m.get('allocation_id')!=ALLOCATION or m['assignment_sha256']!=ASSIGNMENT
        or m.get('transition_plan_sha256')!=sha(active_plan_path()) or m.get('adoption_receipt_sha256')!=sha(LOCAL/'ADOPTION.json')
        or r.get('adopted') is not True or r.get('assignment_sha256')!=ASSIGNMENT):
        raise ValueError('176 stopped-host adoption receipt required')
    return r


def validate_cells(a,current,p):
    if current['assignment_sha256']!=ASSIGNMENT or current.get('allocation_id')!=ALLOCATION or current['config_hash']!=a['config_hash'] or len(current['cells'])!=900:
        raise ValueError('176 ledger binding differs')
    for e,row in p['protected_completed_entries'].items():
        if current['cells'].get(e)!=row:raise ValueError('Preserved completed result entry changed:'+e)
    owned=set(a['owned_episode_ids'])
    outside={e:r['status'] for e,r in current['cells'].items() if e not in owned and r['status']!='pending'}
    if outside!={e:'completed' for e in p['foreign_completed_ids']}:raise ValueError('Unreviewed foreign execution or returned episode not owned')
    for e in p['retired_outgoing_ids']:
        if current['cells'][e]!=p['source_cells'][e] or current['cells'][e]['status']!='pending' or current['cells'][e].get('attempts',0):
            raise ValueError('Retired donor ID was executed/modified on Hamza:'+e)


def require_retained(a,current):
    require_local_activation(a);p=sealed();validate_cells(a,current,p)
    if p['code_sha256']!=load(HERE/'SOURCE_AMENDMENT.json')['code_sha256']:raise ValueError('176 source-binding amendment differs')
    for n,h in p['code_sha256'].items():
        if code_sha(member(ROOT,n))!=h:raise ValueError('176 pinned source changed:'+n)
    for n,h in p['immutable_sha256'].items():
        if sha(member(ROOT,n))!=h:raise ValueError('176 retained evidence changed:'+n)
    return p


def require_dispatch():
    """Fetch is operator-controlled;never synthesize another host's receipt."""
    own=require_local_activation(registered_assignment('worker-02'))
    def published(n):
        result=subprocess.run(['git','show','origin/main:'+n],cwd=ROOT,capture_output=True)
        if result.returncode:raise ValueError('v3 dispatch blocked:missing published receipt '+n+';ask coordinator/Immad')
        return result.stdout
    for n,p in ((RELEASE_PATH,LOCAL/'DONOR_RETIREMENT.json'),(ADOPTION_PATH,LOCAL/'ADOPTION.json')):
        if __import__('hashlib').sha256(published(n)).hexdigest()!=sha(p):raise ValueError('Published Hamza v3 receipt differs')
    peer=json.loads(published(PEER_PATH))
    if (peer.get('worker')!='worker-01' or peer.get('allocation_id')!=ALLOCATION or peer.get('adopted') is not True
        or peer.get('assignment_sha256')!=registered_assignment('worker-01')['assignment_sha256']
        or peer.get('donor_release_sha256')!=sha(LOCAL/'DONOR_RETIREMENT.json')
        or peer.get('cells_and_results_preserved') is not True):
        raise ValueError('v3 dispatch blocked:Immad adoption must bind exact Hamza donor retirement and preserved evidence')
    return dict(own=own,peer=peer)


def adopt():
    bootstrap()
    from tier1_campaign import exclusive_lock
    from .recovery import write_new
    from candidate_integration import screen
    context=Context.installed()
    with exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
        if screen.active_qemu():raise ValueError('Guest active;do not adopt')
        p=sealed();a=registered_assignment('worker-02');context.verify()
        lp=context.output/'CAMPAIGN_LEDGER.json';mp=ROOT/'data/team-allocation-local/ADOPTED.json'
        if load(mp).get('allocation_id')==ALLOCATION:require_retained(a,load(lp));print('Already adopted176;no mutation.');return
        if sha(lp)!=p['source_ledger_sha256'] or sha(mp)!=p['source_marker_sha256'] or sha(context.output/'EPISODE_INDEX.jsonl')!=p['source_index_sha256']:
            raise ValueError('Stopped source ledger/marker/index changed;review required')
        before=load(lp)
        if before['cells']!=p['source_cells'] or any(x['status']=='claimed' for x in before['cells'].values()):raise ValueError('Active/unsettled claim or evidence drift')
        for n,h in p['immutable_sha256'].items():
            if sha(member(ROOT,n))!=h:raise ValueError('Source evidence changed:'+n)
        for n,h in p['snapshot_sha256'].items():
            if sha(member(ROOT,n))!=h:raise ValueError('Paused/deferred VM state changed:'+n)
        after=copy.deepcopy(before);after.update(allocation_id=ALLOCATION,assignment_sha256=ASSIGNMENT)
        validate_cells(a,after,p)
        if after['cells']!=before['cells']:raise AssertionError('Cell rewrite forbidden')
        # Retire before rebinding. If interrupted here,old queues are blocked by this durable record.
        when=datetime.datetime.now(datetime.timezone.utc).isoformat()
        release=dict(schema='host-local-tail-donor-retirement-v1',worker='worker-02',donor_worker='worker-02',allocation_id=ALLOCATION,
            retired_at_utc=when,retired=True,source_allocation_id=before['allocation_id'],source_assignment_sha256=before['assignment_sha256'],
            target_assignment_sha256=ASSIGNMENT,retired_outgoing_ids=p['retired_outgoing_ids'],count=36,
            exact36_reverified_untouched=True,recheck_sha256=p['outgoing_recheck_sha256'],
            transition_plan_sha256=sha(PLAN),source_ledger_sha256=sha(lp),source_index_sha256=sha(context.output/'EPISODE_INDEX.jsonl'),
            cells_and_results_preserved=True,state_transfer=False,study_launched=False,qualification_waiver=False,
            note='Old211 dispatch retired on Hamza;receipt authorizes no recipient dispatch until compatible local adoption receipts are published')
        write_new(LOCAL/'DONOR_RETIREMENT.json',release)
        save(lp,after)
        adoption=dict(schema='host-local-tail-adoption-receipt-v1',worker='worker-02',allocation_id=ALLOCATION,adopted=True,adopted_at_utc=when,
            assignment_sha256=ASSIGNMENT,assignment_file_sha256=sha(HOME/'worker-02.json'),source_ledger_sha256=p['source_ledger_sha256'],adopted_ledger_sha256=sha(lp),
            source_adoption_marker_sha256=p['source_marker_sha256'],transition_plan_sha256=sha(PLAN),donor_release_sha256=sha(LOCAL/'DONOR_RETIREMENT.json'),
            cells_and_results_preserved=True,all900_cell_entries_unchanged=True,completed=139,solved=85,unsolved=54,
            unfinished=37,pending=32,paused=1,deferred_infrastructure=3,infra_na=1,returned_paused_episode=RETURNED,
            returned_state_restarted=False,budgets_reset=False,source_amendment_sha256=sha(HERE/'SOURCE_AMENDMENT.json'),
            peer_adoption_verified=False,qualification_required=True,fresh_qualification_passed=False,qualification_waiver=False,
            study_launched=False,dispatch_blocked_pending_peer_receipt=True)
        write_new(LOCAL/'ADOPTION.json',adoption)
        save(mp,dict(worker='worker-02',allocation_id=ALLOCATION,assignment_sha256=ASSIGNMENT,transition_plan=str(PLAN),transition_plan_sha256=sha(PLAN),
            adoption_receipt=str(LOCAL/'ADOPTION.json'),adoption_receipt_sha256=sha(LOCAL/'ADOPTION.json'),donor_release_sha256=sha(LOCAL/'DONOR_RETIREMENT.json'),
            previous_marker_backup=str(LOCAL/'ADOPTED_BEFORE.json'),source_marker_sha256=p['source_marker_sha256'],peer_adoption_verified=False))
        require_retained(a,load(lp))
        print('ADOPTED176:139completed,32pending,1paused,3deferred,1infraNA;all900cells unchanged;old211retired;no work launched.')


def main():
    parser=argparse.ArgumentParser(description=__doc__);m=parser.add_mutually_exclusive_group(required=True)
    m.add_argument('--adopt',action='store_true');m.add_argument('--check',action='store_true');m.add_argument('--require-dispatch',action='store_true');args=parser.parse_args()
    if args.adopt:return adopt()
    if args.require_dispatch:require_dispatch();print('PASS both peer adoption receipts and donor release;qualification still required.');return
    require_retained(registered_assignment('worker-02'),load(Context.installed().output/'CAMPAIGN_LEDGER.json'));print('PASS176local adoption;peer/qualification gates not bypassed.')

if __name__=='__main__':main()
