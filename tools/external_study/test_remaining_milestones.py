"""Offline dispatch integrity and global-gate tests. Never executes study work."""
import csv
import importlib.util
from pathlib import Path

import pytest

ROOT=Path(__file__).resolve().parents[2]
def module(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/f'{name}.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

split=module('make_external_remaining_split');gate=module('external_milestone_status')
FOLDER=ROOT/'docs/external-study-milestones870-20261211'
def read(name):
    with (FOLDER/name).open(encoding='utf-8') as f:return list(csv.DictReader(f))


def test_final_shares_nested_coverage_and_block_ownership():
    full=read('schedule_full_design.csv');remaining=read('queue_all.csv');done=read('completed_nemotron_baselines.csv')
    split.validate(full,remaining,done)
    assert [r['milestone'] for r in remaining]==sorted(r['milestone'] for r in remaining)
    with (ROOT/'docs/external-study-qualified-20261211/schedule_all.csv').open() as f:original={r['episode_id']:r for r in csv.DictReader(f)}
    for r in full:
        for key in ['program_id','condition_code','model_id','analysis_sha256','oracle_sha256','corpus_id','milestone']:
            assert r[key]==original[r['episode_id']][key]
    for host in split.HOSTS:
        queue=read('queue_'+host+'.csv')
        assert [int(r['queue_index']) for r in queue]==list(range(1,len(queue)+1))
        concatenated=[]
        for stage in range(1,5):concatenated+=read(f'M{stage}/queue_{host}.csv')
        assert concatenated==queue


def test_global_gate_requires_every_host_and_opens_only_next_stage():
    initial=gate.status(FOLDER,[]);assert initial['active_milestone']=='M1'
    assert sum(len(v) for v in initial['dispatchable_by_host'].values())==435
    rows=read('queue_all.csv');m1=[r['episode_id'] for r in rows if r['milestone']=='M1']
    assert gate.status(FOLDER,m1[:-1])['active_milestone']=='M1'
    assert gate.status(FOLDER,m1)['active_milestone']=='M2'
    assert gate.status(FOLDER,[r['episode_id'] for r in rows])['active_milestone'] is None


def test_duplicate_or_unknown_completion_ids_rejected():
    with pytest.raises(ValueError):gate.status(FOLDER,['unknown'])
    eid=read('queue_all.csv')[0]['episode_id']
    with pytest.raises(ValueError):gate.status(FOLDER,[eid,eid])
