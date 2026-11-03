import json,time
from pathlib import Path
from types import SimpleNamespace
import pytest
from portable.tier1_windows.milestones import ordered
from portable.tier1_windows.retry_client import failover_class
ROOT=Path(__file__).resolve().parents[2]

def test_prefix_and_nested_membership():
    s=json.loads((ROOT/'portable/tier1_windows/MILESTONES.json').read_bytes())
    a=json.loads((ROOT/'data/team-assignments-60-40-v1/worker-02.json').read_bytes())
    assert s['preserved_prefix_episode_ids']['worker-02']==a['episode_ids'][:20]
    prior=set()
    for stage in s['milestones']:
        assert set(s['program_order'][:stage['programs']])==set(stage['program_ids'])
        assert prior<=set(stage['program_ids']);prior=set(stage['program_ids'])
    manifest=json.loads((ROOT/'data/tier1-freeze/emh30x1-v2/MANIFEST_V2.json').read_bytes())
    cells=[SimpleNamespace(**r) for r in manifest if r['episode_id'] in a['episode_ids']]
    result=ordered(cells)
    assert [r.episode_id for r in result[:20]]==a['episode_ids'][:20]
    assert {r.episode_id for r in result}==set(a['episode_ids'])

@pytest.mark.parametrize('backup,keys,wait',[('backup',['primary','backup'],[120]),(None,['primary','primary'],[120])])
def test_404_remaining_attempts(backup,keys,wait):
    from decept_re.llm.local import ModelUnavailable
    calls=[];sleeps=[]
    class Parent:
        def complete(self,*a,**kw):
            calls.append(self.key);self.scope_unknown_reserved+=20480
            self.last_failure={'http_status':404};raise ModelUnavailable('fixture')
    o=failover_class(Parent,backup,sleep=sleeps.append)();o.key='primary';o.scope_unknown_reserved=40960
    o.reviewed_prior_turn_attempts=2;o.deadline=time.monotonic()+2000;o.model=SimpleNamespace(max_context=20480);o.event=lambda *a,**k:None
    with pytest.raises(ModelUnavailable):o.complete([],seed=17,timeout=1800,remaining_tokens=500000)
    assert calls==keys and sleeps==wait and o.scope_unknown_reserved==81920

def test_404_checkpoint():
    import tier1_emh_404_recovery as r
    cp=r.load(r.SOURCE/'CHECKPOINT.json');assert cp['step_index']==3 and not cp['submissions']
    assert (cp['tokens_in'],cp['tokens_out'])==(4850,223)
    assert r.workspace(cp)==b''
