"""Build the decided external baseline programs in the project's trusted offline compiler VM (same VM plumbing as pilot_build.py).

Programs: BAR 2026 tagme + ono; NYU CTF Bench 2023 whataxor + baby_s_third; CREBench pool of 45 (hardcode_plain instance).
Sources come from external-programs/baselines (see scripts/fetch_baselines.ps1); answers from external-programs/audit/answer_keys_PRIVATE.csv.
No model or provider call is made. One compiler VM at a time. The study VM images, Study 1 files and data/ evidence are not touched.
Every guest action goes through the pinned python3 (the compiler guest may lack coreutils); each command stays under the 60 s guest limit.

The result is a REBUILD of each baseline in the study toolchain (Debian 12 gcc 12.2, binutils 2.40), not the upstream binary. Flags,
normalizations and a comparison with the shipped binary are recorded per program in BUILD_RECORDS.json. Variants are NOT built here.

Usage (the user launches it; `--dry-run` starts no VM):
  python -B external_build.py --dry-run [--only ...] [--group ...] [--limit N] [--opt O0]
  python -B external_build.py --confirm "BUILD EXTERNAL BASELINES" [--run-name NAME] [--opt O0] [--lto] [--limit N]
Re-running with the same --run-name resumes: programs already recorded (and hash-verified) are skipped.
"""
import argparse
import base64
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sys
import tarfile
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/route_screen'))   # candidate_integration, screen_runner, tier1_materials live there
CODE_ROOT = Path('D:/Orca/home/workspaces/Project/Comsec-Project')   # same pinned VM tooling Tier 1 preparation used
EXT = ROOT / 'external-programs'
BASE = EXT / 'baselines'
KEYS = EXT / 'audit/answer_keys_PRIVATE.csv'
BUILD_HOME = EXT / 'build'
CONFIRM = 'BUILD EXTERNAL BASELINES'
GUEST_LIFETIME = 1800          # same guest lifetime the pilot build used
IMAGE_DEADLINE = 3480          # compiler image preparation allowance, as in pilot_build.py
MIN_FREE = 8 * 1024 ** 3
MAX_ELF = 400_000
UP_CHUNK, DOWN_CHUNK = 1500, 3000
ONO_FLAGS = ['-Oz', '-s', '-Wall', '-Wpedantic', '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections,--build-id=none']
GEN_OLD = 'f"unsigned char data[] = {{{",".join(str(n) for n in b)}}};\\n"'
GEN_NEW = '"unsigned char data[] = {" + ",".join(str(n) for n in b) + "};\\n"'


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + '.part')
    part.write_text(json.dumps(value, indent=2, sort_keys=True), encoding='utf-8')
    part.replace(path)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_keys():
    if not KEYS.is_file():
        raise FileNotFoundError(f'Missing {KEYS}; run the audit first')
    with KEYS.open(encoding='utf-8', newline='') as f:
        return {(r['group'], r['program']): r['accepted_input'] for r in csv.DictReader(f)}


# --------------------------------------------------------------------------------------------- recipes
def hardened(opt, lto):
    flags = [f'-{opt}', '-fno-ident', '-fno-record-gcc-switches']
    return flags + (['-flto'] if lto else [])


def recipe(group, task, opt, lto, keys):
    """One dict per program: files to upload, ordered guest steps [(cwd, argv)], artifact path, how to run and judge it."""
    folder = BASE / group / task
    answer = keys[(group, task)]
    files, steps, flags = {}, [], hardened(opt, lto)
    if group == 'crebench':
        gen = folder / 'challenge_src/generated/hardcode_plain'
        files['challenge_src/challenge.c'] = (gen / 'challenge.c').read_bytes()
        files['challenge_src/key_source.c'] = (gen / 'key_source.c').read_bytes()
        for p in sorted((folder / 'src').iterdir()):
            if p.suffix in ('.c', '.h'):
                files[f'src/{p.name}'] = p.read_bytes()
        csrc = [f'../src/{p.name}' for p in sorted((folder / 'src').glob('*.c'))]
        cflags = ['-std=c11', *flags]
        if task == 'CAMELLIA-128':
            cflags.append('-DNDEBUG')      # its assert() strings embed "../src/camellia.c", which names the algorithm
        steps = [('pkg/challenge_src', ['gcc', *cflags, '-I../src', 'challenge.c', 'key_source.c', *csrc, '-o', '../program'])]
        n = len(answer)
        flipped = answer[:-1] + ('0' if answer[-1] != '0' else '1')
        run = dict(mode='argv', accept=dict(rc=0), cases=[(answer, True), ('00' * (n // 2), False), (flipped, False), ('zz', False), ('', False)])
        shipped = folder / f'public-hardcode_plain-{opt}/challenge' if opt in ('O0', 'O3') else None
        normal = ['hardcode_plain instance sources from challenge_src/generated/hardcode_plain', 'stripped (--strip-all, .comment removed)', *(['-flto (as the upstream Makefile)'] if lto else []),
                  *(['-DNDEBUG: removes assert strings containing the source path'] if task == 'CAMELLIA-128' else [])]
        build_flags = ' '.join(cflags)
    elif (group, task) == ('bar2026', 'ono'):
        for name in ('ono.c', 'ono2.c', 'ono3.c', 'ono4.c', 'gen.py'):
            files[name] = (folder / name).read_bytes()
        gen_py = files['gen.py'].decode('utf-8')
        if GEN_OLD not in gen_py:
            raise ValueError('ono gen.py no longer matches the expected line; review before patching')
        files['gen.py'] = gen_py.replace(GEN_OLD, GEN_NEW).encode('utf-8')    # same output; Debian 12 python3 is 3.11 (no nested same-quote f-strings)
        for stage in ('ono4', 'ono3', 'ono2'):
            steps += [('pkg', ['gcc', *ONO_FLAGS, f'{stage}.c', '-o', stage]), ('pkg', ['strip', stage]), ('pkg', ['python3', 'gen.py'])]
        steps += [('pkg', ['gcc', *ONO_FLAGS, 'ono.c', '-o', 'ono']), ('pkg', ['strip', 'ono']),
                  ('pkg', ['strip', '--strip-all', '--remove-section=.comment', 'ono'])]
        run = dict(mode='stdin', accept=dict(rc=0, contains='found the flag'),
                   cases=[(answer, True), ('a' * 32, False), ('dice{' + 'a' * 26 + '}', False), ('short', False), ('', False)])
        shipped = folder / 'ono'
        normal = ['upstream Makefile flags (-Oz -s ...) for every stage; gen.py one f-string rewritten (identical output); final .comment removed']
        build_flags = ' '.join(ONO_FLAGS)
    else:
        src = {'tagme': 'tagme.c', 'whataxor': 'whataxor.c', 'baby_s_third': 'babysthird.c'}[task]
        files[src] = (folder / src).read_bytes()
        steps = [('pkg', ['gcc', *flags, src, '-o', 'program'])]
        if task == 'tagme':
            run = dict(mode='stdin', accept=dict(rc=0, contains='Accepted'), cases=[(answer, True), ('corctf{wrong}', False), ('x', False), ('', False)])
            shipped = folder / 'tagme'
        else:
            run = dict(mode='stdin', accept=dict(contains='Correct!', not_contains='Access denied.'),
                       cases=[(answer, True), ('wrong', False), (answer[:-1], False), (answer + 'x', False)])
            shipped = folder / ('whataxor' if task == 'whataxor' else 'babysthird')
        steps += [('pkg', ['strip', '--strip-all', '--remove-section=.comment', 'program'])]
        normal = ['stripped (--strip-all, .comment removed)']
        build_flags = ' '.join(flags)
    if group == 'crebench':
        steps += [('pkg', ['strip', '--strip-all', '--remove-section=.comment', 'program'])]
    artifact = 'pkg/ono' if (group, task) == ('bar2026', 'ono') else 'pkg/program'
    per_command = 3 if (group, task) == ('bar2026', 'ono') else len(steps)      # ono: gcc + strip + gen.py per command
    step_groups = [steps[i:i + per_command] for i in range(0, len(steps), per_command)]
    return dict(program_id=f'{group}/{task}', group=group, task=task, files=files, steps=steps, step_groups=step_groups, artifact=artifact, run=run, answer=answer,
                shipped=shipped if shipped and shipped.exists() else None, flags=build_flags, normalizations=normal,
                source_sha256=sha256(b''.join(files[k] for k in sorted(files))))


def all_programs(opt, lto, keys):
    order = [('nyu-2023', 'whataxor'), ('nyu-2023', 'baby_s_third'), ('bar2026', 'tagme'), ('bar2026', 'ono')]
    order += [('crebench', p.name) for p in sorted((BASE / 'crebench').iterdir()) if p.is_dir()]
    return [recipe(g, t, opt, lto, keys) for g, t in order]


def select(programs, only, group, limit):
    out = programs
    if group:
        out = [p for p in out if p['group'] == group]
    if only:
        wanted = {x.strip().lower() for x in re.split(r'[,\s]+', only) if x.strip()}   # PowerShell may join a comma list with spaces
        out = [p for p in out if p['program_id'].lower() in wanted or p['task'].lower() in wanted]
        missing = wanted - {p['program_id'].lower() for p in out} - {p['task'].lower() for p in out}
        if missing:
            raise SystemExit(f'Unknown program(s): {sorted(missing)}')
    return out[:limit] if limit else out


# --------------------------------------------------------------------------------------------- guest command helpers
def pycmd(script):
    return 'python3 -S -c ' + shlex.quote(script)


def pyexec(script):
    """Multi-line script as ONE single-line command (base64 + exec), so no newline ever crosses the guest transport."""
    return pycmd("import base64; exec(base64.b64decode('" + base64.b64encode(script.encode()).decode() + "').decode())")


def pack(files):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz', compresslevel=9) as tar:
        for name in sorted(files):
            info = tarfile.TarInfo('pkg/' + name)
            info.size, info.mtime, info.mode, info.uid, info.gid = len(files[name]), 0, 0o644, 0, 0
            tar.addfile(info, io.BytesIO(files[name]))
    return buffer.getvalue()


def upload_commands(blob):
    text = base64.b64encode(blob).decode()
    commands = [pycmd("import shutil,os; shutil.rmtree('pkg',ignore_errors=True); [os.unlink(x) for x in ('pkg.tgz',) if os.path.exists(x)]")]
    for i in range(0, len(text), UP_CHUNK):
        commands.append(pycmd(f"import base64; open('pkg.tgz','{'wb' if i == 0 else 'ab'}').write(base64.b64decode('{text[i:i + UP_CHUNK]}'))"))
    commands.append(pycmd("import tarfile; tarfile.open('pkg.tgz').extractall('.')"))
    return commands


def step_command(steps):
    spec = json.dumps(steps)
    return pyexec("import json,subprocess,sys\n"
                  f"for cwd,argv in json.loads({spec!r}):\n"
                  "    r=subprocess.run(argv,cwd=cwd,capture_output=True,timeout=50)\n"
                  "    if r.returncode:\n"
                  "        print('STEPFAIL',argv[0],r.stderr[-700:].decode(errors='replace')); sys.exit(1)\n"
                  "print('ok')")


def verify_command(run):
    cases = [dict(arg=(c if run['mode'] == 'argv' else None), stdin=(c + '\n' if run['mode'] == 'stdin' else ''))
             for c, _ in run['cases']]
    payload = base64.b64encode(json.dumps(cases).encode()).decode()
    return pyexec("import base64,json,subprocess\n"
                  f"cases=json.loads(base64.b64decode('{payload}'))\n"
                  "out=[]\n"
                  "for c in cases:\n"
                  "    argv=['./program']+([c['arg']] if c['arg'] is not None else [])\n"
                  "    r=subprocess.run(argv,input=c['stdin'].encode(),capture_output=True,timeout=8,cwd='pkg')\n"
                  "    out.append(dict(rc=r.returncode,so=r.stdout.decode(errors='replace')[:300]))\n"
                  "print(json.dumps(out))")


def judged_accepted(accept, result):
    if 'rc' in accept and result['rc'] != accept['rc']:
        return False
    if 'contains' in accept and accept['contains'] not in result['so']:
        return False
    if 'not_contains' in accept and accept['not_contains'] in result['so']:
        return False
    return True


def evaluate(run, results):
    """All accepted cases must be accepted and every other case rejected (per the program's own acceptance signal)."""
    if len(results) != len(run['cases']):
        return False, 'result count differs'
    for (case, should), result in zip(run['cases'], results):
        if judged_accepted(run['accept'], result) != should:
            return False, f"case {'accept' if should else 'reject'} mismatch (rc={result['rc']})"
    return True, 'ok'


# --------------------------------------------------------------------------------------------- VM build
def build(programs, out, event, base, hard_deadline_s):
    v = base.dependencies(CODE_ROOT)
    from decept_re.kaggle.control_gate import compiler_image
    from decept_re.kaggle.tool_functional import cleanup_image_file, create_vm_sandbox, prepare_compiler_cache
    from decept_re.kaggle.study_v2_validation import check_isolation, compiler_dependency_probe, settings
    from tier1_materials import cleanup_cache
    from elftools.elf.elffile import ELFFile
    import screen_runner as screen
    records = json.loads((out / 'BUILD_RECORDS.json').read_bytes()) if (out / 'BUILD_RECORDS.json').exists() else []
    done = {r['program_id'] for r in records}
    for r in records:     # a resumed run must still match the binaries it recorded
        if sha256((out / r['binary_path']).read_bytes()) != r['binary_sha256']:
            raise ValueError(f"Recorded binary changed: {r['program_id']}")
    todo = [p for p in programs if p['program_id'] not in done]
    if not todo:
        print('Nothing to build: all selected programs are already recorded.')
        return records
    prepare_compiler_cache(ROOT, out / 'compiler-cache')
    image = compiler_image(ROOT, out, time.monotonic() + IMAGE_DEADLINE)
    owned, primary, cleanup, n, consecutive = None, None, [], 0, 0
    try:
        with create_vm_sandbox(settings(ROOT, compiler=True), image, out / 'COMPILER.log', root=CODE_ROOT, lifetime=GUEST_LIFETIME) as guest:
            owned = guest.process
            guest_start = time.monotonic()
            deadline = guest_start + hard_deadline_s
            check_isolation(guest, lambda x: save(out / 'COMPILER_S4.json', x))

            def cmd(command, keep=160):
                nonlocal n
                if time.monotonic() + 70 >= deadline:
                    raise TimeoutError('Compiler guest time budget reached; rerun with the same --run-name to resume')
                result = guest.shell(command, timeout=65)
                n += 1
                save(out / 'compiler-commands' / f'{n:05d}.json',
                     dict(command=command[:keep], output=result.output[-1500:], returncode=result.returncode, timed_out=result.timed_out))
                if result.returncode or result.timed_out:
                    raise RuntimeError('Compiler command failed: ' + result.output[-900:])
                return result.output.strip()

            dependency = json.loads(cmd(compiler_dependency_probe()))
            if dependency.get('status') != 'passed':
                raise ValueError('Compiler dependency preflight did not pass')
            toolchain = dict(gcc=cmd('gcc --version').splitlines()[0], triple=cmd('gcc -dumpmachine'),
                             python=cmd('python3 --version'), strip=cmd('strip --version').splitlines()[0])
            if toolchain['triple'] != 'x86_64-linux-gnu':
                raise ValueError('Unexpected compiler target')
            save(out / 'TOOLCHAIN.json', toolchain)
            for number, p in enumerate(todo, 1):
                if time.monotonic() + 240 >= deadline:
                    print('Time budget nearly used; stopping before the next program. Rerun with the same --run-name to continue.', flush=True)
                    break
                began = time.monotonic()
                try:
                    for command in upload_commands(pack(p['files'])):
                        cmd(command)
                    for group in p['step_groups']:
                        cmd(step_command(group), keep=120)
                    size = int(cmd(pycmd(f"import os; print(os.stat('{p['artifact']}').st_size)")))
                    if not 0 < size <= MAX_ELF:
                        raise ValueError(f'Unexpected ELF size {size}')
                    if p['artifact'] != 'pkg/program':
                        cmd(pycmd(f"import shutil; shutil.copyfile('{p['artifact']}','pkg/program'); import os; os.chmod('pkg/program',0o755)"))
                    else:
                        cmd(pycmd("import os; os.chmod('pkg/program',0o755)"))
                    blob = b''.join(base64.b64decode(cmd(pycmd(
                        f"import base64; f=open('pkg/program','rb'); f.seek({offset}); print(base64.b64encode(f.read({DOWN_CHUNK})).decode())")),
                        validate=True) for offset in range(0, size, DOWN_CHUNK))
                    if len(blob) != size:
                        raise ValueError('Incomplete ELF transfer')
                    results = json.loads(cmd(verify_command(p['run']), keep=120))
                    passed, why = evaluate(p['run'], results)
                    if not passed:
                        raise ValueError(f'Acceptance check failed: {why}')
                    elf = ELFFile(io.BytesIO(blob))
                    target = out / 'binaries' / p['group'] / p['task'] / 'program'
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(blob)
                    shipped = p['shipped'].read_bytes() if p['shipped'] else None
                    plain = p['answer'].encode()
                    record = dict(program_id=p['program_id'], group=p['group'], task=p['task'], variant='baseline-rebuild',
                                  source_sha256=p['source_sha256'], flags=p['flags'], normalizations=p['normalizations'],
                                  binary_path=target.relative_to(out).as_posix(), binary_sha256=sha256(blob), bytes=size,
                                  e_type=elf['e_type'], text_sha256=sha256(elf.get_section_by_name('.text').data()),
                                  acceptance_cases=len(p['run']['cases']), acceptance_passed=True,
                                  answer_plaintext_in_binary=(plain in blob),
                                  shipped_binary=(dict(path=p['shipped'].relative_to(EXT).as_posix(), sha256=sha256(shipped), bytes=len(shipped),
                                                       identical_to_rebuild=(shipped == blob)) if shipped else None),
                                  seconds=round(time.monotonic() - began, 1))
                    records.append(record)
                    save(out / 'BUILD_RECORDS.json', records)
                    event(name='built', program_id=p['program_id'], completed=len(records), total=len(programs), seconds=record['seconds'])
                    consecutive = 0
                except (RuntimeError, ValueError) as error:
                    consecutive += 1
                    event(name='failed', program_id=p['program_id'], completed=len(records), total=len(programs), error=str(error)[-400:])
                    save(out / 'FAILURES.json', [*json.loads((out / 'FAILURES.json').read_bytes() if (out / 'FAILURES.json').exists() else b'[]'),
                                                 dict(program_id=p['program_id'], error=str(error)[-1200:])])
                    if consecutive >= 3:
                        raise RuntimeError('Three programs failed in a row; stopping to preserve the guest state for review') from error
    except BaseException as error:
        primary = error
        raise
    finally:
        report = screen.guest_cleanup_report(owned)
        save(out / 'COMPILER-CLEANUP.json', report)
        screen.enforce_guest_cleanup(report, primary)
        if report['passed']:
            try:
                cleanup_image_file(image, out, cleanup, 'Pinned compiler lock and verified packages')
                cleanup_cache(ROOT, out)
            except Exception as error:
                if primary is None:
                    raise
                primary.add_note('Cleanup failed: ' + str(error))
    return records


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--confirm')
    ap.add_argument('--opt', default='O0', choices=['O0', 'O1', 'O2', 'O3', 'Os'])
    ap.add_argument('--lto', action='store_true')
    ap.add_argument('--only')
    ap.add_argument('--group', choices=['nyu-2023', 'bar2026', 'crebench'])
    ap.add_argument('--limit', type=int)
    ap.add_argument('--run-name')
    ap.add_argument('--selftest', action='store_true', help='local transfer round-trip test (no VM, no compiler)')
    a = ap.parse_args()
    keys = read_keys()
    programs = select(all_programs(a.opt, a.lto, keys), a.only, a.group, a.limit)
    total_files = sum(len(p['files']) for p in programs)
    chunks = sum(len(upload_commands(pack(p['files']))) for p in programs)
    print(f'{len(programs)} programs, {total_files} source files, about {chunks} upload commands (+ about {len(programs) * 25} build/transfer/verify commands).')
    for p in programs[:60]:
        print(f"  {p['program_id']:34} files={len(p['files']):2} steps={len(p['steps']):2} cases={len(p['run']['cases'])} shipped={'yes' if p['shipped'] else 'no '} {p['flags'][:50]}")
    if a.selftest:
        selftest(programs)
    if a.dry_run or a.selftest:
        print('Dry run only: no VM started.')
        return
    if a.confirm != CONFIRM:
        ap.error(f'Exact confirmation required: --confirm "{CONFIRM}"')
    run_name = a.run_name or f'baselines-{a.opt}{"-lto" if a.lto else ""}'
    out = BUILD_HOME / run_name
    import candidate_integration as base
    base.dependencies(CODE_ROOT)
    if base.screen.active_qemu():
        raise RuntimeError('A guest is already active; preserve it')
    if shutil.disk_usage(ROOT).free < MIN_FREE:
        raise RuntimeError('Need 8 GiB free disk')
    from decept_re.kaggle.tier0_preparation import offline_network_guard
    offline_network_guard()
    out.mkdir(parents=True, exist_ok=True)
    lock = out.parent / 'ACTIVE.lock'
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise RuntimeError(f'Lock exists: {lock} (another external build running, or a previous one died; check then delete it)') from None
    os.close(fd)
    start = time.monotonic()

    def event(**value):
        with (out / 'PROGRESS.jsonl').open('a', encoding='utf-8') as f:
            f.write(json.dumps(dict(time=time.strftime('%H:%M:%S'), elapsed_s=round(time.monotonic() - start, 1), **value)) + '\n')
        label = value.get('name', '')
        print(f"{time.strftime('%H:%M:%S')} | {label:6} | {value.get('completed')}/{value.get('total')} | {value.get('program_id')}"
              f"{' | ' + str(value.get('seconds')) + 's' if value.get('seconds') else ''}{' | ' + value['error'][-160:] if value.get('error') else ''}", flush=True)

    print(f'External baseline build -> {out} (opt {a.opt}{", LTO" if a.lto else ""}); no model calls; study VM images untouched.', flush=True)
    try:
        records = build(programs, out, event, base, GUEST_LIFETIME - 120)
        failures = json.loads((out / 'FAILURES.json').read_bytes()) if (out / 'FAILURES.json').exists() else []
        built = {r['program_id'] for r in records}
        status = 'external_baselines_verified' if {p['program_id'] for p in programs} <= built else 'partial_rerun_to_resume'
        save(out / 'SUMMARY.json', dict(status=status, programs_built=len(records), selected=len(programs), failures=len(failures),
                                        model_api_calls=0, elapsed_s=round(time.monotonic() - start, 1)))
        print(f'DONE: {len(records)} built, {len(failures)} failure(s), status {status}. Output: {out}', flush=True)
    except BaseException:
        (out / 'ERROR.log').write_text(traceback.format_exc(), encoding='utf-8')
        save(out / 'SUMMARY.json', dict(status='failed_preserve_partial', model_api_calls=0, elapsed_s=round(time.monotonic() - start, 1)))
        print('FAILED: see ' + str(out / 'ERROR.log'), flush=True)
        raise
    finally:
        lock.unlink(missing_ok=True)


def selftest(programs):
    """Local round trip of the exact transfer commands and the acceptance judge (no compiler, no VM)."""
    import subprocess
    import tempfile
    bad = 0
    for p in programs[:3]:
        with tempfile.TemporaryDirectory() as tmp:
            for command in upload_commands(pack(p['files'])):
                argv = shlex.split(command)           # ['python3', '-S', '-c', script]
                r = subprocess.run([sys.executable, *argv[1:]], cwd=tmp, capture_output=True, text=True)
                if r.returncode:
                    print('transfer command failed:', r.stderr[:200]); bad += 1; break
            else:
                same = all((Path(tmp) / 'pkg' / k).read_bytes() == v for k, v in p['files'].items())
                print(f"  selftest {p['program_id']}: round trip {'OK' if same else 'MISMATCH'}")
                bad += (not same)
    ok, _ = evaluate(dict(accept=dict(rc=0, contains='X'), cases=[('a', True), ('b', False)]), [dict(rc=0, so='X'), dict(rc=1, so='X')])
    ok2, _ = evaluate(dict(accept=dict(contains='Correct!', not_contains='Access denied.'), cases=[('a', True), ('b', False)]),
                      [dict(rc=0, so='Correct!'), dict(rc=0, so='Access denied.')])
    print('  judge logic:', 'OK' if ok and ok2 else 'BROKEN')
    if bad or not (ok and ok2):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
