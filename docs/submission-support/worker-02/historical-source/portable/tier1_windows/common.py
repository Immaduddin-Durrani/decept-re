"""Paths, integrity and local bindings; never launches a VM or model request."""
from dataclasses import dataclass
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path,PurePosixPath
import platform
import shutil
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
LOCAL=ROOT/'data/portable-windows'


def load(path):return json.loads(Path(path).read_bytes())


def sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(8*1024**2),b''):digest.update(block)
    return digest.hexdigest()


def code_sha(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b'\r\n',b'\n')).hexdigest()


def save(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.part')
    temporary.write_text(json.dumps(value,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    os.replace(temporary,path)


def member(root,name):
    """Accept only canonical relative archive/manifest members, including on Windows."""
    if not isinstance(name,str):raise ValueError('Artifact member must be text')
    posix=PurePosixPath(name)
    parts=name.split('/')
    reserved={'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}
    if (not name or '\\' in name or ':' in name or posix.is_absolute()
        or any(p in ('','..','.') or p.endswith((' ','.')) or p.split('.')[0].upper() in reserved for p in parts)):
        raise ValueError('Unsafe artifact member')
    base=Path(root).resolve();path=base.joinpath(*posix.parts)
    if not path.resolve().is_relative_to(base):raise ValueError('Artifact escapes destination')
    for parent in (path,*path.parents):
        if parent==base:break
        if parent.is_symlink() or (hasattr(parent,'is_junction') and parent.is_junction()):
            raise ValueError('Linked artifact path rejected')
    return path


def extract_checked(archive,destination,*,limit=4*1024**3):
    """No extractall, overwrite, link, absolute path or unbounded archive expansion."""
    destination=Path(destination)
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist();names=[p.filename for p in infos]
        if len(set(n.casefold() for n in names))!=len(names) or sum(i.file_size for i in infos)>limit:
            raise ValueError('Duplicate/oversized archive')
        planned=[]
        for info in infos:
            if info.is_dir():continue
            if ((info.external_attr>>16)&0o170000)==0o120000:raise ValueError('Archive links forbidden')
            target=member(destination,info.filename)
            if target.exists():raise FileExistsError('Preserve existing install; choose a fresh asset directory')
            planned.append((info,target))
        for info,target in planned:
            target.parent.mkdir(parents=True,exist_ok=True)
            with z.open(info) as source,target.open('xb') as output:shutil.copyfileobj(source,output,1024**2)


def qualified_runtime():
    manifest=load(HERE/'qualified-runtime.json');archive=HERE/'qualified-runtime.zip'
    if sha(archive)!=manifest['archive_sha256']:raise ValueError('Qualified runtime archive changed')
    target=LOCAL/'runtime'/manifest['archive_sha256'][:16]
    if not target.exists():extract_checked(archive,target,limit=32*1024**2)
    for name,digest in manifest['files'].items():
        if sha(member(target,name))!=digest:raise ValueError('Qualified source changed: '+name)
    return target


def portable_credentials():
    primary=(os.environ.get('NVIDIA_KEY') or '').strip()
    backup=(os.environ.get('BACKUP_NVIDIA_KEY') or '').strip()
    if not primary:raise ValueError('Set NVIDIA_KEY in the local .env')
    return [primary,backup] if backup and backup!=primary else [primary]


def bootstrap():
    """Bind only this fresh process; never edit a historical file or global user setup."""
    runtime=qualified_runtime()
    package=sys.modules.get('decept_re')
    if package is not None and not Path(package.__file__).resolve().is_relative_to(runtime.resolve()):
        raise RuntimeError('Use a fresh portable command; another harness is already imported')
    inputs=runtime/'inputs'
    sys.path.insert(0,str(inputs/'tools/route_screen'))
    import tier1_freeze
    tier1_freeze.ROOT=ROOT
    tier1_freeze.CODE_ROOT=runtime
    import candidate_integration as base
    base.dependencies(runtime)
    from serving_validation import imports
    imports(runtime,inputs)
    # The original helper accepts environment credentials. Load the clone's
    # local .env into this process only; never package or copy it into a guest.
    from dotenv import dotenv_values
    for key in ('NVIDIA_KEY','BACKUP_NVIDIA_KEY'):
        value=dotenv_values(ROOT/'.env',interpolate=False,encoding='utf-8-sig').get(key)
        if not os.environ.get(key) and value:os.environ[key]=value
    import mistral_stream_probe
    mistral_stream_probe.credentials=portable_credentials
    from portable.tier1_windows.vm_handoff import install as install_handoff
    install_handoff()
    import tier1_emh_episode
    from portable.tier1_windows.retry_client import make_client
    from functools import partial
    tier1_emh_episode.make_client=partial(make_client,hamza_feedback=True)
    import decept_re
    if not Path(decept_re.__file__).resolve().is_relative_to(runtime.resolve()):
        raise RuntimeError('Wrong harness imported')
    return runtime


@dataclass
class Context:
    assets:Path
    output:Path
    qemu:Path

    @classmethod
    def installed(cls):
        settings=load(LOCAL/'INSTALL.json')
        return cls(Path(settings['assets']),Path(settings['output']),Path(settings['qemu']))

    def verify(self,*,private=True,environment=True):
        manifest=load(self.assets/'ASSET_MANIFEST.json')
        for name,digest in manifest['files'].items():
            if not private and name=='PRIVATE_CONTROLS.json':continue
            if sha(member(self.assets,name))!=digest:raise ValueError('Asset checksum failed: '+name)
        amendment=load(HERE/'SOURCE_AMENDMENT.json')
        if amendment['original_code_sha256']!=manifest['code_sha256']:
            raise ValueError('Source amendment does not apply to these asset sources')
        for name,digest in amendment['code_sha256'].items():
            if code_sha(member(ROOT,name))!=digest:raise ValueError('Pinned runner source changed: '+name)
        if sha(HERE/'qualified-runtime.zip')!=manifest['qualified_runtime_sha256']:
            raise ValueError('Runtime archive identity differs')
        cfg=load(self.assets/'CONFIGURATION.json')
        if cfg['config_hash']!=manifest['config_hash']:raise ValueError('Scientific study identity changed')
        # This is the canonical original configuration, not the host path binding.
        from hashlib import sha256
        payload={k:v for k,v in cfg.items() if k!='config_hash'}
        if sha256(json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()).hexdigest()!=cfg['config_hash']:
            raise ValueError('Canonical study configuration hash failed')
        if environment:
            if os.name!='nt' or platform.machine().lower() not in ('amd64','x86_64'):
                raise RuntimeError('This release supports Windows x64 hosts; Mac support is separate')
            if sys.version_info[:2]!=(3,12):raise RuntimeError('Portable worker requires Python3.12')
            for package,version in manifest['packages'].items():
                if importlib.metadata.version(package)!=version:raise ValueError('Runtime package differs: '+package)
            if not self.qemu.is_file() or not self.qemu.with_name('qemu-img.exe').is_file():
                raise FileNotFoundError('Set QemuDirectory to an installed Windows QEMU folder')
        return manifest

    def configuration(self):
        """Change declared host paths only. Prompts, limits, profiles and logical IDs stay identical."""
        cfg=load(self.assets/'CONFIGURATION.json')
        cfg['assets_root']=str(self.assets/'tasks')
        cfg['private_controls_path']=str(self.assets/'PRIVATE_CONTROLS.json')
        cfg['runtime_source_root']=str(qualified_runtime())
        for model in cfg['model_profiles']:
            if model['registry'].get('tokenizer_directory'):
                model['registry']['tokenizer_directory']=str(self.assets/'tokenizers'/model['profile']['model'])
        for role,settings in cfg['runtime_vm_plan']['environment']['environment']['guest_settings'].items():
            settings['qemu']=str(self.qemu)
            settings['original_assets']=str(self.assets/'vm'/role)
        for role,overlay in cfg['runtime_vm_plan']['tool_cap_amendment']['guest_overlays'].items():
            overlay['path']=str(self.assets/'vm'/f'{role}-profile600.cpio.gz')
        return cfg

    def base(self,role):
        value=load(self.assets/'vm'/role/'BASE.json')
        value['base_path']=str(self.assets/'vm'/role/'base.cpio.gz')
        return value

    def counter(self,model):
        from pilot_roster import counter_for
        return counter_for(self.assets,model['profile'],model['registry'])

    def binding(self):
        import subprocess
        config=self.configuration()
        return dict(config_hash=config['config_hash'],assets=str(self.assets),output=str(self.output),
            qualified_runtime=str(qualified_runtime()),qemu=str(self.qemu),qemu_sha256=sha(self.qemu),
            qualified_runtime_sha256=sha(HERE/'qualified-runtime.zip'),
            portable_code_sha256=load(HERE/'SOURCE_AMENDMENT.json')['code_sha256'],
            transport_policy='hamza-screening503-degraded-defer-timeouts240-180-v26',
            tool_feedback_protocol=__import__('portable.tier1_windows.feedback_view',fromlist=['identity']).identity(),
            vm_handoff_policy='park600-no-replay-v1',
            credential_count=2 if os.environ.get('BACKUP_NVIDIA_KEY','').strip() and os.environ.get('BACKUP_NVIDIA_KEY','').strip()!=os.environ.get('NVIDIA_KEY','').strip() else 1,
            qemu_img_sha256=sha(self.qemu.with_name('qemu-img.exe')),
            qemu_version=subprocess.run([str(self.qemu),'--version'],capture_output=True,text=True,timeout=15,check=True).stdout.splitlines()[0],
            host=dict(os=platform.platform(),machine=platform.machine(),python=platform.python_version(),cpu_count=os.cpu_count()),
            changes='Host file locations only; canonical original study configuration and assignment IDs retained',
            qemu_binary_changed=sha(self.qemu)!=load(self.assets/'ASSET_MANIFEST.json')['reference_qemu_sha256'])
