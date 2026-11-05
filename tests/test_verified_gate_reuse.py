import time
import pytest
from portable.tier1_windows.reuse_verified_gates import without_age,historical_qualification
MAX_AGE=86400

def gate():
 if not VALID_HASH:raise ValueError('changed evidence')
 if time.time()-RECEIPT_TIME>86400:raise ValueError('expired')
 return 'verified'
VALID_HASH=True
RECEIPT_TIME=1

def qualification(config):
 if not config['valid']:raise ValueError('changed evidence')
 if config['age']>MAX_AGE:raise ValueError('expired')
 return dict(passed=True,completed_epoch=1)

def test_reuse_keeps_integrity_checks_and_original_timestamps(monkeypatch):
 with pytest.raises(ValueError,match='expired'):gate()
 check=without_age(gate,{'completed_epoch':1})
 assert check()=='verified' and RECEIPT_TIME==1
 monkeypatch.setitem(check.__globals__,'VALID_HASH',False)
 with pytest.raises(ValueError,match='changed evidence'):check()

def test_historical_serving_receipt_is_not_a_new_pass():
 check=historical_qualification(qualification)
 result=check(dict(valid=True,age=999999))
 assert result['qualification_current'] is False and result['fresh_qualification_waived'] is True and result['completed_epoch']==1
 assert MAX_AGE==86400
 with pytest.raises(ValueError,match='changed evidence'):check(dict(valid=False,age=1))


def test_team_configuration_pins_parent_child_run_folder(monkeypatch):
 import sys
 from pathlib import Path
 from types import SimpleNamespace
 from portable.tier1_windows import team_worker,team_allocation,milestones
 original=milestones.ordered;monkeypatch.setattr(milestones,'ordered',original)
 fake=SimpleNamespace(RUN=Path('data/runs/fixed-parent-folder'))
 monkeypatch.setitem(sys.modules,'tier1_emh_handoff_assigned_run',fake)
 monkeypatch.setenv('EMH_RUN_NAME','previous')
 result=team_worker.configure(team_allocation.load(team_allocation.HOME/'worker-01.json'),True)
 assert result is fake and __import__('os').environ['EMH_RUN_NAME']=='fixed-parent-folder'
