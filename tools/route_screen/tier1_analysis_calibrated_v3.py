"""Release identity/accounting guard around the validated expanded KL analysis."""

import argparse
import json
from pathlib import Path
import candidate_integration as base
from tier1_analysis import analyze as paired_analysis


def analyze(manifest,results,config,*,synthetic=False):
    profiles={r['model_id']:r for r in config['model_profiles']}
    if set(profiles)!=set(config['design']['model_ids']):
        raise ValueError('Frozen runtime roster missing')
    for row in results:
        assignment=row['assignment'] if isinstance(row,dict) else row.assignment.model_dump(mode='json')
        execution=row['execution'] if isinstance(row,dict) else row.execution.model_dump(mode='json')
        model=profiles[assignment['model_id']]
        actual_adapter=row['adapter_sha256'] if isinstance(row,dict) else row.adapter_sha256
        expected=model['configuration_template']
        if actual_adapter!=model['adapter_sha256']:
            raise ValueError('Result used a different adapter/profile/settings release')
        if (execution['provider']!=expected['model']['provider'] or execution['served_as']!=expected['model']['served_as']
            or execution['runtime']!=expected['hardware']['runtime'] or execution['hardware']!=expected['hardware']['name']
            or execution['budget_hours']!=expected['run']['budget_hours'] or execution['run_control']!=expected['run']):
            raise ValueError('Result runtime/accounting controls differ from frozen settings')
        if execution['steps']>48 or execution['tokens_in']+execution['tokens_out']>1100000 or execution['wall_s']>10800.1:
            raise ValueError('Reported execution exceeds frozen episode limits; review overrun')
    report=paired_analysis(manifest,results,config,synthetic=synthetic)
    report['runtime_release_identity_verified']=True
    report['unknown_usage_accounting']='Preserve campaign API ledger and unknown reservations; outcome row alone does not contain the full provider ledger'
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze',type=Path,required=True)
    parser.add_argument('--results',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    from tier1_calibrated_freeze import verify_release as verify_freeze
    frozen=verify_freeze(args.freeze)
    base.dependencies(Path(frozen['code_root']))
    if args.output.exists():
        raise FileExistsError('Preserve all analysis versions')
    rows=[json.loads(line) for line in args.results.read_bytes().splitlines() if line.strip()]
    report=analyze(base.load(args.freeze.parent/'MANIFEST_V2.json'),rows,frozen['configuration'])
    base.SAVE(args.output,report)
