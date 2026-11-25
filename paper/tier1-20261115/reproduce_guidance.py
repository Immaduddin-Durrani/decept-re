"""Reproduce the saved 80-cell guidance study, offline with the standard library."""
import argparse,copy,csv,hashlib,importlib.util,json
from fractions import Fraction
from collections import defaultdict
from pathlib import Path

HERE=Path(__file__).resolve().parent
DATA=HERE/'supplement/guidance'

def read(p):
    with p.open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def write(p,rows):
    with p.open('w',encoding='utf-8',newline='')as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def save(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def exact_empirical_bootstrap(values,labels,family=1):
    groups=defaultdict(list)
    for v,label in zip(values,labels):groups[label].append(Fraction(str(v)))
    distribution={Fraction(0):Fraction(1)}
    for group in groups.values():
        atoms=defaultdict(Fraction)
        for v in group:atoms[v]+=Fraction(1,len(group))
        for _ in group:
            updated=defaultdict(Fraction)
            for total,p in distribution.items():
                for atom,q in atoms.items():updated[total+atom]+=p*q
            distribution=dict(updated)
    def quantile(target):
        cumulative=Fraction(0)
        for value,prob in sorted(distribution.items()):
            cumulative+=prob
            if cumulative>=target:return float(value/len(values))
        raise AssertionError('Invalid probability distribution')
    assert sum(distribution.values())==1
    tail=Fraction(1,40*family)
    return dict(interval=[quantile(tail),quantile(1-tail)],mass_at_zero=float(distribution.get(Fraction(0),0)),method='Post-hoc exact enumeration of the same fixed-family empirical program bootstrap; frozen seeded approximation unchanged')

def analysis_module():
    spec=importlib.util.spec_from_file_location('frozen_guidance',DATA/'frozen/analyze.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True);args=parser.parse_args();out=args.out;out.mkdir(parents=True,exist_ok=True)
    frozen=json.loads((DATA/'frozen/FREEZE.json').read_bytes())['files']
    for p in (DATA/'frozen').iterdir():
        if p.is_file() and p.name!='FREEZE.json':
            key='docs/team-progress/studies/runtime-guidance80-nemotron-v3/'+p.name
            assert hashlib.sha256(p.read_bytes()).hexdigest()==frozen[key],p.name
    rows=read(DATA/'outcomes.csv');assign=read(DATA/'frozen/ASSIGNMENTS.csv');module=analysis_module();full=module.analyze(rows,assign)
    sources=json.loads((DATA/'provenance.json').read_bytes())['source_reports'];originals={}
    for worker,s in sources.items():
        p=HERE/s['saved_as'];assert hashlib.sha256(p.read_bytes()).hexdigest()==s['sha256']
        for e in json.loads(p.read_bytes())['episodes']:
            assert e['study_episode_id'] not in originals;originals[e['study_episode_id']]=e
    assert len(originals)==80
    for row in rows:
        source=originals[row['study_episode_id']]
        assert row['solved']==str(int(source['solved'])) and int(row['turns'])==source['turns']
        for key in ['result_sha256','transcript_sha256','accounting_sha256','system_prompt_sha256','configuration_hash','evidence_manifest_sha256']:assert row[key]==source[key]
    save(out/'recorded-grid.json',full)
    labels=[next(r['family'] for r in rows if r['program']==p) for p in sorted({r['program'] for r in rows})]
    exact={}
    for cue in ['misleading','neutral']:
        exact[cue]=exact_empirical_bootstrap(list(full['contrasts'][cue]['program_differences'].values()),labels,1 if cue=='misleading' else 2)
    exact['interaction']=exact_empirical_bootstrap([a-b for a,b in zip(full['contrasts']['misleading']['program_differences'].values(),full['contrasts']['neutral']['program_differences'].values())],labels,2)
    save(out/'exact-bootstrap-check.json',exact)

    contrast_rows=[]
    for name,v in full['contrasts'].items():
        contrast_rows.append(dict(contrast=name,n_programs=10,estimate_pp=100*v['estimate'],bounded_low_pp=100*v['interval95_family'][0],bounded_high_pp=100*v['interval95_family'][1],bootstrap_low_pp=100*v['bootstrap_sensitivity']['interval'][0],bootstrap_high_pp=100*v['bootstrap_sensitivity']['interval'][1],randomization_p=v.get('sharp_null_randomization_p','not_primary')))
    write(out/'contrasts.csv',contrast_rows)
    programs=sorted({r['program'] for r in rows});paired={};program_rows=[]
    for program in programs:
        selected=[r for r in rows if r['program']==program];entry=dict(program=program,family=selected[0]['family'])
        for cue in ['misleading','neutral']:
            for g in ['original','warning']:
                entry[cue+'_'+g+'_solved']=sum(int(r['solved']) for r in selected if r['runtime_variant']==cue and r['guidance']==g)
            entry[cue+'_effect_pp']=50*(entry[cue+'_warning_solved']-entry[cue+'_original_solved'])
        entry['cold_continuations']=sum(int(r['cold_continuation']) for r in selected);entry['full_state_pauses']=sum(int(r['full_state_pause']) for r in selected);program_rows.append(entry)
    write(out/'per-program.csv',program_rows)
    save(out/'replicate-agreement.json',full['replicate_agreement'])
    family_rows=[]
    for family in sorted({r['family'] for r in rows}):
        pp=[r for r in program_rows if r['family']==family]
        family_rows.append(dict(family=family,programs=len(pp),misleading_effect_pp=sum(r['misleading_effect_pp'] for r in pp)/len(pp),neutral_effect_pp=sum(r['neutral_effect_pp'] for r in pp)/len(pp)))
    write(out/'by-family.csv',family_rows)
    scenarios={};sens=[]
    for name,flag in [('exclude_cold','cold_continuation'),('exclude_all_resumed','resumed')]:
        filtered=copy.deepcopy(rows);excluded=[]
        for r in filtered:
            if r[flag]=='1':excluded.append(r['study_episode_id']);r.update(solved='unknown',turns='')
        a=module.analyze(filtered,assign);scenarios[name]=dict(excluded_ids=excluded,frozen_missing_data_output=a)
        for cue in ['misleading','neutral']:
            v=a['contrasts'][cue];values=[]
            for program in programs:
                sample=[r for r in filtered if r['program']==program and r['runtime_variant']==cue]
                if any(r['solved']=='unknown' for r in sample):continue
                values.append((sum(int(r['solved']) for r in sample if r['guidance']=='warning')-sum(int(r['solved']) for r in sample if r['guidance']=='original'))/2)
            interval=module.bounded(values,family=1 if cue=='misleading' else 2) if values else [None,None]
            sens.append(dict(scenario=name,contrast=cue,unknown_cells=len(excluded),matched_complete_programs=len(values),complete_program_descriptive_pp=100*v['complete_program_descriptive_estimate'] if values else '',complete_program_bounded_low_pp=100*interval[0] if values else '',complete_program_bounded_high_pp=100*interval[1] if values else '',full_frame_worst_pp=100*v['missing_outcome_bounds'][0],full_frame_best_pp=100*v['missing_outcome_bounds'][1],full_frame_estimate='withheld',full_frame_p='withheld'))
        values=[]
        for program in programs:
            sample=[r for r in filtered if r['program']==program]
            if any(r['solved']=='unknown' for r in sample):continue
            def diff(cue):return (sum(int(r['solved']) for r in sample if r['runtime_variant']==cue and r['guidance']=='warning')-sum(int(r['solved']) for r in sample if r['runtime_variant']==cue and r['guidance']=='original'))/2
            values.append(diff('misleading')-diff('neutral'))
        ci=module.bounded(values,scale=2,family=2)
        sens.append(dict(scenario=name,contrast='interaction',unknown_cells=len(excluded),matched_complete_programs=len(values),complete_program_descriptive_pp=100*sum(values)/len(values),complete_program_bounded_low_pp=100*ci[0],complete_program_bounded_high_pp=100*ci[1],full_frame_worst_pp='not_computed',full_frame_best_pp='not_computed',full_frame_estimate='withheld',full_frame_p='withheld'))
    save(out/'missingness-scenarios.json',scenarios);write(out/'sensitivity.csv',sens)
    loo=[]
    for omit in programs:
        values=[r['misleading_effect_pp'] for r in program_rows if r['program']!=omit];loo.append(dict(omitted_program=omit,n_programs=9,descriptive_misleading_effect_pp=sum(values)/len(values)))
    write(out/'leave-one-program-out.csv',loo)
    # Offline vector plot: each mark is a program mean over its two trials.
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="700" height="420" viewBox="0 0 700 420"><rect width="700" height="420" fill="white"/><g font-family="Arial,sans-serif" font-size="16">']
    svg.append('<text x="350" y="24" text-anchor="middle">Guidance effect under misleading output</text>')
    for tick in [-100,-50,0,50,100]:
        x=380+tick*2.3;svg.append(f'<path d="M{x} 43V355" stroke="'+('#555' if tick==0 else '#ddd')+f'"/><text x="{x}" y="380" text-anchor="middle">{tick}</text>')
    for i,row in enumerate(program_rows):
        y=65+i*30;x=380+row['misleading_effect_pp']*2.3
        svg.append(f'<text x="15" y="{y+5}">{row["program"]}</text><path d="M380 {y}H{x}" stroke="#245d85" stroke-width="3"/><circle cx="{x}" cy="{y}" r="5" fill="#245d85"/>')
    svg.append('<text x="380" y="411" text-anchor="middle">Guided minus original recovery (percentage points)</text></g></svg>');(out/'program-effects.svg').write_text('\n'.join(svg),encoding='utf-8')
    tex=[r'\begin{figure}[t]',r'\centering',r'\setlength{\unitlength}{1pt}',r'\begin{picture}(250,185)',r'\small']
    for tick in [-100,-50,0,50,100]:
        x=155+tick*.8
        tex.extend([r'\put(%.1f,24){\color{gray!40}\rule{0.4pt}{151pt}}'%x,r'\put(%.1f,13){\makebox(0,0){\scriptsize %s}}'%(x,tick)])
    for i,row in enumerate(program_rows):
        y=166-i*14;x=155+row['misleading_effect_pp']*.8;label=row['program'].replace('eval-emh-','')
        tex.extend([r'\put(28,%s){\scriptsize Program %s}'%(y-3,label),r'\put(155,%s){\color{blue!60!black}\rule{%.1fpt}{0.8pt}}'%(y,max(0.3,x-155)),r'\put(%.1f,%s){\circle*{3.5}}'%(x,y)])
    tex.extend([r'\end{picture}',r'\caption{Program-level guidance differences under misleading runtime output. Each point averages two fresh trials in each instruction condition. Three programs show a $+50$-point mean difference and seven show zero net change. Trial-level changes can cancel within a program.}',r'\label{fig:guidance-programs}',r'\end{figure}']);(out/'program-effects.tex').write_text('\n'.join(tex)+'\n',encoding='utf-8')
    summary={'recorded_solved':sum(int(r['solved']) for r in rows),'recorded_unsolved':sum(r['solved']=='0' for r in rows),'cold_continuations':sum(int(r['cold_continuation']) for r in rows),'full_state_pauses':sum(int(r['full_state_pause']) for r in rows),'capped_turns':full['exploratory_capped_effort'],'scope':'Full recorded-grid frozen-estimator output includes cold deviations. Conformity scenarios withhold full-frame estimates/tests as required. Exclusion complete-program intervals are post-hoc descriptive checks, not a replacement primary analysis.'};save(out/'summary.json',summary)
    print(json.dumps(dict(contrasts=contrast_rows,sensitivity=sens,summary=summary),indent=2))

if __name__=='__main__':main()
