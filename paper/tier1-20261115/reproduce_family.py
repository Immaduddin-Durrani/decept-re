"""Regroup the saved Study 1 outcomes by program family, without new experiments."""
import argparse
import csv
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent

def read(p):
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    rows=read(HERE/'supplement/episode-outcomes.csv')
    inventory=read(HERE/'supplement/program-inventory.csv')
    programs={r['program']:r for r in inventory}
    assert len(programs)==30 and len(rows)==900
    assert set(Counter(r['family'] for r in inventory).values())=={5}
    cells=[(r['program_id'],r['model_id'],r['condition'][2:] if r['condition'].startswith(('A-','B-')) else r['condition']) for r in rows]
    assert len(set(cells))==900
    result=[]
    for family in sorted({r['family'] for r in inventory}):
        for model in sorted({r['model_id'] for r in rows}):
            group=[r for r in rows if r['model_id']==model and programs[r['program_id']]['family']==family]
            assert len(group)==50
            tiers={r['tier'] for r in group};assert len(tiers)==1
            result.append(dict(family=family,tier=tiers.pop(),model=model,solved=sum(int(r['solved']) for r in group),n=len(group)))
    with (args.out/'family-rates.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(result[0]));w.writeheader();w.writerows(result)
    expected=read(HERE/'supplement/difficulty-rates.csv')
    for r in expected:
        assert sum(x['solved'] for x in result if x['model']==r['model'] and x['tier']==r['tier'])==int(r['solved'])
    print('Verified 18 descriptive family cells, each out of 50; all difficulty totals agree.')

if __name__=='__main__':main()
