"""No API/VM tests: authorization, ledger, claims, reconciliation, stop reasons."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path(__file__).parent))
import tier1_campaign as t

POLICY=Path(__file__).parents[2]/'configs/experiment/tier1_calibrated_v3_policy.json'
HASH='b'*64


@pytest.fixture
def config():
    c=json.loads(POLICY.read_bytes());c['config_hash']=HASH;return c


@pytest.fixture
def cells():
    return [dict(episode_id=f'{i:016x}',config_hash=HASH,model_id=['glm','nemo','stepfun-ai/step-5-preview'][i%3],program_id='p',cue='c',level='l') for i in range(900)]


def auth(c,tmp_path,number=1,**over):
    ids=c.slice_ids(number)
    value=dict(authorized=True,authorized_by='user',config_hash=HASH,slice=number,assignment_ids=ids,
        seconds=124200,requests=1944,tokens=11491520,output=str(tmp_path/f'run{number}'))
    value.update(over);return value


def make(tmp_path,config,cells):
    return t.Campaign(tmp_path/'home',config,cells)


class Fake:
    """Runner persisting results like the real runner; accounting is cumulative."""
    def __init__(self,out,outcomes=None,fail_at=None,persist_then_fail=None,steps=5):
        self.out=Path(out);self.n=0;self.ledger=dict(requests=0,tokens=0,unknown_usage_reserved=0)
        self.outcomes=outcomes or {};self.fail_at=fail_at;self.persist_then_fail=persist_then_fail;self.steps=steps
    def accounting(self):return dict(self.ledger)
    def __call__(self,cell,authorization,limits):
        assert authorization['authorized'] and cell['episode_id'] in authorization['assignment_ids']
        self.n+=1;self.ledger['requests']+=10;self.ledger['tokens']+=1000;self.ledger['unknown_usage_reserved']+=100
        if self.fail_at==self.n:raise RuntimeError('simulated crash')
        na=self.outcomes.get(self.n)=='na'
        row=dict(assignment=dict(episode_id=cell['episode_id']),execution=dict(outcome=None if na else True,
            infra_error='x' if na else None,termination_reason='infra_error' if na else 'submitted_correct',steps=0 if na else self.steps,wall_s=100,tokens_in=10,tokens_out=5))
        self.out.mkdir(parents=True,exist_ok=True)
        with (self.out/'RESULTS_V2.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
        if self.persist_then_fail==self.n:raise RuntimeError('na after persist')
        return SimpleNamespace(model_dump=lambda mode=None,row=row:row)


def clock():
    state=[0.0]
    def tick():state[0]+=100.0;return state[0]
    return tick


def run(c,a,tmp_path,fake,events=None,**kw):
    return c.run_slice(a,output=a['output'],runner=fake,accounting=fake.accounting,event=lambda *x,**y:(events if events is not None else []).append((x,y)),clock=clock(),**kw)


def test_freeze_alone_authorizes_nothing_and_authorization_is_validated(config,cells,tmp_path):
    c=make(tmp_path,config,cells)
    for bad in [dict(authorized=False),dict(authorized_by='codex'),dict(config_hash='a'*64),dict(assignment_ids=['x']),
                dict(seconds=0),dict(seconds=124201),dict(requests=1945),dict(tokens=11491521),dict(output=str(tmp_path/'elsewhere'))]:
        with pytest.raises(ValueError):c.validate_authorization(auth(c,tmp_path,**bad),output=tmp_path/'run1')
    a=auth(c,tmp_path);del a['authorized']
    with pytest.raises(ValueError):c.validate_authorization(a,output=tmp_path/'run1')
    assert c.ledger['authorized']==t.zero()


def test_runs_whole_slice_with_atomic_progress_and_conservative_charges(config,cells,tmp_path):
    c=make(tmp_path,config,cells);a=auth(c,tmp_path);fake=Fake(a['output']);events=[]
    progress=run(c,a,tmp_path,fake,events)
    assert progress['stop_reason']=='slice_complete' and progress['completed']==10
    ledger=t.load(tmp_path/'home/CAMPAIGN_LEDGER.json')
    assert sum(r['status']==t.COMPLETED for r in ledger['assignments'].values())==10
    assert ledger['slices']['slice-001']['spent']['requests']==100 and ledger['spent']['unknown_reserved']==1000
    assert [e[0][0] for e in events].count('ASSIGNMENT_CLAIMED')==10 and not list((tmp_path/'home').rglob('*.part'))
    seed=c.initial_ledger('slice-001');assert seed['requests']==100 and seed['tokens']==10000 and seed['unknown_usage_reserved']==1000
    # Re-running completed work never replays anything.
    again=Fake(a['output']);assert run(c,a,tmp_path,again)['stop_reason']=='slice_complete' and again.n==0


def test_insufficient_allowance_stops_before_starting_an_episode(config,cells,tmp_path):
    c=make(tmp_path,config,cells);a=auth(c,tmp_path,seconds=t.EPISODE_SECONDS+t.EXPORT_RESERVE+50)
    fake=Fake(a['output']);p=run(c,a,tmp_path,fake)
    assert p['stop_reason']=='insufficient_slice_seconds' and fake.n==1
    for field,reason in [('requests','insufficient_slice_requests'),('tokens','insufficient_slice_tokens')]:
        d=make(tmp_path/field,config,cells);b=auth(d,tmp_path/field,**{field:{'requests':t.PER_EPISODE_ATTEMPTS-1,'tokens':t.PER_EPISODE_TOKENS-1}[field]})
        f=Fake(b['output']);assert run(d,b,tmp_path/field,f)['stop_reason']==reason and f.n==0


def test_crash_without_result_is_retained_for_review_and_never_replayed(config,cells,tmp_path):
    c=make(tmp_path,config,cells);a=auth(c,tmp_path);fake=Fake(a['output'],fail_at=3)
    p=run(c,a,tmp_path,fake)
    assert p['stop_reason']=='runner_exception_halt' and fake.n==3
    victim=c.slice_ids(1)[2];assert c.ledger['assignments'][victim]['status']==t.INTERRUPTED
    # A restarted supervisor refuses to continue until a reviewed disposition exists.
    c2=make(tmp_path,config,cells);fresh=Fake(a['output'])
    assert run(c2,a,tmp_path,fresh)['stop_reason']=='unknown_interruption_halt' and fresh.n==0
    c2.review_interruption(victim,reviewer='user',seconds=500,requests=10,tokens=2000,note='reviewed')
    p=run(c2,a,tmp_path,fresh)
    assert p['stop_reason']=='slice_complete' and fresh.n==7          # slots 4..10 only
    assert c2.ledger['assignments'][victim]['status']==t.REVIEWED and p['completed']==10


def test_infrastructure_na_halts_with_row_retained(config,cells,tmp_path):
    c=make(tmp_path,config,cells);a=auth(c,tmp_path)
    p=run(c,a,tmp_path,Fake(a['output'],outcomes={2:'na'}))
    assert p['stop_reason']=='infrastructure_na_halt' and p['completed']==2
    assert c.ledger['assignments'][c.slice_ids(1)[1]]['status']==t.COMPLETED_NA
    p=run(c,a,tmp_path,Fake(a['output'],persist_then_fail=1))      # runner raises AFTER persisting an NA row
    assert p['stop_reason']=='infrastructure_na_halt'


def test_reconciliation_after_supervisor_crash(config,cells,tmp_path):
    c=make(tmp_path,config,cells);a=auth(c,tmp_path);key,_=c.open_slice(a,output=a['output'])
    ids=c.slice_ids(1)
    # id0: result persisted but ledger still says claimed; id1: claimed with nothing persisted.
    c.ledger['assignments'][ids[0]]=dict(slice=key,status=t.CLAIMED);c.ledger['assignments'][ids[1]]=dict(slice=key,status=t.CLAIMED)
    out=Path(a['output']);out.mkdir(parents=True)
    (out/'RESULTS_V2.jsonl').write_text(json.dumps(dict(assignment=dict(episode_id=ids[0]),execution=dict(outcome=False,infra_error=None,
        termination_reason='budget_steps',steps=48,wall_s=9,tokens_in=1,tokens_out=1)))+'\n')
    assert c.reconcile()==[ids[1]]
    done=c.ledger['assignments'][ids[0]]
    assert done['status']==t.COMPLETED and done['charged']['conservative_cap_charge'] is True
    assert c.ledger['assignments'][ids[1]]['status']==t.INTERRUPTED


def test_cumulative_authorization_cannot_exceed_frozen_aggregate_and_reuse_needs_same_record(config,cells,tmp_path):
    c=make(tmp_path,config,cells);a=auth(c,tmp_path);c.open_slice(a,output=a['output'])
    with pytest.raises(ValueError):c.validate_authorization(auth(c,tmp_path,seconds=100000),output=a['output'])
    small=copy.deepcopy(config);small['aggregate_limits']['max_transport_attempts']=2000
    d=make(tmp_path/'agg',small,cells);d.open_slice(auth(d,tmp_path/'agg'),output=tmp_path/'agg'/'run1')
    with pytest.raises(ValueError,match='aggregate'):d.validate_authorization(auth(d,tmp_path/'agg',number=2),output=tmp_path/'agg'/'run2')
    other=make(tmp_path/'x',config,cells)
    with pytest.raises(ValueError):other.validate_authorization(auth(other,tmp_path/'x',number=91),output=tmp_path/'x'/'run91')


def test_ledger_never_reused_for_another_configuration_and_lock_is_exclusive(config,cells,tmp_path):
    make(tmp_path,config,cells)
    other=copy.deepcopy(config);other['config_hash']='c'*64
    with pytest.raises(ValueError):t.Campaign(tmp_path/'home',other,[dict(c,config_hash='c'*64) for c in cells])
    with t.exclusive_lock(tmp_path/'ACTIVE.lock'):
        with pytest.raises(RuntimeError):
            with t.exclusive_lock(tmp_path/'ACTIVE.lock'):pass
    with t.exclusive_lock(tmp_path/'ACTIVE.lock'):pass


def test_stop_request_preserves_progress(config,cells,tmp_path):
    c=make(tmp_path,config,cells);a=auth(c,tmp_path);fake=Fake(a['output']);calls=[]
    p=run(c,a,tmp_path,fake,stop=lambda:len(calls.append(1) or calls)>3)
    assert p['stop_reason']=='stop_requested' and fake.n==3


def test_settle_charges_unbilled_overhead_once(config,cells,tmp_path):
    c=make(tmp_path,config,cells);a=auth(c,tmp_path);fake=Fake(a['output']);run(c,a,tmp_path,fake)
    spent=c.ledger['slices']['slice-001']['spent'];base_s=spent['seconds']
    ledger=dict(requests=spent['requests']+24,tokens=spent['tokens']+5000,unknown_usage_reserved=spent['unknown_reserved']+300)
    d=c.settle('slice-001',ledger=ledger,launch_seconds=base_s+900,seconds_before=0)
    assert d==dict(requests=24,tokens=5000,unknown=300,seconds=900)
    assert c.settle('slice-001',ledger=ledger,launch_seconds=base_s+900,seconds_before=0)==dict(requests=0,tokens=0,unknown=0,seconds=0.0)


def test_step5_last_order_migration_keeps_records_and_releases_unused_authorization(config,cells,tmp_path):
    c=make(tmp_path,config,cells);a=auth(c,tmp_path)                       # legacy manifest order: slice 1 mixes all three models
    assert any(x['model_id'].endswith('step-5-preview') for x in c.exec_cells[:10])
    p=run(c,a,tmp_path,Fake(a['output'],outcomes={3:'na'}))                  # 3rd assignment is a Step5 cell -> infrastructure NA
    assert p['stop_reason']=='infrastructure_na_halt'
    na_id=c.slice_ids(1)[2]
    before=dict(c.ledger['spent']);authorized_before=dict(c.ledger['authorized'])
    c.migrate_order(t.ORDER_STEP5_LAST,reviewer='user',note='n',renames={a['output']:str(tmp_path/'legacy-run')})
    assert c.ledger['slices']=={} and 'legacy-slice-001' in c.ledger['legacy_slices'] and c.ledger['spent']==before
    assert c.ledger['assignments'][na_id]['slice']=='legacy-slice-001' and c.ledger['assignments'][na_id]['status']==t.COMPLETED_NA
    assert c.ledger['authorized']['seconds']<authorized_before['seconds']          # unused part released, spent part kept
    first600=[x for i in range(1,61) for x in c.slice_ids(i)];last300=[x for i in range(61,91) for x in c.slice_ids(i)]
    models={x['episode_id']:x['model_id'] for x in cells}
    assert not any(models[i].endswith('step-5-preview') for i in first600) and all(models[i].endswith('step-5-preview') for i in last300)
    assert sorted(first600+last300)==sorted(models)                              # same 900 assignments, only reordered
    again=make(tmp_path,config,cells)                                             # relaunch keeps the stored order
    assert again.ledger['order']==t.ORDER_STEP5_LAST and again.slice_ids(1)==c.slice_ids(1)
    with pytest.raises(ValueError):c.migrate_order(t.ORDER_STEP5_LAST,reviewer='u',note='',renames={})
    b=auth(c,tmp_path,output=str(tmp_path/'new1'));fake=Fake(b['output'])
    p=run(c,b,tmp_path,fake);assert p['stop_reason']=='slice_complete' and p['completed']==10 and fake.n==8   # 2 were already done in the legacy slice: never replayed


def test_original_order_can_be_restored_with_unique_legacy_keys_and_no_replay(config,cells,tmp_path):
    c=make(tmp_path,config,cells);a=auth(c,tmp_path);original=c.slice_ids(1)
    run(c,a,tmp_path,Fake(a['output']))
    c.migrate_order(t.ORDER_STEP5_LAST,reviewer='u',note='',renames={a['output']:str(tmp_path/'legacy-run')})
    b=auth(c,tmp_path,output=str(tmp_path/'mid'));fake=Fake(b['output']);run(c,b,tmp_path,fake)         # slice 1 of the Step5-last order, partly charged
    c.migrate_order(t.ORDER_MANIFEST,reviewer='u',note='',renames={b['output']:str(tmp_path/'legacy2-run')})
    assert c.ledger['order']==t.ORDER_MANIFEST and c.ledger['slices']=={}
    assert {'legacy-slice-001','legacy2-slice-001'}<=set(c.ledger['legacy_slices']) and c.slice_ids(1)==original
    with pytest.raises(ValueError):c.migrate_order(t.ORDER_MANIFEST,reviewer='u',note='',renames={})
    assert t.Campaign(tmp_path/'h',config,cells).ledger['order']==t.ORDER_MANIFEST


def test_new_ledger_can_start_with_step5_last_and_order_cannot_silently_change(config,cells,tmp_path):
    c=t.Campaign(tmp_path/'h',config,cells,order=t.ORDER_STEP5_LAST)
    assert c.ledger['order']['name']=='models_last'
    with pytest.raises(ValueError):t.Campaign(tmp_path/'h',config,cells,order=t.ORDER_MANIFEST)
    assert t.Campaign(tmp_path/'h',config,cells).ledger['order']==t.ORDER_STEP5_LAST


def test_zero_turn_na_can_be_reopened_once_archived_then_rerun_with_history_and_attempt_cap(config,cells,tmp_path):
    c=t.Campaign(tmp_path/'h',config,cells,order=t.ORDER_STEP5_LAST)
    step5_slice=61;ids=c.slice_ids(step5_slice);a=auth(c,tmp_path,number=step5_slice)
    p=run(c,a,tmp_path,Fake(a['output'],outcomes={1:'na'}))
    assert p['stop_reason']=='infrastructure_na_halt'
    victim=ids[0];spent_before=dict(c.ledger['spent'])
    with pytest.raises(ValueError):c.reopen_zero_turn(victim,reviewer='u',note='',zero_turn_verified=False,archive='x')
    c.reopen_zero_turn(victim,reviewer='u',note='stalled provider',zero_turn_verified=True,archive=str(tmp_path/'arch'))
    assert c.ledger['spent']==spent_before and len(c.ledger['assignments'][victim]['attempts'])==1
    # Until the evidence archive step is finished the slice refuses to run it.
    assert run(c,a,tmp_path,Fake(a['output']))['stop_reason']=='review_required'
    c.finish_archive(victim)
    fake=Fake(a['output']);p=run(c,a,tmp_path,fake)
    assert p['stop_reason']=='slice_complete' and fake.n==10
    r=c.ledger['assignments'][victim]
    assert r['status']==t.COMPLETED and len(r['attempts'])==1 and r['attempts'][0]['status']==t.COMPLETED_NA
    for second in range(2):                                                         # attempt cap is MAX_ATTEMPTS in total
        r=c.ledger['assignments'][victim];r.update(status=t.COMPLETED_NA,termination='infra_error',steps=0)
        if second==0:c.reopen_zero_turn(victim,reviewer='u',note='again',zero_turn_verified=True,archive='y');c.finish_archive(victim);c.ledger['assignments'][victim].update(status=t.COMPLETED_NA,termination='infra_error',steps=0)
    with pytest.raises(ValueError,match='cap'):c.reopen_zero_turn(victim,reviewer='u',note='third',zero_turn_verified=True,archive='z')


def test_prestart_harness_fault_can_be_reopened_without_using_up_an_attempt(config,cells,tmp_path):
    c=t.Campaign(tmp_path/'h',config,cells,order=t.ORDER_STEP5_LAST)
    n=61;ids=c.slice_ids(n);a=auth(c,tmp_path,number=n)
    run(c,a,tmp_path,Fake(a['output'],outcomes={1:'na'}))
    victim=ids[0]
    c.reopen_zero_turn(victim,reviewer='u',note='stall',zero_turn_verified=True,archive='a1');c.finish_archive(victim)
    r=c.ledger['assignments'][victim];r.update(status=t.INTERRUPTED,error='ValueError: Do not overwrite existing VM state')
    with pytest.raises(ValueError):c.reopen_zero_turn(victim,reviewer='u',note='',zero_turn_verified=True,archive='x')   # needs the explicit harness flag
    c.reopen_zero_turn(victim,reviewer='u',note='leftover VM state',zero_turn_verified=True,archive='a2',harness_fault=True);c.finish_archive(victim)
    r=c.ledger['assignments'][victim]
    assert r['status']==t.PENDING_RETRY and [x.get('harness_fault') for x in r['attempts']]==[None,True]
    r.update(status=t.COMPLETED_NA,termination='infra_error',steps=0)
    c.reopen_zero_turn(victim,reviewer='u',note='second real stall',zero_turn_verified=True,archive='a3');c.finish_archive(victim)   # the fault did not count
    c.ledger['assignments'][victim].update(status=t.COMPLETED_NA,termination='infra_error',steps=0)
    with pytest.raises(ValueError,match='cap'):c.reopen_zero_turn(victim,reviewer='u',note='third real',zero_turn_verified=True,archive='a4')


def test_storage_prune_records_then_removes_only_big_images(tmp_path):
    import tier1_storage as st
    root=tmp_path/'run';root.mkdir();big=root/'ep-analysis-state.qcow2';big.write_bytes(b'x'*2048);small=root/'RESULT.json';small.write_text('{}')
    other=root/'notes.qcow2';other.write_bytes(b'y'*10)
    m=tmp_path/'PRUNE.jsonl'
    r=st.prune_images(root,manifest=m,reason='t',min_bytes=1024)
    assert r==dict(files=1,bytes=2048) and not big.exists() and small.exists() and other.exists()
    row=__import__('json').loads(m.read_text().splitlines()[0])
    assert row['bytes']==2048 and len(row['sha256'])==64 and row['reason']=='t'
    (root/'ep-oracle-state.qcow2').write_bytes(b'z'*4096);arch=tmp_path/'arch'
    out=st.archive_episode_vm_files(root,'ep',arch,min_bytes=1024)
    assert out['pruned']['files']==1 and not list(root.glob('ep-*.qcow2')) and (arch/'VM_STATE_PRUNED.jsonl').exists()


def test_non_zero_turn_or_other_failures_cannot_be_reopened(config,cells,tmp_path):
    c=make(tmp_path,config,cells);a=auth(c,tmp_path);run(c,a,tmp_path,Fake(a['output']))
    done=c.slice_ids(1)[0]
    with pytest.raises(ValueError):c.reopen_zero_turn(done,reviewer='u',note='',zero_turn_verified=True,archive='x')
