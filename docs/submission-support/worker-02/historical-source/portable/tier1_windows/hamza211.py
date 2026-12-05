"""Exact Hamza211 adoption under a disclosed local user override, never a peer receipt.

No VM/API or episode calls. Old assignments, evidence and spent recovery claims survive.
"""
import copy
import json
import os
from pathlib import Path
from .common import ROOT,HERE,Context,load,sha,code_sha,member,save

ALLOCATION='team-equal-tail-290-135-245-v2'
HOME=HERE/'allocations'/ALLOCATION
LOCAL=ROOT/'data/team-allocation-local/hamza211-user-override-v1'
VERSION='hamza211-user-activation-override-v1'
ASSIGNMENT='c3ae1b347886a3c17be5d94a54dedb349626a51c5ad746ad1bb8d6176e490819'
FOREIGN={'c4992830844b2c69':'completed','9ae44f31859447df':'completed','64af6550da8f3e21':'completed','8db41d07616257fe':'paused'}


def sealed(path):
    path=Path(path)
    if sha(path)!=path.with_suffix('.sha256').read_text().strip():
        raise ValueError('Hamza211 local seal changed: '+path.name)
    return load(path)


def registered_assignment(worker):
    if worker!='worker-02':raise ValueError('Local activation override applies only to Hamza worker-02')
    value=load(HOME/'worker-02.json')
    from .team_allocation import identity
    if value['assignment_sha256']!=ASSIGNMENT or identity({k:v for k,v in value.items() if k!='assignment_sha256'})!=ASSIGNMENT:
        raise ValueError('Exact registered211 assignment changed')
    old=load(HERE/'allocations/team-50-15-35-v1/worker-02.json')
    if value['episode_ids'][:135]!=old['episode_ids'] or len(value['episode_ids'])!=211:
        raise ValueError('Original135 prefix or exact incoming76 differs')
    flat=[]
    plan=load(HOME/'PLAN.json')
    for w in ('worker-01','worker-02','worker-03'):
        a=load(HOME/(w+'.json'))
        if identity({k:v for k,v in a.items() if k!='assignment_sha256'})!=plan['assignments'][w]:
            raise ValueError('Registered next ownership changed')
        if a['assignment_sha256']!=plan['assignments'][w] or set(a['episode_ids'])!=set(a['owned_episode_ids']):
            raise ValueError('Ownership/order inconsistent')
        flat.extend(a['owned_episode_ids'])
    if len(flat)!=900 or len(set(flat))!=900:raise ValueError('Registered ownership overlaps')
    if set(value['owned_episode_ids']) & set(FOREIGN):raise ValueError('Foreign evidence cannot be dispatched')
    return value


def require_local_activation(assignment):
    if assignment!=registered_assignment(assignment['worker']):raise ValueError('Only exact worker02 next assignment allowed')
    receipt=sealed(LOCAL/'ACTIVATION_OVERRIDE.json')
    if (receipt['version']!=VERSION or receipt['assignment_sha256']!=ASSIGNMENT
        or receipt.get('scope')!='worker-02-only' or receipt.get('coordinated_peer_activation_verified') is not False
        or receipt.get('user_authorized') is not True):raise ValueError('Local activation authorization differs')
    for n,h in receipt['registered_files_sha256'].items():
        if sha(member(ROOT,n))!=h:raise ValueError('Activation inventory changed:'+n)
    return receipt


def validate_state(assignment,current,plan):
    if assignment!=registered_assignment('worker-02') or plan['version']!=VERSION:raise ValueError('Exact211 retention required')
    if current['assignment_sha256']!=ASSIGNMENT or current['config_hash']!=assignment['config_hash']:
        raise ValueError('Adopted211 ledger identity differs')
    if current.get('allocation_id')!=ALLOCATION or plan['assignment_sha256']!=ASSIGNMENT:raise ValueError('Allocation identity differs')
    outside={e:r['status'] for e,r in current['cells'].items() if e not in set(assignment['owned_episode_ids']) and r['status']!='pending'}
    if outside!=FOREIGN or plan['foreign_statuses']!=FOREIGN:raise ValueError('Only four retained worker03 records permitted')
    if any(r['status']=='claimed' for r in current['cells'].values()):raise ValueError('Unsettled claim; review before a new window')
    for e,row in plan['protected_ledger_entries'].items():
        if current['cells'].get(e)!=row:raise ValueError('Original completed/foreign entry changed:'+e)
    if len(plan['protected_ledger_entries'])!=139:raise ValueError('Protect135completed plus four foreign records')
    if len(current['cells'])!=900:raise ValueError('Original full900 ledger must remain intact')


def require_retained(assignment,current):
    require_local_activation(assignment)
    marker=load(ROOT/'data/team-allocation-local/ADOPTED.json')
    path=Path(marker['reviewed_foreign_retention']).resolve()
    root_plan=LOCAL/'RETENTION_PLAN.json'
    if path!=root_plan.resolve() and not path.is_relative_to((LOCAL/'source-bindings').resolve()):
        raise ValueError('211 retention must use original plan or reviewed source-binding child')
    if (marker['assignment_sha256']!=ASSIGNMENT
        or marker['reviewed_foreign_retention_sha256']!=sha(path)
        or marker['activation_override_sha256']!=sha(LOCAL/'ACTIVATION_OVERRIDE.json')):
        raise ValueError('Adopted211 seal identity differs')
    plan=sealed(path)
    if path!=root_plan.resolve():
        parent=sealed(root_plan)
        if (plan['parent_retention_sha256']!=sha(root_plan)
            or plan['protected_ledger_entries']!=parent['protected_ledger_entries']
            or any(plan['evidence_sha256'].get(n)!=h for n,h in parent['evidence_sha256'].items())):
            raise ValueError('211 retention migration must preserve all parent entries/evidence')
    validate_state(assignment,current,plan)
    amendment=load(HERE/'SOURCE_AMENDMENT.json')
    if plan['code_sha256']!=amendment['code_sha256']:raise ValueError('211 source binding requires reviewed migration')
    for n,h in plan['code_sha256'].items():
        if code_sha(member(ROOT,n))!=h:raise ValueError('211 pinned source changed:'+n)
    for n,h in plan['evidence_sha256'].items():
        if sha(member(ROOT,n))!=h:raise ValueError('Preserved original evidence changed:'+n)
    return plan


def adopt():
    """One explicit stopped-host adoption; changes ledger binding, never cell entries."""
    from .common import bootstrap
    bootstrap()
    from tier1_campaign import exclusive_lock
    with exclusive_lock(ROOT/'data/pilot-harder/capability-v1/ACTIVE.lock'):
        context=Context.installed();context.verify()
        assignment=registered_assignment('worker-02');require_local_activation(assignment)
        ledger_path=context.output/'CAMPAIGN_LEDGER.json';marker_path=ROOT/'data/team-allocation-local/ADOPTED.json'
        if load(marker_path)['assignment_sha256']==ASSIGNMENT:
            require_retained(assignment,load(ledger_path));print('Already adopted211; evidence verified.');return
        before=LOCAL/'LEDGER_BEFORE.json';prior=load(before)
        if sha(ledger_path)!=sha(before) or sha(marker_path)!=sha(LOCAL/'ADOPTED_BEFORE.json'):
            raise ValueError('Stopped ledger/marker changed since review')
        current=copy.deepcopy(prior);current.update(assignment_sha256=ASSIGNMENT,allocation_id=ALLOCATION)
        plan=sealed(LOCAL/'RETENTION_PLAN.json');validate_state(assignment,current,plan)
        if plan['code_sha256']!=load(HERE/'SOURCE_AMENDMENT.json')['code_sha256']:raise ValueError('Final source binding differs')
        for n,h in plan['evidence_sha256'].items():
            if sha(member(ROOT,n))!=h:raise ValueError('Evidence differs before adoption:'+n)
        for e in assignment['episode_ids'][135:]:
            row=prior['cells'][e]
            if row['status']!='pending' or row.get('attempts',0)!=0 or any(row.get(k) for k in ('run_folder','claimed_at','pause_receipt','finished_at')):
                raise ValueError('Incoming episode already has local execution evidence:'+e)
        if current['cells']!=prior['cells']:raise AssertionError('Cell mutation forbidden')
        save(ledger_path,current)
        save(marker_path,dict(allocation_id=ALLOCATION,worker='worker-02',assignment_sha256=ASSIGNMENT,
            prior_ledger_sha256=sha(before),backup=str(before),cells_and_results_unchanged=True,
            reviewed_foreign_retention=str(LOCAL/'RETENTION_PLAN.json'),reviewed_foreign_retention_sha256=sha(LOCAL/'RETENTION_PLAN.json'),
            activation_override=str(LOCAL/'ACTIVATION_OVERRIDE.json'),activation_override_sha256=sha(LOCAL/'ACTIVATION_OVERRIDE.json'),
            coordinated_peer_activation_verified=False,user_authorized_local_override=True))
        require_retained(assignment,load(ledger_path))
        print('Adopted exact211:135completed retained;76incoming pending;four foreign records held. Qualification required;no work launched.')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--adopt',action='store_true',required=True)
    args=parser.parse_args();adopt()
