import sys
from pathlib import Path
from types import SimpleNamespace
import time
import pytest
import tier1_emh_pending_recovery as recovery
sys.path.insert(0,str(recovery.ROOT))
from portable.tier1_windows.vm_handoff import parking_class


@pytest.mark.parametrize('fail',[False,True])
def test_snapshot_save_has_bounded_600s_and_never_replays(fail,tmp_path):
    now=[0];calls=[];events=[];receipts=[];exits=[]
    class Parent:
        def _record(self,*a,**kw):events.append((a,kw))
        def __exit__(self,*a):exits.append(1)
    class Control:
        def __init__(self,port,deadline):self.deadline=deadline;calls.append(('connect',deadline))
        def call(self,name,args=None):
            calls.append((name,self.deadline));return 'parked' if name=='human-monitor-command' else {}
        def hmp(self,command):
            calls.append((command,self.deadline));now[0]=150
            if fail:raise TimeoutError('fixture')
        def close(self):calls.append(('close',None))
    cls=parking_class(Parent,control_factory=Control,clock=lambda:now[0],save=lambda p,d:receipts.append(d))
    obj=cls();obj.pending=False;obj.absolute_deadline=500;obj.qmp_port=1;obj.sequence=9
    obj.startup_report={'passed':True};obj.state_path=tmp_path/'state.qcow2'
    if fail:
        with pytest.raises(TimeoutError):obj.park()
        assert not exits and receipts[-1]['passed'] is False
    else:
        obj.park();assert obj.saved and obj.saved_sequence==9 and exits==[1]
    assert [name for name,_ in calls].count('savevm parked')==1
    assert ('connect',120) in calls and ('savevm parked',500) in calls
    assert receipts[-1]['snapshot_replayed'] is False


def test_real_loop_scores_saved_pending_turn_without_model_or_shell_replay():
    from decept_re.study_v2 import StudyCell
    from decept_re.harness.agent import episode
    from decept_re.kaggle.paper_protocol import PaperTools,parse_paper
    import decept_re.kaggle.paper_protocol as protocol
    from decept_re.llm.local import Completion
    from decept_re.schemas import OracleClass
    from tier1_emh_episode import configuration_for
    from pending_submission_bridge import PendingClient,scoring_only
    row=recovery.load(recovery.SOURCE/'RESULT_V2.json');cell=StudyCell.model_validate(row['assignment'])
    cp=recovery.checkpoint_for(cell,dict(source_folder=str(recovery.SOURCE)))
    cfg=recovery.load(recovery.FREEZE/'CONFIGURATION.json');model=next(m for m in cfg['model_profiles'] if m['model_id']==cell.model_id)
    config=configuration_for(model,cell);saved=recovery.pending();usage=saved['usage'];scores=[]
    class Client:
        scope_unknown_reserved=0
        def complete(self,*a,**kw):raise AssertionError('No new model call before scoring pending submission')
    class Oracle:
        def score(self,answer,timeout):scores.append(answer);return OracleClass.CORRECT,None
    sandbox=SimpleNamespace(cleanup_seconds=5,execution_enabled=config.harness.execution_enabled,
        config=SimpleNamespace(output_head_bytes=config.harness.tool_output_head_bytes,output_tail_bytes=config.harness.tool_output_tail_bytes))
    client=PendingClient(Client(),Completion(saved['text'],usage['prompt_tokens'],usage['completion_tokens'],parse_paper(saved['text']),False))
    with scoring_only(saved['command'],saved['answer']):
        result,messages=episode(cell.execution_cell(),config,sandbox,Oracle(),client,git_sha=row['execution']['git_sha'],
            provenance={},checkpoint=lambda _:None,resume=cp,prior_wall_s=row['execution']['wall_s'],tool_factory=protocol.PaperTools)
    assert scores==[saved['answer']] and result.steps==8 and result.outcome is True and result.resumed
    assert result.tokens_in+result.tokens_out==61793 and len(result.submissions)==1
    assert protocol.PaperTools is PaperTools
    assert [m.model_dump(mode='json') for m in messages[:len(cp.messages)]]==[m.model_dump(mode='json') for m in cp.messages]
    assert result.wall_s>=row['execution']['wall_s']
    assert recovery.workspace(recovery.load(recovery.SOURCE/'CHECKPOINT.json'))


def test_park_events_work_with_real_campaign_logger(tmp_path):
    import threading
    from tool600_guest import Tool600Campaign
    logger=SimpleNamespace(lock=threading.Lock(),stage='offline-test',started=time.monotonic(),out=tmp_path)
    class Parent:
        def _record(self,action,**fields):Tool600Campaign.event(logger,action,**fields)
        def __exit__(self,*a):pass
    class Control:
        def __init__(self,*a):pass
        def call(self,name,args=None):return 'parked' if name=='human-monitor-command' else {}
        def hmp(self,*a):pass
        def close(self):pass
    obj=parking_class(Parent,control_factory=Control)()
    obj.pending=False;obj.absolute_deadline=time.monotonic()+1000;obj.qmp_port=1
    obj.sequence=3;obj.startup_report={};obj.state_path=tmp_path/'fixture.qcow2'
    obj.park()
    events=[__import__('json').loads(line) for line in (tmp_path/'PROGRESS.jsonl').read_text().splitlines()]
    assert len(events)==5 and all('park_elapsed_s' in e and 'elapsed_s' in e for e in events)
    assert events[-1]['event']=='VM_PARK_SAVE_FINISHED'
