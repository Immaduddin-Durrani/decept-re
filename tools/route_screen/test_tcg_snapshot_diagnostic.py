"""Offline-only diagnostic scope, settings, failure classification and evidence tests."""
from pathlib import Path
import sys
from types import SimpleNamespace
import time
import json
import base64
import pytest
sys.path.insert(0,str(Path(__file__).parent))
import tcg_snapshot_diagnostic as diag


def test_tcg_settings_only_diagnostic_keep_memory_limits_and_java_untouched():
    original=diag.base.sealed_plan(diag.pilot.PLAN)
    c=object.__new__(diag.DiagnosticCampaign);c.plan=original
    before=json.dumps(original,sort_keys=True)
    for role in ['analysis','oracle']:
        actual=c.settings(role);prior=original['environment']['environment']['guest_settings'][role]
        assert actual==dict(prior,accelerator='tcg,thread=single',boot_seconds=600,process_cpu_seconds=2700)
    assert json.dumps(original,sort_keys=True)==before
    assert diag.LIMITS==dict(seconds=2700,export_reserve_seconds=180,boot_seconds=600,command_seconds=240,max_live_vms=1,api_requests=0,model_episodes=0)


def test_snapshot_gate_precedes_heavy_tools_and_no_provider_or_campaign_launch():
    source=Path(diag.__file__).read_text()
    assert source.index("'SNAPSHOT_GATE.json'")<source.index('for name,command in TOOLS[1:]')
    assert 'credential(' not in source and 'NimClient' not in source and 'make_client(' not in source
    assert "HOME=ROOT/'data/tcg-snapshot-diagnostic/v1'" in source
    assert 'offline_network_guard()' in source and 'protected_campaign_unchanged=after==before' in source
    assert "tier1_launched=False,calibration_resumed=False,settings_adopted=False" in source
    assert '-Xint' not in source


def test_bounded_tool_timeout_is_not_called_incompatibility(tmp_path):
    c=SimpleNamespace(out=tmp_path,deadline=time.monotonic()+1000,event=lambda *a,**kw:None)
    guest=SimpleNamespace(cleanup_seconds=5,shell=lambda *a,**kw:SimpleNamespace(output='limited',returncode=-9,timed_out=True))
    with pytest.raises(RuntimeError,match='not proof of incompatibility'):diag.measured(c,guest,'python_solver','test')
    assert json.loads((tmp_path/'python_solver.json').read_text())['timed_out']


def test_partial_evidence_chunks_survive_later_export_failure(tmp_path):
    c=SimpleNamespace(out=tmp_path,deadline=time.monotonic()+200)
    calls=[]
    def shell(command,**kw):
        calls.append(command)
        if len(calls)==1:value=[dict(path='/work/tcg-ghidra.log',size=20000)]
        elif len(calls)==2:value=dict(data=base64.b64encode(b'first evidence').decode())
        else:raise RuntimeError('fixture channel lost')
        return SimpleNamespace(output=json.dumps(value),returncode=0,timed_out=False)
    diag.capture_ghidra(c,SimpleNamespace(shell=shell))
    evidence=tmp_path/'GHIDRA_EVIDENCE'
    assert (evidence/'00-00.bin').read_bytes()==b'first evidence'
    assert json.loads((evidence/'EXPORT_ERROR.json').read_text())['partial_chunks_retained']
    assert json.loads((evidence/'INDEX.json').read_text())[0]['chunks'][0]['bytes']==14


def test_campaign_state_read_only_and_no_zeroed_ledger_written():
    before=diag.protected_state();assert before
    after=diag.protected_state();assert after==before
    source=Path(diag.__file__).read_text()
    assert "base.SAVE(pilot.HOME/" not in source
    assert "base.SAVE(out/'API_LEDGER.json'" not in source


def test_external_network_guard_blocks_before_connect_without_real_network():
    import subprocess
    code="import sys,socket;sys.path.insert(0,%r);from decept_re.kaggle.tier0_preparation import offline_network_guard;offline_network_guard();s=socket.socket();\ntry:s.connect(('192.0.2.1',443))\nexcept PermissionError:print('blocked')\nelse:raise AssertionError('network allowed')"%str(diag.pilot.CODE_ROOT/'src')
    result=subprocess.run([sys.executable,'-B','-c',code],capture_output=True,text=True,timeout=15)
    assert result.returncode==0 and 'blocked' in result.stdout
