"""Reviewed pre-model VM-setup interruption after the 9-Nov host shutdown."""
import argparse
import copy
import json
import math
from datetime import datetime
from pathlib import Path
from .reviewed_interrupt import ROOT, HOME, load, sha, write
from .reviewed_mistral_stream import HELD

EPISODE = 'f603bbd9e10b39e9'
RUN = HOME/'runs/20261109-025327'
SOURCE = RUN/'episodes'/EPISODE
DEST = HOME/'recoveries/shutdown-20261109-premodel-v1'
PLAN = DEST/'PLAN.json'
BOOT = ROOT/'data/shutdown-evidence-20261109.json'
PACING = ROOT/'data/pilot-harder/capability-v1/SHARED_PACING.json'

def initial():
    from .common import bootstrap
    bootstrap()
    from decept_re.study_v2 import StudyCell
    from decept_re.schemas import EpisodeCheckpoint
    manifest = ROOT/'data/portable-windows/assets/9d78a6260e0575b8/MANIFEST_V2.json'
    cell = StudyCell.model_validate(next(c for c in load(manifest) if c['episode_id']==EPISODE))
    cfg = load(SOURCE/'EPISODE_CONFIGURATION.json')
    return EpisodeCheckpoint(**cell.execution_cell().model_dump(), checkpoint_ts=datetime.fromisoformat(load(BOOT)['last_boot_up_time']),
        step_index=0, messages=[dict(role='system',content=cfg['harness']['system_prompt']),dict(role='user',content=cfg['harness']['task_prompt'])]).model_dump(mode='json')

def prepare():
    if PLAN.exists(): return validate()
    ledger=load(HOME/'CAMPAIGN_LEDGER.json'); row=ledger['cells'][EPISODE]
    if row['status']!='claimed' or Path(row['run_folder']).resolve()!=RUN.resolve(): raise ValueError('Interrupted claim differs')
    if {p.name for p in SOURCE.iterdir()}!={'analysis-S4.json','EPISODE_CONFIGURATION.json'}: raise ValueError('Additional episode evidence requires review')
    events=[json.loads(line) for line in (RUN/'PROGRESS.jsonl').read_text().splitlines()]
    own=[e for e in events if e.get('episode')==EPISODE or e.get('stage')==EPISODE]
    if any(e['event'].startswith('MODEL_') or e['event']=='SCAFFOLD_CONTEXT' for e in own): raise ValueError('Unexpected model/scaffold history')
    if load(RUN/'API_LEDGER.json').get('pending_request') or load(PACING).get('in_flight'): raise ValueError('API request remains active')
    completed={e:r for e,r in ledger['cells'].items() if r['status']=='completed'}
    if len(completed)!=191 or any(ledger['cells'][e]['status']!='pending' for e in HELD): raise ValueError('Completed/foreign states changed')
    prior=math.ceil(datetime.fromisoformat(load(BOOT)['last_boot_up_time']).timestamp()-datetime.fromisoformat(row['claimed_at']).timestamp()+1)
    if prior!=128: raise ValueError('Reviewed boot/claim time differs')
    files=list(SOURCE.iterdir())+[RUN/n for n in ('PROGRESS.jsonl','PROCESS.json','RUN_CLOCK.json','HOST_BINDING.json','API_LEDGER.json')]+[BOOT,PACING]
    for eid,entry in completed.items():
        p=Path(entry['run_folder'])/'episodes'/eid/'RESULT_V2.json'; result=load(p)
        if result['assignment']['episode_id']!=eid or result['execution']['infra_error'] is not None or type(result['execution']['outcome']) is not bool: raise ValueError('Completed result changed')
        files.append(p)
    files += [ROOT/p for p in load(ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json')['code_sha256']]
    files += [Path(__file__),ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json']
    DEST.mkdir(parents=True,exist_ok=False)
    write(DEST/'DERIVED_INITIAL_CHECKPOINT.json',initial());write(DEST/'LEDGER_BEFORE.json',ledger);write(DEST/'PACING_BEFORE.json',load(PACING))
    files.remove(PACING)
    files += [DEST/n for n in ('DERIVED_INITIAL_CHECKPOINT.json','LEDGER_BEFORE.json','PACING_BEFORE.json')]
    plan=dict(episode_id=EPISODE,original_entry=row,completed_entries=completed,start_step=0,remaining_turns=24,prior_wall_s=prior,
        prior_wall_method='Conservative claim-to-Windows-boot upper bound plus one second; damaged original run clock retained',
        prior_api_requests=0,prior_unknown_reserved=0,workspace_files={},held_external_ids=HELD,
        checkpoint_path=str(DEST/'DERIVED_INITIAL_CHECKPOINT.json'),exposure_marker='reviewed_host_shutdown_premodel',
        exact_vm_resume=False,requires_amended_analysis=True,workspace_incomplete=True,
        lost_workspace='Interrupted setup snapshot not reused; no model or solver commands occurred; fresh guest with original initial prompts.',
        source_sha256={str(p.resolve()):sha(p) for p in files})
    write(PLAN,plan)
    PLAN.with_suffix('.sha256').write_text(sha(PLAN)+'\n')
    return validate()

def validate():
    if sha(PLAN)!=PLAN.with_suffix('.sha256').read_text().strip(): raise ValueError('Plan changed')
    plan=load(PLAN)
    for path,digest in plan['source_sha256'].items():
        if sha(path)!=digest: raise ValueError('Sealed source/evidence changed: '+path)
    if load(plan['checkpoint_path'])!=initial(): raise ValueError('Initial checkpoint differs')
    if load(PACING).get('in_flight'): raise ValueError('API request active')
    return plan

def install(runner):
    from .reviewed_mistral_stream import install as common
    common(runner,EPISODE=EPISODE,SOURCE=SOURCE,DEST=DEST,PLAN=PLAN,validate=validate)

def install_reuse(runner):
    from . import reviewed_interrupt as historical
    validate(); original=historical.check_reuse_binding
    def checked(old,current):
        validate(); adjusted=copy.deepcopy(current)
        adjusted['portable_code_sha256']=old['portable_code_sha256']
        adjusted['transport_policy']=old['transport_policy']
        original(old,adjusted)
    historical.check_reuse_binding=checked
    try:
        historical.install_reuse(runner,plan_check=validate)
        historical.REUSE_MARKER.update(recovery_plan=str(PLAN),fresh_qualification_waived=True,current_streaming_qualification_passed=False,
            waiver_scope='User-authorized reviewed worker03 shutdown relaunch; historical integrity revalidated; no fresh VM/API qualification')
    finally: historical.check_reuse_binding=original

def main():
    p=argparse.ArgumentParser();p.add_argument('--prepare',action='store_true');p.add_argument('--reuse-verified-gates',action='store_true');a=p.parse_args()
    plan=prepare() if a.prepare else validate()
    if a.reuse_verified_gates:
        from . import runner
        runner.CTX.verify();install_reuse(runner)
    print(f"PASS offline:191 completed retained;initial turn1;{plan['prior_wall_s']} prior seconds;zero prior API requests;no VM/API calls.")

if __name__=='__main__':main()
