"""Build clean calibration ELFs once in a separate, offline trusted WHPX guest."""
import argparse
import base64
import gzip
import hashlib
import io
import json
import lzma
from pathlib import Path
import shlex
import tarfile
import time
import urllib.request

from decept_re.generator.build import check_leakage
from decept_re.generator.templates import TEMPLATES, generate_program
from decept_re.kaggle.local_linux import digest
from decept_re.kaggle.paper_prepare import add, read_newc, safe_name, vm, write_newc
from decept_re.orchestration.storage import atomic_json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/nim-local-linux/scaffold-transfer-assets-v1'
PACKAGES = ('gcc-12', 'cpp-12', 'libgcc-12-dev', 'libc6-dev', 'linux-libc-dev',
    'libgmp10', 'libmpfr6', 'libmpc3', 'libisl23', 'zlib1g', 'libzstd1',
    'libstdc++6', 'libgcc-s1', 'binutils-x86-64-linux-gnu', 'binutils-common',
    'libbinutils', 'libctf0', 'libctf-nobfd0', 'libjansson4')


def fetch(url, path, sha=None):
    if not path.exists() or (sha and digest(path) != sha):
        with urllib.request.urlopen(url, timeout=30) as response:
            data = response.read(100 * 1024 * 1024 + 1)
        if len(data) > 100 * 1024 * 1024:
            raise ValueError('Compiler download exceeds bound')
        if sha and hashlib.sha256(data).hexdigest() != sha:
            raise ValueError('Compiler package checksum mismatch')
        path.write_bytes(data)
    return path.read_bytes()


def main():
    global OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version',choices=('v1','v2','v3'),default='v1')
    version=parser.parse_args().version
    OUT=ROOT/('data/nim-local-linux/scaffold-transfer-assets-'+version)
    seed={'v1':90751,'v2':90781,'v3':90811}[version]
    prefix={'v1':'cal-notes','v2':'cal-record','v3':'cal-repeat'}[version]
    OUT.mkdir(parents=True, exist_ok=True)
    if (OUT/'DONE.json').exists():
        done = json.loads((OUT/'DONE.json').read_bytes())
        for name, sha in done['files'].items():
            if digest(OUT/name) != sha:
                raise ValueError('Completed binary artifact changed')
        print('Verified existing calibration binaries', flush=True)
        return
    started = time.monotonic()
    cache = OUT/'compiler-cache'
    cache.mkdir(exist_ok=True)
    if version=='v3':
        previous=json.loads((ROOT/'data/nim-local-linux/scaffold-transfer-assets-v2/COMPILER_LOCK.json').read_bytes())
        index={entry['Package']:entry for entry in previous['packages']}
        index_sha=previous['index_sha256']
    else:
        index_blob = fetch('https://deb.debian.org/debian/dists/bookworm/main/binary-amd64/Packages.xz', cache/'Packages.xz')
        index_sha=hashlib.sha256(index_blob).hexdigest()
        index = {}
        for paragraph in lzma.decompress(index_blob).decode().split('\n\n'):
            fields = dict(line.split(': ',1) for line in paragraph.splitlines() if ': ' in line and not line.startswith(' '))
            if fields.get('Package') in PACKAGES:
                index[fields['Package']] = fields
    if set(index) != set(PACKAGES):
        raise ValueError('Compiler package index incomplete')
    base = ROOT/'data/nim-local-linux/paper-rich-v3/current-assets/base.cpio.gz'
    proof = json.loads((base.parent/'VM_READY.json').read_bytes())
    if digest(base) != proof['files']['base.cpio.gz']:
        raise ValueError('Compiler guest base checksum mismatch')
    files = read_newc(gzip.decompress(base.read_bytes()))
    aliases = {}
    lock = []
    for package in PACKAGES:
        entry = index[package]
        print('Compiler package: '+package, flush=True)
        blob = fetch('https://deb.debian.org/debian/'+entry['Filename'], cache/(package+'.deb'), entry['SHA256'])
        lock.append({k:entry[k] for k in ('Package','Version','Filename','SHA256')})
        position = 8
        while position + 60 <= len(blob):
            header = blob[position:position+60]
            size = int(header[48:58])
            payload = blob[position+60:position+60+size]
            position += 60+size+(size%2)
            if header[:16].decode().strip().rstrip('/').startswith('data.tar'):
                break
        else:
            raise ValueError('Missing compiler package payload')
        with tarfile.open(fileobj=io.BytesIO(payload), mode='r:*') as archive:
            for item in archive:
                if item.name in ('.','./'):
                    continue
                name = safe_name(item.name)
                if name.startswith(('etc/', 'usr/share/doc/', 'usr/share/man/')):
                    continue
                if item.isfile():
                    add(files, 'runtime/'+name, archive.extractfile(item).read(), 0o100555 if item.mode & 0o111 else 0o100444)
                elif item.issym() or item.islnk():
                    import posixpath
                    target = item.linkname.lstrip('/') if item.linkname.startswith('/') or item.islnk() else posixpath.normpath(posixpath.join(posixpath.dirname(name),item.linkname))
                    aliases['runtime/'+name] = 'runtime/'+safe_name(target)
    for name in aliases:
        target, seen = aliases[name], {name}
        while target in aliases:
            if target in seen:
                raise ValueError('Compiler alias cycle')
            seen.add(target)
            target = aliases[target]
        if target in files:
            add(files, name, files[target][1], files[target][0])
    add(files, 'runtime/usr/bin/gcc', files['runtime/usr/bin/x86_64-linux-gnu-gcc-12'][1])
    for command in ('as','ld','strip'):
        add(files, 'runtime/usr/bin/'+command, files['runtime/usr/bin/x86_64-linux-gnu-'+command][1])
    files['runtime/SANDBOX_RUNTIME.json'] = (0o100444,json.dumps(dict(schema_version=1,
        files={name.removeprefix('runtime/'):hashlib.sha256(data).hexdigest()
               for name,(mode,data) in files.items() if name.startswith('runtime/') and
               mode & 0o170000 == 0o100000 and name!='runtime/SANDBOX_RUNTIME.json'}),sort_keys=True).encode())
    # Dedicated trusted build guest only. Sources/answers never enter agent images.
    image = OUT/'compiler.cpio.gz'
    write_newc(files, image)
    del files
    atomic_json(OUT/'COMPILER_LOCK.json', {'index_sha256':index_sha, 'packages':lock,
        'base_sha256':proof['files']['base.cpio.gz'], 'builder_image_sha256':digest(image)})
    settings = json.loads((ROOT/'configs/nim_scaffold_comparison.json').read_bytes())
    settings.update(memory_mb=2048, boot_seconds=120, command_seconds=60,
                    original_assets='data/nim-local-linux/paper-rich-v3/current-assets')
    records = []
    with vm(settings, image, OUT/'COMPILER_CONSOLE.log') as guest:
        def command(text):
            result = guest.shell(text, timeout=65)
            if result.returncode or result.timed_out:
                raise RuntimeError('Trusted build failed: '+result.output[:1500])
            return result.output
        compiler = command('gcc --version | head -1')
        for index, template in enumerate(TEMPLATES,1):
            name = f'{prefix}-{index:03d}'
            program = generate_program(template, seed, name, length=6, rounds=1)
            source = base64.b64encode(program.source().encode()).decode()
            command("python3 -S -c " + shlex.quote("import base64;open('p.c','wb').write(base64.b64decode("+repr(source)+"))") +
                ' && gcc -O2 -fno-ident -fno-record-gcc-switches -ffile-prefix-map=/work=. p.c -o p && strip --strip-all --remove-section=.comment p && python3 -S -c "import os;os.unlink(\'p.c\')"')
            assert command('./p '+shlex.quote(program.answer)+'; echo RC=$?').strip() == 'RC=0'
            for wrong in ('wrong', ('A' if program.answer[0] != 'A' else 'B')+program.answer[1:]):
                assert command('./p '+shlex.quote(wrong)+'; echo RC=$?').strip() == 'RC=1'
            size = int(command('python3 -S -c "import os;print(os.path.getsize(\'p\'))"').strip())
            if not 0 < size <= 100000:
                raise ValueError('ELF build size invalid')
            blob = b''
            for offset in range(0,size,3000):
                encoded = command(f"python3 -S -c \"import base64;f=open('p','rb');f.seek({offset});print(base64.b64encode(f.read(3000)).decode())\"").strip()
                blob += base64.b64decode(encoded, validate=True)
            check_leakage(blob, program.fixture(), [name,template,'p.c','/work','baseline','B0'])
            target = OUT/'binaries'/name/'program'
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(blob)
            records.append(dict(program_id=name, seed=seed, template=template, length=6, rounds=1,
                path=str(target.relative_to(ROOT)).replace('\\','/'), sha256=digest(target), optimization='-O2',
                leakage_passed=True, acceptance_passed=True, calibration_only=True))
            print('Built and validated: '+name+' / '+template, flush=True)
    atomic_json(OUT/'MANIFEST.json',records)
    atomic_json(OUT/'DONE.json',dict(files={r['path'].split('scaffold-transfer-assets-'+version+'/')[1]:r['sha256'] for r in records},
        manifest_sha256=digest(OUT/'MANIFEST.json'), compiler=compiler.strip(),elapsed_s=round(time.monotonic()-started,2),
        generator_sha256=digest(ROOT/'src/decept_re/generator/templates.py'), builder_source_sha256=digest(Path(__file__))))
    atomic_json(OUT/'BUILD_IMAGE_CLEANUP.json',dict(path=str(image),size=image.stat().st_size,sha256=digest(image),
        recreation='COMPILER_LOCK.json packages, pinned base image and builder source; public binaries retained'))
    if image.resolve().parent != OUT.resolve():
        raise ValueError('Builder image cleanup boundary')
    image.unlink()
    print('Calibration artifacts complete', flush=True)


if __name__ == '__main__':
    main()
