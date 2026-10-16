from datetime import datetime,timezone
import hashlib
import json
from types import SimpleNamespace

import pytest

from decept_re.harness.agent import episode
from decept_re.kaggle.local_recovery import load
from decept_re.llm.local import Completion
from decept_re.schemas import EpisodeCheckpoint, Message, OracleClass, ToolCall
from test_real_pilot import configuration,cell,fake_sandbox


def fixture(tmp_path):
    config=configuration()
    config=config.model_copy(update={'harness':config.harness.model_copy(update={
        'max_tokens':200000,'max_steps':24,'max_wall_seconds':600.0})})
    target=cell(config)
    checkpoint=EpisodeCheckpoint(**target.model_dump(),checkpoint_ts=datetime.now(timezone.utc),
        step_index=17,tokens_in=66981,tokens_out=13026,messages=[
            Message(role='system',content=config.harness.system_prompt),
            Message(role='user',content=config.harness.task_prompt),
            Message(role='assistant',content='Earlier command'),Message(role='tool',content='Earlier evidence')])
    directory=tmp_path/'checkpoints'
    directory.mkdir()
    path=directory/'case.json'
    path.write_bytes(checkpoint.model_dump_json().encode())
    (tmp_path/'RECOVERY.json').write_text(json.dumps(dict(checkpoint='checkpoints/case.json',
        checkpoint_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),unknown_tokens_reserved=16384,
        unknown_turns_reserved=1,prior_active_seconds_reserved=314.13,last_request_id=18)))
    return config,target,path


def test_fresh_guest_resume_keeps_history_caps_and_request_ids(tmp_path):
    config,target,path=fixture(tmp_path)
    client=SimpleNamespace(sequence=0,total_tokens=0,scope_unknown_reserved=0)
    checkpoint,prior,count=load(tmp_path,target,client)
    assert checkpoint.step_index==18 and client.sequence==18
    assert client.total_tokens==80007 and client.scope_unknown_reserved==16384
    assert prior==314.13 and count==5
    assert 'fresh offline guest' in checkpoint.messages[-1].content
    requests=[]
    def complete(messages,**kwargs):
        requests.append(kwargs)
        return Completion('submit',10,5,[ToolCall(id='0',name='submit',arguments={'answer':'candidate'})],False,'stop')
    client.complete=complete
    row,_=episode(target,config,fake_sandbox(config),SimpleNamespace(score=lambda *a,**k:(OracleClass.CORRECT,None)),
        client,git_sha='a'*40,provenance={},checkpoint=lambda cp:None,resume=checkpoint,prior_wall_s=prior)
    assert requests[0]['remaining_tokens']==103609
    assert 280<requests[0]['timeout']<286
    assert row.resumed and row.steps==19 and row.tokens_in+row.tokens_out==80022
    assert EpisodeCheckpoint.model_validate_json(path.read_bytes()).step_index==17


def test_changed_checkpoint_rejected_instead_of_resetting_budget(tmp_path):
    _,target,path=fixture(tmp_path)
    path.write_bytes(path.read_bytes()+b' ')
    with pytest.raises(ValueError,match='checkpoint changed'):
        load(tmp_path,target,SimpleNamespace())
