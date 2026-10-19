"""Host/guest command-cap delivery and preserved allowance; no VM/API tests."""
import copy
import gzip
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path(__file__).parent))
import budget_calibration_tool600_continuation as recovery
import budget_calibration as old
import tool600_guest as bridge
import screen_composition as composition
old.base.dependencies(old.CODE_ROOT)


def test_actual_canonical_profiles_change_only_command_seconds(tmp_path,monkeypatch):
    for role in ['analysis','oracle']:
        meta=old.base.load(old.BASE_METADATA/f'BASE-{role}.json')
        payload,spec=bridge.overlay_for(meta)
        assert spec['amended']==dict(spec['original'],command_seconds=600)
        path=tmp_path/(role+'.gz');path.write_bytes(payload)
        parsed=composition.scan(path,captures=('profile.json',))
        assert set(parsed['inventory'])=={'profile.json'}
        assert json.loads(parsed['captured']['profile.json'])==spec['amended']
        for field in ['mode','uid','gid','nlink','mtime','rdev']:
            assert parsed['inventory']['profile.json'][field]==meta['inventory']['profile.json'][field]
        assert hashlib.sha256(payload).hexdigest()==spec['payload_sha256']
        import decept_re.harness.sandbox as module
        from pathlib import PurePosixPath
        # The real guest runs Linux. Validate its POSIX paths with the actual
        # SandboxConfig/command builder, without launching Linux code on Windows.
        with monkeypatch.context() as m:
            m.setattr(module,'Path',PurePosixPath)
            config=module.SandboxConfig(**json.loads(parsed['captured']['profile.json']))
            sandbox=module.LinuxSandbox(config,'/episode/target',execution_enabled=True);sandbox.work=PurePosixPath('/work-fixture')
            command=sandbox.command(['/bin/true'])
        assert '--cpu=600' in command and '--unshare-all' in command and '--as=2147483648' in command


def test_actual_host_rpc_clips_to600_and_remaining_episode_time():
    from decept_re.harness.vm import VmSandbox
    profile=SimpleNamespace(command_seconds=600,command_max_bytes=16384,output_head_bytes=8192,output_tail_bytes=4096)
    sent=[]
    guest=VmSandbox(profile,[],execution_enabled=True)
    guest.channel=SimpleNamespace(settimeout=lambda value:None,sendall=lambda raw:sent.append(json.loads(raw)))
    guest._receive=lambda deadline:dict(id=guest.sequence,result=dict(output='ok',returncode=0,timed_out=False))
    guest.shell('true',timeout=1000)
    assert sent[-1]['timeout']==600
    guest.shell('true',timeout=120)
    assert sent[-1]['timeout']==115


def test_canonical_profile_tampering_rejected(monkeypatch):
    meta=old.base.load(old.BASE_METADATA/'BASE-analysis.json')
    monkeypatch.setattr(composition,'boot_metadata',lambda path:{'profile.json':b'{"command_seconds":600}'})
    with pytest.raises(ValueError,match='Canonical guest profile changed'):bridge.overlay_for(meta)


def test_all_models_host_guest_and_episode_budget_scope():
    parent=old.base.sealed_plan(recovery.previous_protocol.EFFECTIVE_PLAN);plan=recovery.effective_plan()
    c=object.__new__(bridge.Tool600Campaign);c.plan=plan
    for role in ['analysis','oracle']:
        assert c.settings(role)==dict(parent['environment']['environment']['guest_settings'][role],command_seconds=600)
        assert plan['tool_cap_amendment']['guest_overlays'][role]['new_limit']==600
    for prior,model in zip(parent['model_profiles'],plan['model_profiles']):
        assert model['profile']==prior['profile']
        before=copy.deepcopy(prior['configuration_template']);after=copy.deepcopy(model['configuration_template'])
        assert 'Tool execution cap: 600 seconds' in after['harness']['task_prompt']
        after['harness']['task_prompt']=before['harness']['task_prompt']
        assert after==before
    assert plan['episode']['command_seconds']==600
    assert plan['phases']==parent['phases'] and plan['programs']==parent['programs']


def test_user_stop_preserves_spending_and_remaining_allowance():
    _,summary,ledger=recovery.predecessor()
    assert ledger['requests']==14 and ledger['tokens']==12270 and ledger['unknown_usage_reserved']==81920
    assert recovery.campaign_limits()['Clean']['seconds']-(summary['elapsed_s']+60)==pytest.approx(428299.345)
    assert 14430-ledger['requests']==14416
    assert 67000000-ledger['tokens']-ledger['unknown_usage_reserved']==66905810
    assert summary['completed']==0 and summary['cleanup_passed']


def test_image_appends_sealed_profile_without_changing_base_or_binary(monkeypatch,tmp_path):
    meta=old.base.load(old.BASE_METADATA/'BASE-analysis.json');payload,spec=bridge.overlay_for(meta)
    overlay=tmp_path/'profile.gz';overlay.write_bytes(payload);spec['path']=str(overlay)
    image=tmp_path/'image.gz';image.write_bytes(b'existing-base-and-binary')
    def original(self,role,binary,name):return image,1,dict(unpacked=10)
    monkeypatch.setattr(bridge.TCGCalibrationCampaign,'candidate_image',original)
    c=object.__new__(bridge.Tool600Campaign);c.out=tmp_path
    plan=recovery.effective_plan();plan['tool_cap_amendment']['guest_overlays']['analysis']=spec;c.plan=plan
    target,_,_=c.candidate_image('analysis',b'ELF','case')
    assert target.read_bytes()==b'existing-base-and-binary'+payload
    assert old.base.load(tmp_path/'case-TOOL_CAP.json')['guest_command_seconds']==600


def test_new_live_gate_precedes_any_model_calls_and_requires_current_config():
    source=(Path(__file__).parent/'budget_calibration_tool600_runtime.py').read_text()
    assert source.index('live_preflight(c,built,')<source.index('key=credential(ROOT)')<source.index('live_worker(c,plan,phase,rows,ledger,key)')
    assert "tool_gate=base.load(c.out/'TOOL600_PREFLIGHT.json')" in source
    assert "tool_gate.get('host_limit')!=600" in source and "tool_gate.get('guest_profile_limit')!=600" in source
    assert "ledger=copy.deepcopy(review['initial_api_ledger'])" in source
    assert "started=time.monotonic()-review['prior_charged_s']" in source
    probe=Path(bridge.__file__).read_text()
    assert 'time.sleep(245)' in probe and "for role in ['analysis','oracle']" in probe
    assert 'guest.config.command_seconds!=600' in probe
    assert 'timeout=270' in probe and 'time.monotonic()+1800' in probe
