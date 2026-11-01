"""Validate/collect team result envelopes once; do not infer from partial data."""
import argparse
import json
from pathlib import Path
from .common import Context,bootstrap,load,save


def collect(manifest,paths):
    from decept_re.study_v2 import StudyResult
    planned={r['episode_id']:r for r in manifest};found={}
    for path in paths:
        for line in Path(path).read_bytes().splitlines():
            if not line.strip():continue
            row=StudyResult.model_validate(json.loads(line));a=row.assignment.model_dump(mode='json')
            if planned.get(a['episode_id'])!=a:raise ValueError('Nonmanifest result; do not merge another study')
            if a['episode_id'] in found:raise ValueError('Duplicate assignment across inputs; review ownership, never select the best outcome')
            found[a['episode_id']]=row.model_dump(mode='json')
    return [found[r['episode_id']] for r in manifest if r['episode_id'] in found]


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',nargs='+',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();bootstrap();context=Context.installed();context.verify()
    if a.output.exists():raise FileExistsError('Preserve previous merged datasets')
    rows=collect(load(context.assets/'MANIFEST_V2.json'),a.results)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x',encoding='utf-8') as f:
        for row in rows:f.write(json.dumps(row)+'\n')
    print('Collected',len(rows),'/900 distinct assignments. NA/resumed rows retained as labelled; primary analysis still enforces its review gates.')
