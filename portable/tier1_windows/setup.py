"""Install supplied release archives without executing model or guest work."""
import argparse
from pathlib import Path
from .common import LOCAL,ROOT,load,save,sha,extract_checked,Context,bootstrap


def install(public,private,downloads,qemu,output):
    index=load(downloads)
    for source,key in ((public,'public'),(private,'team_only')):
        if sha(source)!=index[key]['sha256']:raise ValueError('Download checksum differs: '+key)
    assets=LOCAL/'assets'/index['config_hash'][:16]
    if assets.exists():raise FileExistsError('Installation exists; use check, never overwrite a working install')
    extract_checked(public,assets)
    extract_checked(private,assets,limit=4*1024**2)
    context=Context(assets,Path(output).resolve(),Path(qemu).resolve()/'qemu-system-x86_64.exe')
    bootstrap();context.verify()
    if index['config_hash']!=load(assets/'ASSET_MANIFEST.json')['config_hash']:raise ValueError('Release identity differs')
    save(LOCAL/'INSTALL.json',dict(assets=str(assets),output=str(context.output),qemu=str(context.qemu),
        downloads_sha256=sha(downloads),config_hash=index['config_hash']))
    save(LOCAL/'EXECUTION_BINDING.json',context.binding())
    print('Installed and hash-verified. No VM/model calls. Run per-machine qualification before study episodes.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--assets',type=Path,required=True);p.add_argument('--controls',type=Path,required=True)
    p.add_argument('--downloads',type=Path,required=True);p.add_argument('--qemu-directory',type=Path,required=True)
    p.add_argument('--output',type=Path,default=LOCAL/'worker')
    a=p.parse_args();install(a.assets,a.controls,a.downloads,a.qemu_directory,a.output)
