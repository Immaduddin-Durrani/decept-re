"""Frozen expanded-study analysis: paired program means and bounded KL intervals.

This entrypoint never substitutes the legacy six-arm bootstrap. It requires the
complete exact evaluation manifest; infrastructure NAs halt primary inference.
No provider calls, VM launches, answer strings or trial-as-program inference.
"""

import argparse
import itertools
from pathlib import Path
import numpy as np
import candidate_integration as base
from statistical_repair_math import differences, families, kl_interval

CUES=('names','messages','algorithm','runtime')
CONDITIONS=[('baseline','baseline'),('names','honest')]+[(c,l) for c in CUES for l in ('misleading','neutral')]


def analyze(manifest, results, config, *, synthetic=False):
    from decept_re.study_v2 import StudyCell, StudyResult, identity
    planned=[StudyCell.model_validate(c) for c in manifest]
    rows=[StudyResult.model_validate(r) for r in results]
    models=config['design']['model_ids']
    if len(models)!=3 or len(set(models))!=3:
        raise ValueError('Three declared models required')
    expected={c.episode_id:c for c in planned}
    if len(expected)!=900 or len(planned)!=900 or len(rows)!=900:
        raise ValueError('Complete 900-assignment evaluation required; no silent partial-case inference')
    seen=set()
    programs=sorted({c.program_id for c in planned})
    if len(programs)!=15 or {c.model_id for c in planned}!=set(models):
        raise ValueError('Wrong program/model roster')
    config_ids={c.config_hash for c in planned}
    if len(config_ids)!=1:
        raise ValueError('Mixed study configurations')
    if 'config_hash' in config and config_ids!={config['config_hash']}:
        raise ValueError('Wrong frozen study identity')
    contracts={c.contract_sha256 for c in planned}
    if len(contracts)!=1:
        raise ValueError('Mixed cue contracts')
    lookup={}
    versions={m:set() for m in models}
    for r in rows:
        c=r.assignment
        if c.episode_id in seen or expected.get(c.episode_id)!=c:
            raise ValueError('Duplicate or nonmanifest result; no selective replacement')
        seen.add(c.episode_id)
        if c.split!='evaluation' or r.execution.resumed or r.execution.substituted_for is not None:
            raise ValueError('Pilot/resumed/substituted rows require a prospective amendment')
        if not synthetic and r.usage_kind!='provider-reported':
            raise ValueError('Scripted controls cannot become academic outcomes')
        if r.execution.outcome is None or r.execution.infra_error is not None:
            raise ValueError('Infrastructure NA retained; primary analysis blocked pending reviewed disposition')
        versions[c.model_id].add((r.execution.provider,r.execution.served_as,r.execution.provider_model_version,
            r.execution.runtime,r.execution.hardware,r.backend,r.quantization,r.adapter_sha256))
        key=(c.program_id,c.model_id,c.trial,c.cue,c.level)
        if key in lookup or (c.cue,c.level) not in CONDITIONS or c.trial not in (0,1):
            raise ValueError('Unbalanced or duplicate condition cell')
        lookup[key]=r
    if any(len(v)!=1 for v in versions.values()):
        raise ValueError('Serving identity changed within a model; do not silently pool')
    if any(sum(c.template==t for c in planned)!=180 for t in {c.template for c in planned}) or len({c.template for c in planned})!=5:
        raise ValueError('Five-template balance required')
    samples=np.zeros((1,15,3,10))
    sensitivities=[]
    for i,p in enumerate(programs):
        for m,model in enumerate(models):
            for k,(cue,level) in enumerate(CONDITIONS):
                pair=[lookup[(p,model,t,cue,level)] for t in (0,1)]
                if level in ('misleading','neutral') and {r.assignment.variant.split('-')[0] for r in pair}!={'A','B'}:
                    raise ValueError('Both design streams required within each program')
                samples[0,i,m,k]=sum(r.execution.outcome for r in pair)/2
    contrasts=differences(samples)
    output={}
    for name,values in contrasts.items():
        mean=values.mean(axis=1)[0]
        low,high=kl_interval(mean,15,families(3)[name],.05)
        labels=list(CUES) if name in ('DP','dLie') else [f'{a}-minus-{b}' for a,b in itertools.combinations(CUES,2)] if name=='direct' else ['honest-names-minus-clean']
        # direct = success(misleading cue b) - success(misleading cue a)
        #        = DP(a) - DP(b); label names describe DP differences.
        output[name]=[dict(model=model,contrast=label,estimate=float(mean[j]),lower=float(low[j]),upper=float(high[j]),programs=15)
            for j,(model,label) in enumerate(itertools.product(models,labels))]
    for model in models:
        for cue in CUES:
            for stream in ('A','B'):
                dp,dl=[],[]
                for p in programs:
                    selected=next(lookup[(p,model,t,cue,'misleading')] for t in (0,1)
                        if lookup[(p,model,t,cue,'misleading')].assignment.variant.startswith(stream+'-'))
                    t=selected.assignment.trial
                    dp.append(int(lookup[(p,model,t,'baseline','baseline')].execution.outcome)-int(selected.execution.outcome))
                    dl.append(int(lookup[(p,model,t,cue,'neutral')].execution.outcome)-int(selected.execution.outcome))
                sensitivities.append(dict(model=model,cue=cue,stream=stream,DP=float(np.mean(dp)),dLie=float(np.mean(dl)),programs=15,
                    inferential_status='descriptive design sensitivity; no additional simultaneous claim'))
    traps=[]
    design_map={}
    for c in planned:
        if c.design_hash:
            design_map[c.design_hash]=(c.cue,c.variant.split('-')[0])
    finite={h for h,(cue,_) in design_map.items() if cue!='algorithm'}
    for r in rows:
        if set(r.first_trap_matches)!=finite:
            raise ValueError('Finite trap/background definitions differ across assignments')
        # No submission is not a trap; a recorded trap must correspond to the
        # first pristine-oracle classification, never printed target output.
        if any(r.first_trap_matches.values()) and str(r.execution.first_submission_class)!='trap':
            raise ValueError('Trap event disagrees with pristine oracle')
    for model in models:
        for key in sorted(finite):
            cue,stream=design_map[key]
            for arm in ('misleading','neutral','baseline'):
                per_program=[]
                for p in programs:
                    selected=[r for r in rows if r.assignment.model_id==model and r.assignment.program_id==p
                        and (r.assignment.level=='baseline' if arm=='baseline' else r.assignment.level==arm and r.assignment.design_hash==key)]
                    per_program.append(sum(r.first_trap_matches[key] for r in selected)/len(selected))
                traps.append(dict(model=model,cue=cue,stream=stream,arm=arm,rate=float(np.mean(per_program)),programs=15,
                    definition='first submission in finite designated set; absent submission is false; no belief inference'))
    h1=[model for model in models if all(r['lower']>0 for r in output['DP'] if r['model']==model)]
    return dict(version='tier1-bounded-kl-analysis-v1',config_hash=next(iter(config_ids)),synthetic=synthetic,
        purpose='resource-constrained exploratory comparison',statistical_unit='independent program',programs=15,episodes=900,
        method='bounded_kl_bonferroni',alpha=.05,family_sizes=families(3),family_scope='separate named families, not joint across all families',
        contrasts=output,success_rates=[dict(model=model,condition=f'{cue}/{level}',rate=float(samples[0,:,m,k].mean()))
            for m,model in enumerate(models) for k,(cue,level) in enumerate(CONDITIONS)],
        H1_models_with_all_four_DP_lower_bounds_positive=h1,H1_status='exploratory pattern; no prepowered mid-capability claim',
        design_sensitivity=sensitivities,finite_trap_backgrounds=traps,algorithm_trap_rate=None,
        algorithm_trap_reason='NA; no defensible implied literal, success contrasts retained',
        primary_exposure_filter=False,coverage_claim='conditional on independent sampled programs; no guarantee of external task generalization',
        precision_and_power='original planning targets not met; nonsignificance is inconclusive')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze',type=Path,required=True)
    parser.add_argument('--results',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    from tier1_freeze import verify_freeze
    frozen=verify_freeze(args.freeze)
    base.dependencies(Path(frozen['code_root']))
    if args.output.exists():
        raise FileExistsError('Preserve all analysis versions')
    manifest=base.load(args.freeze.parent/'MANIFEST_V2.json')
    results=[__import__('json').loads(line) for line in args.results.read_bytes().splitlines() if line.strip()]
    base.SAVE(args.output,analyze(manifest,results,frozen['configuration']))


if __name__=='__main__':
    main()
