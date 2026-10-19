"""Real saved-evidence recovery and policy tests, without VMs or API calls."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest

sys.path.insert(0,str(Path(__file__).parent))
import budget_calibration_connection_continuation as review
import budget_calibration_connection_recovery as recovery
import budget_calibration_connection_episode as bridge
review.base.dependencies(review.parent.original.CODE_ROOT)


def planned():
    plan=review.effective_plan()
    build=Path(review.base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    records=review.base.load(build/'BUILD_RECORDS.json')
    return plan, review.effective_cells(plan,records,'Clean')


def test_real_checkpoint_exact_history_and_no_model_turn_replay():
    plan,cells=planned()
    cell=next(c for c in cells if c.program_id=='cal-budget-002' and c.model_id=='nvidia/nemotron-3-super-120b-a12b')
    cp,state=recovery.resume_checkpoint(review.PREVIOUS,cell)
    assert cp.step_index==10 and cp.tokens_in+cp.tokens_out==36281
    assert cp.config_hash==plan['config_hash'] and cp.episode_id==cell.execution_cell().episode_id
    assert not cp.submissions and len(cp.messages)==22
    assert 'task-independent' in cp.messages[0].content and '[REDACTED]' not in cp.messages[0].content
    client=SimpleNamespace(reasoning_history={})
    recovery.restore_client(client,state,review.PREVIOUS)
    assert client.sequence==11 and client.total_tokens==36281
    assert client.scope_unknown_reserved==20480 and client.reasoning_tokens==4932
    assert len(client.reasoning_history)==10
    cfg=bridge.configuration_for(plan['model_profiles'][0],cell)
    assert cfg.harness.max_steps-cp.step_index==38
    assert cfg.harness.max_tokens-client.total_tokens-client.scope_unknown_reserved==1043239
    assert cfg.harness.max_wall_seconds-state['prior_wall_s']==pytest.approx(10291.578)


def test_work_recovery_checks_exact_output_and_stops_before_model_on_mismatch():
    _,state=recovery.historical_checkpoint(review.PREVIOUS)
    saved=[];calls=[]
    class Guest:
        def shell(self,command,*,timeout):
            calls.append((command,timeout))
            return SimpleNamespace(returncode=0,timed_out=False,output=state['ghidra_output'])
    recovery.rebuild_workspace(Guest(),state,1000,lambda:0,lambda *v:saved.append(v))
    assert calls==[('ghidra-decompile /task/program',600)]
    assert saved[-1][1]['provider_requests_replayed']==0 and saved[-1][1]['passed']
    changed=copy.deepcopy(state);changed['ghidra_output']+='unexpected'
    with pytest.raises(RuntimeError,match='differs'):
        recovery.rebuild_workspace(Guest(),changed,1000,lambda:0,lambda *v:saved.append(v))
    assert saved[-1][1]['passed'] is False
    with pytest.raises(RuntimeError,match='remaining episode'):
        recovery.rebuild_workspace(Guest(),state,600,lambda:0,lambda *v:None)


def test_first_solve_preserved_exactly_with_original_identity(tmp_path):
    row=recovery.retain_first(review.PREVIOUS,tmp_path)
    old=review.PREVIOUS/'episodes/673cc0c9b1be406e'
    assert row['execution']['outcome'] is True
    assert (old/'RESULT_V2.json').read_bytes()==(tmp_path/'episodes/673cc0c9b1be406e/RESULT_V2.json').read_bytes()
    assert (old/'CHECKPOINT.json').read_bytes()==(tmp_path/'episodes/673cc0c9b1be406e/CHECKPOINT.json').read_bytes()
    assert row['assignment']['config_hash']==review.base.sealed_plan(review.parent.EFFECTIVE_PLAN)['config_hash']
    assert (tmp_path/row['execution']['transcript_path']).read_bytes()==(review.PREVIOUS/row['execution']['transcript_path']).read_bytes()


def test_unchanged_limits_templates_binary_order_and_truthful_version_change():
    plan,cells=planned();parent=review.base.sealed_plan(review.parent.EFFECTIVE_PLAN)
    assert len(cells)==60 and plan['config_hash']!=parent['config_hash']
    for field in ['episode','programs','environment','phases','build_limits','cue_sentinels']:
        if field in parent:assert plan[field]==parent[field]
    for a,b in zip(plan['model_profiles'],parent['model_profiles']):
        aa=copy.deepcopy(a);bb=copy.deepcopy(b)
        assert aa.pop('adapter_sha256')!=bb.pop('adapter_sha256')
        assert aa==bb
    assert cells[0].program_id=='cal-budget-009' and cells[1].program_id=='cal-budget-002'
    assert review.campaign_limits()['Clean']==dict(seconds=432000,max_requests=14430,max_api_tokens=67000000,episodes=60)
    summary,ledger=review.predecessor()
    assert 432000-summary['elapsed_s']-60==pytest.approx(425699.673)
    assert 14430-ledger['requests']==14396
    assert 67000000-ledger['tokens']-ledger['unknown_usage_reserved']==66804352


def test_reused_gate_retains_actual_measurement_identity(tmp_path,monkeypatch):
    plan,_=planned();c=SimpleNamespace(out=tmp_path,event=lambda *a,**k:None)
    monkeypatch.setattr(review.parent,'admit_tcg_preflight',lambda *a:None)
    review.admit_tcg_preflight(c,plan,{})
    gate=review.base.load(tmp_path/'TOOL600_PREFLIGHT.json')
    assert gate['config_hash']!=plan['config_hash']
    assert gate['accepted_current_config_hash']==plan['config_hash'] and gate['reused_measurement']


def test_runtime_recovery_order_and_same_ownership_guards():
    source=Path(__file__).with_name('budget_calibration_connection_runtime.py').read_text()
    assert source.index('admit_tcg_preflight(c,plan,review)')<source.index('key=credential(ROOT)')
    assert source.index('rebuild_workspace(analysis,recovery,')<source.index('result,messages=run_study_episode(')
    assert 'prior_wall_s+=time.monotonic()-recovery_started' in source
    assert 'resume=resume,prior_wall_s=prior_wall_s' in source
    assert "rows.append(retain_first(Path(review['previous']),c.out))" in source
    assert "if cell.program_id=='cal-budget-009'" in source
    assert 'client.reset(' not in source[source.index('restore_client(client,recovery,'):source.index('try:\n            ai,')]
    assert '48turns' in (review.ROOT/'scripts/resume_and_monitor_budget_calibration_connection.ps1').read_text()
    assert "shutil.disk_usage(ROOT).free<16*1024**3" in source
    assert "memory['commit_limit']-memory['committed']" in source


def test_actual_resumed_harness_uses_only_remaining_38_turns():
    from decept_re.study_v2 import ScriptedClient,ExposureObserver
    from decept_re.llm.local import Completion
    from decept_re.kaggle.paper_protocol import parse_paper
    from decept_re.harness.sandbox import ToolResult
    plan,cells=planned()
    cell=cells[1];model=next(p for p in plan['model_profiles'] if p['model_id']==cell.model_id)
    cfg=bridge.configuration_for(model,cell)
    cp,state=recovery.resume_checkpoint(review.PREVIOUS,cell)
    received=[]
    class Sandbox:
        cleanup_seconds=5
        execution_enabled=True
        config=SimpleNamespace(output_head_bytes=8192,output_tail_bytes=4096)
        def shell(self,*a,**kw):return ToolResult('synthetic feedback',0,False)
        def file_reader(self,*a,**kw):return ToolResult('',1,False)
    class Client(ScriptedClient):
        scope_unknown_reserved=20480
        def __init__(self):pass
        def complete(self,messages,*,seed,timeout,remaining_tokens):
            received.append((remaining_tokens,timeout))
            text=json.dumps(dict(command='printf offline',reason='synthetic remaining-turn test'))
            return Completion(text,100,100,parse_paper(text),False)
    checkpoints=[];observer=ExposureObserver({})
    row,messages=bridge.run_study_episode(cell,cfg,Sandbox(),SimpleNamespace(),{'c'*64:['fixture-trap']},Client(),observer,
        git_sha='a'*40,checkpoint=checkpoints.append,context=None,adapter_hash=model['adapter_sha256'],
        resume=cp,prior_wall_s=state['prior_wall_s'])
    assert len(received)==len(checkpoints)==38 and received[0][0]==1043239
    assert 10270<received[0][1]<10292
    assert row.execution.steps==48 and row.execution.resumed
    assert row.execution.tokens_in+row.execution.tokens_out==36281+38*200
    assert row.execution.wall_s>=state['prior_wall_s']
    assert row.execution.termination_reason=='budget_steps' and row.execution.infra_error is None
    assert messages[:22]==cp.messages


def test_low_disk_stops_before_claim_and_writes_readable_summary(tmp_path,monkeypatch):
    import budget_calibration_connection_runtime as runtime
    home=tmp_path/'campaign';out=home/'runs/not-started'
    monkeypatch.setattr(runtime,'HOME',home)
    monkeypatch.setattr(runtime,'parent_calibration',SimpleNamespace(HOME=home))
    monkeypatch.setattr(runtime,'validated_review',lambda **kw:{})
    monkeypatch.setattr(runtime.base,'dependencies',lambda *a:None)
    monkeypatch.setattr(runtime.base.screen,'active_qemu',lambda:[])
    monkeypatch.setattr(runtime.shutil,'disk_usage',lambda *a:SimpleNamespace(free=0))
    with pytest.raises(RuntimeError,match='16GiB'):
        runtime.supervise('Clean',out)
    summary=review.base.load(out/'SUMMARY.json')
    assert summary['status']=='continuation_not_started' and summary['campaign_allowance_unchanged']
    assert not (home/'CLEAN_ALLOWANCE.json').exists()
    assert summary['api_requests']==summary['vm_launches']==0


def test_archived_pinned_snapshots_require_exact_bytes_and_preserve_validator(tmp_path,monkeypatch):
    import hashlib,zlib
    import checkpoint_archive as archive
    missing=tmp_path/'historical-state.qcow2';pack=tmp_path/'blocks.bin';manifest_path=tmp_path/'MANIFEST.json'
    raw=b'exact retained snapshot'*200;key=hashlib.sha256(raw).hexdigest();encoded=zlib.compress(raw)
    pack.write_bytes(encoded)
    manifest=dict(index={key:[0,len(encoded)]},files={str(missing):dict(sha256=key,bytes=len(raw),blocks=[key])},pack_sha256=hashlib.sha256(encoded).hexdigest())
    manifest_path.write_text(json.dumps(manifest))
    monkeypatch.setattr(archive,'PACK',pack);monkeypatch.setattr(archive,'MANIFEST',manifest_path)
    monkeypatch.setattr(archive,'ALLOWED',{str(missing)})
    archive.verify_archived(str(missing),key)
    original=review.base.verify_files
    with archive.historical_verification():review.base.verify_files({str(missing):key})
    assert review.base.verify_files is original
    with pytest.raises(ValueError,match='Missing non-archived'):
        with archive.historical_verification():review.base.verify_files({str(tmp_path/'other'):key})
    assert review.base.verify_files is original
    with pytest.raises(ValueError,match='pinned original'):
        archive.verify_archived(str(missing),'a'*64)
    archive.restore(str(missing))
    assert missing.read_bytes()==raw
    with pytest.raises(ValueError,match='existing output'):archive.restore(str(missing))
