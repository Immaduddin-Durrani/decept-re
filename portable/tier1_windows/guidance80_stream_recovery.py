"""Reviewed worker03 truncated-stream continuation; preserve original budgets."""
import argparse,contextlib,copy,json,math
from pathlib import Path
from .guidance80 import ROOT,bind,digest,load,save
HOME=ROOT/'data/studies/runtime-guidance80-nemotron-v3/worker-03'
RUN=HOME/'runs/20261124T013002455053Z'
EID='26ed5feffb51f8e3'
RID='a42f80741bc919e3'
SOURCE=RUN/'episodes'/RID
DEST=HOME/'recoveries/20261124-incomplete-read-turn17'
PLAN=DEST/'PLAN.json'
def response(path):return load(path)['body']

def prepare():
    if PLAN.exists():return validate()
    ledger=load(HOME/'LEDGER.json');assert ledger['cells'][EID]['status']=='infrastructure_unknown'
    assert ledger['cells'][EID]['error_type']=='IncompleteRead'
    assert sum(r['status']=='completed' for r in ledger['cells'].values())==22
    assert load(RUN/'SUMMARY.json')['cleanup_passed'] and load(RUN/'FINAL_CLEANUP.json')['passed']
    assert not load(ROOT/'data/pilot-harder/capability-v1/SHARED_PACING.json')['in_flight']
    cp=load(SOURCE/'CHECKPOINT.json');assert cp['step_index']==16 and not cp['submissions']
    replies=[response(p) for p in sorted((SOURCE/'api').glob('*-response.json'))]
    assert len(replies)==16 and len(list((SOURCE/'api').glob('*-request.json')))==19
    assert (sum(r['usage']['prompt_tokens'] for r in replies),sum(r['usage']['completion_tokens'] for r in replies))==(cp['tokens_in'],cp['tokens_out'])
    failed=load(SOURCE/f'api/019-{RID}-stream.json');assert not failed['done'] and failed['usage'] is None
    index=[json.loads(l) for l in (SOURCE/'STEP_INDEX.jsonl').read_text().splitlines()]
    assert index[-1]['unknown_reserved']==40960
    # All three executed model commands inspect the binary/files; no writes.
    commands=[c['arguments']['command'] for m in cp['messages'] for c in m.get('tool_calls',[])]
    assert commands==['file /task/program && ls -la /task /work && readelf -h /task/program 2>/dev/null | head -30',"objdump -d /task/program | head -200 && echo '---STRINGS---' && strings /task/program","objdump -s -j .rodata /task/program && echo '---' && readelf -l /task/program | head -40"]
    events=[json.loads(l) for l in (RUN/'PROGRESS.jsonl').read_text().splitlines()]
    first=next(e for e in events if e['event']=='SCAFFOLD_CONTEXT' and e.get('episode')==RID)
    prior=math.ceil(events[-1]['elapsed_s']-first['elapsed_s']+2)
    assert 0<prior<10800
    DEST.mkdir(parents=True,exist_ok=False)
    for target,source in [('DERIVED_CHECKPOINT.json',SOURCE/'CHECKPOINT.json'),('LEDGER_BEFORE.json',HOME/'LEDGER.json')]:
        (DEST/target).write_bytes(source.read_bytes())
    pinned=[p for p in SOURCE.rglob('*') if p.is_file()]+list((RUN/(RID+'-analysis-commands')).glob('*.json'))
    pinned += [RUN/n for n in ('SUMMARY.json','FINAL_CLEANUP.json','API_LEDGER.json','PROGRESS.jsonl')]
    pinned += [DEST/'DERIVED_CHECKPOINT.json',DEST/'LEDGER_BEFORE.json',Path(__file__),Path(__file__).with_name('guidance80_stream_fix.py')]
    for eid,row in ledger['cells'].items():
        if row['status']=='completed':
            p=HOME/'receipts'/f'{eid}.json';assert digest(p)==row['receipt_sha256'];rc=load(p);pinned.append(p)
            for path,h in [(Path(row['run'])/rc['result_relative_to_run'],rc['result_sha256']),(Path(row['run'])/rc['transcript_relative_to_run'],rc['transcript_sha256'])]:
                assert digest(path)==h;pinned.append(path)
    plan=dict(study_episode_id=EID,runtime_episode_id=RID,original_entry=ledger['cells'][EID],completed_entries={k:v for k,v in ledger['cells'].items() if v['status']=='completed'},
      prior_wall_s=prior,prior_wall_method='First-scaffold to final adapter timing plus two seconds; excludes offline downtime.',start_step=16,remaining_turns=8,prior_api_requests=19,prior_unknown_reserved=61440,
      checkpoint_path=str(DEST/'DERIVED_CHECKPOINT.json'),workspace_files={},exact_vm_resume=False,requires_amended_analysis=True,
      source_sha256={str(p.resolve()):digest(p) for p in pinned})
    save(PLAN,plan);(DEST/'PLAN.sha256').write_text(digest(PLAN)+'\n')
    return validate()

def validate():
    assert digest(PLAN)==(DEST/'PLAN.sha256').read_text().strip()
    plan=load(PLAN)
    for name,h in plan['source_sha256'].items():assert digest(name)==h,name
    from .common import bootstrap
    bootstrap()
    from decept_re.schemas import EpisodeCheckpoint
    EpisodeCheckpoint.model_validate(load(plan['checkpoint_path']))
    return plan

def install():
    plan=validate()
    from . import guidance80_runtime as runtime, pause_runtime, pause_state
    import tier1_emh_episode as episode
    original_load=runtime.load;previous=pause_runtime.run_assignment
    def reviewed_load(path):
        value=original_load(path)
        if Path(path).resolve()==(HOME/'LEDGER.json').resolve():
            for eid,row in plan['completed_entries'].items():assert value['cells'][eid]==row
            row=value['cells'][EID]
            if row==plan['original_entry']:
                value=copy.deepcopy(value);value['cells'][EID].update(status='pending',recovery_plan_sha256=digest(PLAN))
            elif row['status'] not in ('completed','paused'):raise ValueError('Interrupted claim differs; review required')
        return value
    def assignment(c,configuration,cell,**kwargs):
        if cell.episode_id!=RID or RID in getattr(c,'pause_receipts',{}):return previous(c,configuration,cell,**kwargs)
        validate();assert episode.configuration_for(next(m for m in configuration['model_profiles'] if m['model_id']==cell.model_id),cell).model_dump(mode='json')==load(SOURCE/'EPISODE_CONFIGURATION.json')
        cp=load(plan['checkpoint_path']);assert all(cp[k]==v for k,v in cell.execution_cell().model_dump().items())
        client=dict(scope_unknown_reserved=plan['prior_unknown_reserved'],reviewed_prior_turn_attempts=1,reasoning_tokens=0,reasoning_observed=False,total_tokens=cp['tokens_in']+cp['tokens_out'],reasoning_history={})
        for path in sorted((SOURCE/'api').glob('*-response.json')):
            body=response(path);client['reasoning_tokens']+=body['usage'].get('completion_tokens_details',{}).get('reasoning_tokens',0)
            for choice in body['choices']:
                m=choice['message'];reason=m.get('reasoning_content') or m.get('reasoning')
                if reason and isinstance(m.get('content'),str):client['reasoning_observed']=True;client['reasoning_history'].setdefault(m['content'],[]).append(reason)
        marker=dict(recovery_plan_sha256=digest(PLAN),resume_step=16,exact_vm_resume=False,workspace_incomplete=True,requires_amended_analysis=True,incomplete_model_response_executable=False,prior_wall_s=plan['prior_wall_s'])
        c.reviewed_recoveries={RID:dict(binding=pause_state.binding(),vm_identity={role:dict(settings=c.settings(role),qemu_sha256=digest(c.settings(role)['qemu'])) for role in ('analysis','oracle')},cell=cell.model_dump(mode='json'),configuration=load(SOURCE/'EPISODE_CONFIGURATION.json'),checkpoint=cp,prior_wall_s=plan['prior_wall_s'],api_requests=19,client=client,exposure=marker)}
        old_pair=pause_state.restore_pair
        @contextlib.contextmanager
        def pair(*args,**kw):
            with old_pair(*args,**kw) as result:
                from .workspace_transfer import restore_files
                manager=result[2];restore_files(manager.activate('analysis'),{},plan['workspace_files'],manager.deadline)
                save(c.out/'TRUNCATED_STREAM_CONTINUATION.json',marker)
                yield result
        pause_state.restore_pair=pair
        try:return previous(c,configuration,cell,**kwargs)
        finally:pause_state.restore_pair=old_pair;c.reviewed_recoveries={}
    runtime.load=reviewed_load;pause_runtime.run_assignment=assignment

def main():
    p=argparse.ArgumentParser();p.add_argument('--prepare',action='store_true');p.add_argument('--run',action='store_true');p.add_argument('--hours',type=float,default=24);p.add_argument('--confirm');a=p.parse_args()
    plan=prepare() if a.prepare else validate();binding=bind('worker-03');binding['credential_policy']='configured'
    print(f"PASS offline: 22 completions retained; retry turn17;19 prior requests;61440 unknown reserve;{plan['prior_wall_s']} prior seconds; no VM/API calls.",flush=True)
    if a.run:
        if not 4<=a.hours<=24 or a.confirm!=f'AUTHORIZE NEMOTRON80 worker-03 {a.hours:.2f}H':p.error('Exact authorized window required')
        install()
        from .guidance80_stream_fix import install as transport_fix
        transport_fix()
        from .guidance80_runtime import run
        run(binding,a.hours)
if __name__=='__main__':main()
