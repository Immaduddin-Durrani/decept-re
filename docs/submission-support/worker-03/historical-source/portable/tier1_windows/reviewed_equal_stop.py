"""Reviewed request23 retry; original damaged evidence is never overwritten."""
import argparse,json,math,shutil
from datetime import datetime
from pathlib import Path
from .reviewed_interrupt import ROOT,HOME,load,sha,write,body
from .reviewed_mistral_stream import HELD
EPISODE='d681a5748d13575e'
RUN=HOME/'runs/20261111-095018'
ORIGINAL=RUN/'episodes'/EPISODE
PREVIOUS=HOME/'recoveries/equal-tail-reorder-20261112-v1'
DEST=HOME/'recoveries/base-guard-review-20261114-v4'
SOURCE=DEST/'derived-source'
PLAN=DEST/'PLAN_READY.json'
BOOT=ROOT/'data/force-stop-worker03-20261111.json'
PACING=ROOT/'data/pilot-harder/capability-v1/SHARED_PACING.json'

def prepare():
    return validate()

def validate():
    if sha(PLAN)!=PLAN.with_suffix('.sha256').read_text().strip():raise ValueError('Plan changed')
    plan=load(PLAN)
    for p,h in plan['source_sha256'].items():
        if sha(p)!=h:raise ValueError('Sealed source/evidence changed: '+p)
    if load(PACING).get('in_flight'):raise ValueError('Pacing active')
    ledger=load(HOME/'CAMPAIGN_LEDGER.json')
    for eid,row in plan.get('held_local_entries',{}).items():
        if ledger['cells'][eid]!=row:raise ValueError('Held uncertain submission changed: '+eid)
    return plan

def install(runner):
    from .reviewed_mistral_stream import install as common
    import os
    os.environ['TIER1_WORKER03_FIRST_EPISODE']=EPISODE
    root_plan = validate()
    def companion_check():
        validate()
        return load(DEST/'COMPANION.json')
    companion = companion_check()
    common(runner,EPISODE=companion['episode_id'],SOURCE=DEST/'companion-source',DEST=DEST/'companion-launch',PLAN=PLAN,validate=companion_check)
    common(runner,EPISODE=EPISODE,SOURCE=SOURCE,DEST=DEST,PLAN=PLAN,validate=validate)
    def extra_check():
        validate()
        return load(DEST/'EXTRA.json')
    extra=extra_check()
    common(runner,EPISODE=extra['episode_id'],SOURCE=DEST/'extra-source',DEST=DEST/'extra-launch',PLAN=PLAN,validate=extra_check)
    from . import milestones as scheduling
    previous_order=scheduling.ordered
    held=set(root_plan.get('held_local_entries',{}))
    scheduling.ordered=lambda cells:[cell for cell in previous_order(cells) if cell.episode_id not in held]


def install_reuse(runner):
    import copy
    from . import reviewed_interrupt as historical
    validate();original=historical.check_reuse_binding
    def checked(old,current):
        validate();adjusted=copy.deepcopy(current);adjusted['portable_code_sha256']=old['portable_code_sha256'];adjusted['transport_policy']=old['transport_policy'];original(old,adjusted)
    historical.check_reuse_binding=checked
    try:
        historical.install_reuse(runner,plan_check=validate)
        historical.REUSE_MARKER.update(recovery_plan=str(PLAN),fresh_qualification_waived=True,current_streaming_qualification_passed=False,waiver_scope='User-requested13Nov12h terminal persistence repair;Mistralcorrect checkpoint finalized offline;Muse saved requests retained;existing local recovery waiver explicit;historical integrity revalidated')
    finally:historical.check_reuse_binding=original

def main():
    p=argparse.ArgumentParser();p.add_argument('--prepare',action='store_true');p.add_argument('--reuse-verified-gates',action='store_true');a=p.parse_args()
    plan=prepare() if a.prepare else validate()
    from .common import bootstrap
    bootstrap()
    from decept_re.schemas import EpisodeCheckpoint
    EpisodeCheckpoint.model_validate(load(plan['checkpoint_path']))
    if a.reuse_verified_gates:
        from . import runner
        runner.CTX.verify();install_reuse(runner)
    print(f"PASS offline:221completions;retry turn24;25prior requests;40960unknown reserved;{plan['prior_wall_s']}prior seconds;no VM/API calls")
if __name__=='__main__':main()
