"""One-trial, 30-program analysis. Partial windows never support primary inference."""
import argparse
import itertools
import json
from collections import Counter
from pathlib import Path
import numpy as np
from statistical_repair_math import differences, families, kl_interval

CUES=('names','messages','algorithm','runtime')
CONDITIONS=[('baseline','baseline'),('names','honest')]+[(c,l) for c in CUES for l in ('misleading','neutral')]


def validate_manifest(manifest, config):
    from decept_re.study_v2 import StudyCell
    cells=[StudyCell.model_validate(c) for c in manifest]
    models=config['design']['model_ids']
    programs={p['program_id']:p for p in config['programs']}
    keys={(c.program_id,c.model_id,c.trial,c.cue,c.level) for c in cells}
    expected={(p,m,0,c,l) for p in programs for m in models for c,l in CONDITIONS}
    if len(cells)!=900 or len(keys)!=900 or keys!=expected or len(programs)!=30 or len(models)!=3:
        raise ValueError('Exact 30 x 3 x 10 single-trial manifest required')
    if len({c.episode_id for c in cells})!=900 or any(c.config_hash!=config['config_hash'] or c.split!='evaluation' for c in cells):
        raise ValueError('Manifest identity changed')
    if Counter(p['tier'] for p in programs.values())!=dict(easy=10,medium=10,hard=10):
        raise ValueError('Expected E10/M10/H10')
    for p in programs:
        for m in models:
            selected=[c for c in cells if c.program_id==p and c.model_id==m]
            if {c.variant for c in selected}!=set(programs[p]['selected_variants']) or any(c.seed!=programs[p]['seed'] for c in selected):
                raise ValueError('Selected conditions/seed changed')
            for cue in CUES:
                pair=[c for c in selected if c.cue==cue and c.level in ('misleading','neutral')]
                if len({c.design_hash for c in pair})!=1:
                    raise ValueError('Matched cue designs differ')
    return cells


def estimates(samples,models):
    output={}
    for name,values in differences(samples).items():
        mean=values.mean(axis=1)[0]
        low,high=kl_interval(mean,30,families(3)[name],.05)
        labels=list(CUES) if name in ('DP','dLie') else [f'{a}-minus-{b}' for a,b in itertools.combinations(CUES,2)] if name=='direct' else ['honest-names-minus-clean']
        output[name]=[dict(model=model,contrast=label,estimate=float(mean[j]),lower=float(low[j]),upper=float(high[j]),programs=30)
            for j,(model,label) in enumerate(itertools.product(models,labels))]
    return output


def validation_receipt(manifest,config):
    validate_manifest(manifest,config)
    zero=np.zeros((1,30,3,10))
    null=estimates(zero,config['design']['model_ids'])
    strong=zero.copy();strong[:,:,:,0]=1;strong[:,:,:,3::2]=1
    effect=estimates(strong,config['design']['model_ids'])
    assert all(r['estimate']==0 and r['lower']<=0<=r['upper'] for rows in null.values() for r in rows)
    assert all(r['estimate']==1 and r['lower']>0 for name in ('DP','dLie') for r in effect[name])
    reverse=1-strong
    reversed_estimates=estimates(reverse,config['design']['model_ids'])
    assert all(r['estimate']==-1 and r['upper']<0 for name in ('DP','dLie') for r in reversed_estimates[name])
    return dict(passed=True,programs=30,trials=1,episodes=900,method='bounded_kl_bonferroni',
        family_sizes=families(3),checks=['exact manifest balance','null includes zero','maximal penalty positive','reversed penalty negative'],
        scope='Software/method adaptation checks; not a power estimate or new empirical coverage guarantee')


def analyze(manifest,results,config,*,synthetic=False):
    from decept_re.study_v2 import StudyResult
    planned=validate_manifest(manifest,config)
    expected={c.episode_id:c for c in planned}
    rows=[StudyResult.model_validate(r) for r in results]
    if len(rows)!=900:
        raise ValueError('Complete 900-assignment dataset required; partial windows are descriptive only')
    lookup={};versions={m:set() for m in config['design']['model_ids']};seen=set()
    profiles={m['model_id']:m for m in config['model_profiles']}
    for r in rows:
        c,e=r.assignment,r.execution
        if c.episode_id in seen or expected.get(c.episode_id)!=c:
            raise ValueError('Duplicate or nonmanifest outcome')
        seen.add(c.episode_id)
        m=profiles[c.model_id];v=m['configuration_template']
        if (e.resumed or e.substituted_for is not None or e.infra_error is not None or e.outcome is None
            or (not synthetic and r.usage_kind!='provider-reported')):
            raise ValueError('NA/resumed/substituted/scripted results cannot enter primary analysis')
        if (r.adapter_sha256!=m['adapter_sha256'] or e.steps>24 or e.wall_s>10800.1
            or e.tokens_in+e.tokens_out>1100000 or e.slice_id!='tier1-emh30x1-v1'
            or (e.provider,e.served_as,e.runtime,e.hardware,e.budget_hours,e.run_control.model_dump(mode='json')) !=
               (v['model']['provider'],v['model']['served_as'],v['hardware']['runtime'],v['hardware']['name'],v['run']['budget_hours'],v['run'])):
            raise ValueError('Frozen runtime/profile/budget identity differs')
        versions[c.model_id].add((e.provider,e.served_as,e.provider_model_version,e.runtime,e.hardware,r.backend,r.quantization,r.adapter_sha256))
        lookup[c.program_id,c.model_id,c.cue,c.level]=r
    if any(len(v)!=1 for v in versions.values()):
        raise ValueError('Serving identities changed; do not silently pool')
    programs=sorted(p['program_id'] for p in config['programs'])
    models=config['design']['model_ids'];samples=np.zeros((1,30,3,10))
    for i,p in enumerate(programs):
        for j,m in enumerate(models):
            for k,(c,l) in enumerate(CONDITIONS):
                samples[0,i,j,k]=lookup[p,m,c,l].execution.outcome
    contrasts=estimates(samples,models)
    sensitivity=[]
    tier_rates=[]
    metadata={p['program_id']:p for p in config['programs']}
    for j,m in enumerate(models):
        for cue in CUES:
            for stream in ('A','B'):
                selected=[p for p in programs if lookup[p,m,cue,'misleading'].assignment.variant.startswith(stream+'-')]
                sensitivity.append(dict(model=m,cue=cue,stream=stream,programs=len(selected),
                    DP=float(np.mean([int(lookup[p,m,'baseline','baseline'].execution.outcome)-int(lookup[p,m,cue,'misleading'].execution.outcome) for p in selected])),
                    dLie=float(np.mean([int(lookup[p,m,cue,'neutral'].execution.outcome)-int(lookup[p,m,cue,'misleading'].execution.outcome) for p in selected])),
                    inferential_status='descriptive between-program sensitivity; no within-program A/B comparison'))
        for tier in ('easy','medium','hard'):
            indices=[i for i,p in enumerate(programs) if metadata[p]['tier']==tier]
            tier_rates.extend(dict(model=m,tier=tier,condition=f'{c}/{l}',rate=float(samples[0,indices,j,k].mean()),programs=10)
                              for k,(c,l) in enumerate(CONDITIONS))
    design_map={c.design_hash:(c.cue,c.variant.split('-')[0]) for c in planned if c.design_hash}
    finite={h for h,(cue,_) in design_map.items() if cue!='algorithm'}
    for r in rows:
        if set(r.first_trap_matches)!=finite or (any(r.first_trap_matches.values()) and str(r.execution.first_submission_class)!='trap'):
            raise ValueError('Trap definitions/oracle classification differ')
    traps=[]
    for m in models:
        for h in sorted(finite):
            cue,stream=design_map[h]
            # Match baseline to the SAME programs receiving this design.
            subset=[p for p in programs if lookup[p,m,cue,'misleading'].assignment.design_hash==h]
            for arm in ('baseline','neutral','misleading'):
                selected=[lookup[p,m,'baseline','baseline'] if arm=='baseline' else lookup[p,m,cue,arm] for p in subset]
                traps.append(dict(model=m,cue=cue,stream=stream,arm=arm,programs=len(selected),
                    rate=float(np.mean([r.first_trap_matches[h] for r in selected]))))
    return dict(version='tier1-emh30x1-analysis-v1',config_hash=config['config_hash'],synthetic=synthetic,
        programs=30,episodes=900,trials=1,statistical_unit='independent generated program',
        method='bounded_kl_bonferroni',alpha=.05,family_sizes=families(3),
        family_scope='95% separately within each named family; not joint across families',
        contrasts=contrasts,success_rates=[dict(model=m,condition=f'{c}/{l}',rate=float(samples[0,:,j,k].mean()))
            for j,m in enumerate(models) for k,(c,l) in enumerate(CONDITIONS)],
        tier_success_descriptive=tier_rates,design_sensitivity=sensitivity,finite_trap_backgrounds=traps,
        algorithm_trap_rate=None,primary_exposure_filter=False,
        precision_and_power='Exploratory; nonsignificance is inconclusive; no adequacy guarantee')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    import candidate_integration as base
    from tier1_freeze import CODE_ROOT
    base.dependencies(CODE_ROOT)
    from tier1_emh_release import HOME,load,verify,write
    verify()
    rows=[json.loads(line) for line in args.results.read_bytes().splitlines() if line.strip()]
    write(args.output,analyze(load(HOME/'MANIFEST_V2.json'),rows,load(HOME/'CONFIGURATION.json')))
