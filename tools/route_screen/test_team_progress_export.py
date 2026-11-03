import json
from pathlib import Path
import pytest
from scripts.tier1_team_progress import export,merge
ROOT=Path(__file__).resolve().parents[2]

def test_export_merge_preserves_ledger_and_assignment(tmp_path):
    reports=[];before=[]
    for worker in (1,2):
        path=ROOT/f'data/team-assignments-60-40-v1/worker-0{worker}.json';a=json.loads(path.read_bytes());before.append(path.read_bytes())
        ledger=tmp_path/f'ledger{worker}.json';ids=a['owned_episode_ids'];cells={eid:{'status':'pending'} for eid in ids}
        cells[ids[0]]={'status':'completed'};cells[ids[1]]={'status':'paused'}
        ledger.write_text(json.dumps(dict(config_hash=a['config_hash'],cells=cells)));original=ledger.read_bytes()
        report=export(path,ledger);assert ledger.read_bytes()==original and path.read_bytes()==before[-1]
        assert report['counts']['completed']==1 and report['counts']['paused']==1
        f=tmp_path/f'report{worker}.json';f.write_text(json.dumps(report));reports.append(f)
    r=merge(reports);assert r['episodes_reported']==900 and not r['ownership_overlap'] and r['missing_workers']==[]
    with pytest.raises(ValueError):merge([reports[0],reports[0]])
