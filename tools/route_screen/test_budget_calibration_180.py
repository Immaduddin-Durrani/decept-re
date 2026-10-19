"""Offline regressions for prospective wall-time amendment; no API or VM."""
import copy
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path(__file__).parent))
import budget_calibration_180_continuation as recovery
import budget_calibration as old
old.base.dependencies(old.CODE_ROOT)


def material():
    claim=old.base.load(old.HOME/'BUILD_ALLOWANCE.json')
    return old.base.load(Path(claim['owner_output'])/'BUILD_RECORDS.json')


def test_saved_progress_and_unchanged_remaining_campaign():
    _,summary,ledger=recovery.predecessor()
    assert ledger==dict(requests=10,tokens=8260,reasoning=6524,unknown_usage_reserved=61440)
    assert recovery.campaign_limits()['Clean']['seconds']-(summary['elapsed_s']+60)==pytest.approx(429504.203)
    assert 14430-ledger['requests']==14420
    assert 67000000-ledger['tokens']-ledger['unknown_usage_reserved']==66930300


def test_all_models_receive_only_amended_wall_prompt_and_adapter():
    from budget_calibration_180_episode import configuration_for
    plan=recovery.effective_plan(); parent=old.base.sealed_plan(old.PLAN)
    records=material();cells=recovery.effective_cells(plan,records,'Clean')
    assert plan['config_hash']!=parent['config_hash']
    assert plan['phases']['Clean']==dict(parent['phases']['Clean'],seconds=432000)
    assert plan['phases']['Cues']==parent['phases']['Cues'] and plan['programs']==parent['programs']
    for profile,prior in zip(plan['model_profiles'],parent['model_profiles']):
        restored=copy.deepcopy(profile)
        restored['configuration_template']['harness']['max_wall_seconds']=3600
        restored['configuration_template']['harness']['task_prompt']=restored['configuration_template']['harness']['task_prompt'].replace('48 turns, 10800 wall-clock seconds','48 turns, 3600 wall-clock seconds')
        restored['adapter_sha256']=prior['adapter_sha256']
        assert restored==prior
        cell=next(c for c in cells if c.model_id==profile['model_id'])
        cfg=configuration_for(profile,cell)
        assert (cfg.harness.max_wall_seconds,cfg.harness.max_steps,cfg.harness.max_tokens)==(10800,48,1100000)
        assert '48 turns, 10800 wall-clock seconds' in cfg.harness.task_prompt


def test_order_binary_seed_allocation_retained_new_ids():
    plan=recovery.effective_plan();parent=old.base.sealed_plan(old.PLAN);records=material()
    for phase,count in [('Clean',60),('Cues',120)]:
        before=old.cells_for(parent,records,phase);after=recovery.effective_cells(plan,records,phase)
        assert len(after)==count
        for a,b in zip(before,after):
            va=a.model_dump();vb=b.model_dump()
            assert va.pop('config_hash')!=vb.pop('config_hash')
            assert va.pop('episode_id')!=vb.pop('episode_id')
            assert va==vb


def test_no_post_setup_evidence_can_be_replayed(monkeypatch):
    read=recovery.base.load
    def bad(path):
        value=read(path)
        if Path(path)==recovery.PREVIOUS/'SUMMARY.json':
            value=copy.deepcopy(value);value['completed']=1
        return value
    monkeypatch.setattr(recovery.base,'load',bad)
    with pytest.raises(ValueError,match='predecessor'): recovery.predecessor()


def test_vm_cpu_and_lifetime_and_pair_headroom():
    from budget_calibration_180_campaign import BudgetCalibrationCampaign
    c=object.__new__(BudgetCalibrationCampaign)
    c.plan=dict(environment=dict(environment=dict(guest_settings=dict(analysis=dict(vcpus=1)))))
    assert c.settings('analysis')['process_cpu_seconds']==11700
    assert c.plan['environment']['environment']['guest_settings']['analysis']==dict(vcpus=1)
    runtime=(Path(__file__).parent/'budget_calibration_180_runtime.py').read_text()
    assert 'c.need(11730)' in runtime and 'c.need(4530)' not in runtime
    assert 'from budget_calibration_180_episode import configuration_for,make_client' in runtime
    assert 'from budget_calibration_180_campaign import BudgetCalibrationCampaign' in runtime
    assert "review_reuse['reuse_serving']" in runtime
    assert 'wall_near_cap=e[\'wall_s\']>=9720' in runtime
    assert "authorization.get('plan_sha256')!=base.SHA(parent_calibration.PLAN)" in runtime
    campaign=(Path(__file__).parent/'budget_calibration_180_campaign.py').read_text()
    assert 'lifetime=min(11700,' in campaign


def test_actual_agent_can_spend_over_old_hour(monkeypatch):
    import decept_re.harness.agent as agent
    from budget_calibration_180_episode import configuration_for,run_study_episode
    from decept_re.study_v2 import ScriptedClient,ExposureObserver
    from decept_re.llm.local import Completion
    from decept_re.kaggle.paper_protocol import parse_paper
    from decept_re.harness.sandbox import ToolResult
    plan=recovery.effective_plan();cell=recovery.effective_cells(plan,material(),'Clean')[0]
    profile=next(p for p in plan['model_profiles'] if p['model_id']==cell.model_id)
    cfg=configuration_for(profile,cell)
    # Reuse the qualified loop through a fake clock, tool and client.
    clock=[0.0]
    class Sandbox:
        cleanup_seconds=5
        execution_enabled=True
        config=SimpleNamespace(output_head_bytes=8192,output_tail_bytes=4096)
        def shell(self,*a,**kw): return ToolResult('synthetic feedback',0,False)
        def file_reader(self,*a,**kw): return ToolResult('',1,False)
    class Client(ScriptedClient):
        def __init__(self): self.scope_unknown_reserved=0
        def complete(self,*args,**kw):
            clock[0]+=100
            text='{"command":"true","reason":"offline"}'
            return Completion(text,10,10,parse_paper(text),False)
    # Match existing harness clock entry point, if it imports time as a module.
    monkeypatch.setattr(agent.time,'monotonic',lambda:clock[0])
    result,_=run_study_episode(cell,cfg,Sandbox(),SimpleNamespace(),{'c'*64:['fixture-trap']},Client(),ExposureObserver({}),git_sha='0'*40,checkpoint=lambda cp:None,context=None,adapter_hash=profile['adapter_sha256'])
    assert result.execution.steps==48 and result.execution.wall_s>=4800
    assert result.execution.termination_reason=='budget_steps'


def test_campaign_extension_is_wall_only_and_original_authorization_retained():
    limits=recovery.campaign_limits()
    assert limits['Clean']==dict(old.LIMITS['Clean'],seconds=432000)
    assert limits['Cues']==old.LIMITS['Cues']
    assert 20*3+40*1+60*.25+5==120
    runtime=(Path(__file__).parent/'budget_calibration_180_runtime.py').read_text()
    assert "authorization.get('limits')!=parent_calibration.LIMITS[phase]" in runtime
    assert 'LIMITS=campaign_limits()' in runtime
