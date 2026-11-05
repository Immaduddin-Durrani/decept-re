import importlib.util,json
from collections import Counter,defaultdict
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
import pytest
from portable.tier1_windows import team_allocation as team


def fixtures():
    root=team.ROOT;freeze=root/'data/tier1-freeze/emh30x1-v2'
    manifest=team.load(freeze/'MANIFEST_V2.json');cfg=team.load(freeze/'CONFIGURATION.json')
    schedule=team.load(root/'portable/tier1_windows/MILESTONES.json')
    originals={w:team.load(root/'data/team-assignments-60-40-v1'/(w+'.json')) for w in ['worker-01','worker-02']}
    return manifest,cfg,schedule,originals


def test_exact_totals_balance_and_no_overlap():
    m,cfg,schedule,originals=fixtures();lookup={r['episode_id']:r for r in m}
    rows=[team.validate_assignment(team.load(team.HOME/(w+'.json')),m) for w in team.WORKERS]
    flat=[e for row in rows for e in row['owned_episode_ids']]
    assert len(flat)==len(set(flat))==900
    owners={e:row['worker'] for row in rows for e in row['owned_episode_ids']}
    for row,total,tier_count,model_count in zip(rows,[450,135,315],[150,45,105],[150,45,105]):
        assert len(row['episode_ids'])==total and set(row['tier_episode_counts'].values())=={tier_count}
        assert set(row['model_episode_counts'].values())=={model_count}
        assert row['assignment_sha256']==team.identity({k:v for k,v in row.items() if k!='assignment_sha256'})
    units=defaultdict(set)
    for r in m:units[(r['program_id'],r['variant'])].add(owners[r['episode_id']])
    assert all(len(owners)==1 for owners in units.values())
    plan=team.load(team.HOME/'PLAN.json')
    assert all(owners[e]=='worker-01' for e in plan['details']['first150_immad'])
    assert rows[1]['episode_ids'][:30]==originals['worker-02']['episode_ids'][:30]
    assert plan['details']['milestones']==schedule['milestones']
    h=team.load(team.ROOT/'docs/team-progress/worker-02/20261104T173416Z.json')
    assert all(owners[e]=='worker-02' for e,status in h['states'].items() if status!='pending')
    assert owners['5e9b8c172023f457']=='worker-02'
    assert owners['4b17209a968d8aff']=='worker-02'
    assert h['saved_turns']['5e9b8c172023f457']==20


def test_per_worker_program_block_rotation_inside_each_milestone():
    m,cfg,schedule,originals=fixtures();lookup={r['episode_id']:r for r in m};tiers={p['program_id']:p['tier'] for p in cfg['programs']}
    for w in team.WORKERS:
        ids=team.load(team.HOME/(w+'.json'))['episode_ids']
        if w=='worker-02':ids=ids[30:]
        previous=set()
        for milestone in schedule['milestones']:
            increment=set(milestone['program_ids'])-previous;previous.update(increment)
            blocks=[]
            for e in ids:
                pid=lookup[e]['program_id']
                if pid in increment and (not blocks or blocks[-1]!=pid):blocks.append(pid)
            queues={t:[pid for pid in blocks if tiers[pid]==t] for t in team.TIERS};expected=[]
            while any(queues.values()):
                for tier in team.TIERS:
                    if queues[tier]:expected.append(queues[tier].pop(0))
            assert blocks==expected


def test_candidate_not_executable_without_activation(tmp_path,monkeypatch):
    assignment=team.load(team.HOME/'worker-03.json')
    (tmp_path/'worker-03.json').write_text(json.dumps(assignment))
    monkeypatch.setattr(team,'HOME',tmp_path)
    with pytest.raises(FileNotFoundError):team.require_activation(assignment)


def test_planning_deterministic_and_preserves_newer_completed_work():
    m,cfg,schedule,originals=fixtures()
    states={'worker-01':{},'worker-02':team.load(team.ROOT/'docs/team-progress/worker-02/20261104T173416Z.json')['states']}
    states['worker-01']={e:('completed' if i<160 else 'pending') for i,e in enumerate(sorted(originals['worker-01']['owned_episode_ids'],key=lambda e:next(i for i,r in enumerate(m) if r['episode_id']==e)))}
    # Real historical snapshot rather than assigning160 random started tasks across too many tiers.
    states['worker-01']=team.load(team.ROOT/'docs/team-progress/worker-01/20261104-empty-repair-prepared.json')['states']
    a,details=team.plan(m,cfg['programs'],schedule,originals,states)
    b,_=team.plan(m,cfg['programs'],schedule,originals,states)
    assert a==b
    for row in a:
        if row['worker'] in states:assert all(e in row['owned_episode_ids'] for e,s in states[row['worker']].items() if s!='pending')


def test_adoption_preserves_cells_and_archives_original_ledger(tmp_path,monkeypatch):
    import sys
    spec=importlib.util.spec_from_file_location('adoption',team.ROOT/'scripts/adopt_team_allocation.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    root=tmp_path/'root';output=root/'output';output.mkdir(parents=True)
    original={'config_hash':'frozen','assignment_sha256':'old','cells':{'done':{'program_id':'p1','status':'completed','result_sha256':'same'},'partial':{'program_id':'p1','status':'paused','pause_receipt':'keep'},'next':{'program_id':'p1','status':'pending'}}}
    ledger=output/'CAMPAIGN_LEDGER.json';ledger.write_text(json.dumps(original));before=ledger.read_bytes()
    row={'worker':'worker-02','config_hash':'frozen','assignment_sha256':'new','previous_assignment_sha256':'old','owned_episode_ids':['done','partial','next']}
    allocation=root/'portable/tier1_windows/allocations/team-50-15-35-v1';allocation.mkdir(parents=True);(allocation/'ACTIVATION.json').write_text('{}')
    schedule=root/'portable/tier1_windows/MILESTONES.json';schedule.write_text(json.dumps({'ownership':{'worker-02':{'program_ids':['p1']}}}))
    assignment=root/'assignment.json';assignment.write_text(json.dumps(row))
    monkeypatch.setattr(module,'ROOT',root);monkeypatch.setattr(module,'HOME',allocation);monkeypatch.setattr(module,'validate_assignment',lambda r:r);monkeypatch.setattr(module,'require_activation',lambda r:{})
    monkeypatch.setitem(sys.modules,'tier1_campaign',SimpleNamespace(exclusive_lock=lambda path:nullcontext()))
    monkeypatch.setitem(sys.modules,'portable.tier1_windows.common',SimpleNamespace(bootstrap=lambda:None,Context=SimpleNamespace(installed=lambda:SimpleNamespace(output=output))))
    module.adopt(assignment)
    changed=json.loads(ledger.read_bytes());assert changed['cells']==original['cells'] and changed['assignment_sha256']=='new'
    assert (output/('CAMPAIGN_LEDGER.before-'+team.ALLOCATION_ID+'.json')).read_bytes()==before
    after=ledger.read_bytes();module.adopt(assignment);assert ledger.read_bytes()==after


def test_activation_rejects_unreconciled_new_hamza_completion(tmp_path,monkeypatch):
    from datetime import datetime,timezone
    spec=importlib.util.spec_from_file_location('allocation_planner',team.ROOT/'scripts/prepare_team_50_15_35.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    manifest,cfg,schedule,originals=fixtures();home=tmp_path/'allocation';home.mkdir()
    rows={w:team.load(team.HOME/(w+'.json')) for w in team.WORKERS}
    for w,row in rows.items():(home/(w+'.json')).write_text(json.dumps(row))
    (home/'PLAN.json').write_text(json.dumps({'config_hash':manifest[0]['config_hash'],'original_assignment_sha256':{w:r['assignment_sha256'] for w,r in originals.items()}}))
    reports=[]
    for w in ['worker-01','worker-02']:
        original_path=tmp_path/'data/team-assignments-60-40-v1'/(w+'.json');original_path.parent.mkdir(parents=True,exist_ok=True);original_path.write_text(json.dumps(originals[w]))
        report=team.load(team.ROOT/('docs/team-progress/worker-01/20261104-empty-repair-prepared.json' if w=='worker-01' else 'docs/team-progress/worker-02/20261104T173416Z.json'))
        report['exported_at']=datetime.now(timezone.utc).isoformat()
        if w=='worker-02':
            moved=next(e for e,status in report['states'].items() if status=='pending' and e not in rows[w]['owned_episode_ids'])
            report['states'][moved]='completed';report['counts']=dict(Counter(report['states'].values()))
        path=tmp_path/(w+'.json');path.write_text(json.dumps(report));reports.append(path)
    monkeypatch.setattr(module,'ROOT',tmp_path);monkeypatch.setattr(module,'HOME',home);monkeypatch.setattr(module,'validate_assignment',lambda r:r)
    with pytest.raises(ValueError,match='would transfer'):module.activate(reports,'ACTIVATE 50 15 35 AFTER BOTH WINDOWS STOPPED')
    assert not (home/'ACTIVATION.json').exists()


def test_team24h_supervisor_keeps_episode_budget(monkeypatch):
    import sys
    from portable.tier1_windows import team_worker as worker
    from portable.tier1_windows import pause_state
    import check_vm_handoff,tier1_emh_qualify
    calls=[]
    assignment=team.HOME/'worker-01.json'
    runner=SimpleNamespace(FREEZE=team.ROOT/'data/tier1-freeze/emh30x1-v2',supervise=lambda hours,*a,**kw:calls.append((hours,kw)))
    monkeypatch.setattr(worker,'configure',lambda *a:runner)
    monkeypatch.setattr(pause_state,'require_gate',lambda:None)
    monkeypatch.setattr(check_vm_handoff,'require_gate',lambda:None)
    monkeypatch.setattr(tier1_emh_qualify,'current_qualification',lambda cfg:None)
    for key in ['TIER1_TEAM_ASSIGNMENT','TIER1_TEAM_ORIGINAL','TIER1_ORIGINAL_ASSIGNMENT','TIER1_WINDOWS_ASSIGNMENT']:monkeypatch.setenv(key,'')
    monkeypatch.setattr(sys,'argv',['team_worker','--run','--assignment',str(assignment),'--original','--hours','24','--confirm','AUTHORIZE TEAM WINDOW 24.00H'])
    worker.main()
    assert calls[0][0]==24 and calls[0][1]['worker_entry'].name=='team_worker_entry.py'
    cfg=team.load(runner.FREEZE/'CONFIGURATION.json')
    assert all(m['configuration_template']['harness']['max_steps']==24 for m in cfg['model_profiles'])
    assert all(m['generation_tokens']==8192 for m in cfg['model_profiles'])
