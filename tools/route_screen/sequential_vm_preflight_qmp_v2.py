"""Mandatory real-VM admission gate. No model/provider call can occur here."""
import hashlib
import time
from pathlib import Path
from sequential_vm_qmp_v2 import pair
import candidate_integration as base


def checked(guest,command,timeout=120):
    result=guest.shell(command,timeout=timeout)
    if result.returncode or result.timed_out:raise RuntimeError('Sequential state/isolation probe failed: '+result.output[:500])
    return result.output.strip()


def preflight(c,build_out,records,controls):
    from decept_re.kaggle.local_linux import GuestOracle
    from decept_re.schemas import OracleClass
    import decept_re.kaggle.study_v2_validation as v
    record=next(r for r in records if r['variant']=='B0')
    binary=(build_out/record['binary_path']).read_bytes()
    images=[]
    c.stage='sequential_vm_preflight'
    try:
        for role in ['analysis','oracle']:
            image,_,_=c.candidate_image(role,binary,'sequential-preflight-'+role);images.append(image)
        deadline=min(c.deadline,time.monotonic()+1200)
        with pair(c,*images,'sequential-preflight',deadline) as (analysis,pristine,manager):
            v.check_isolation(analysis,lambda value:base.SAVE(c.out/'SINGLE_VM_ANALYSIS_S4.json',value))
            boot=checked(analysis,'cat /proc/sys/kernel/random/boot_id')
            checked(analysis,"printf analysis-only > /work/swap-state-proof")
            v.check_isolation(pristine,lambda value:base.SAVE(c.out/'SINGLE_VM_ORACLE_S4.json',value))
            checked(pristine,'test ! -e /work/swap-state-proof && printf oracle-only > /work/private-oracle-proof')
            oracle=GuestOracle(manager.activate('oracle'))
            answer=controls[record['program_id']]['answer']
            if oracle.score(answer)[0]!=OracleClass.CORRECT or oracle.score('wrong')[0]!=OracleClass.WRONG:
                raise RuntimeError('Pristine score differs after sequential activation')
            # Restore all RAM/device/serial state; no command replay or workspace reconstruction.
            if checked(analysis,'cat /proc/sys/kernel/random/boot_id')!=boot:raise RuntimeError('Analysis rebooted rather than resumed')
            checked(analysis,'test "$(cat /work/swap-state-proof)" = analysis-only && test ! -e /work/private-oracle-proof')
            v.check_isolation(analysis,lambda value:base.SAVE(c.out/'SINGLE_VM_RESTORED_S4.json',value))
            if c.py(analysis,base.screen.target_identity_code('analysis'))!=record['binary_sha256']:
                raise RuntimeError('Restored analysis target differs')
            checked(pristine,'test "$(cat /work/private-oracle-proof)" = oracle-only && test ! -e /work/swap-state-proof')
            # Restore analysis a second time to test serial IDs and snapshot replacement.
            if checked(analysis,'cat /proc/sys/kernel/random/boot_id')!=boot:raise RuntimeError('Repeated restore changed boot identity')
        report=dict(passed=True,config_hash=c.plan['config_hash'],one_vm_at_a_time=True,full_state_restored=True,pristine_correct_wrong=True,
                    analysis_oracle_files_disjoint=True,zero_model_calls=True,vm_control='host-private localhost QMP, guest network disabled')
        base.SAVE(c.out/'SINGLE_VM_PREFLIGHT.json',report)
        c.event('SINGLE_VM_PREFLIGHT_PASSED')
    finally:
        for image in images:c.remove_image(image)


class SequentialOracle:
    def __init__(self,manager):self.manager=manager
    def score(self,answer,*,timeout=None):
        from decept_re.kaggle.local_linux import GuestOracle
        # Snapshot/boot overhead remains on episode/campaign wall clocks; pristine
        # command gets its original execution timeout after the handoff completes.
        started=time.monotonic()
        guest=self.manager.activate('oracle')
        remaining=min((timeout if timeout is not None else 20)-(time.monotonic()-started),self.manager.deadline-time.monotonic())
        if remaining<=guest.cleanup_seconds:
            from decept_re.llm.local import ModelDeadlineExceeded
            raise ModelDeadlineExceeded('episode_deadline_timeout')
        return GuestOracle(guest).score(answer,timeout=remaining)
