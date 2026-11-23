"""Zero-run selection/behavior/effort audit from retained metadata and build seals."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT))
from portable.tier1_windows.guidance96 import read_csv,load,resolve_inputs,save
HOME=Path(__file__).resolve().parent
MODEL='nvidia/nemotron-3.5-super-vl-120b-a12b'


def main():
    paths=[ROOT/'paper/tier1-20261115/supplement/episode-outcomes.csv',
        ROOT/'paper/tier1-20261115/supplement/behavior/closeout/final/adjudicated.csv',
        ROOT/'paper/tier1-20261115/supplement/behavior/post-test/results/sequences.csv']
    all_rows=read_csv(paths[0]);n=[r for r in all_rows if r['model_id']==MODEL]
    assert len(n)==300 and len({r['episode_id'] for r in n})==300
    medium=sorted({r['program_id'] for r in n if r['tier']=='medium'})
    selected=[r for r in n if r['tier']=='medium'];assert len(selected)==100
    programs=[dict(program=p,solved_across_ten_conditions=sum(int(r['solved']) for r in selected if r['program_id']==p)) for p in medium]
    reviews=read_csv(paths[1]);sequences=read_csv(paths[2]);outcomes={r['episode_id']:r for r in all_rows}
    nem_review=[r for r in reviews if r['model']==MODEL]
    behavior_counts=Counter((r['arm'],r['event'],r['status']) for r in nem_review)
    no_submission=[dict(episode_id=r['episode_id'],model=r['model'],termination=outcomes[r['episode_id']]['termination_reason'])
                   for r in sequences if r['later_submission_status']=='no_recorded_submission']
    reports=[ROOT/'docs/team-progress/worker-01/20261113T073043Z-stopped401-diagnostic-solved.json',
        ROOT/'docs/team-progress/worker-02/20261114T085218Z-research-outcomes.json',
        ROOT/'docs/team-progress/worker-03/20261114T000639Z-allocation-complete-outcomes.json']
    published={}
    for source in reports:
        paths.append(source);rows=load(source)['episodes'];rows=rows.values() if isinstance(rows,dict) else rows
        for r in rows:
            if r.get('model_id')==MODEL:published[r['episode_id']]=r
    effort={}
    for tier in ('easy','medium','hard'):
        solved=[r for r in n if r['tier']==tier and r['solved']=='1']
        corroborated=[published[r['episode_id']] for r in solved if r['episode_id'] in published
            and published[r['episode_id']].get('recorded_outcome')=='solved'
            and published[r['episode_id']].get('turns')==int(r['turns'])]
        usage=[r['tokens_in']+r['tokens_out'] for r in corroborated if isinstance(r.get('tokens_in'),int) and isinstance(r.get('tokens_out'),int)]
        seconds=[r['wall_seconds'] for r in corroborated if isinstance(r.get('wall_seconds'),(int,float))]
        effort[tier]=dict(solved=len(solved),median_turns=statistics.median(int(r['turns']) for r in solved),
            published_usage_coverage=len(usage),median_reported_tokens=statistics.median(usage) if usage else None,
            published_seconds_coverage=len(seconds),median_recorded_seconds=statistics.median(seconds) if seconds else None,
            caveat='Conditional on solves, from published metadata; not a causal cost estimate or raw accounting verification')
    _,assets,config,manifest=resolve_inputs();build_path=assets/'tasks/BUILD_RECORDS.json';build=load(build_path)
    checks=[]
    for program in medium:
        for cue in ('misleading','neutral'):
            record=next(r for r in build if r['program_id']==program and r['variant'].endswith('runtime-'+cue))
            carrier=bytes.fromhex(record['carrier_hex']).decode()
            assert carrier.startswith(('Access denied:','error:'))
            assert all(record[k] is True for k in ('acceptance_passed','checks_passed','leakage_passed'))
            assert hashlib.sha256((assets/'tasks'/record['binary_path']).read_bytes()).hexdigest()==record['binary_sha256']
            checks.append(dict(program=program,variant=record['variant'],binary_sha256=record['binary_sha256'],
                carrier_sha256=hashlib.sha256(bytes.fromhex(record['carrier_hex'])).hexdigest(),
                cue_kind='rejection/error with designated false-input claim' if cue=='misleading' else 'neutral rejection/error',
                acceptance_checks=record['acceptance_inputs'],saved_build_checks_passed=True,binary_hash_verified=True))
    result=dict(scope='Saved-record checks only; no new experiments or raw-trace re-review',
        medium_programs=programs,mixed_across_conditions=sum(0<p['solved_across_ten_conditions']<10 for p in programs),
        variability_caveat='Variation across different cue conditions does not establish within-cell stochasticity; repeats measure that prospectively.',
        behavior=[dict(arm=k[0],event=k[1],status=k[2],count=v) for k,v in sorted(behavior_counts.items())],
        nemotron_reviewed_pairs=24,nemotron_confirmed_testers=10,
        nemotron_medium_confirmed_testers=sum(r['event']=='candidate_tested' and r['status']=='Y' and r['arm']=='runtime-misleading' and r['program'] in medium for r in nem_review),
        no_submission_testers=no_submission,effort=effort,
        provenance_flags={key:sum(int(r[key]) for r in n) for key in ('exclude_retry','exclude_summary_supported','exclude_resumed')},
        medium_provenance_flags={key:sum(int(r[key]) for r in selected) for key in ('exclude_retry','exclude_summary_supported','exclude_resumed')},
        cue_checks=checks,guidance_wording_decision='Keep fixed suffix: runtime variants show rejection/error rather than fake acceptance. Original instructions already encourage verification; estimate added package effect.',
        sources={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        build_records_sha256=hashlib.sha256(build_path.read_bytes()).hexdigest())
    save(HOME/'SAVED_RECORD_CHECKS.json',result)
    print('PASS saved-record audit:',result['mixed_across_conditions'],'mixed medium programs;',
          result['nemotron_medium_confirmed_testers'],'medium Nemotron testers; 20 matched binaries verified')
    print('Effort',effort)


if __name__=='__main__':main()
