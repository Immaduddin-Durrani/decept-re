"""Seal the reviewed package, preserving explicit main/local VM helper variants."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT))
from portable.tier1_windows.guidance80 import HOME,save,frozen_digest,digest,load


def main():
    if (HOME/'FREEZE.json').exists():raise ValueError('Already frozen; amendments require a new version')
    dependencies=[*sorted((ROOT/'portable/tier1_windows').glob('guidance80*.py')),
        *sorted((ROOT/'scripts').glob('*guidance80*.ps1')),ROOT/'tests/test_guidance80.py']
    dependencies += [ROOT/'portable/tier1_windows'/name for name in
        ('common.py','pause_runtime.py','pause_state.py','retry_client.py','vm_handoff.py','qualified-runtime.json','qualified-runtime.zip')]
    files=[p for p in HOME.rglob('*') if p.is_file() and p.name not in ('FREEZE.json','SHA256SUMS.txt') and '__pycache__' not in p.parts and 'progress' not in p.relative_to(HOME).parts]
    compatible=load(ROOT/'docs/team-progress/studies/runtime-guidance96-v1/FREEZE.json').get('compatible_files',{})
    save(HOME/'FREEZE.json',dict(version=3,status='frozen_not_launched',
        files={p.relative_to(ROOT).as_posix():frozen_digest(p) for p in sorted(files+dependencies)},
        compatible_files={k:v for k,v in compatible.items() if ROOT/k in dependencies},
        compatibility_scope='Only inherited main/local VM pause helpers differing in legacy continuation bindings/reserved-submission support; fresh study configuration unchanged. Exact active hashes recorded per host.'))
    (HOME/'SHA256SUMS.txt').write_text(''.join(digest(p)+'  '+p.relative_to(HOME).as_posix()+'\n' for p in sorted(files+[HOME/'FREEZE.json'])),encoding='utf-8',newline='\n')
    print('Frozen Nemotron80 package; zero scientific episodes or live qualification calls.')


if __name__=='__main__':main()
