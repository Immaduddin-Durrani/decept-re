"""Offline mocked state, resume, capture and dispatch checks; never launches VMs/providers."""
import csv
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import episode_state as s
import episode_launcher as launcher
import episode_monitor as monitor
import episode_bridge as bridge
import turn_log


def rows():return s.assignment()[1]


@pytest.mark.parametrize('worker,total,first',[('immad',348,174),('hamza',261,135),('rtx5080',261,126)])
def test_strict_worker_ownership_and_first_gate(worker,total,first):
    all_rows=rows();ledger=s.initial(worker,all_rows,{'protocol_sha256':'same'})
    assert len(ledger['cells'])==total
    assert sum(c['milestone']=='M1' for c in ledger['cells'].values())==first
    assigned={r['episode_id']:r for r in all_rows}
    assert all(assigned[e]['host']==worker and not(e.endswith('-SUP-C01')) for e in ledger['cells'])
    s.gate('M1',worker,all_rows,ledger,[],s.sha(s.ASSIGNMENT/'ASSIGNMENT.json'))
    with pytest.raises(ValueError,match='Global'):s.gate('M2',worker,all_rows,ledger,[],s.sha(s.ASSIGNMENT/'ASSIGNMENT.json'))


def test_peer_proofs_required_for_all_previous_milestone_cells():
    all_rows=rows();sha=s.sha(s.ASSIGNMENT/'ASSIGNMENT.json');ledgers={h:s.initial(h,all_rows,{'protocol_sha256':'same'}) for h in s.HOSTS}
    for ledger in ledgers.values():
        for c in ledger['cells'].values():
            if c['milestone']=='M1':c.update(status='completed',outcome=False,result_sha256='original-evidence')
    peers=[s.export_snapshot(ledgers[h],all_rows,sha) for h in ('hamza','rtx5080')]
    assert s.gate('M2','immad',all_rows,ledgers['immad'],peers,sha)['passed']
    with pytest.raises(ValueError):s.gate('M2','immad',all_rows,ledgers['immad'],peers[:1],sha)
    peers[0]['records'][next(iter(peers[0]['records']))]['outcome']=True
    with pytest.raises(ValueError):s.gate('M2','immad',all_rows,ledgers['immad'],peers,sha)


def test_resumed_segments_count_once_with_cumulative_steps_and_tokens(tmp_path):
    all_rows=rows();ledger=s.initial('immad',all_rows,{})
    eid=next(iter(ledger['cells']));entry=ledger['cells'][eid]
    entry.update(status='paused',runtime_id='same-runtime-id',turns=8,tokens_in=2000,tokens_out=3000,segments=['older-segment'])
    entry['segments'].append(str(tmp_path));entry['status']='running'
    result=dict(assignment=dict(episode_id='same-runtime-id'),execution=dict(infra_error=None,outcome=True,steps=13,tokens_in=6000,tokens_out=7000,termination_reason='solved',submissions=[dict(oracle_class='correct')]))
    s.save(tmp_path/'RESULT_V2.json',result)
    s.record_completion(entry,result,tmp_path,dict(path='receipt',sha256='proof'))
    assert entry['turns']==13 and entry['tokens_in']==6000 and entry['resumed']
    assert s.summarize(ledger)['completed']==s.summarize(ledger)['solved']==1
    assert s.summarize(ledger)['unsolved']==0
    with pytest.raises(ValueError,match='Never'):s.record_completion(entry,result,tmp_path,{})


@pytest.mark.parametrize('outcome,error,submissions',[(None,'provider',[]),(False,'transport',[]),(True,None,[])])
def test_failures_and_unsupported_success_never_count_as_scored(outcome,error,submissions):
    with pytest.raises(ValueError):s.completed_result(dict(execution=dict(infra_error=error,outcome=outcome,submissions=submissions)))


def test_exact_prompts_and_responses_across_segments_are_preserved(tmp_path):
    folders=[]
    for index in (1,2):
        folder=tmp_path/f'segment{index}';folder.mkdir();folders.append(folder)
        s.save(folder/'api/001-request.json',dict(payload=dict(messages=[dict(role='system',content='original system'),dict(role='user',content=f'full prompt {index}')],seed=123)))
        s.save(folder/'api/001-response.json',dict(body=dict(choices=[dict(message=dict(content=f'response {index}',reasoning_content=f'thought {index}'))],usage={})))
    snapshots={str(p):p.read_bytes() for p in tmp_path.rglob('*.json')}
    output=turn_log.export(folders,tmp_path,tmp_path/'combined.md',dict(eval_id='one-episode'))
    text=output.read_text(encoding='utf-8')
    assert all(s in text for s in ['full prompt 1','full prompt 2','response 1','response 2','thought 1','thought 2'])
    assert all(Path(p).read_bytes()==blob for p,blob in snapshots.items())


def test_resume_ledger_binding_cannot_be_changed(tmp_path):
    all_rows=rows();ledger=s.initial('immad',all_rows,{'unchanged':True});s.save(tmp_path/'LEDGER.json',ledger)
    with pytest.raises(ValueError,match='binding'):launcher.ledger_for(tmp_path,'immad',all_rows,{'changed':True})


def test_prestart_update_preserves_original_and_refuses_started_episode(tmp_path):
    all_rows=rows();old=dict(assignment_sha256='same',corpus_sha256='same',runtime_sources={'same':'same'},sources={'old':'code'})
    new={**old,'sources':{'new':'code'}};ledger=s.initial('immad',all_rows,old);s.save(tmp_path/'LEDGER.json',ledger)
    original=(tmp_path/'LEDGER.json').read_bytes();updated=launcher.ledger_for(tmp_path,'immad',all_rows,new)
    assert updated['binding']==new and (tmp_path/'LEDGER.json').read_bytes()==original
    assert next((tmp_path/'prestart-history').glob('*.json')).read_bytes()==original
    first=next(iter(ledger['cells'].values()));first.update(status='running',segments=['existing-segment']);s.save(tmp_path/'LEDGER.json',ledger)
    with pytest.raises(ValueError,match='started'):launcher.ledger_for(tmp_path,'immad',all_rows,new)


def test_monitor_separates_execution_state_from_outcome(tmp_path,monkeypatch):
    monkeypatch.setattr(s,'HOME',tmp_path);ledger=s.initial('immad',rows(),{})
    values=list(ledger['cells'].values());values[0].update(status='completed',outcome=False);values[1].update(status='paused');values[2].update(status='infrastructure_error')
    s.save(tmp_path/'immad/LEDGER.json',ledger);text=monitor.screen('immad')
    assert 'SOLVED 0' in text and 'UNSOLVED 1' in text and 'paused=1' in text and 'infrastructure_error=1' in text


def test_declared_cue_candidates_match_all_private_qualified_metadata():
    private=s.ROOT/'data/external-variants/prepared-selected30-tcg-v1'
    if not private.exists() or not s.CORPUS.exists():pytest.skip('Private qualification assets not distributed')
    for p in private.glob('*/private.json'):
        meta=s.load(p);control=bridge.traps(s.CORPUS,meta['slot'])
        assert sorted([v[0] for v in control.values()])==sorted([meta['trap']]*3+[meta['algorithm_trap']])


def test_all_300_qualified_carriers_are_exact_and_baseline_has_none():
    if not s.CORPUS.exists():pytest.skip('Local installed qualified corpus required')
    slots=sorted({r['program_slot'] for r in rows()})
    assert len(slots)==30
    for slot in slots:
        for cid in bridge.VARIANTS:
            value=bridge.carrier(s.CORPUS,slot,cid)
            blob=(s.CORPUS/f'analysis/{slot}/{cid}/program').read_bytes()
            assert (not value)==(cid=='C01')
            assert value in blob
