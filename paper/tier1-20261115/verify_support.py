"""Verify package integrity and reproduce the published analyses offline."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,default=Path('reproduced'))
    args=ap.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    report={'python':sys.version,'manifest_files_verified':0,'analyses':[],'comparisons':[]}
    # The repository also retains an older manuscript SHA256SUMS file. It is
    # historical evidence, not the manifest of this newly built public ZIP.
    packaged=(ROOT/'SOURCE_COMMIT.json').is_file()
    manifest=ROOT/'SHA256SUMS.txt' if packaged else ROOT/'submission-support/SHA256SUMS.txt'
    if packaged and not manifest.is_file():raise ValueError('Package manifest missing')
    report['manifest_scope']='support_archive' if packaged else 'repository_checkout_without_package_manifest'
    if manifest.exists():
        for line in manifest.read_text(encoding='utf-8').splitlines():
            digest,name=line.split('  ',1);p=(ROOT/name).resolve()
            if not p.is_relative_to(ROOT):raise ValueError('Unsafe manifest path')
            if hashlib.sha256(p.read_bytes()).hexdigest()!=digest:raise ValueError('Hash mismatch: '+name)
            report['manifest_files_verified']+=1
    commands=[
        ('study1','reproduce.py',['--outcomes',str(ROOT/'supplement/episode-outcomes.csv')],ROOT/'supplement'),
        ('behavior-final','reproduce_behavior.py',['--scope','final'],ROOT/'supplement/behavior/closeout/final'),
        ('spot-check','reproduce_behavior.py',['--scope','spot-check'],ROOT/'supplement/behavior/spot-check/results'),
        ('post-test','reproduce_post_test.py',[],ROOT/'supplement/behavior/post-test/results'),
        ('study2','reproduce_guidance.py',[],ROOT/'supplement/guidance/results'),
        ('family','reproduce_family.py',[],ROOT/'supplement'),
    ]
    for name,script,flags,expected in commands:
        dest=out/name
        command=[sys.executable,'-B',str(ROOT/script),*flags,'--out',str(dest)]
        run=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
        (out/(name+'.stdout.txt')).write_text(run.stdout,encoding='utf-8')
        (out/(name+'.stderr.txt')).write_text(run.stderr,encoding='utf-8')
        if run.returncode:raise RuntimeError(name+' failed: '+run.stderr)
        report['analyses'].append({'name':name,'status':'passed','command':[Path(sys.executable).name,'-B',script,*flags,'--out',str(dest)]})
        for p in sorted(dest.iterdir()):
            if not p.is_file():continue
            q=expected/p.name
            if not q.exists() or p.read_bytes()!=q.read_bytes():raise ValueError('Reproduction differs: '+str(q.relative_to(ROOT)))
            report['comparisons'].append({'analysis':name,'file':p.name,'status':'byte_equal','sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    report['status']='passed'
    (out/'VERIFICATION.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':'passed','manifest_files_verified':report['manifest_files_verified'],'analysis_commands':len(commands),'byte_equal_outputs':len(report['comparisons'])},indent=2))

if __name__=='__main__':main()
