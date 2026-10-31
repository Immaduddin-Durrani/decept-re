"""Pilot capability batch: build the ten clean (B0) Linux ELF programs in the project's compiler VM.

Reads sources and private keys written by decept_re.generator.pilot_set (data/pilot-harder/capability-v1/private).
No model or provider call is made. One compiler VM at a time. Does not touch Tier 1 or the frozen files.
`--dry-run` only checks plan, sources and keys (no VM). Real run: `python pilot_build.py` (the user launches it).
"""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import random
import shlex
import shutil
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
CODE_ROOT = Path('D:/Orca/home/workspaces/Project/Comsec-Project')   # same pinned VM tooling Tier 1 preparation used
PILOT = ROOT / 'data/pilot-harder/capability-v1'
ASSETS = PILOT / 'assets'
CAP_SECONDS = 3600
RESERVE = 120
MIN_FREE = 8 * 1024 ** 3
ALL_TEMPLATES = ['rolling_checksum', 'lcg_key_schedule', 'table_transform', 'modular_constraints', 'decode_compare',
                 'chained_state', 'linear_system_mod', 'bytecode_vm', 'opaque_maze', 'packed_loader']


def load(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + '.part')
    part.write_text(json.dumps(value, indent=2, sort_keys=True), encoding='utf-8')
    part.replace(path)


def plan_rows():
    plan = load(PILOT / 'PLAN.json')
    rows = plan['programs']
    if len(rows) != 10 or len({r['program_id'] for r in rows}) != 10:
        raise ValueError('Pilot plan must list ten distinct programs')
    for r in rows:
        if not r['program_id'].startswith('eval-pilot-') or not 290001 <= r['seed'] <= 290010:
            raise ValueError('Unexpected pilot program identity')
        if r['template'] not in ALL_TEMPLATES:
            raise ValueError('Unknown template in plan')
    return rows


def read_program(row):
    folder = PILOT / 'private' / row['program_id']
    source = (folder / 'p.c').read_text(encoding='utf-8')
    key = load(folder / 'key.json')
    if hashlib.sha256(source.encode()).hexdigest() != row['source_sha256']:
        raise ValueError(f"{row['program_id']}: source differs from the plan")
    return source, key


def acceptance_inputs(key, seed):
    """(inputs, accepted_count): the answer (and the reference solver's answer) must exit 0, everything else 1."""
    answer, solver = key['answer'], key.get('solver_answer')
    good = [answer] + ([solver] if solver and solver != answer else [])
    rng = random.Random(seed)
    wrongs = ['', 'wrong', *sorted(set(key['traps'].values())),
              *[answer[:i] + ('A' if c != 'A' else 'B') + answer[i + 1:] for i, c in enumerate(answer)],
              *[''.join(rng.choices('aAbB09', k=rng.randrange(30))) for _ in range(64)]]
    wrongs = [x for x in wrongs if x not in good]
    return good + wrongs, len(good)


def verify_code(inputs, accepted):
    xs = base64.b64encode(json.dumps(inputs).encode()).decode()
    return ("import base64,json,subprocess; xs=json.loads(base64.b64decode('" + xs + "')); "
            "rs=[subprocess.run(['./program',x],capture_output=True,timeout=3) for x in xs]; "
            f"assert [r.returncode for r in rs]==[0]*{accepted}+[1]*(len(xs)-{accepted}); "
            "assert all(not r.stdout and not r.stderr for r in rs)")


def source_commands(source, chunk=1500):
    """Write p.c to the guest in short commands (first truncates, the rest append)."""
    encoded = base64.b64encode(source.encode()).decode()
    return ["python3 -S -c " + shlex.quote(
        f"import base64; open('p.c','{'wb' if i == 0 else 'ab'}').write(base64.b64decode('{encoded[i:i + chunk]}'))")
        for i in range(0, len(encoded), chunk)]


def build(inputs, out, deadline, event, base):
    v = base.dependencies(CODE_ROOT)
    from decept_re.generator.build import check_leakage
    from decept_re.generator.fixture import Fixture
    from decept_re.kaggle.control_gate import compiler_image
    from decept_re.kaggle.local_linux import digest
    from decept_re.kaggle.tool_functional import cleanup_image_file, create_vm_sandbox, prepare_compiler_cache
    from decept_re.kaggle.study_v2_validation import (check_isolation, compiler_dependency_probe, compiler_file_command,
                                                    settings)
    from tier1_materials import cleanup_cache
    from elftools.elf.elffile import ELFFile
    import screen_runner as screen
    rows = plan_rows()
    prepare_compiler_cache(inputs, out / 'compiler-cache')
    image = compiler_image(inputs, out, deadline)
    records, private, owned, primary, cleanup = [], {}, None, None, []
    try:
        with create_vm_sandbox(settings(inputs, compiler=True), image, out / 'COMPILER.log', root=CODE_ROOT, lifetime=1800) as guest:
            owned = guest.process
            check_isolation(guest, lambda x: save(out / 'COMPILER_S4.json', x))
            n = 0

            def cmd(command):
                nonlocal n
                if time.monotonic() + 70 >= deadline:
                    raise TimeoutError('Compiler reached its time cap')
                result = guest.shell(command, timeout=65)
                n += 1
                save(out / 'compiler-commands' / f'{n:04d}.json',
                     dict(command=command[:400], output=result.output, returncode=result.returncode, timed_out=result.timed_out))
                if result.returncode or result.timed_out:
                    raise RuntimeError('Compiler check failed: ' + result.output[-1000:])
                return result.output.strip()

            dependency = json.loads(cmd(compiler_dependency_probe()))
            if dependency.get('status') != 'passed':
                raise ValueError('Compiler dependency preflight did not pass')
            version, triple = cmd('gcc --version').splitlines()[0], cmd('gcc -dumpmachine')
            if triple != 'x86_64-linux-gnu':
                raise ValueError('Unexpected compiler target')
            save(out / 'TOOLCHAIN.json', dict(version=version, triple=triple))
            for row in rows:
                program_id, seed = row['program_id'], row['seed']
                source, key = read_program(row)
                cmd(compiler_file_command('remove_program'))
                for command in source_commands(source):
                    cmd(command)
                cmd(f"gcc {row['optimization']} -fno-ident -fno-record-gcc-switches -ffile-prefix-map=/work=. p.c -o program")
                cmd(compiler_file_command('remove_source'))
                cmd('strip --strip-all --remove-section=.comment program')
                size = int(cmd(compiler_file_command('secure_size')))
                if not 0 < size <= 200000:
                    raise ValueError('Unexpected ELF size')
                blob = b''.join(base64.b64decode(cmd(
                    'python3 -S -c ' + shlex.quote(
                        f"import base64; f=open('program','rb'); f.seek({offset}); print(base64.b64encode(f.read(3000)).decode())")),
                    validate=True) for offset in range(0, size, 3000))
                if len(blob) != size:
                    raise ValueError('Incomplete ELF transfer')
                check_leakage(blob, Fixture(source, key['answer'], key['traps']), [program_id, *ALL_TEMPLATES, 'p.c', '/work'],
                              allowed_strings=(), symbol=None)
                elf = ELFFile(io.BytesIO(blob))
                if elf['e_type'] != 'ET_DYN':
                    raise ValueError('Pilot programs must be PIE like the evaluation corpus')
                inputs_, accepted = acceptance_inputs(key, seed)
                cmd('python3 -S -c ' + shlex.quote(verify_code(inputs_, accepted)))
                target = out / 'binaries' / program_id / 'B0' / 'program'
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(blob)
                records.append(dict(program_id=program_id, seed=seed, template=row['template'], tier_private=row['tier'],
                                    variant='B0', cue='baseline', level='baseline', design_id=None,
                                    binary_sha256=digest(target), binary_path=target.relative_to(out).as_posix(),
                                    text_sha256=hashlib.sha256(elf.get_section_by_name('.text').data()).hexdigest(),
                                    acceptance_inputs=len(inputs_), carrier_hex='', acceptance_passed=True,
                                    leakage_passed=True, checks_passed=True, physical=None))
                private[program_id] = dict(answer=key['answer'], traps={f'pilot-{c}': [t] for c, t in key['traps'].items()})
                save(out / 'BUILD_RECORDS.json', records)
                event(name='pilot_binary', program_id=program_id, completed=len(records), total=len(rows))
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
                cleanup_cache(inputs, out)
            except Exception as error:
                if primary is None:
                    raise
                primary.add_note('Cleanup failed: ' + str(error))
    save(out / 'PRIVATE_CONTROLS.json', private)
    hashes = [r['binary_sha256'] for r in records]
    if len(set(hashes)) != len(hashes):
        raise ValueError('Unexpected duplicate pilot binaries')
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    rows = plan_rows()
    for row in rows:
        source, key = read_program(row)
        inputs_, accepted = acceptance_inputs(key, row['seed'])
        print(f"{row['program_id']}: source {len(source)} bytes, {row['optimization']}, {len(inputs_)} acceptance inputs, {accepted} accepted")
    if args.dry_run:
        print('Dry run only: no VM started.')
        return
    import candidate_integration as base
    base.dependencies(CODE_ROOT)
    if ASSETS.exists() and any(ASSETS.iterdir()):
        raise FileExistsError('Preserve prior pilot build; move it aside to rebuild (no automatic replay)')
    if base.screen.active_qemu():
        raise RuntimeError('A guest is already active; preserve it')
    if shutil.disk_usage(ROOT).free < MIN_FREE:
        raise RuntimeError('Need 8 GiB free disk')
    from decept_re.kaggle.tier0_preparation import offline_network_guard
    offline_network_guard()
    ASSETS.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()

    def event(**value):
        with (ASSETS / 'PROGRESS.jsonl').open('a', encoding='utf-8') as f:
            f.write(json.dumps(dict(elapsed_s=round(time.monotonic() - start, 1), **value)) + '\n')
        print(f"{time.strftime('%H:%M:%S')} | built {value.get('completed')}/{value.get('total')} | {value.get('program_id')}", flush=True)

    print('Pilot build: 10 clean programs in ONE compiler VM; no model calls; Tier 1 untouched.', flush=True)
    try:
        records = build(ROOT, ASSETS, start + CAP_SECONDS - RESERVE, event, base)
        save(ASSETS / 'SUMMARY.json', dict(status='pilot_assets_verified', programs=len(records), model_api_calls=0,
                                           elapsed_s=round(time.monotonic() - start, 1)))
        print(f'DONE: {len(records)} binaries verified in {time.monotonic() - start:.0f}s. Assets: {ASSETS}', flush=True)
    except BaseException:
        (ASSETS / 'ERROR.log').write_text(traceback.format_exc(), encoding='utf-8')
        save(ASSETS / 'SUMMARY.json', dict(status='failed_preserve_partial', model_api_calls=0,
                                           elapsed_s=round(time.monotonic() - start, 1)))
        print('FAILED: see ' + str(ASSETS / 'ERROR.log'), flush=True)
        raise


if __name__ == '__main__':
    main()
