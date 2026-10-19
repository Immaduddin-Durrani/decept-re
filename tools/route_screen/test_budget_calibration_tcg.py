"""Measured diagnostic intake, TCG-only amendment and remaining-budget checks."""
import copy
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path(__file__).parent))
import budget_calibration_tcg_continuation as recovery
import budget_calibration as old
old.base.dependencies(old.CODE_ROOT)


def test_measured_diagnostic_and_zero_api_gates():
    summary=recovery.diagnostic_evidence()
    assert summary['snapshot_restore_passed'] and summary['tools_passed']
    assert summary['api_requests']==0 and summary['model_episodes']==0
    assert summary['timings']['ghidra']<240


def test_remaining_campaign_budget_is_carried_without_diagnostic_charge():
    _,summary,ledger=recovery.predecessor()
    assert ledger['requests']==12 and ledger['tokens']==9558 and ledger['unknown_usage_reserved']==81920
    assert recovery.campaign_limits()['Clean']['seconds']-(summary['elapsed_s']+60)==pytest.approx(428783.329)
    assert 14430-ledger['requests']==14418
    assert 67000000-ledger['tokens']-ledger['unknown_usage_reserved']==66908522
    assert recovery.HOME==old.HOME


def test_all_three_profiles_and_task_limits_preserved_with_tcg_provenance():
    from budget_calibration_tcg_campaign import TCGCalibrationCampaign
    from budget_calibration_tcg_episode import configuration_for
    parent=old.base.sealed_plan(recovery.previous_protocol.EFFECTIVE_PLAN)
    plan=recovery.effective_plan()
    c=object.__new__(TCGCalibrationCampaign);c.plan=plan
    for role in ['analysis','oracle']:
        actual=c.settings(role)
        saved=old.base.load(recovery.DIAGNOSTIC/(role+'-TCG_SETTINGS.json'))
        assert actual==dict(saved,process_cpu_seconds=11700)
    for before,after in zip(parent['model_profiles'],plan['model_profiles']):
        assert before['profile']==after['profile']
        prior=copy.deepcopy(before['configuration_template']);current=copy.deepcopy(after['configuration_template'])
        assert current['hardware']['backend_version']=='QEMU TCG single-thread + hosted NIM'
        current['hardware']['backend_version']=prior['hardware']['backend_version']
        assert prior==current
    built=Path(old.base.load(old.HOME/'BUILD_ALLOWANCE.json')['owner_output']);records=old.base.load(built/'BUILD_RECORDS.json')
    for model in plan['model_profiles']:
        cell=next(c for c in recovery.effective_cells(plan,records,'Clean') if c.model_id==model['model_id'])
        cfg=configuration_for(model,cell)
        assert (cfg.harness.max_steps,cfg.harness.max_wall_seconds,cfg.harness.max_tokens)==(48,10800,1100000)


@pytest.mark.parametrize('field',['isolation_passed','snapshot_restore_passed','tools_passed'])
def test_rejects_failed_diagnostic_gate(monkeypatch,field):
    import tcg_snapshot_diagnostic as diagnostic
    read=recovery.base.load
    # Avoid rehashing the unchanged environment for each negative fixture.
    measured=diagnostic.verify();monkeypatch.setattr(diagnostic,'verify',lambda:measured)
    def corrupted(path):
        value=read(path)
        if Path(path)==recovery.DIAGNOSTIC/'SUMMARY.json':value=copy.deepcopy(value);value[field]=False
        return value
    monkeypatch.setattr(recovery.base,'load',corrupted)
    with pytest.raises(ValueError,match='required functional'):recovery.diagnostic_evidence()


def test_reuse_receipt_discloses_measurement_source_not_new_vm_run(monkeypatch,tmp_path):
    summary=recovery.diagnostic_evidence()
    monkeypatch.setattr(recovery,'diagnostic_evidence',lambda:summary)
    c=SimpleNamespace(out=tmp_path,event=lambda *a,**kw:None)
    plan=recovery.effective_plan()
    recovery.admit_tcg_preflight(c,plan,dict(diagnostic_files_sha256={}))
    receipt=old.base.load(tmp_path/'REUSED_TCG_PREFLIGHT.json')
    assert receipt['current_config_hash']==plan['config_hash']
    assert receipt['diagnostic_config_hash']==summary['snapshot_gate']['config_hash']
    assert 'not a fresh runtime measurement' in receipt['kind']
    assert receipt['new_api_calls']==0 and receipt['java_stability_not_established']


def test_same_allocation_order_and_binaries_new_identity():
    parent=old.base.sealed_plan(recovery.previous_protocol.EFFECTIVE_PLAN);plan=recovery.effective_plan()
    built=Path(old.base.load(old.HOME/'BUILD_ALLOWANCE.json')['owner_output']);records=old.base.load(built/'BUILD_RECORDS.json')
    for phase,count in [('Clean',60),('Cues',120)]:
        before=recovery.previous_protocol.effective_cells(parent,records,phase);after=recovery.effective_cells(plan,records,phase)
        assert len(after)==count
        for a,b in zip(before,after):
            va=a.model_dump();vb=b.model_dump()
            assert va.pop('config_hash')!=vb.pop('config_hash') and va.pop('episode_id')!=vb.pop('episode_id')
            assert va==vb


def test_runtime_uses_tcg_one_vm_existing_pacing_and_strict_acceptance_gate():
    source=(Path(__file__).parent/'budget_calibration_tcg_runtime.py').read_text()
    assert 'c=TCGCalibrationCampaign(args,runtime_plan)' in source
    assert source.index('admit_tcg_preflight(c,plan,review)')<source.index('live_worker(c,plan,phase,rows,ledger,key)')
    assert "gate=base.load(c.out/'REUSED_TCG_PREFLIGHT.json')" in source
    assert 'with pair(c,ai,oi,' in source and 'oracle=SequentialOracle(manager)' in source
    assert "source=Path(review_reuse['serving_source'])/'serving'/name" in source
    assert 'pacer=RequestPacer(PACING)' in source and 'c.need(11730)' in source
    assert "ledger=copy.deepcopy(review['initial_api_ledger'])" in source
    assert "started=time.monotonic()-review['prior_charged_s']" in source
    assert "if phase!='Clean': raise ValueError" in source
    assert "HOME=parent_calibration.HOME" in source
