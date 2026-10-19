"""Small verified initramfs profile overlay; canonical bases remain immutable."""
import gzip
import hashlib
import io
import json
from pathlib import Path
import screen_composition as composition
import candidate_integration as base
from budget_calibration_tcg_campaign import TCGCalibrationCampaign


def overlay_for(metadata):
    original=composition.boot_metadata(Path(metadata['base_path']))['profile.json']
    if hashlib.sha256(original).hexdigest()!=metadata['inventory']['profile.json']['sha256']:
        raise ValueError('Canonical guest profile changed')
    profile=json.loads(original)
    if profile['command_seconds']!=240:raise ValueError('Expected original240s guest profile')
    amended=dict(profile,command_seconds=600)
    content=json.dumps(amended,sort_keys=True).encode()
    row=metadata['inventory']['profile.json']
    fields=[777,row['mode'],row['uid'],row['gid'],row['nlink'],row['mtime'],0,0,0,*row['rdev'],0,0]
    raw=io.BytesIO();composition.emit(raw,'profile.json',fields,content);composition.trailer(raw)
    payload=gzip.compress(raw.getvalue(),compresslevel=1,mtime=0)
    return payload,dict(original_profile_sha256=hashlib.sha256(original).hexdigest(),
        amended_profile_sha256=hashlib.sha256(content).hexdigest(),payload_sha256=hashlib.sha256(payload).hexdigest(),
        original=profile,amended=amended,only_changed_field='command_seconds',new_limit=600)


class Tool600Campaign(TCGCalibrationCampaign):
    def settings(self,role):
        value=super().settings(role)
        if value['command_seconds']!=600:raise ValueError('Reviewed600s host limit required')
        return value
    def candidate_image(self,role,binary,name):
        image,elapsed,info=super().candidate_image(role,binary,name)
        spec=self.plan['tool_cap_amendment']['guest_overlays'][role]
        payload=Path(spec['path']).read_bytes()
        if hashlib.sha256(payload).hexdigest()!=spec['payload_sha256']:
            raise ValueError('Sealed600s guest overlay changed')
        # Last cpio member overrides only boot-time /profile.json. No executable,
        # task binary, runtime manifest, source or isolation setting changes.
        with image.open('ab') as stream:stream.write(payload);stream.flush()
        base.SAVE(self.out/(name+'-TOOL_CAP.json'),dict(role=role,host_command_seconds=self.settings(role)['command_seconds'],
            guest_command_seconds=600,overlay_sha256=spec['payload_sha256'],original_profile_sha256=spec['original_profile_sha256'],
            amended_profile_sha256=spec['amended_profile_sha256'],canonical_base_unchanged=True))
        info=dict(info)
        info['compressed_bytes']=image.stat().st_size
        info['guest_command_seconds']=600
        info['profile_overlay_sha256']=spec['payload_sha256']
        if 'inventory' in info:
            inventory=dict(info['inventory']);row=dict(inventory['profile.json'])
            row.update(sha256=spec['amended_profile_sha256'],size=len(json.dumps(spec['amended'],sort_keys=True).encode()))
            inventory['profile.json']=row;info['inventory']=inventory
        return image,elapsed,info


def live_preflight(c,build_out,records,controls):
    from sequential_vm_qmp_v2 import OneVM
    from decept_re.kaggle import study_v2_validation as v
    from decept_re.kaggle.local_linux import GuestOracle
    from decept_re.schemas import OracleClass
    import time
    row=next(r for r in records if r['variant']=='B0');binary=(build_out/row['binary_path']).read_bytes()
    manager=None;images=[];checks={};c.stage='tool600_preflight'
    try:
        for role in ['analysis','oracle']:
            image,_,_=c.candidate_image(role,binary,'tool600-preflight-'+role);images.append(image)
        manager=OneVM(c,dict(analysis=(images[0],'tool600-preflight-analysis'),oracle=(images[1],'tool600-preflight-oracle')),min(c.deadline,time.monotonic()+1800))
        for role in ['analysis','oracle']:
            guest=manager.activate(role)
            if guest.config.command_seconds!=600:raise ValueError('Host transport limit did not become600s')
            v.check_isolation(guest,lambda value,role=role:base.SAVE(c.out/(role+'-TOOL600_S4.json'),value))
            if c.py(guest,base.screen.target_identity_code(role),timeout=60)!=row['binary_sha256']:
                raise ValueError('Amended guest target mismatch')
            c.event('TOOL600_LONG_PROBE_STARTED',role=role,requested_sleep_s=245)
            started=time.monotonic()
            result=guest.shell("python3 -S -c \"import time;time.sleep(245);print('tool-over240-passed')\"",timeout=270)
            value=dict(seconds=time.monotonic()-started,returncode=result.returncode,timed_out=result.timed_out,output=result.output)
            base.SAVE(c.out/(role+'-TOOL600_LONG_PROBE.json'),value)
            if result.returncode or result.timed_out or 'tool-over240-passed' not in result.output or value['seconds']<240:
                raise ValueError('Host/guest did not allow a command beyond old240s cap')
            checks[role]=value;c.event('TOOL600_LONG_PROBE_PASSED',role=role,seconds=value['seconds'])
        oracle=GuestOracle(manager.activate('oracle'))
        if oracle.score(controls[row['program_id']]['answer'])[0]!=OracleClass.CORRECT or oracle.score('wrong')[0]!=OracleClass.WRONG:
            raise ValueError('Private scoring changed with600s profile')
        restored=manager.activate('analysis')
        if restored.config.command_seconds!=600:raise ValueError('Restored host limit mismatch')
        v.check_isolation(restored,lambda value:base.SAVE(c.out/'RESTORED_TOOL600_S4.json',value))
        manager.completed_normally=True
        base.SAVE(c.out/'TOOL600_PREFLIGHT.json',dict(passed=True,config_hash=c.plan['config_hash'],host_limit=600,
            guest_profile_limit=600,old_limit_surpassed_in_both_roles=True,checks=checks,zero_api_calls=True,
            exact_guest_limit_source='sealed profile600 plus canonical LinuxSandbox enforcement; live positive probes exceed240s'))
        c.event('TOOL600_PREFLIGHT_PASSED')
    finally:
        try:
            if manager is not None:manager.close()
        finally:
            for image in images:c.remove_image(image)
