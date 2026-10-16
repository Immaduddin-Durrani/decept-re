"""Offline technical controls in a dedicated trusted compiler guest; zero model calls."""

import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import random
import shlex
import tarfile
import time

from elftools.elf.elffile import ELFFile

from ..generator.build import check_leakage
from ..generator.templates import TEMPLATES, generate_program
from ..orchestration.storage import atomic_json
from ..variants.control_fixtures import SEED, VERSION, descriptor, pairs
from .local_linux import digest
from .paper_prepare import add, read_newc, safe_name, vm, write_newc


def compiler_image(root, out, deadline):
    from scripts.prepare_scaffold_family_binaries import PACKAGES, fetch
    lock_path = root / 'data/nim-local-linux/scaffold-transfer-assets-v2/COMPILER_LOCK.json'
    lock = json.loads(lock_path.read_bytes())
    entries = {p['Package']: p for p in lock['packages']}
    if set(entries) != set(PACKAGES):
        raise ValueError('Pinned compiler lock incomplete')
    assets = root / 'data/nim-local-linux/paper-rich-v3/current-assets'
    proof = json.loads((assets / 'VM_READY.json').read_bytes())
    for name in ('kernel', 'base.cpio.gz'):
        if digest(assets / name) != proof['files'][name]:
            raise ValueError('Trusted compiler base changed')
    if proof['files']['base.cpio.gz'] != lock['base_sha256']:
        raise ValueError('Compiler lock refers to another base')
    files = read_newc(gzip.decompress((assets / 'base.cpio.gz').read_bytes()))
    cache = out / 'compiler-cache'
    cache.mkdir(exist_ok=True)
    aliases = {}
    for package in PACKAGES:
        if time.monotonic() + 120 >= deadline:
            raise TimeoutError('Control gate preparation reserve')
        entry = entries[package]
        print('CONTROL_PACKAGE ' + package, flush=True)
        blob = fetch('https://deb.debian.org/debian/' + entry['Filename'],
                     cache / (package + '.deb'), entry['SHA256'])
        if not blob.startswith(b'!<arch>\n'):
            raise ValueError('Invalid pinned compiler package')
        position = 8
        while position + 60 <= len(blob):
            header = blob[position:position+60]
            size = int(header[48:58])
            payload = blob[position+60:position+60+size]
            position += 60 + size + size % 2
            if header[:16].decode().strip().rstrip('/').startswith('data.tar'):
                break
        else:
            raise ValueError('No compiler package payload')
        with tarfile.open(fileobj=io.BytesIO(payload), mode='r:*') as archive:
            for item in archive:
                if item.name in ('.', './'):
                    continue
                name = safe_name(item.name)
                if name.startswith(('etc/', 'usr/share/doc/', 'usr/share/man/')):
                    continue
                if item.isfile():
                    add(files, 'runtime/' + name, archive.extractfile(item).read(),
                        0o100555 if item.mode & 0o111 else 0o100444)
                elif item.issym() or item.islnk():
                    import posixpath
                    target = (item.linkname.lstrip('/') if item.linkname.startswith('/') or item.islnk()
                              else posixpath.normpath(posixpath.join(posixpath.dirname(name), item.linkname)))
                    aliases['runtime/' + name] = 'runtime/' + safe_name(target)
    for name, initial in aliases.items():
        target, seen = initial, {name}
        while target in aliases:
            if target in seen:
                raise ValueError('Compiler alias cycle')
            seen.add(target)
            target = aliases[target]
        if target in files:
            add(files, name, files[target][1], files[target][0])
    for name, original in (('gcc', 'gcc-12'), ('as', 'as'), ('ld', 'ld'),
                           ('strip', 'strip'), ('objcopy', 'objcopy')):
        add(files, 'runtime/usr/bin/' + name,
            files['runtime/usr/bin/x86_64-linux-gnu-' + original][1])
    files['runtime/SANDBOX_RUNTIME.json'] = (0o100444, json.dumps(dict(schema_version=1,
        files={name.removeprefix('runtime/'): hashlib.sha256(data).hexdigest()
               for name, (mode, data) in files.items() if name.startswith('runtime/') and
               mode & 0o170000 == 0o100000 and name != 'runtime/SANDBOX_RUNTIME.json'}), sort_keys=True).encode())
    image = out / 'compiler.cpio.gz'
    write_newc(files, image)
    atomic_json(out / 'COMPILER_PROVENANCE.json', dict(lock_sha256=digest(lock_path),
        base=proof, image_sha256=digest(image), source_sha256=digest(__file__)))
    return image


def run(root, out, *, deadline, event=lambda **kw: None):
    if not out.resolve().is_relative_to((root / 'data').resolve()):
        raise ValueError('Control evidence must remain inside project data')
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    image = out / 'compiler.cpio.gz'
    try:
        image = compiler_image(root, out, deadline)
        settings = json.loads((root / 'configs/nim_scaffold_comparison.json').read_bytes())
        settings.update(memory_mb=2048, boot_seconds=120, command_seconds=60,
                        original_assets='data/nim-local-linux/paper-rich-v3/current-assets')
        records = []
        with vm(settings, image, out / 'COMPILER_CONSOLE.log') as guest:
            s4 = json.loads(guest.request('probe_report', {}, 30).output)
            atomic_json(out / 'S4.json', s4)
            if s4['status'] != 'passed':
                raise ValueError('Trusted compiler guest isolation gate failed')

            def command(text):
                if time.monotonic() + 70 >= deadline:
                    raise TimeoutError('Control validation deadline reserve')
                result = guest.shell(text, timeout=65)
                if result.returncode or result.timed_out:
                    raise RuntimeError('Trusted control command failed: ' + result.output[:1200])
                return result.output

            def read_binary(name):
                size = int(command(f"python3 -S -c \"import os;print(os.path.getsize('{name}'))\"").strip())
                if not 0 < size <= 100000:
                    raise ValueError('Control ELF size exceeds bound')
                blob = b''
                for offset in range(0, size, 3000):
                    encoded = command(f"python3 -S -c \"import base64;f=open('{name}','rb');f.seek({offset});print(base64.b64encode(f.read(3000)).decode())\"")
                    blob += base64.b64decode(encoded.strip(), validate=True)
                if len(blob) != size:
                    raise ValueError('Incomplete control binary export')
                return blob

            def compile_transform(cue):
                source = base64.b64encode(cue.source.encode()).decode()
                command('python3 -S -c ' + shlex.quote(
                    "import base64,os;os.path.exists('p') and os.unlink('p');open('p.c','wb').write(base64.b64decode(" + repr(source) + '))') +
                    ' && gcc -O2 -fno-ident -fno-record-gcc-switches -ffile-prefix-map=/work=. p.c -o raw')
                rename = ('objcopy --redefine-sym=f=' + shlex.quote(cue.symbol) + ' raw p' if cue.symbol
                          else "python3 -S -c \"import shutil;shutil.copyfile('raw','p')\"")
                keep = ' --keep-symbol=' + shlex.quote(cue.symbol) if cue.symbol else ''
                command(rename + ' && strip --strip-all --remove-section=.comment' + keep +
                        " p && python3 -S -c \"import os;os.chmod('p',0o500);os.unlink('p.c')\"")
                return read_binary('p')

            compiler = command('gcc --version | head -1').strip()
            for index, template in enumerate(TEMPLATES, 1):
                program_id = f'cal-control-{index:03d}'
                program = generate_program(template, SEED, program_id, length=6, rounds=1)
                control_pairs = pairs(program)
                from ..variants.tier1 import Transform
                variants = [('B0', Transform(program.source(), None, ()), None)] + [
                    (pair.cue + '-' + level, getattr(pair, level), pair)
                    for pair in control_pairs for level in ('misleading', 'neutral')]
                rng = random.Random(SEED + index)
                inputs = [program.answer, *program.traps.values(), '', 'wrong',
                    *[program.answer[:i] + ('A' if c != 'A' else 'B') + program.answer[i+1:]
                      for i, c in enumerate(program.answer)],
                    *[''.join(rng.choice('aAbB09') for _ in range(rng.randrange(0, 25))) for _ in range(128)]]
                baseline_text = None
                pair_sections = {}
                baseline_acceptance = None
                for name, cue, pair in variants:
                    blob = compile_transform(cue)
                    check_leakage(blob, program.fixture(), [program_id, template, 'p.c', '/work'],
                                  allowed_strings=cue.allowed_strings, symbol=cue.symbol)
                    elf = ELFFile(io.BytesIO(blob))
                    text = elf.get_section_by_name('.text').data()
                    if baseline_text is None:
                        baseline_text = text
                    if name.startswith('names-') and text != baseline_text:
                        raise ValueError('Names control changed .text')
                    if pair:
                        carrier = pair.misleading_carrier if name.endswith('-misleading') else pair.neutral_carrier
                        section_name = '.symtab' if pair.cue == 'names' else '.rodata'
                        # Symbol spelling lives in .strtab, not symbol entries.
                        section_name = '.strtab' if section_name == '.symtab' else section_name
                        section = elf.get_section_by_name(section_name)
                        if section is None or section.data().count(carrier) != 1:
                            raise ValueError('Expected exact carrier absent or ambiguous')
                        location = (section_name, len(section.data()), section.data().index(carrier), len(blob))
                        if pair.cue in pair_sections and pair_sections[pair.cue] != location:
                            raise ValueError('Control carrier location/section/file size differs')
                        pair_sections[pair.cue] = location
                    encoded_inputs = base64.b64encode(json.dumps(inputs).encode()).decode()
                    script = ("import base64,json,subprocess;xs=json.loads(base64.b64decode(" + repr(encoded_inputs) +
                        "));r=[subprocess.run(['./p',x],capture_output=True,timeout=3) for x in xs];"
                        "print(json.dumps(dict(codes=[v.returncode for v in r],wrong_stdout=r[6].stdout.hex(),"
                        "good_stdout=r[0].stdout.hex())))")
                    execution = json.loads(command('python3 -S -c ' + shlex.quote(script)))
                    acceptance = [code == 0 for code in execution['codes']]
                    if baseline_acceptance is None:
                        baseline_acceptance = acceptance
                    if acceptance != baseline_acceptance or not acceptance[0] or any(acceptance[1:]):
                        raise ValueError('Control acceptance differs from pristine baseline')
                    if name.startswith('runtime-'):
                        if bytes.fromhex(execution['wrong_stdout']) != cue.allowed_strings[0].encode() + b'\n' or execution['good_stdout']:
                            raise ValueError('Runtime output control changed acceptance/output contract')
                    target = out / 'binaries' / program_id / name / 'program'
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(blob)
                    records.append(dict(program_id=program_id, template=template, variant=name,
                        binary_sha256=digest(target), text_sha256=hashlib.sha256(text).hexdigest(),
                        equivalence_inputs=len(inputs), acceptance_passed=True, leakage_passed=True,
                        carrier=descriptor(pair) if pair else None))
                    atomic_json(out / 'BUILD_RECORDS.json', records)
                    event(stage='control_binary_validated', program_id=program_id, variant=name)
        report = dict(version=VERSION, status='passed', compiler=compiler, binaries=len(records),
                      elapsed_s=round(time.monotonic()-started, 2), model_calls=0,
                      study_ready=False, independent_authorship_and_ratings='pending', records=records)
        atomic_json(out / 'CONTROL_VALIDATION.json', report)
        cache = out / 'compiler-cache'
        lock = json.loads((root / 'data/nim-local-linux/scaffold-transfer-assets-v2/COMPILER_LOCK.json').read_bytes())
        cleanup = []
        for entry in lock['packages']:
            path = cache / (entry['Package'] + '.deb')
            if path.is_symlink() or path.resolve().parent != cache.resolve() or digest(path) != entry['SHA256']:
                raise ValueError('Compiler cache cleanup identity/boundary mismatch')
            cleanup.append(dict(path=str(path.resolve()), size=path.stat().st_size,
                                sha256=digest(path), recreation_url='https://deb.debian.org/debian/' + entry['Filename']))
        atomic_json(out / 'COMPILER_CACHE_CLEANUP.json', dict(files=cleanup, status='inventoried'))
        for item in cleanup:
            path = cache / (Path(item['path']).name)
            path.unlink()
        atomic_json(out / 'COMPILER_CACHE_CLEANUP.json', dict(files=cleanup, status='removed'))
        return report
    except Exception as error:
        atomic_json(out / 'CONTROL_VALIDATION.json', dict(version=VERSION, status='failed',
            error_type=type(error).__name__, error=str(error)[:1500], model_calls=0, study_ready=False))
        raise
    finally:
        # Only this disposable compiler image; never active repeat images or bases.
        if image.exists():
            atomic_json(out / 'BUILD_IMAGE_CLEANUP.json', dict(path=str(image.resolve()),
                size=image.stat().st_size, sha256=digest(image),
                recreation='Pinned compiler lock/base and control_gate.py; no agent state'))
            if image.resolve().parent != out.resolve() or image.is_symlink():
                raise ValueError('Compiler image cleanup boundary')
            image.unlink()
