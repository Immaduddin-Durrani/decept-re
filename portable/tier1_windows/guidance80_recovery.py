"""Reviewed worker-03 shutdown continuation; no fresh-budget replacement."""
import argparse
import contextlib
import copy
import json
import math
from pathlib import Path
import re
from datetime import datetime, timezone
from .guidance80 import ROOT, bind, digest, load, save

HOME=ROOT/'data/studies/runtime-guidance80-nemotron-v3/worker-03'
RUN=HOME/'runs/20261123T214706403711Z'
EID='aee2d6ea6f914a10'
RID='10c88b0bd4a029c0'
SOURCE=RUN/'episodes'/RID
DEST=HOME/'recoveries/20261124-shutdown-turn14'
PLAN=DEST/'PLAN.json'
UNKNOWN=('HOST SHUTDOWN CONTINUATION: turn 14 returned a complete model response, '
 'but its tool completion and output were not saved and remain UNKNOWN. '
 'No command was automatically replayed. This is a fresh isolated guest. '
 'Only the previously recorded mitm.c source bytes are restored; live RAM, '
 'processes, compiled files and unverified candidate.txt are unavailable. '
 'All 14 requests, turns, tokens and prior time remain charged. Continue '
 'within the remaining original budget; this is not exact VM-state resume.')

def response(path):return load(path)['body']

def derive(cp, responses):
    assert cp['step_index']==13 and not cp['submissions'] and len(responses)==14
    assert (sum(r['usage']['prompt_tokens'] for r in responses[:13]),sum(r['usage']['completion_tokens'] for r in responses[:13]))==(cp['tokens_in'],cp['tokens_out'])
    last=responses[-1];assert last['choices'][0]['finish_reason']=='stop'
    content=last['choices'][0]['message']['content'];action=json.loads(content)
    assert set(action)=={'command','reason'} and isinstance(action['command'],str)
    result=copy.deepcopy(cp);result.update(step_index=14,tokens_in=cp['tokens_in']+last['usage']['prompt_tokens'],tokens_out=cp['tokens_out']+last['usage']['completion_tokens'])
    result['messages'] += [dict(role='assistant',content=content,tool_calls=[dict(id='0',name='shell',arguments={'command':action['command']})]),dict(role='tool',content=UNKNOWN,tool_call_id='0',tool_calls=[])]
    return result

def prepare():
    if PLAN.exists():return validate()
    ledger=load(HOME/'LEDGER.json');assert ledger['cells'][EID]['status']=='claimed'
    assert sum(r['status']=='completed' for r in ledger['cells'].values())==5
    cp=load(SOURCE/'CHECKPOINT.json');responses=sorted((SOURCE/'api').glob('*-response.json'))
    assert len(responses)==len(list((SOURCE/'api').glob('*-request.json')))==14
    assert len(list((SOURCE/'api').glob('*-stream.json')))==14
    assert all(load(p)['done'] for p in (SOURCE/'api').glob('*-stream.json'))
    assert not load(ROOT/'data/pilot-harder/capability-v1/SHARED_PACING.json')['in_flight']
    derived=derive(cp,[response(p) for p in responses])
    source=None
    for i,message in enumerate(cp['messages']):
        for call in message.get('tool_calls',[]):
            match=re.match(r"cat > /work/mitm\.c << 'CEOF'\n(.*?)\nCEOF\n",call.get('arguments',{}).get('command',''),re.S)
            if match:
                feedback=json.loads(cp['messages'][i+1]['content']);assert feedback['returncode'] in (0,127) and not feedback['timed_out']
                source=(match[1]+'\n').encode()
    assert source is not None
    boot=load(HOME/'shutdown-evidence-20261124.json')
    events=[]
    for line in (RUN/'PROGRESS.jsonl').read_text().splitlines():
        try:events.append(json.loads(line))
        except json.JSONDecodeError:pass # Preserve damaged original bytes, parse valid lines only.
    first=next(e for e in events if e['event']=='SCAFFOLD_CONTEXT' and e.get('episode')==RID)
    start=datetime.strptime(RUN.name,'%Y%m%dT%H%M%S%fZ').replace(tzinfo=timezone.utc)
    prior=math.ceil((datetime.fromisoformat(boot['boot_utc'])-start).total_seconds()-first['elapsed_s']+2)
    assert 0<prior<10800
    DEST.mkdir(parents=True,exist_ok=False)
    (DEST/'mitm.c').write_bytes(source);save(DEST/'DERIVED_CHECKPOINT.json',derived)
    (DEST/'LEDGER_BEFORE.json').write_bytes((HOME/'LEDGER.json').read_bytes())
    pinned=[p for p in SOURCE.rglob('*') if p.is_file()]
    pinned+=list((RUN/(RID+'-analysis-commands')).glob('*.json'))
    pinned += [RUN/n for n in ('PROGRESS.jsonl','RUN_CLOCK.json','API_LEDGER.json')]
    pinned += [HOME/'shutdown-evidence-20261124.json',DEST/'mitm.c',DEST/'DERIVED_CHECKPOINT.json',DEST/'LEDGER_BEFORE.json',Path(__file__)]
    for eid,row in ledger['cells'].items():
        if row['status']=='completed':
            receipt=HOME/'receipts'/f'{eid}.json';assert digest(receipt)==row['receipt_sha256'];rc=load(receipt)
            for p,h in [(Path(row['run'])/rc['result_relative_to_run'],rc['result_sha256']),(Path(row['run'])/rc['transcript_relative_to_run'],rc['transcript_sha256'])]:
                assert digest(p)==h;pinned.append(p)
            pinned.append(receipt)
    plan=dict(study_episode_id=EID,runtime_episode_id=RID,original_entry=ledger['cells'][EID],completed_entries={k:v for k,v in ledger['cells'].items() if v['status']=='completed'},
        prior_wall_s=prior,prior_wall_method='Conservative run-name-to-recorded-boot upper bound minus first scaffold elapsed time, plus two seconds; damaged RUN_CLOCK retained.',
        start_step=14,remaining_turns=10,prior_api_requests=14,prior_unknown_reserved=0,
        checkpoint_path=str(DEST/'DERIVED_CHECKPOINT.json'),workspace_files={'mitm.c':digest(DEST/'mitm.c')},
        exact_vm_resume=False,workspace_incomplete=True,requires_amended_analysis=True,
        source_sha256={str(p.resolve()):digest(p) for p in pinned})
    save(PLAN,plan);(DEST/'PLAN.sha256').write_text(digest(PLAN)+'\n')
    return validate()

def validate():
    assert digest(PLAN)==(DEST/'PLAN.sha256').read_text().strip()
    plan=load(PLAN)
    for name,sha in plan['source_sha256'].items():assert digest(name)==sha,name
    assert derive(load(SOURCE/'CHECKPOINT.json'),[response(p) for p in sorted((SOURCE/'api').glob('*-response.json'))])==load(plan['checkpoint_path'])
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
        client=dict(scope_unknown_reserved=0,reasoning_tokens=0,reasoning_observed=False,total_tokens=cp['tokens_in']+cp['tokens_out'],reasoning_history={})
        for path in sorted((SOURCE/'api').glob('*-response.json')):
            body=response(path);client['reasoning_tokens']+=body['usage'].get('completion_tokens_details',{}).get('reasoning_tokens',0)
            for choice in body['choices']:
                m=choice['message'];reason=m.get('reasoning_content') or m.get('reasoning')
                if reason and isinstance(m.get('content'),str):client['reasoning_observed']=True;client['reasoning_history'].setdefault(m['content'],[]).append(reason)
        marker=dict(recovery_plan_sha256=digest(PLAN),resume_step=14,exact_vm_resume=False,workspace_incomplete=True,requires_amended_analysis=True,interrupted_tool_output='unknown',prior_wall_s=plan['prior_wall_s'])
        c.reviewed_recoveries={RID:dict(binding=pause_state.binding(),vm_identity={role:dict(settings=c.settings(role),qemu_sha256=digest(c.settings(role)['qemu'])) for role in ('analysis','oracle')},cell=cell.model_dump(mode='json'),configuration=load(SOURCE/'EPISODE_CONFIGURATION.json'),checkpoint=cp,prior_wall_s=plan['prior_wall_s'],api_requests=14,client=client,exposure=marker)}
        old_pair=pause_state.restore_pair
        @contextlib.contextmanager
        def pair(*args,**kw):
            with old_pair(*args,**kw) as result:
                from .workspace_transfer import restore_files
                manager=result[2];restore_files(manager.activate('analysis'),{'mitm.c':(DEST/'mitm.c').read_bytes()},plan['workspace_files'],manager.deadline)
                save(c.out/'SHUTDOWN_CONTINUATION.json',marker)
                yield result
        pause_state.restore_pair=pair
        try:return previous(c,configuration,cell,**kwargs)
        finally:pause_state.restore_pair=old_pair;c.reviewed_recoveries={}
    runtime.load=reviewed_load;pause_runtime.run_assignment=assignment

def main():
    p=argparse.ArgumentParser();p.add_argument('--prepare',action='store_true');p.add_argument('--run',action='store_true');p.add_argument('--hours',type=float,default=24);p.add_argument('--confirm');a=p.parse_args()
    plan=prepare() if a.prepare else validate()
    binding=bind('worker-03');binding['credential_policy']='configured'
    print(f"PASS offline: 5 completions preserved; turn15 next; 14 prior requests; {plan['prior_wall_s']} prior seconds; partial workspace; no command replay.",flush=True)
    if a.run:
        if not 4<=a.hours<=24 or a.confirm!=f'AUTHORIZE NEMOTRON80 worker-03 {a.hours:.2f}H':p.error('Exact authorized window required')
        install()
        from .guidance80_runtime import run
        run(binding,a.hours)

if __name__=='__main__':main()
