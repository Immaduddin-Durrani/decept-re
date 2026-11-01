"""Build an allowlisted, relocatable asset distribution; never uploads or runs workloads."""
import argparse
import json
import shutil
from pathlib import Path
import zipfile
from .common import ROOT,HERE,LOCAL,load,sha,code_sha,save


def build(destination):
    import sys
    sys.path.insert(0,str(ROOT/'tools/route_screen'))
    from tier1_emh_release import HOME,verify
    verify()
    cfg=load(HOME/'CONFIGURATION.json')
    destination=Path(destination).resolve()
    destination.mkdir(parents=True,exist_ok=False)
    assets=destination/'assets';assets.mkdir()
    def copy(source,name):
        target=assets/name;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,target)
        return target
    for name in ('CONFIGURATION.json','MANIFEST_V2.json','PROGRAM_METADATA.json','ANALYSIS_VALIDATION.json'):
        copy(HOME/name,name)
    from tier1_campaign_runtime import BASE_METADATA
    from tier1_emh_prepare import HOME as PREP
    copy(PREP/'PLAN.json','PLAN.json')
    copy(PREP/'assets/BUILD_RECORDS.json','tasks/BUILD_RECORDS.json')
    copy(PREP/'assets/SUMMARY.json','tasks/SUMMARY.json')
    records=load(PREP/'assets/BUILD_RECORDS.json')
    if len(records)!=300:raise ValueError('All300 selected ELFs required')
    for row in records:
        path=copy(PREP/'assets'/row['binary_path'],'tasks/'+row['binary_path'])
        if sha(path)!=row['binary_sha256']:raise ValueError('Task binary changed')
    copy(PREP/'assets/PRIVATE_CONTROLS.json','PRIVATE_CONTROLS.json')
    for role in ('analysis','oracle'):
        meta=load(BASE_METADATA/f'BASE-{role}.json')
        copy(meta['base_path'],f'vm/{role}/base.cpio.gz')
        save(assets/f'vm/{role}/BASE.json',meta)
        settings=cfg['runtime_vm_plan']['environment']['environment']['guest_settings'][role]
        copy(Path(settings['original_assets'])/'kernel',f'vm/{role}/kernel')
        overlay=cfg['runtime_vm_plan']['tool_cap_amendment']['guest_overlays'][role]
        path=copy(overlay['path'],f'vm/{role}-profile600.cpio.gz')
        if sha(path)!=overlay['payload_sha256']:raise ValueError('Overlay differs')
    copy(ROOT/'data/nemotron-super35-tokenizer/tokenizer.zip','data/nemotron-super35-tokenizer/tokenizer.zip')
    for model in cfg['model_profiles']:
        directory=model['registry'].get('tokenizer_directory')
        if not directory:continue
        folder=Path(directory)
        # Only explicit tokenizer files, never arbitrary caches, weights or credentials.
        names=set(model['registry']['tokenizer']['files'])
        for name in names:copy(folder/name,'tokenizers/'+model['profile']['model']+'/'+name)
    # Canonical files preserve the historical paths as provenance only. All
    # execution paths are explicitly bound by Context, never used from provenance.
    # All legacy helper bytes are in the small pinned runtime archive. New code
    # has its own readable source checksums; unrelated worktree files are unused.
    code=list(HERE.glob('*.py'))
    code.extend([ROOT/'portable/__init__.py',HERE/'qualified-runtime.json'])
    code.extend((ROOT/'scripts').glob('*tier1_windows.ps1'))
    code.append(HERE/'requirements.txt')
    manifest=dict(version='tier1-windows-assets-v1',config_hash=cfg['config_hash'],programs=30,assignments=900,
        files={p.relative_to(assets).as_posix():sha(p) for p in assets.rglob('*') if p.is_file()},
        code_sha256={p.relative_to(ROOT).as_posix():code_sha(p) for p in code},
        qualified_runtime_sha256=sha(HERE/'qualified-runtime.zip'),
        reference_qemu_sha256=cfg['environment']['environment']['qemu_sha256'],
        reference_qemu_version='QEMU 11.1.0 (v11.1.0-12130-ge470268ff4)',
        packages={line.split('==')[0]:line.split('==')[1] for line in (HERE/'requirements.txt').read_text().splitlines() if '==' in line},python_major_minor='3.12',
        private_files=['PRIVATE_CONTROLS.json'],
        provenance=dict(parent_freeze_sha256=sha(HOME/'FREEZE.json'),same_compiled_tasks=True,
            same_prompts_profiles_limits=True,host_qualification_required=True,
            git_sha=load(ROOT/'data/tier0-high-qualification/runs/904694bf538f4bef8f54401ca825f380/PLAN.json')['git_provenance']['commit']))
    save(assets/'ASSET_MANIFEST.json',manifest)
    public=destination/'tier1-windows-assets-v1.zip'
    private=destination/'tier1-windows-controls-v1.zip'
    for path,is_private in ((public,False),(private,True)):
        with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_STORED,allowZip64=True) as z:
            for item in sorted(assets.rglob('*')):
                if not item.is_file():continue
                secret=item.name=='PRIVATE_CONTROLS.json'
                if secret==is_private:z.write(item,item.relative_to(assets).as_posix())
    index=dict(version='tier1-windows-distribution-v1',config_hash=cfg['config_hash'],
        public=dict(name=public.name,sha256=sha(public),bytes=public.stat().st_size),
        team_only=dict(name=private.name,sha256=sha(private),bytes=private.stat().st_size),
        contains_credentials=False,contains_model_weights=False,contains_results_or_snapshots=False,
        install='scripts/setup_tier1_windows.ps1',release_assets_not_git_blobs=True)
    save(destination/'DOWNLOADS.json',index)
    print(json.dumps(index,indent=2))
    return index


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=LOCAL/'distribution/emh30x1-v1')
    args=parser.parse_args();build(args.output)
