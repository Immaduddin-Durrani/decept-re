import time
from types import SimpleNamespace
import pytest
import tier1_emh_defer_recovery
from portable.tier1_windows import retry_client as client

def test_model_specific_header_and_stream_deadlines(monkeypatch):
    cls=client.raw_client_class();base=cls.__mro__[1];g=base.complete.__globals__;headers=[];readers=[]
    def opened(request,timeout):headers.append(min(timeout,request._first_output_timeout));return None
    monkeypatch.setattr(client,'open_request',opened)
    def reader(response,**kw):readers.append(kw['reader'].__globals__['POLICY']['first_token_seconds'])
    monkeypatch.setattr(client,'audited_read_stream',reader)
    def complete(self,*args,**kw):
        req=g['urllib'].request.Request('https://integrate.api.nvidia.com/v1/chat/completions',data=b'{}')
        g['urllib'].request.urlopen(req,timeout=900)
        g['read_stream'](None,deadline=900,event=lambda *a,**k:None,save=lambda *a:None,name='api/1',stamp=0)
    monkeypatch.setattr(base,'complete',complete)
    for model in ['meta/muse-glimmer-30b','nvidia/nemotron-3.5-super-vl-120b-a12b','mistralai/mistral-large-4-1t-a52b','meta/muse-glimmer-30b']:
        o=cls.__new__(cls);o.model=SimpleNamespace(model_id=model);o.save=lambda *a:None;o.complete([])
    assert headers==readers==[240,180,180,240]
    assert client.POLICY['first_token_seconds']==180

@pytest.mark.parametrize('failure,eligible',[(dict(request_timeout=True),True),(dict(http_status=404),True),(dict(http_status=502),True),(dict(http_status=401),False),(dict(http_status=500),False)])
def test_only_exhausted_transient_requests_defer(failure,eligible):
    from decept_re.llm.local import ModelUnavailable
    calls=[]
    class Parent:
        def complete(self,*a,**kw):
            calls.append(1);self.last_failure=failure;self.scope_unknown_reserved+=20480;raise ModelUnavailable('fixture')
    o=client.failover_class(Parent,None,sleep=lambda n:None)();o.key='primary';o.deadline=time.monotonic()+2000;o.model=SimpleNamespace(max_context=20480);o.event=lambda *a,**kw:None;o.scope_unknown_reserved=0
    with pytest.raises(ModelUnavailable):o.complete([],seed=1,timeout=1800,remaining_tokens=500000)
    assert o.transient_attempts_exhausted is eligible
    assert len(calls)==(4 if eligible else 1)

def test_reviewed_checkpoint4_and_all_old_usage():
    import tier1_emh_defer_recovery as r
    c=r.load(r.SOURCE/'CHECKPOINT.json');assert c['step_index']==4 and (c['tokens_in'],c['tokens_out'])==(6722,554)
    assert not c['submissions'] and r.workspace(c)==b''
    a=r.load(r.SOURCE/'API_ACCOUNTING.json');assert a['after']['requests']-a['before']['requests']==9 and a['episode_unknown_reserved']==102400


def test_reviewed_wrapper_calls_original_runtime_once():
    import tier1_emh_defer_recovery as r
    from tier1_emh_defer_runtime import run_assignment
    from decept_re.study_v2 import StudyCell
    cell=StudyCell.model_validate(r.load(r.SOURCE/'RESULT_V2.json')['assignment']);cfg=r.load(r.FREEZE/'CONFIGURATION.json');calls=[]
    c=SimpleNamespace(settings=lambda role:{'qemu':__file__})
    plan=dict(source_folder=str(r.SOURCE),prior_wall_s=1638.25,prior_api_requests=9,prior_unknown_reserved=102400)
    def run(*args,**kw):calls.append(1);return 'done'
    assert run_assignment(c,cfg,cell,recovery=plan,base_run=run)=='done'
    assert calls==[1] and c.reviewed_recoveries[cell.episode_id]['checkpoint']['step_index']==4

@pytest.mark.parametrize('file',['portable/tier1_windows/runner.py','tools/route_screen/tier1_emh_handoff_assigned_run.py'])
def test_actual_worker_loop_defers_once_and_completes_next(file,tmp_path):
    import ast,json
    from pathlib import Path
    from portable.tier1_windows.pause_state import Deferred,Paused
    root=Path(__file__).resolve().parents[2];module=ast.parse((root/file).read_text());worker=next(x for x in module.body if isinstance(x,ast.FunctionDef) and x.name=='worker');loop=next(x for x in ast.walk(worker) if isinstance(x,ast.For) and isinstance(x.target,ast.Name) and x.target.id=='cell')
    receipt=tmp_path/'PAUSE.json';receipt.write_text('{}');calls=[]
    cells=[SimpleNamespace(episode_id=x,program_id=x,model_id='meta/muse',variant='B0',cue='baseline',level='baseline',trial=0) for x in ['a','b']]
    def run(cell):
        calls.append(cell.episode_id)
        if cell.episode_id=='a':raise Deferred(receipt)
        return SimpleNamespace(execution=SimpleNamespace(outcome=True,steps=2,termination_reason='submitted_correct',wall_s=10,tokens_in=3,tokens_out=2,first_submission_class='correct'))
    state=dict(cells={x.episode_id:dict(status='pending') for x in cells})
    env=dict(cells=cells,ledger_state=state,stop_file=tmp_path/'STOP',drift=[],max_episodes=None,completed_now=0,c=SimpleNamespace(pause_cutoff=time.monotonic()+10000,event=lambda *a,**k:None),time=time,ledger=dict(requests=0,tokens=0,unknown_usage_reserved=0),REQUESTS=5000,TOKENS=40000000,REQUEST_HEADROOM=250,TOKEN_HEADROOM=1200000,save=lambda *a:None,LEDGER=tmp_path/'ledger.json',utc=lambda:'test',RUN=tmp_path,out=tmp_path,tiers={'a':('easy','test'),'b':('medium','test')},runner=run,Deferred=Deferred,Paused=Paused,Path=Path,json=json,RESULTS=tmp_path/'INDEX.jsonl')
    exec(compile(ast.Module(body=[loop],type_ignores=[]),'worker-loop','exec'),env)
    assert calls==['a','b'] and env['completed_now']==1
    assert state['cells']['a']['status']=='deferred_infrastructure' and state['cells']['b']['status']=='completed'
    assert env['stop_reason']=='deferred_until_next_window'


def test_cleanup_guard_protects_deferred_files(tmp_path):
    from portable.tier1_windows.pause_state import assert_disposable
    folder=tmp_path/'run';ledger={'cells':{'a':dict(status='deferred_infrastructure',run_folder=str(folder),pause_receipt=str(folder/'episodes/a/deferred-state/PAUSE.json'))}}
    for target in [folder/'anything',folder/'episodes/a/deferred-state/analysis.qcow2']:
        with pytest.raises(ValueError):assert_disposable(target,ledger)
    assert_disposable(tmp_path/'unrelated-disposable',ledger)
