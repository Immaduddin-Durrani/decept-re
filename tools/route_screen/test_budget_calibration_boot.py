"""Offline regression coverage; no QEMU or provider requests."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
import candidate_integration as base
import budget_calibration_boot_continuation as review
base.dependencies(review.parent.parent.original.CODE_ROOT)
from decept_re.harness.sandbox import SandboxUnavailable
from tcg_boot_retry import PANIC, boot_retry_class


def simulated_parent(tmp_path, errors, *, saved=False, ready=None, clock=None):
    class Parent:
        def __init__(self):
            self.saved=saved;self.startup_report=ready;self.sequence=0
            self.process=self.channel=None;self.generation=0
            self.absolute_deadline=1000;self.startup_seconds=600;self.cleanup_seconds=5
            self.original_stderr=tmp_path/'stderr';self.command=[];self.seen=[]
        def __enter__(self):
            self.generation+=1;self.seen.append(self.startup_seconds)
            log=tmp_path/f'serial.epoch{self.generation}'
            self.command=['qemu','-serial','file:'+str(log)]
            if errors:
                text=errors.pop(0);log.write_text(text)
                if clock is not None:clock[0]+=7
                raise SandboxUnavailable('VM transport unavailable')
            self.startup_report={'ready':True}
            return self
    return Parent


def test_original_transport_stops_on_real_panic_without_retry(tmp_path):
    text=(review.PREVIOUS/(review.FAILED_SLOT+'-analysis.log.epoch1')).read_text()
    parent=simulated_parent(tmp_path,[text])
    guest=parent()
    with pytest.raises(SandboxUnavailable):guest.__enter__()
    assert guest.generation==1


def test_exact_panic_retries_once_same_common_deadline_and_keeps_both_logs(tmp_path):
    now=[0.0]
    serial=(review.PREVIOUS/(review.FAILED_SLOT+'-analysis.log.epoch1')).read_text()
    cls=boot_retry_class(simulated_parent(tmp_path,[serial],clock=now),
        clock=lambda:now[0],sleep=lambda n:now.__setitem__(0,now[0]+n),active_query=lambda:[])
    g=cls();assert g.__enter__() is g
    assert g.generation==2 and g.seen==[600,590] and g.startup_seconds==600
    receipt=base.load(Path(str(g.original_stderr)+'.boot-retry.json'))
    assert [r['status'] for r in receipt['attempts']]==['retry','ready']
    assert receipt['commands_replayed']==receipt['restores_replayed']==0
    assert (tmp_path/'serial.epoch1').exists()


@pytest.mark.parametrize('kind',['other-panic','missing-log','restore','ready','used-command','foreign-vm','deadline'])
def test_fail_closed_without_retry_for_other_failures(tmp_path,kind):
    now=[0.0]
    text=PANIC+'\nsetup_IO_APIC'
    if kind=='other-panic':text='Kernel panic - out of memory'
    if kind=='missing-log':text=''
    parent=simulated_parent(tmp_path,[text],saved=kind=='restore',ready={'ready':False} if kind=='ready' else None)
    cls=boot_retry_class(parent,clock=lambda:now[0],sleep=lambda n:None,
        active_query=lambda:[999] if kind=='foreign-vm' else [])
    g=cls()
    if kind=='used-command':g.sequence=1
    if kind=='deadline':g.absolute_deadline=6
    with pytest.raises(SandboxUnavailable):g.__enter__()
    assert g.generation==1


def test_second_panic_stops_and_does_not_change_kernel_arguments(tmp_path):
    text=PANIC+'\nsetup_IO_APIC'
    cls=boot_retry_class(simulated_parent(tmp_path,[text,text,text]),clock=lambda:0,sleep=lambda n:None,active_query=lambda:[])
    g=cls()
    with pytest.raises(SandboxUnavailable):g.__enter__()
    assert g.generation==2 and '-append' not in g.command
    assert [r['status'] for r in base.load(Path(str(g.original_stderr)+'.boot-retry.json'))['attempts']]==['retry','failed']


def test_preserve_all_twelve_real_results_and_transcripts_including_failures(tmp_path):
    rows=review.retain_completed(review.PREVIOUS,tmp_path)
    assert len(rows)==12 and sum(r['execution']['outcome'] is True for r in rows)==10
    assert {r['execution']['termination_reason'] for r in rows if not r['execution']['outcome']}=={'budget_steps','model_format_error_limit'}
    assert len((tmp_path/'RESULTS_V2.jsonl').read_text().splitlines())==12
    for row in rows:
        rel=Path('episodes')/row['assignment']['episode_id']/'RESULT_V2.json'
        assert (review.PREVIOUS/rel).read_bytes()==(tmp_path/rel).read_bytes()
        path=Path(row['execution']['transcript_path'])
        assert base.SHA(review.PREVIOUS/path)==base.SHA(tmp_path/path)


def test_retention_rejects_attempt_to_omit_valid_failure(tmp_path,monkeypatch):
    rows=review.completed()
    monkeypatch.setattr(review.base,'load',lambda path: next(r for r in rows if r['execution']['outcome']))
    with pytest.raises(ValueError,match='twelve valid'):review.completed()


def test_real_ledger_and_no_task_work_in_failed_slot():
    summary,ledger=review.predecessor()
    assert summary['completed']==12
    assert 432000-summary['elapsed_s']-60==pytest.approx(415203.689)
    assert ledger['requests']==166 and ledger['tokens']==1009821 and ledger['unknown_usage_reserved']==122880
    assert ledger['reasoning']==153159


def test_new_identity_same_model_limits_order_and_fortyeight_pending():
    plan=review.effective_plan();old=base.sealed_plan(review.parent.EFFECTIVE_PLAN)
    assert plan['config_hash']!=old['config_hash']
    for field in ['environment','episode','phases','programs']:
        assert plan[field]==old[field]
    for a,b in zip(plan['model_profiles'],old['model_profiles']):
        a=copy.deepcopy(a);b=copy.deepcopy(b)
        assert a.pop('adapter_sha256')!=b.pop('adapter_sha256')
        assert a==b
    build=Path(base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    records=base.load(build/'BUILD_RECORDS.json')
    new=review.effective_cells(plan,records,'Clean');prior=review.effective_cells(old,records,'Clean')
    assert [review.key(c.model_dump()) for c in new]==[review.key(c.model_dump()) for c in prior]
    retained={review.key(r['assignment']) for r in review.completed()}
    pending=[c for c in new if review.key(c.model_dump()) not in retained]
    assert len(pending)==48 and pending[0].program_id=='cal-budget-005' and pending[0].model_id=='stepfun-ai/step-5-preview'
    for r in review.completed():
        c=next(c for c in new if review.key(c.model_dump())==review.key(r['assignment']))
        assert c.binary_sha256==r['assignment']['binary_sha256']


def test_runtime_live_gate_before_key_or_dispatch_and_retention_before_gate():
    source=Path(__file__).with_name('budget_calibration_boot_runtime.py').read_text()
    assert source.index('rows.extend(retain_completed(')<source.index('admit_tcg_preflight(c,plan,review)')<source.index('key=credential(ROOT)')
    assert 'from sequential_vm_boot_retry import pair' in source
    assert 'resume_checkpoint' not in source
    assert "cell_key(r['assignment']) for r in rows" in source
    assert "memory['commit_limit']-memory['committed']" in source
    assert 'shutil.disk_usage(ROOT).free<16*1024**3' in source


def test_one_vm_pair_closes_on_exception_and_preserves_failed_snapshots(monkeypatch):
    import sequential_vm_boot_retry as module
    calls=[]
    class Manager:
        def __init__(self,*a):self.completed_normally=False
        def proxy(self,role):return role
        def close(self):calls.append(self.completed_normally)
    monkeypatch.setattr(module,'OneVM',Manager)
    with pytest.raises(RuntimeError):
        with module.pair(None,None,None,'test',100):raise RuntimeError('stop')
    with module.pair(None,None,None,'test',100):pass
    assert calls==[False,True]


def test_low_disk_never_claims_or_launches(tmp_path,monkeypatch):
    import budget_calibration_boot_runtime as runtime
    home=tmp_path/'campaign';out=home/'runs/no-launch'
    monkeypatch.setattr(runtime,'HOME',home)
    monkeypatch.setattr(runtime,'parent_calibration',SimpleNamespace(HOME=home))
    monkeypatch.setattr(runtime,'validated_review',lambda **kw:{})
    monkeypatch.setattr(runtime.base,'dependencies',lambda *a:None)
    monkeypatch.setattr(runtime.base.screen,'active_qemu',lambda:[])
    monkeypatch.setattr(runtime.shutil,'disk_usage',lambda *a:SimpleNamespace(free=0))
    with pytest.raises(RuntimeError,match='16GiB'):runtime.supervise('Clean',out)
    receipt=base.load(out/'SUMMARY.json')
    assert receipt['campaign_allowance_unchanged'] and receipt['api_requests']==receipt['vm_launches']==0
    assert not (home/'CLEAN_ALLOWANCE.json').exists()


def test_failed_live_gate_exports_twelve_retained_rows_without_reading_credentials(tmp_path,monkeypatch):
    import threading
    import time
    import budget_calibration_boot_runtime as runtime
    import tool600_guest
    import serving_validation
    plan=review.effective_plan()
    ledger=base.load(review.PREVIOUS/'API_LEDGER.json')
    initial={k:ledger[k] for k in review.FIELDS}
    reviewed=dict(initial_api_ledger=initial,interrupted_request=None,previous=str(review.PREVIOUS))
    base.SAVE(tmp_path/'OWNED_JOB.json',dict(started_monotonic=time.monotonic()))
    class Campaign:
        def __init__(self,args,plan):
            self.out=args.output;self.plan=plan;self.bases={};self.image_paths=[]
            self.stop=threading.Event()
        def heartbeat(self):pass
        def event(self,*a,**kw):pass
    monkeypatch.setattr(tool600_guest,'Tool600Campaign',Campaign)
    monkeypatch.setattr(runtime.base,'dependencies',lambda *a:None)
    monkeypatch.setattr(serving_validation,'imports',lambda *a:None)
    monkeypatch.setattr(runtime.base,'sealed_plan',lambda *a:plan)
    monkeypatch.setattr(runtime,'validated_review',lambda **kw:reviewed)
    monkeypatch.setattr(runtime,'verify',lambda *a,**kw:None)
    build=Path(base.load(review.HOME/'BUILD_ALLOWANCE.json')['owner_output'])
    monkeypatch.setattr(runtime,'verified_phase_output',lambda *a:build)
    def fail_gate(*args):raise RuntimeError('simulated isolation gate failure')
    monkeypatch.setattr(runtime,'admit_tcg_preflight',fail_gate)
    def credential_forbidden(*args):raise AssertionError('credential read before gate')
    monkeypatch.setattr(serving_validation,'credential',credential_forbidden)
    monkeypatch.setattr(runtime.base.screen,'guest_cleanup_report',lambda *a,**kw:{'passed':True})
    with pytest.raises(RuntimeError,match='simulated isolation'):runtime.worker('Clean',tmp_path)
    receipt=base.load(tmp_path/'WORKER_SUMMARY.json')
    assert receipt['completed']==12 and receipt['api_ledger']==initial
    assert receipt['tier1_launched'] is False


def test_real_live_worker_accepts_fresh_gate_and_stops_on_wrong_identity(tmp_path,monkeypatch):
    import budget_calibration_boot_runtime as runtime
    plan=review.effective_plan()
    base.SAVE(tmp_path/'TOOL600_PREFLIGHT.json',dict(passed=True,accepted_current_config_hash=plan['config_hash'],host_limit=600,guest_profile_limit=600))
    good=dict(passed=True,config_hash=plan['config_hash'],one_vm_at_a_time=True)
    base.SAVE(tmp_path/'BOOT_PREFLIGHT.json',good)
    def stop_after_gate(**kw):raise RuntimeError('offline marker after gate admission')
    monkeypatch.setattr(runtime,'validated_review',stop_after_gate)
    with pytest.raises(RuntimeError,match='offline marker'):runtime.live_worker(SimpleNamespace(out=tmp_path),plan,'Clean',[],{},None)
    base.SAVE(tmp_path/'BOOT_PREFLIGHT.json',dict(good,config_hash='wrong'))
    with pytest.raises(ValueError,match='full-state isolation'):runtime.live_worker(SimpleNamespace(out=tmp_path),plan,'Clean',[],{},None)


def test_preflight_receipt_bridge_keeps_actual_old_measurement_and_requires_fresh_boot_gate(tmp_path,monkeypatch):
    import time
    import sequential_vm_preflight_qmp_v2 as probe
    from sequential_vm_boot_retry import pair
    plan=review.effective_plan();old_pair=probe.pair
    c=SimpleNamespace(out=tmp_path,plan=plan,ledger={'requests':166},stage_deadline=123,
        deadline=time.monotonic()+5000,need=lambda n:None,event=lambda *a,**kw:None)
    def offline_probe(*args):
        assert probe.pair is pair
        base.SAVE(tmp_path/'SINGLE_VM_PREFLIGHT.json',dict(passed=True,full_state_restored=True,pristine_correct_wrong=True))
        for role in ['analysis','oracle']:
            base.SAVE(tmp_path/f'sequential-preflight-{role}-qemu-stderr.log.boot-retry.json',dict(attempts=[{'status':'ready'}]))
    monkeypatch.setattr(probe,'preflight',offline_probe)
    review.admit_tcg_preflight(c,plan,{})
    assert probe.pair is old_pair and c.stage_deadline==123 and c.ledger=={'requests':166}
    gate=base.load(tmp_path/'BOOT_PREFLIGHT.json')
    assert gate['passed'] and gate['config_hash']==plan['config_hash'] and gate['one_vm_at_a_time']
    tool=base.load(tmp_path/'TOOL600_PREFLIGHT.json')
    assert tool['config_hash']!=plan['config_hash'] and tool['accepted_current_config_hash']==plan['config_hash']
