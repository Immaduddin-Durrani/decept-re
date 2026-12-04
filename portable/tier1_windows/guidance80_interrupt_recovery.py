"""Resume the reviewed turn-3 continuation after an accidental Ctrl+C."""
import argparse,copy,json,math
from pathlib import Path
from .guidance80 import bind,load,save,digest,ROOT
from . import guidance80_shutdown2_recovery as parent

HOME=parent.HOME
RUN=HOME/'runs/20261124T140208132241Z'
DEST=HOME/'recoveries/20261124-ctrlc-turn3'
PLAN=DEST/'PLAN.json'
EID=parent.EID
RID=parent.RID

def prepare():
    if PLAN.exists():return validate()
    old=parent.validate();ledger=load(HOME/'LEDGER.json');row=ledger['cells'][EID]
    assert row['error_type']=='KeyboardInterrupt' and row['status']=='infrastructure_unknown' and Path(row['run']).resolve()==RUN.resolve()
    assert load(RUN/'FINAL_CLEANUP.json')['passed'] and load(RUN/'SUMMARY.json')['cleanup_passed']
    assert not load(parent.PACING)['in_flight']
    ep=RUN/'episodes'/RID
    assert len(list((ep/'api').glob('*-request.json')))==1 and not list((ep/'api').glob('*-response.json')) and not (ep/'CHECKPOINT.json').exists()
    api=load(RUN/'API_LEDGER.json');assert (api['requests'],api['tokens'],api['unknown_usage_reserved'])==(7,3256,102400)
    events=[json.loads(l) for l in (RUN/'PROGRESS.jsonl').read_text().splitlines()]
    first=next(e for e in events if e['event']=='SCAFFOLD_CONTEXT' and e.get('episode')==RID)
    prior=old['prior_wall_s']+math.ceil(events[-1]['elapsed_s']-first['elapsed_s']+2)
    plan=copy.deepcopy(old);plan.update(original_entry=row,prior_wall_s=prior,prior_api_requests=7,prior_unknown_reserved=102400,prior_turn_attempts=2,reason='Accidental KeyboardInterrupt awaiting headers; no new complete response/turn',prior_wall_method='Previous conservative carry-in plus last active episode interval and two seconds')
    pinned=[p for p in ep.rglob('*') if p.is_file()]+[RUN/n for n in ('API_LEDGER.json','SUMMARY.json','FINAL_CLEANUP.json','PROGRESS.jsonl')]+[parent.PLAN,Path(__file__)]
    plan['source_sha256'].update({str(p.resolve()):digest(p) for p in pinned})
    DEST.mkdir(parents=True,exist_ok=False);(DEST/'LEDGER_BEFORE.json').write_bytes((HOME/'LEDGER.json').read_bytes());plan['source_sha256'][str((DEST/'LEDGER_BEFORE.json').resolve())]=digest(DEST/'LEDGER_BEFORE.json')
    save(PLAN,plan);(DEST/'PLAN.sha256').write_text(digest(PLAN)+'\n');return validate()

def validate():
    assert digest(PLAN)==(DEST/'PLAN.sha256').read_text().strip()
    p=load(PLAN)
    for name,h in p['source_sha256'].items():assert digest(name)==h,name
    return p

def carry_forward(data,plan):
    value=copy.deepcopy(data);value['api_requests']=plan['prior_api_requests']
    value['client']['reviewed_prior_turn_attempts']=plan['prior_turn_attempts']
    value['client']['scope_unknown_reserved']=plan['prior_unknown_reserved']
    return value

def install():
    plan=validate()
    from .common import bootstrap
    bootstrap()
    from . import pause_runtime,guidance80_console
    original=pause_runtime.run_assignment
    def carried(c,configuration,cell,**kwargs):
        if cell.episode_id==RID and RID in getattr(c,'reviewed_recoveries',{}):
            c.reviewed_recoveries[RID]=carry_forward(c.reviewed_recoveries[RID],plan)
        return original(c,configuration,cell,**kwargs)
    pause_runtime.run_assignment=carried
    parent.validate=validate;parent.PLAN=PLAN;parent.DEST=DEST
    parent.install()
    previous=guidance80_console.completed_turns
    def completed(folder):return max(previous(folder),2 if folder.name==RID else 0)
    guidance80_console.completed_turns=completed

def main():
    p=argparse.ArgumentParser();p.add_argument('--prepare',action='store_true');p.add_argument('--run',action='store_true');p.add_argument('--hours',type=float,default=24);p.add_argument('--confirm');a=p.parse_args()
    plan=prepare() if a.prepare else validate();binding=bind('worker-03');binding['credential_policy']='configured'
    print(f"PASS offline:26completed;retry turn3;7prior requests;102400unknown reserved;{plan['prior_wall_s']}prior seconds;no new VM/API calls.",flush=True)
    if a.run:
        if not 4<=a.hours<=24 or a.confirm!=f'AUTHORIZE NEMOTRON80 worker-03 {a.hours:.2f}H':p.error('Exact window confirmation required')
        if load(parent.PACING).get('in_flight'):raise ValueError('Another request is in flight')
        install()
        from .guidance80_stream_fix import install as fix
        fix()
        from .guidance80_runtime import run
        run(binding,a.hours)

if __name__=='__main__':main()
