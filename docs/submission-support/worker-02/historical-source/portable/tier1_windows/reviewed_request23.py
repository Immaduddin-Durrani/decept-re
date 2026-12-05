"""Reviewed request23 retry; original damaged evidence is never overwritten."""
import argparse,json,math,shutil
from datetime import datetime
from pathlib import Path
from .reviewed_interrupt import ROOT,HOME,load,sha,write,body
from .reviewed_mistral_stream import HELD
EPISODE='94ed52fa7387d21e'
RUN=HOME/'runs/20261109-125146'
ORIGINAL=RUN/'episodes'/EPISODE
DEST=HOME/'recoveries/request23-20261110-v1'
SOURCE=DEST/'derived-source'
PLAN=DEST/'PLAN.json'
BOOT=ROOT/'data/request23-boot-evidence-20261110.json'
PACING=ROOT/'data/pilot-harder/capability-v1/SHARED_PACING.json'

def prepare():
    if PLAN.exists():return validate()
    cp=load(ORIGINAL/'CHECKPOINT.json')
    if (cp['step_index'],cp['tokens_in'],cp['tokens_out'],cp['submissions'])!=(22,183266,63124,[]):raise ValueError('Checkpoint differs')
    requests=sorted((ORIGINAL/'api').glob('*-request.json'));responses=sorted((ORIGINAL/'api').glob('*-response.json'))
    if len(requests)!=23 or len(responses)!=23:raise ValueError('History differs')
    if set(responses[-1].read_bytes())!={0}:raise ValueError('Request23 response requires new review')
    values=[body(p) for p in responses[:22]]
    if (sum(v['usage']['prompt_tokens'] for v in values),sum(v['usage']['completion_tokens'] for v in values))!=(cp['tokens_in'],cp['tokens_out']):raise ValueError('Usage mismatch')
    if any(not load(p)['done'] for p in sorted((ORIGINAL/'api').glob('*-stream.json'))[:22]):raise ValueError('Earlier stream incomplete')
    if load(PACING).get('in_flight'):raise ValueError('Pacing active')
    ledger=load(HOME/'CAMPAIGN_LEDGER.json');row=ledger['cells'][EPISODE]
    if row['status']!='claimed' or Path(row['run_folder']).resolve()!=RUN.resolve():raise ValueError('Claim differs')
    completed={e:r for e,r in ledger['cells'].items() if r['status']=='completed'}
    if len(completed)!=221 or any(ledger['cells'][e]['status']!='pending' for e in HELD):raise ValueError('Preserved states differ')
    prior=math.ceil(datetime.fromisoformat(load(BOOT)['last_boot_up_time']).timestamp()-datetime.fromisoformat(row['claimed_at']).timestamp()+1)
    if not 0<prior<10800:raise ValueError('Invalid carried time')
    # Only recover a complete file from its successful saved cat output.
    reads=[]
    for i,m in enumerate(cp['messages']):
        for call in m.get('tool_calls',[]):
            if call['arguments']['command']=='cat /work/ghidra-decompiled.c':
                receipt=load_content(cp['messages'][i+1]['content'])
                if receipt['returncode']!=0 or receipt['timed_out']:raise ValueError('Read failed')
                reads.append(receipt['output'])
    if len(reads)!=1 or not reads[0].endswith('\n'):raise ValueError('Complete file unavailable')
    files=[p for p in ORIGINAL.rglob('*') if p.is_file()]+list((RUN/(EPISODE+'-analysis-commands')).glob('*.json'))
    files += [RUN/n for n in ('PROGRESS.jsonl','PROCESS.json','RUN_CLOCK.json','HOST_BINDING.json','API_LEDGER.json')]+[BOOT]
    for e,r in completed.items():
        p=Path(r['run_folder'])/'episodes'/e/'RESULT_V2.json';v=load(p)
        if v['assignment']['episode_id']!=e or v['execution']['infra_error'] is not None or type(v['execution']['outcome']) is not bool:raise ValueError('Completed result differs')
        files.append(p)
    files += [ROOT/p for p in load(ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json')['code_sha256']]+[ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json']
    DEST.mkdir(parents=True,exist_ok=False);(SOURCE/'api').mkdir(parents=True)
    for name in ('CHECKPOINT.json','EPISODE_CONFIGURATION.json'):shutil.copyfile(ORIGINAL/name,SOURCE/name)
    for p in responses[:22]:shutil.copyfile(p,SOURCE/'api'/p.name)
    (DEST/'ghidra-decompiled.c').write_bytes(reads[0].encode('utf-8'))
    write(DEST/'LEDGER_BEFORE.json',ledger);write(DEST/'PACING_BEFORE.json',load(PACING))
    files += [p for p in DEST.rglob('*') if p.is_file()]
    plan=dict(episode_id=EPISODE,original_entry=row,completed_entries=completed,start_step=22,remaining_turns=2,
      prior_wall_s=prior,prior_wall_method='Claim to recorded Windows boot upper bound plus1s;damaged original clocks preserved',
      prior_api_requests=23,prior_unknown_reserved=20480,workspace_files={'ghidra-decompiled.c':sha(DEST/'ghidra-decompiled.c')},
      checkpoint_path=str(SOURCE/'CHECKPOINT.json'),held_external_ids=HELD,exposure_marker='reviewed_damaged_request23',
      exact_vm_resume=False,requires_amended_analysis=True,workspace_incomplete=True,
      lost_workspace='Fresh guest. Live RAM/processes,Ghidra project/log and dis.txt lost. Only complete saved ghidra-decompiled.c restored. No solver replay. Original damaged response/accounting preserved;request23 charged unknown;retry model turn23.',
      source_sha256={str(p.resolve()):sha(p) for p in files})
    write(PLAN,plan);PLAN.with_suffix('.sha256').write_text(sha(PLAN)+'\n')
    return validate()

def load_content(value):return json.loads(value)

def validate():
    if sha(PLAN)!=PLAN.with_suffix('.sha256').read_text().strip():raise ValueError('Plan changed')
    plan=load(PLAN)
    for p,h in plan['source_sha256'].items():
        if sha(p)!=h:raise ValueError('Sealed source/evidence changed: '+p)
    if load(PACING).get('in_flight'):raise ValueError('Pacing active')
    return plan

def install(runner):
    from .reviewed_mistral_stream import install as common
    common(runner,EPISODE=EPISODE,SOURCE=SOURCE,DEST=DEST,PLAN=PLAN,validate=validate)

def install_reuse(runner):
    import copy
    from . import reviewed_interrupt as historical
    validate();original=historical.check_reuse_binding
    def checked(old,current):
        validate();adjusted=copy.deepcopy(current);adjusted['portable_code_sha256']=old['portable_code_sha256'];adjusted['transport_policy']=old['transport_policy'];original(old,adjusted)
    historical.check_reuse_binding=checked
    try:
        historical.install_reuse(runner,plan_check=validate)
        historical.REUSE_MARKER.update(recovery_plan=str(PLAN),fresh_qualification_waived=True,current_streaming_qualification_passed=False,waiver_scope='User-authorized reviewed request23 retry,19h window;historical integrity revalidated')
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
    print(f"PASS offline:221completions;retry turn23;23prior requests;20480unknown reserved;{plan['prior_wall_s']}prior seconds;no VM/API calls")
if __name__=='__main__':main()
