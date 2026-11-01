"""Offline fresh-clone integration check with old checkout reads explicitly denied."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from .common import ROOT,HERE,LOCAL,load,save


def run(assets,report,qemu_directory):
    parent=LOCAL/'relocation-check';parent.mkdir(parents=True,exist_ok=True)
    import time
    clone=parent/('Other Windows Clone With Spaces-'+str(time.time_ns()))
    clone.mkdir(exist_ok=False)
    shutil.copytree(ROOT/'portable',clone/'portable',ignore=shutil.ignore_patterns('__pycache__'))
    (clone/'scripts').mkdir()
    for p in (ROOT/'scripts').glob('*tier1_windows.ps1'):shutil.copyfile(p,clone/'scripts'/p.name)
    target=clone/'data/portable-windows/assets/test-release'
    for source in Path(assets).rglob('*'):
        if not source.is_file():continue
        item=target/source.relative_to(assets);item.parent.mkdir(parents=True,exist_ok=True)
        os.link(source,item)
    qemu=clone/'Program Files/QEMU';qemu.mkdir(parents=True)
    for name in ('qemu-system-x86_64.exe','qemu-img.exe'):os.link(Path(qemu_directory)/name,qemu/name)
    save(clone/'data/portable-windows/INSTALL.json',dict(assets=str(target),output=str(clone/'worker output'),qemu=str(qemu/'qemu-system-x86_64.exe')))
    script=r'''
import os,sys,json,pathlib
clone=pathlib.Path.cwd().resolve()
old=pathlib.Path(sys.argv[1]).resolve()
old_runtime=pathlib.Path(sys.argv[2]).resolve()
venv=old/'.venv'
denied=[]
def under(path,root):
    try:return path.is_relative_to(root)
    except (OSError,ValueError):return False
def audit(event,args):
    if event!='open' or not isinstance(args[0],(str,bytes,os.PathLike)):return
    p=pathlib.Path(os.path.abspath(os.fsdecode(args[0])))
    # The producer interpreter is editable-installed; metadata discovery may
    # inspect its egg-info. That is not an import of old code or study assets.
    if any(part.endswith(('.egg-info','.dist-info')) for part in p.parts) and p.suffix not in ('.py','.pyc','.pyd'):return
    if under(p,old_runtime) or (under(p,old) and not under(p,clone) and not under(p,venv)):
        denied.append(str(p));raise RuntimeError('Old checkout access rejected during portability test')
sys.addaudithook(audit)
from portable.tier1_windows.common import Context,bootstrap,load
from portable.tier1_windows.check import check
context=Context.installed()
result=check(context)
from decept_re.study_v2 import StudyCell
from tier1_emh_episode import configuration_for
from screen_composition import payload_bytes
original=load(context.assets/'CONFIGURATION.json');bound=context.configuration()
assert [m['configuration_template'] for m in original['model_profiles']]==[m['configuration_template'] for m in bound['model_profiles']]
records=load(context.assets/'tasks/BUILD_RECORDS.json')
assert len(records)==300
before=load(context.assets/'vm/analysis/BASE.json');after=context.base('analysis');families=set()
for row in records:
    if row['template'] in families:continue
    blob=(context.assets/'tasks'/row['binary_path']).read_bytes()
    assert payload_bytes(before,blob)==payload_bytes(after,blob)
    families.add(row['template'])
import portable.tier1_windows.runner
assert not denied
result.update(fresh_clone_without_original_checkout=True,verified_binary_hashes=300,matched_payload_families=len(families),old_checkout_read_attempts=denied)
print('RELOCATION_RESULT='+json.dumps(result))
'''
    env=dict(os.environ,PYTHONPATH='',PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
    original_runtime=load(Path(assets)/'CONFIGURATION.json')['runtime_source_root']
    child=subprocess.run([sys.executable,'-B','-c',script,str(ROOT),original_runtime],cwd=clone,env=env,capture_output=True,text=True,timeout=180)
    if child.returncode:
        print(child.stdout);print(child.stderr);raise RuntimeError('Fresh-clone relocation check failed')
    marker=next(line for line in child.stdout.splitlines() if line.startswith('RELOCATION_RESULT='))
    value=json.loads(marker.split('=',1)[1]);save(report,value)
    print(json.dumps(value,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets',type=Path,required=True)
    parser.add_argument('--report',type=Path,default=LOCAL/'RELOCATION_CHECK.json')
    parser.add_argument('--qemu-directory',type=Path,required=True)
    a=parser.parse_args();run(a.assets,a.report,a.qemu_directory)
