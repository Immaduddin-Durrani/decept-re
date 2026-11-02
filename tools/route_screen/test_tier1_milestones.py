import json
from pathlib import Path
from types import SimpleNamespace
from portable.tier1_windows.milestones import ordered
ROOT=Path(__file__).resolve().parents[2]

def test_nested_schedule_and_disjoint_ownership():
    s=json.loads((ROOT/'portable/tier1_windows/MILESTONES.json').read_bytes())
    prior=set()
    for stage in s['milestones']:
        ids=set(stage['program_ids'])
        assert prior<=ids and len(ids)==stage['programs']
        assert stage['episodes']==30*len(ids)
        prior=ids
    a,b=s['ownership'].values()
    assert len(a['program_ids'])==18 and len(b['program_ids'])==12
    assert not set(a['program_ids'])&set(b['program_ids'])
    assert set(a['program_ids'])|set(b['program_ids'])==prior

def test_order_keeps_every_cell_and_within_program_order():
    s=json.loads((ROOT/'portable/tier1_windows/MILESTONES.json').read_bytes())
    cells=[SimpleNamespace(program_id=p,config_hash=s['config_hash'],n=i) for i,p in enumerate(reversed(s['program_order'])) for _ in range(2)]
    result=ordered(cells)
    assert {id(c) for c in result}=={id(c) for c in cells}
    assert [c.n for c in result if c.program_id==cells[0].program_id]==[cells[0].n]*2

def test_recovery_checkpoint_and_accounting():
    import tier1_emh_milestone_recovery as r
    cp=r.load(r.SOURCE/'CHECKPOINT.json')
    assert cp['step_index']==17 and not cp['submissions']
    assert len(r.workspace(cp))==3077
    a=r.load(r.SOURCE/'API_ACCOUNTING.json')
    assert a['after']['requests']-a['before']['requests']==31
    assert a['episode_unknown_reserved']==286720


def test_shared_backoff_and_original_accounting():
    import time
    import pytest
    from decept_re.llm.local import ModelUnavailable
    from portable.tier1_windows.retry_client import failover_class
    for backup,expected in [('backup',[30,60,120]),(None,[60,60,120])]:
        for failure in [{'http_status':502},{'request_timeout':True},{'empty_response':True},{'incomplete_stream':True},{'http_status':404}]:
            calls=[];sleeps=[]
            class Parent:
                def complete(self,messages,**kw):
                    calls.append((self.key,kw['remaining_tokens']))
                    self.scope_unknown_reserved+=20480
                    self.last_failure=failure
                    raise ModelUnavailable('fixture')
            obj=failover_class(Parent,backup,sleep=sleeps.append)()
            obj.key='primary';obj.scope_unknown_reserved=0;obj.deadline=time.monotonic()+2000
            obj.model=SimpleNamespace(max_context=20480);obj.event=lambda *a,**k:None
            with pytest.raises(ModelUnavailable):
                obj.complete([],seed=17,timeout=1800,remaining_tokens=500000)
            count=1 if failure.get('http_status')==404 else 4
            assert len(calls)==count and obj.scope_unknown_reserved==20480*count
            assert sleeps==([] if count==1 else expected)
            assert [x[1] for x in calls]==[500000-20480*i for i in range(count)]
            assert [x[0] for x in calls]==[('backup' if backup and i%2 else 'primary') for i in range(count)]
            assert obj.key=='primary'
