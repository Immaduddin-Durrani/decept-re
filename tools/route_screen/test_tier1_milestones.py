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
