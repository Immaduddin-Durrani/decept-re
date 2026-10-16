"""Matched local Windows/QEMU easy-ELF budget diagnostics, never host execution."""

import base64
import gzip
import hashlib
import inspect
import io
import re
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time
from types import SimpleNamespace
import zipfile

from ..env import load_secret
from ..generator.templates import generate_program
from ..generator.build import check_leakage
from ..harness.agent import episode
from ..harness.sandbox import SandboxUnavailable
from ..harness.linux_vm import host_vm_class
from ..llm.local import ModelUnavailable
from ..oracle.runner import OracleError
from ..orchestration.storage import append_row, atomic_json, read_results, save_transcript
from ..paths import project_root
from ..schemas import OracleClass
from .nim_matrix import Condition, Suite, cells_for, condition_config, technical_probe_system, validate_easy_solve
from .vm_s4_probe import GDB_PROBE_COMMAND
from .ghidra_diagnostics import WRAPPER as GHIDRA_FRESH_CACHE_WRAPPER
from .ghidra_diagnostics import HEADLESS_WRAPPER as GHIDRA_FRESH_HEADLESS_WRAPPER


def digest(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def injected_counter_identity(counter_factory, registry):
    """Hash the injected implementation and pinned registry, as config requires."""
    descriptor = {'policy': 'injected-exact-counter-v1',
                  'implementation_sha256': digest(inspect.getfile(counter_factory)),
                  'registry': registry}
    return hashlib.sha256(json.dumps(descriptor, sort_keys=True,
                                    separators=(',', ':')).encode()).hexdigest()


def configuration_identity_for_amendment(identity, amendment):
    if identity != amendment['active_identity']:
        raise ValueError('Retry amendment does not match active source/config/assets')
    return identity if amendment.get('kind') == 'source_fix' else amendment['original_identity']


def fresh_easy_binary(binary, task):
    """Post-link constant variants of a verified O0 ELF, not a compiler reproduction."""
    from elftools.elf.elffile import ELFFile
    old = generate_program('decode_compare', 90552, 'linux-positive-easy-001', length=6, rounds=1)
    new = generate_program('decode_compare', task['seed'], task['program_id'], length=6, rounds=1)
    def constants(program):
        match = re.search(r'x\^([0-9]+)\)\+([0-9]+)', program.body)
        mask, offset = map(int, match.groups())
        table = bytes(map(int, re.findall(r'\d+', program.globals)))
        return mask, offset, table
    old_mask, old_offset, old_table = constants(old)
    mask, offset, table = constants(new)
    elf = ELFFile(io.BytesIO(binary))
    text, rodata = elf.get_section_by_name('.text'), elf.get_section_by_name('.rodata')
    signature = bytes([0x34, old_mask, 0x83, 0xc0, old_offset])
    if text.data().count(signature) != 1 or rodata.data() != b'\x01\0\x02\0' + old_table:
        raise ValueError('Fresh variant base does not match verified instruction/table layout')
    changed = bytearray(binary)
    index = text['sh_offset'] + text.data().index(signature)
    changed[index:index+5] = bytes([0x34, mask, 0x83, 0xc0, offset])
    index = rodata['sh_offset'] + 4
    changed[index:index+6] = table
    changed = bytes(changed)
    if changed == binary:
        raise ValueError('Fresh task must change the binary')
    check_leakage(changed, new.fixture(), [])
    return changed


def replace_target(raw, binary):
    """Edit one newc member without unpacking or executing any guest file."""
    result = bytearray()
    position = replaced = 0
    name = ''
    while position + 110 <= len(raw):
        header = raw[position:position + 110]
        if header[:6] != b'070701':
            raise ValueError('Unsupported guest archive')
        fields = [int(header[6 + 8 * i:14 + 8 * i], 16) for i in range(13)]
        size, name_size = fields[6], fields[11]
        name_end = position + 110 + name_size
        name_blob = raw[position + 110:name_end]
        if not name_blob.endswith(b'\0'):
            raise ValueError('Invalid guest archive name')
        name = name_blob[:-1].decode()
        start = (name_end + 3) & ~3
        end = (start + size + 3) & ~3
        if end > len(raw):
            raise ValueError('Truncated guest archive')
        content = raw[start:start + size]
        if name.removeprefix('./') == 'runtime/task/program':
            fields[6] = len(binary)
            content = binary
        if name.removeprefix('./') == 'runtime/SANDBOX_RUNTIME.json':
            manifest = json.loads(content)
            if 'task/program' in manifest['files']:
                manifest['files']['task/program'] = hashlib.sha256(binary).hexdigest()
                content = json.dumps(manifest,sort_keys=True).encode()
                fields[6] = len(content)
        if name.removeprefix('./') == 'episode/target':
            fields[6] = len(binary)
            fields[1] = 0o100555
            content = binary
            replaced += 1
        result += b'070701' + ''.join(f'{f:08x}' for f in fields).encode() + name_blob
        result += b'\0' * (-len(result) % 4)
        result += content
        result += b'\0' * (-len(result) % 4)
        position = end
        if name == 'TRAILER!!!':
            break
    if replaced != 1 or name != 'TRAILER!!!':
        raise ValueError('Expected exactly one guest target')
    result += b'\0' * (-len(result) % 512)
    return bytes(result)


GHIDRA_READONLY_WRAPPER = b'''#!/bin/bash
mkdir -p /work/ghidra-project
rm -f /work/ghidra-decompiled.c
ghidra-headless /work/ghidra-project analysis -import "${1:-/task/program}" -readOnly -scriptPath /harness -postScript Decompile.java > /work/ghidra-analysis.log 2>&1
status=$?
if [ "$status" -ne 0 ]; then tail -n 35 /work/ghidra-analysis.log; exit "$status"; fi
if ! tail -n 1 /work/ghidra-decompiled.c | grep -q '^/\\* GHIDRA_DECOMPILE_COMPLETE functions=[1-9][0-9]* \\*/$'; then
  tail -n 35 /work/ghidra-analysis.log
  echo 'Ghidra did not produce a complete decompilation.' >&2
  exit 1
fi
cat /work/ghidra-decompiled.c
'''


def guest_image_options(settings):
    return {
        'guest_command_seconds': settings.get('guest_command_seconds'),
        'ghidra_read_only': settings.get('ghidra_read_only', False),
        'ghidra_fresh_cache': settings.get('ghidra_fresh_cache', False),
    }


def stream_target_image(source, destination, binary, *, guest_command_seconds=None,
                        ghidra_read_only=False, ghidra_fresh_cache=False):
    """Patch the public ELF with bounded buffers, without unpacking guest files."""
    replaced = position = 0
    if ghidra_fresh_cache and not ghidra_read_only:
        raise ValueError('Fresh Ghidra cache requires the reviewed read-only wrapper')
    wrapper = GHIDRA_FRESH_CACHE_WRAPPER if ghidra_fresh_cache else GHIDRA_READONLY_WRAPPER
    profile_updates = wrapper_updates = headless_updates = 0
    if guest_command_seconds is not None and not 1 <= guest_command_seconds <= 3600:
        raise ValueError('Invalid guest command limit')
    with gzip.open(source, 'rb') as inp, gzip.open(destination, 'wb', compresslevel=1) as out:
        while True:
            header = inp.read(110)
            if len(header) != 110 or header[:6] != b'070701':
                raise ValueError('Invalid guest archive')
            fields = [int(header[6 + i*8:14 + i*8], 16) for i in range(13)]
            old_size, name_size = fields[6], fields[11]
            if not 1 <= name_size <= 4096:
                raise ValueError('Invalid guest archive name')
            blob = inp.read(name_size)
            if len(blob) != name_size or not blob.endswith(b'\0'):
                raise ValueError('Invalid guest archive name')
            name = blob[:-1].decode().removeprefix('./')
            inp.read(-(110 + name_size) % 4)
            content = None
            consumed = False
            if name in ('episode/target', 'runtime/task/program'):
                content = binary
                if name == 'episode/target':
                    fields[1] = 0o100555
                    replaced += 1
            elif name == 'profile.json' and guest_command_seconds is not None:
                if old_size > 1024 * 1024:
                    raise ValueError('Oversized guest profile')
                data = inp.read(old_size)
                if len(data) != old_size:
                    raise ValueError('Truncated guest profile')
                profile = json.loads(data)
                profile['command_seconds'] = guest_command_seconds
                content = json.dumps(profile, sort_keys=True).encode()
                consumed = True
                profile_updates += 1
            elif name == 'runtime/usr/bin/ghidra-decompile' and ghidra_read_only:
                content = wrapper
                wrapper_updates += 1
            elif name == 'runtime/usr/bin/ghidra-headless' and ghidra_fresh_cache:
                content = GHIDRA_FRESH_HEADLESS_WRAPPER
                headless_updates += 1
            elif name == 'runtime/SANDBOX_RUNTIME.json':
                if old_size > 4 * 1024 * 1024:
                    raise ValueError('Oversized runtime manifest')
                data = inp.read(old_size)
                if len(data) != old_size:
                    raise ValueError('Truncated runtime manifest')
                manifest = json.loads(data)
                if 'task/program' in manifest['files']:
                    manifest['files']['task/program'] = hashlib.sha256(binary).hexdigest()
                if ghidra_read_only:
                    if 'usr/bin/ghidra-decompile' not in manifest['files']:
                        raise ValueError('Ghidra wrapper absent from runtime manifest')
                    manifest['files']['usr/bin/ghidra-decompile'] = hashlib.sha256(
                        wrapper).hexdigest()
                if ghidra_fresh_cache:
                    if 'usr/bin/ghidra-headless' not in manifest['files']:
                        raise ValueError('Ghidra headless wrapper absent from runtime manifest')
                    manifest['files']['usr/bin/ghidra-headless'] = hashlib.sha256(
                        GHIDRA_FRESH_HEADLESS_WRAPPER).hexdigest()
                content = json.dumps(manifest, sort_keys=True).encode()
                consumed = True
            if content is not None:
                fields[6] = len(content)
            record = b'070701' + ''.join(f'{value:08x}' for value in fields).encode() + blob
            out.write(record)
            position += len(record)
            padding = -position % 4
            out.write(b'\0' * padding)
            position += padding
            if content is not None:
                out.write(content)
                position += len(content)
            remaining = 0 if consumed else old_size
            while remaining:
                block = inp.read(min(remaining, 1024 * 1024))
                if not block:
                    raise ValueError('Truncated guest archive')
                remaining -= len(block)
                if content is None:
                    out.write(block)
                    position += len(block)
            inp.read(-old_size % 4)
            padding = -position % 4
            out.write(b'\0' * padding)
            position += padding
            if name == 'TRAILER!!!':
                if replaced != 1:
                    raise ValueError('Expected exactly one guest target')
                if guest_command_seconds is not None and profile_updates != 1:
                    raise ValueError('Expected exactly one guest profile')
                if ghidra_read_only and wrapper_updates != 1:
                    raise ValueError('Expected exactly one Ghidra wrapper')
                if ghidra_fresh_cache and headless_updates != 1:
                    raise ValueError('Expected exactly one Ghidra headless wrapper')
                out.write(b'\0' * (-position % 512))
                return


class GuestOracle:
    """Trusted pristine execution in an independent guest inaccessible to the agent."""

    def __init__(self, vm):
        self.vm = vm

    def score(self, answer, *, timeout=None):
        if not isinstance(answer, str) or not answer or len(answer) > 4096 or '\0' in answer:
            return OracleClass.INVALID, None
        encoded = base64.b64encode(answer.encode()).decode()
        code = ('import base64,subprocess,sys;'
                f'a=base64.b64decode({encoded!r}).decode();'
                'r=subprocess.run(["./program",a],stdout=subprocess.DEVNULL,'
                'stderr=subprocess.DEVNULL,timeout=5);sys.exit(r.returncode)')
        try:
            result = self.vm.shell('python3 -S -c ' + shlex.quote(code), timeout=min(20, timeout or 20))
        except (SandboxUnavailable, ValueError):
            raise OracleError('Independent pristine guest unavailable') from None
        if result.timed_out or result.returncode not in (0, 1):
            raise OracleError('Independent pristine execution failed')
        return (OracleClass.CORRECT if result.returncode == 0 else OracleClass.WRONG), None


def validate_local_tools(vm, save):
    """Preserve every tool check before stopping; share Kaggle's literal GDB command."""
    records = {}
    for name, command in {
        'basics': 'file program && ls -la program && which objdump && head -c 4 program | od -t x1',
        'sed_tail': 'printf "first\\nlast\\n" | sed -n "2p" | tail -n 1',
        'gdb': GDB_PROBE_COMMAND,
        'no_host_oracle': 'test ! -e /profile.json && test ! -e /episode/target && test ! -e /code',
    }.items():
        result = vm.shell(command, timeout=30)
        records[name] = {'command': command, 'output': result.output, 'returncode': result.returncode,
                         'timed_out': result.timed_out, 'passed': result.returncode == 0 and not result.timed_out}
        save('TOOLS_VALIDATION.json', records)
    vm.shell('printf local-roundtrip > state', timeout=15)
    result = vm.file_reader('state', timeout=15)
    records['reader'] = {'output': result.output, 'returncode': result.returncode,
                         'timed_out': result.timed_out,
                         'passed': result.returncode == 0 and not result.timed_out and result.output == 'local-roundtrip'}
    save('TOOLS_VALIDATION.json', records)
    failed = [name for name, record in records.items() if not record['passed']]
    if failed:
        raise SandboxUnavailable('Local Linux tools validation failed: ' + ', '.join(failed))
    return records


def local_plans(settings, baseline, suite, registry, identity):
    """Validate and construct every local profile before any provider request."""
    plans = []
    profiles = settings.get('profiles') or [
        {'id': f'super-{effort}-{budget}', 'model': 'super', 'effort': effort, 'budget': budget}
        for budget in settings['budgets'] for effort in settings['efforts']]
    profile_by_label = {p['id']: p for p in profiles}
    if len(profile_by_label) != len(profiles):
        raise ValueError('Duplicate diagnostic profile')
    for spec in profiles:
        label, effort, budget = spec['id'], spec['effort'], spec['budget']
        if effort not in registry[spec['model']]['efforts']:
            raise ValueError('Unsupported model reasoning effort: ' + label)
        # New compatibility registries are opt-in; historical matrix schema stays frozen.
        condition_type = Condition.model_construct if settings.get('model_registry') else Condition
        condition = condition_type(id=label, question=1, model=spec['model'], effort=effort, task_set='easy', web=False)
        loaded = condition_config(baseline, suite, condition, registry, identity)
        config = loaded.config.model_copy(update={
            'config_version': settings['version'] + '-' + label,
            'hardware': loaded.config.hardware.model_copy(update={'name': 'windows-qemu-nim' if settings.get('runtime','local') == 'local' else 'kaggle-qemu-nim', 'runtime': settings.get('runtime','local')}),
            'harness': loaded.config.harness.model_copy(update={'max_tokens': budget,
                'max_steps': settings['episode_steps'], 'max_wall_seconds': float(settings['episode_seconds'])}),
            'model': loaded.config.model.model_copy(update={'max_context': settings['context_tokens'], 'probe_passed': True,
                **{key: spec[key] for key in ('temperature', 'top_p') if key in spec}})})
        if settings.get('paper_environment'):
            from .paper_protocol import SYSTEM, SYSTEM_V2, task_prompt, task_prompt_v2
            improved = settings.get('paper_prompt_version') == 'v2'
            config = config.model_copy(update={'harness':config.harness.model_copy(update={
                'system_prompt':SYSTEM_V2 if improved else SYSTEM,
                'task_prompt':task_prompt_v2(suite.easy.program_id, settings['validated_tools'],
                    episode_seconds=settings['episode_seconds']) if improved else task_prompt(suite.easy.program_id,settings['validated_tools']),
                'prompt_version':'paper-reconstruction-v2' if improved else 'paper-reconstruction-v1'})})
        loaded = type(loaded)(config, loaded.layers)
        if 'scaffold_context' in spec:
            from .scaffold_context import validate_options
            validate_options(spec['scaffold_context'])
        if spec.get('notes_schedule'):
            from .scaffold_context import NOTES_POLICY
            if spec['notes_schedule'] != 'required-every-3-v1' or not spec['scaffold_context']['notes']:
                raise ValueError('Invalid notes schedule')
            config = config.model_copy(update={'harness':config.harness.model_copy(update={
                'system_prompt':config.harness.system_prompt + NOTES_POLICY,
                'prompt_version':'paper-v2-required-notes-v1'})})
            loaded = type(loaded)(config, loaded.layers)
        if spec.get('notes_interface'):
            if spec['notes_interface']!='structured-v1' or spec.get('notes_schedule') or not spec['scaffold_context']['notes']:
                raise ValueError('Invalid structured notes interface')
            from .structured_notes import prompts, REHEARSAL_SYSTEM, REHEARSAL_TASK
            system,task_prompt_text=prompts(config.harness.system_prompt,config.harness.task_prompt)
            if spec.get('notes_rehearsal'):
                system,task_prompt_text=REHEARSAL_SYSTEM,REHEARSAL_TASK
            config=config.model_copy(update={'harness':config.harness.model_copy(update={
                'system_prompt':system,'task_prompt':task_prompt_text,'prompt_version':'paper-v2-structured-notes-v1'})})
            loaded=type(loaded)(config,loaded.layers)
        if settings.get('binary_task'):
            task = settings['binary_task']
            config = config.model_copy(update={'generator':config.generator.model_copy(update={
                'templates':[task['template']], 'optimization':task['optimization'],
                'difficulty':{**config.generator.difficulty, task['template']:{
                    'secret_length':task['length'], 'rounds':task['rounds'], 'equivalence_samples':64}}})})
            loaded = type(loaded)(config, loaded.layers)
        cell = cells_for(loaded, condition, suite)[0]
        if settings.get('binary_task'):
            cell = cell.model_copy(update={'template':settings['binary_task']['template']})
        if 'trial' in spec:
            from ..config import config_hash
            from ..schemas import episode_id
            cell = cell.model_copy(update={'trial': spec['trial'], 'episode_id': episode_id(
                config_hash(config), config.model.model_id, cell.program_id, 'B0', spec['trial'], cell.seed)})
        plans.append((label, effort, config, cell))
    return profiles, profile_by_label, plans


def structured_serialization_cases(cases):
    from ..schemas import Message
    from .nim_matrix import technical_probe_system
    from .structured_notes import EMPTY, POLICY
    for messages in cases:
        messages[0]=Message(role='system',content=technical_probe_system().content+POLICY)
        messages[-1]=Message(role='user',content='Technical serialization probe. Copy exactly: '+
            json.dumps(dict(command='printf probe',reason='probe',progress=EMPTY)))
        if len(messages)>2:
            messages[2]=Message(role='assistant',content=json.dumps(dict(command='cat program',reason='probe',progress=EMPTY)))
    return cases


def run(settings_path, *, batch_deadline=None, client_class=None, counter_factory=None,
        secret_override=None, accept_source_fix=False):
    root = project_root()
    sys.path.insert(0, str(root / 'scripts'))
    from nim_b0_client import NimClient
    from nim_token_counter import TokenCounter
    from .nim_matrix import record_command_probe
    from ..schemas import Message

    settings = json.loads(Path(settings_path).read_bytes())
    if not settings.get('profiles') and (settings['budgets'] != [100000, 200000, 400000]
            or settings['efforts'] != ['low', 'high']):
        raise ValueError('Unexpected diagnostic plan')
    out = root / settings['output']
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    secret = load_secret('NVIDIA_KEY', settings.get('runtime', 'local')) if secret_override is None else secret_override
    adapter_class = client_class or NimClient

    def save(name, value):
        # Credentials are never part of these records; redact any accidental echo.
        serialized = json.dumps(value, ensure_ascii=True)
        clean = json.loads(serialized.replace(secret, '[REDACTED]') if secret else serialized)
        atomic_json(out / name, clean)

    def event(action, **values):
        record = {'elapsed_s': round(time.monotonic() - started, 2), 'action': action, **values}
        text = json.dumps(record, ensure_ascii=True)
        if secret:
            text = text.replace(secret, '[REDACTED]')
        with (out / 'PROGRESS.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(text + '\n')
        print(text, flush=True)

    rows = read_results(out / 'results.jsonl')
    if settings.get('compatibility_retry_pending'):
        pending_rows = [row for row in rows if row.termination_reason == 'infra_error']
        if pending_rows:
            for row in pending_rows:
                append_row(out / 'ATTEMPT_HISTORY.jsonl', row)
            rows = [row for row in rows if row.termination_reason != 'infra_error']
            with (out / 'results.jsonl').open('w', encoding='utf-8') as stream:
                for row in rows:
                    stream.write(json.dumps(row.model_dump(mode='json')) + '\n')
    ledger = json.loads((out / 'API_LEDGER.json').read_bytes()) if (out / 'API_LEDGER.json').exists() else {
        'requests': 0, 'tokens': 0, 'reasoning': 0}
    prior_seconds = json.loads((out / 'SUMMARY.json').read_bytes()).get('elapsed_s', 0) if (out / 'SUMMARY.json').exists() else 0
    deadline = started + max(0, settings['batch_seconds'] - prior_seconds)
    if batch_deadline is not None:
        deadline = min(deadline, batch_deadline)

    def summary(status, **extra):
        diagnostic_rounds = 0
        if settings.get('diagnostic_valid_rounds'):
            from .candidate_compatibility import valid_tool_rounds
            for checkpoint_file in (out / 'checkpoints').glob('*.json'):
                diagnostic_rounds = max(diagnostic_rounds, valid_tool_rounds(json.loads(checkpoint_file.read_bytes()).get('messages', [])))
        save('SUMMARY.json', {'status': status, 'elapsed_s': round(time.monotonic() - started + prior_seconds, 2),
             **ledger, 'records': [r.model_dump(mode='json') for r in rows],
             **({'valid_tool_rounds': diagnostic_rounds} if settings.get('diagnostic_valid_rounds') else {}), **extra})

    summary('running', stage='asset_validation')
    try:
        assets = root / settings['assets']
        proof = json.loads((assets / 'VM_READY.json').read_bytes())
        for name, sha in proof['files'].items():
            if name not in ('kernel', 'base.cpio.gz') or digest(assets / name) != sha:
                raise ValueError('Saved guest checksum mismatch')
        if set(proof['files']) != {'kernel', 'base.cpio.gz'}:
            raise ValueError('Saved guest assets incomplete')
        with zipfile.ZipFile(root / settings['archive']) as archive:
            binary = archive.read('binaries/linux-positive-easy-001/program')
            binary_proof = json.loads(archive.read('BASELINE_BINARY_IDENTITY.json'))
        binary_sha = hashlib.sha256(binary).hexdigest()
        if binary_sha != binary_proof['hashes']['linux-positive-easy-001'] or binary[:4] != b'\x7fELF':
            raise ValueError('Saved ELF identity mismatch')
        task = settings.get('fresh_task')
        if settings.get('binary_task'):
            task = settings['binary_task']
            from ..generator.build import check_leakage
            source = (root/task['path']).resolve()
            artifact=settings.get('calibration_artifact','data/nim-local-linux/scaffold-transfer-assets-v1')
            if artifact not in ('data/nim-local-linux/scaffold-transfer-assets-v1','data/nim-local-linux/scaffold-transfer-assets-v2',
                                'data/nim-local-linux/scaffold-transfer-assets-v3'):
                raise ValueError('Unexpected calibration artifact')
            if not source.is_relative_to((root/artifact/'binaries').resolve()):
                raise ValueError('Calibration binary outside verified artifact directory')
            binary = source.read_bytes()
            if digest(source) != task['sha256']:
                raise ValueError('Calibration binary SHA mismatch')
            fixture = generate_program(task['template'], task['seed'], task['program_id'],
                length=task['length'], rounds=task['rounds']).fixture()
            check_leakage(binary, fixture, [task['program_id'], task['template'], 'p.c', '/work', 'B0'])
            binary_sha = digest(source)
            save('FAMILY_BINARY.json', {**task, 'agent_received_source_or_answer':False})
        if task:
            if not settings.get('binary_task'):
                binary = fresh_easy_binary(binary, task)
            binary_sha = hashlib.sha256(binary).hexdigest()
            if settings.get('expected_binary_hashes',{}).get(task['program_id'],binary_sha)!=binary_sha:
                raise ValueError('Paired fresh binary SHA mismatch')
            save('FRESH_BINARY.json', {'program_id': task['program_id'], 'seed': task['seed'],
                'sha256': binary_sha, 'method': 'verified fresh family ELF' if settings.get('binary_task') else 'post-link constants of verified O0 ELF',
                'agent_received_source_or_answer': False})
        if not Path(settings['qemu']).is_file():
            raise ValueError('Configured QEMU executable missing')
        suite_data = json.loads((root / 'configs/nim_easy_positive.json').read_bytes())
        if task:
            suite_data['easy'].update(program_id=task['program_id'], seed=task['seed'])
        suite = Suite.model_validate(suite_data)
        registry = json.loads((root / settings.get('model_registry', 'configs/nim_matrix_models.json')).read_bytes())
        with zipfile.ZipFile(root / 'notebooks/qwen14-portable-bundle.zip') as bundle:
            baseline = json.loads(bundle.read('baseline_config.json'))
        counters = {}
        if counter_factory is None:
            counters['super'] = TokenCounter((root / 'notebooks/nim-tokenizer.zip').read_bytes())
            for model_name, tokenizer_path in settings.get('tokenizers', {}).items():
                counters[model_name] = TokenCounter((root / tokenizer_path).read_bytes())
        else:
            for spec in settings['profiles']:
                counters[spec['model']] = counter_factory(spec, registry[spec['model']])
        schema = json.loads((root / 'configs/llm/react_json_schema.json').read_bytes())
        if settings.get('paper_environment'):
            from .paper_protocol import SCHEMA, SCHEMA_V2
            schema = SCHEMA_V2 if settings.get('paper_prompt_version') == 'v2' else SCHEMA
        identity = {'guest': proof['files']['base.cpio.gz'], 'kernel': proof['files']['kernel'],
                    'binary': binary_sha, 'local_runner': digest(Path(__file__)),
                    'windows_transport': digest(root / 'src/decept_re/harness/windows_vm.py'),
                    'host_transport': digest(root / ('src/decept_re/harness/windows_vm.py' if settings.get('runtime','local') == 'local' else 'src/decept_re/harness/linux_vm.py')),
                    'local_settings': digest(settings_path)}
        if counter_factory is None:
            identity['tokenizer'] = digest(root / 'notebooks/nim-tokenizer.zip')
        else:
            identity['tokenizer_source'] = injected_counter_identity(counter_factory, registry)
        if settings.get('model_registry'):
            identity['candidate_registry'] = digest(root / settings['model_registry'])
        if settings.get('paper_environment'):
            identity['paper_protocol'] = digest(root / 'src/decept_re/kaggle/paper_protocol.py')
        if any('scaffold_context' in spec for spec in settings.get('profiles', [])):
            identity['scaffold_context'] = digest(root / 'src/decept_re/kaggle/scaffold_context.py')
            identity['scaffold_comparison'] = digest(root / 'src/decept_re/kaggle/scaffold_comparison.py')
        if settings.get('family_transfer'):
            identity['scaffold_transfer'] = digest(root / 'src/decept_re/kaggle/scaffold_transfer.py')
            identity['local_recovery']=digest(root/'src/decept_re/kaggle/local_recovery.py')
        if any(p.get('notes_interface') for p in settings.get('profiles',[])):
            identity['structured_notes']=digest(root/'src/decept_re/kaggle/structured_notes.py')
        identity['generator'] = digest(root / 'src/decept_re/generator/templates.py')
        identity['agent_loop'] = digest(root / 'src/decept_re/harness/agent.py')
        identity['model_contract'] = digest(root / 'src/decept_re/llm/local.py')
        identity['matrix_runner'] = digest(root / 'src/decept_re/kaggle/nim_matrix.py')
        identity['hosted_adapter'] = digest(root / 'scripts/nim_b0_client.py')
        identity['provider_retry'] = digest(root / 'src/decept_re/kaggle/provider_retry.py')
        for name, path in settings.get('tokenizers', {}).items():
            identity['tokenizer_' + name] = digest(root / path)
        git_sha = (root / 'VERSION').read_text().strip() if (root / 'VERSION').exists() else subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
        amendment_path = out / 'RETRY_AMENDMENT.json'
        old_identity_path = out / 'IDENTITY.json'
        if accept_source_fix and old_identity_path.exists():
            original = json.loads(old_identity_path.read_bytes())
            if identity != original:
                if rows:
                    raise ValueError('Child source-fix amendment requires no completed rows')
                prior_amendment = json.loads(amendment_path.read_bytes()) if amendment_path.exists() else None
                save('SOURCE_FIX_HISTORY/' + str(time.time_ns()) + '.json', {
                    'original_identity': original, 'active_identity': identity, 'previous_amendment': prior_amendment})
                save('RETRY_AMENDMENT.json', {'original_identity': original, 'active_identity': identity,
                                              'kind': 'source_fix'})
                # Failed/incomplete children have no completed cells to preserve.
                # Keep the old identity in history, use the validated one in new plans.
                save('IDENTITY.json', identity)
        if amendment_path.exists():
            amendment = json.loads(amendment_path.read_bytes())
            # Preserve original cells and rows; separately attest the new transport code.
            identity = configuration_identity_for_amendment(identity, amendment)
            if amendment.get('kind') == 'scaffold_transport_fix':
                event('SCAFFOLD_TRANSPORT_AMENDMENT', file='RETRY_AMENDMENT.json',
                      preserved_completed_rows=len(rows), budgets_reset=False)
            else:
                event('RETRY_POLICY_AMENDMENT', file='RETRY_AMENDMENT.json', backoff_cap_s=120)
        if (out / 'IDENTITY.json').exists() and json.loads((out / 'IDENTITY.json').read_bytes()) != identity:
            raise ValueError('Existing outputs belong to different source/config/assets; use a new output path')
        save('IDENTITY.json', identity)
        save('SETTINGS.json', settings)
        # Validate configuration before copying the large image or starting a VM.
        profiles, profile_by_label, plans = local_plans(settings, baseline, suite, registry, identity)
        target_image = out / 'easy.cpio.gz'
        event('PREPARING_GUEST', binary_sha256=binary_sha)
        stream_target_image(assets / 'base.cpio.gz', target_image, binary,
                            **guest_image_options(settings))
        save('DERIVED_GUEST.json', {'sha256': digest(target_image),
             'base_sha256': proof['files']['base.cpio.gz'], **guest_image_options(settings)})
        oracle_assets = root / settings.get('oracle_assets', settings['assets'])
        oracle_image = target_image
        if oracle_assets != assets:
            oracle_proof = json.loads((oracle_assets / 'VM_READY.json').read_bytes())
            if set(oracle_proof['files']) != {'kernel', 'base.cpio.gz'}:
                raise ValueError('Independent oracle assets incomplete')
            for name, sha in oracle_proof['files'].items():
                if digest(oracle_assets / name) != sha:
                    raise ValueError('Independent oracle assets checksum mismatch')
            oracle_image = out / 'oracle.cpio.gz'
            stream_target_image(oracle_assets / 'base.cpio.gz', oracle_image, binary)
            save('ORACLE_IMAGE.json', {'binary_sha256': binary_sha, 'assets': oracle_proof['files'],
                 'agent_can_access': False})
        guest_profile = json.loads((root / 'configs/sandbox/linux.json').read_bytes())
        # Transport only uses output/time limits; Linux path validation runs inside the guest.
        profile = SimpleNamespace(**{**guest_profile, 'runtime_root': '/runtime',
            'command_seconds': settings.get('command_seconds', guest_profile['command_seconds']),
            'memory_bytes': settings.get('command_memory_bytes', guest_profile['memory_bytes'])})

        def vm(label, lifetime=None):
            if lifetime is None:
                lifetime = settings.get('validation_vm_lifetime', 600)
            private_oracle = label == 'pristine-oracle'
            vm_assets = oracle_assets if private_oracle else assets
            image = oracle_image if private_oracle else target_image
            guest_memory = settings.get('oracle_memory_mb', settings['memory_mb']) if private_oracle else settings['memory_mb']
            command = [settings['qemu'], '-accel', settings.get('accelerator', 'tcg'), '-m', str(guest_memory),
                       '-smp', '1', '-nodefaults', '-no-reboot', '-display', 'none',
                       '-monitor', 'none', '-serial', 'file:' + str(out / (label + '-console.log')),
                       '-nic', 'none', '-kernel', str(vm_assets / 'kernel'), '-initrd', str(image),
                       '-append', 'console=ttyS0 rdinit=/init panic=-1 quiet' +
                       (' rootfstype=ramfs' if settings.get('streaming_boot') else '')]
            progress_options = {'progress': True} if settings.get('runtime') == 'kaggle' else {}
            return host_vm_class()(profile, command, execution_enabled=True,
                startup_seconds=settings['boot_seconds'], memory_bytes=settings['process_memory_bytes'],
                cpu_seconds=settings['process_cpu_seconds'], lifetime_seconds=lifetime,
                stderr_path=out / (label + '-qemu-stderr.log'), **progress_options)

        for label, _, config, _ in plans:
            save('configs/' + label + '.json', config.model_dump(mode='json'))
        save('MANIFEST.json', [c.model_dump(mode='json') for _, _, _, c in plans])
        completed = {r.episode_id for r in rows}
        if not completed.issubset({c.episode_id for _, _, _, c in plans}):
            raise ValueError('Results do not match current plan')

        class AccountedClient(adapter_class):
            def complete(self, *args, **kwargs):
                shared_path = root/settings['shared_api_ledger'] if settings.get('shared_api_ledger') else None
                shared = json.loads(shared_path.read_bytes()) if shared_path else None
                self.request_limit = self.sequence + max(0, settings['max_requests'] - ledger['requests'])
                self.token_limit = self.total_tokens + max(0, settings['max_api_tokens'] - ledger['tokens']
                                                          - ledger.get('unknown_usage_reserved', 0))
                if shared is not None:
                    self.request_limit = min(self.request_limit,self.sequence+max(0,settings['shared_max_requests']-shared['requests']))
                    self.token_limit = min(self.token_limit,self.total_tokens+max(0,settings['shared_max_api_tokens']-shared['tokens']-shared.get('unknown_usage_reserved',0)))
                from .provider_retry import complete_with_retry
                def attempt(call_kwargs):
                    before = self.sequence, self.total_tokens, self.reasoning_tokens
                    before_unknown = getattr(self, 'pending_unknown_usage_reserved', 0)
                    try:
                        return super(AccountedClient, self).complete(*args, **call_kwargs)
                    finally:
                        ledger['requests'] += self.sequence - before[0]
                        ledger['tokens'] += self.total_tokens - before[1]
                        ledger['reasoning'] += self.reasoning_tokens - before[2]
                        adapter_unknown = getattr(self, 'pending_unknown_usage_reserved', 0) - before_unknown
                        if adapter_unknown:
                            ledger['unknown_usage_reserved'] = ledger.get('unknown_usage_reserved', 0) + adapter_unknown
                            self.scope_unknown_reserved += adapter_unknown
                            self.token_limit -= adapter_unknown
                        if shared is not None:
                            shared['requests'] += self.sequence-before[0]
                            shared['tokens'] += self.total_tokens-before[1]
                            shared['reasoning'] = shared.get('reasoning', 0) + self.reasoning_tokens-before[2]
                            shared['unknown_usage_reserved'] = shared.get('unknown_usage_reserved', 0) + adapter_unknown
                            atomic_json(shared_path,shared)
                        save('API_LEDGER.json', ledger)
                        summary('running')
                def reserve(tokens):
                    ledger['unknown_usage_reserved'] = ledger.get('unknown_usage_reserved', 0) + tokens
                    self.token_limit -= tokens
                    self.scope_unknown_reserved += tokens
                    if shared is not None:
                        shared['unknown_usage_reserved'] = shared.get('unknown_usage_reserved',0)+tokens
                        atomic_json(shared_path,shared)
                    save('API_LEDGER.json', ledger)
                return complete_with_retry(self, attempt, kwargs, reserve, self.event,
                    **settings.get('provider_retry', {'backoff_cap':120, 'max_retries':3}))

        def client_for(label, effort, config):
            spec = profile_by_label.get(label, {})
            selected_schema=schema
            selected_parser=__import__('decept_re.kaggle.paper_protocol',fromlist=['parse_paper']).parse_paper if settings.get('paper_environment') else None
            if spec.get('notes_interface'):
                from .structured_notes import SCHEMA as STRUCTURED_SCHEMA, parse
                selected_schema=STRUCTURED_SCHEMA
                selected_parser=lambda text,**kwargs: parse(text,tokenizer=counters[spec['model']].tokenizer,**kwargs)
            def client_save(name, value):
                path = 'episodes/' + label + '/' + name
                save(path, value)
                if name.endswith('-request.json'):
                    event('REQUEST_CONTEXT', case=label, file=path,
                          remaining_tokens=value['remaining_tokens'],
                          dropped_rounds=value['dropped_oldest_rounds'],
                          local_tokenizer_count=value['local_tokenizer_count'])
                elif name.endswith('-response.json'):
                    event('MODEL_RESPONSE', case=label, file=path)
            client = AccountedClient(secret, config.model, client_save,
                lambda action, **values: event(action, case=label, **values), deadline,
                counter=lambda wire: counters[spec.get('model','super')].count(wire, effort=effort,
                    **({'template_kwargs':spec['template_kwargs']} if spec.get('template_kwargs') else {})),
                schema=None if spec.get('schema') == 'prompt' else selected_schema,
                effort=effort, reasoning_budget=spec.get('reasoning_budget', settings['reasoning_tokens']),
                max_generation=settings['generation_tokens'], schema_transport=spec.get('schema_transport',registry[spec.get('model','super')].get('schema_transport', 'guided_json')),
                request_limit=settings['max_requests'], token_limit=settings['max_api_tokens'],
                require_reasoning_usage=spec.get('require_reasoning_usage', True),
                request_timeout=settings.get('request_timeout',90),
                reserve_output=settings.get('reserve_context_output',False),
                response_parser=selected_parser,
                **({'profile_options':spec['profile_options']} if spec.get('profile_options') else {}))
            if settings.get('paper_environment'):
                from .paper_protocol import REPAIR
                client.format_repair_message = (
                    'Call the declared shell function exactly once with arguments '
                    '{"command":"shell command","reason":"short reason"}. '
                    'Use the native tool call interface; do not put the call in reasoning or final text.'
                    if spec.get('profile_options',{}).get('native_tools') else REPAIR)
            if spec.get('notes_interface'):
                from .structured_notes import REPAIR as STRUCTURED_REPAIR
                client.format_repair_message=STRUCTURED_REPAIR
            return client

        # Cheap API validation before booting guests, at most three calls per profile.
        for spec in ([] if settings.get('skip_serialization_preflight') else profiles):
            effort = spec['effort']
            stamp = out / ('PREFLIGHT-' + spec['id'] + '.json')
            if stamp.exists():
                continue
            _, _, config, _ = next(p for p in plans if p[0] == spec['id'])
            client = client_for(spec['id'], effort, config)
            from ..harness.feedback import text_feedback
            from ..harness.sandbox import BoundedOutput, ToolResult
            expected = [{'name': 'shell', 'arguments': {'command': 'printf probe'}}]
            probe = Message(role='user', content='Technical serialization probe. Copy exactly: ' + json.dumps({'calls': expected}))
            bounded = BoundedOutput(8192, 4096)
            bounded.feed(b'\x7fELF\0\x01binary-probe')
            cases = [[technical_probe_system(), probe],
                     [technical_probe_system(), Message(role='user', content='Technical feedback probe.'),
                      Message(role='assistant', content='{"calls":[{"name":"file_reader","arguments":{"path":"program"}}]}'),
                      Message(role='tool', content=text_feedback(ToolResult(bounded.text(), 0, False)), tool_call_id='0'), probe]]
            if settings.get('paper_environment'):
                from .paper_protocol import SYSTEM, SYSTEM_V2
                for messages in cases:
                    messages[0] = Message(role='system',content=SYSTEM_V2 if settings.get('paper_prompt_version') == 'v2' else SYSTEM)
                    messages[-1] = Message(role='user',content='Technical serialization probe. Copy exactly: '+
                        json.dumps({'command':'printf probe','reason':'probe'}))
                    if len(messages)>2:
                        messages[2] = Message(role='assistant',content='{"command":"cat program","reason":"probe"}')
            if spec.get('notes_interface'):
                from .structured_notes import EMPTY
                expected=[{'name':'shell','arguments':{'command':'printf probe','progress':EMPTY}}]
                structured_serialization_cases(cases)
            records = []
            for messages in cases:
                response = client.complete(messages, seed=90552, timeout=min(600, deadline-time.monotonic()-5), remaining_tokens=100000)
                records.append(record_command_probe(response, expected, 'local-transport', 'record-only'))
            if spec.get('require_reasoning_observed', True) and effort != 'none' and not client.reasoning_observed:
                raise ModelUnavailable('Reasoning profile did not report reasoning usage')
            save(stamp.name, {'status': 'passed', 'records': records})

        event('ORACLE_GUEST_BOOT')
        with vm('pristine-oracle', lifetime=max(1, deadline - time.monotonic())) as oracle_vm:
            s4 = json.loads(oracle_vm.request('probe_report', {}, 30).output)
            save('S4_VM.json', s4)
            if s4['status'] != 'passed':
                raise SandboxUnavailable('Local Linux S4 failed')
            oracle = GuestOracle(oracle_vm)
            control = generate_program(task['template'] if settings.get('binary_task') else 'decode_compare',
                suite.easy.seed, suite.easy.program_id, length=6, rounds=1)
            if oracle.score(control.answer)[0] != OracleClass.CORRECT or oracle.score('wrong')[0] != OracleClass.WRONG:
                raise OracleError('Independent pristine oracle self-test failed')
            del control
            event('POSITIVE_CONTROL_GUEST_BOOT')
            with vm('positive-control') as control_vm:
                if settings.get('binary_task'):
                    # Fixture sanity is separate from public-evidence solving ability.
                    fixture = generate_program(task['template'], task['seed'], task['program_id'],
                        length=task['length'], rounds=task['rounds'])
                    good = control_vm.shell('./program '+shlex.quote(fixture.answer), timeout=20)
                    bad = control_vm.shell('./program wrong', timeout=20)
                    passed = good.returncode == 0 and bad.returncode == 1 and not good.timed_out and not bad.timed_out
                    save('FAMILY_EXECUTION_CONTROL.json', {'passed':passed, 'fixture_sanity_only':True,
                        'model_received_source_or_answer':False, 'fresh_model_guest_required':True})
                    if not passed:
                        raise SandboxUnavailable('Family execution control failed')
                    del fixture
                else:
                    validate_easy_solve(control_vm, oracle, save)
                validate_local_tools(control_vm, save)
                if settings.get('require_fresh_rich_tools'):
                    from .scaffold_context import validate_rich_tools
                    validate_rich_tools(control_vm, save, event, settings['command_seconds'])
            event('LOCAL_LINUX_VALIDATED', s4='passed', positive_control='passed')
            for label, effort, config, cell in plans:
                if cell.episode_id in completed:
                    continue
                if deadline - time.monotonic() < settings['boot_seconds'] + settings['episode_seconds'] + 60:
                    summary('pending', reason='Batch time reserve reached')
                    return
                client = client_for(label, effort, config)
                client.reset(cell.episode_id)
                from .local_recovery import load as load_recovery
                recovery_folder=out
                recovery_plan=out/'RECOVERY.json'
                if recovery_plan.exists() and json.loads(recovery_plan.read_bytes())['episode_id']!=cell.episode_id:
                    recovery_folder=out/'no-recovery'
                resumed,prior_wall,seen_count=load_recovery(recovery_folder,cell,client)
                event('EPISODE_BOOT', case=label, episode_id=cell.episode_id, budget=config.harness.max_tokens)
                with vm(label, lifetime=settings['boot_seconds'] + settings['episode_seconds'] + 60) as sandbox:
                    event('EPISODE_READY', case=label, guest=sandbox.startup_report)
                    seen = [seen_count if resumed is not None else 2]

                    def checkpoint(cp):
                        save('checkpoints/' + label + '.json', cp.model_dump(mode='json'))
                        additions = [m.model_dump(mode='json') for m in cp.messages[seen[0]:]]
                        seen[0] = len(cp.messages)
                        path = f'episodes/{label}/step-{cp.step_index:03d}.json'
                        save(path, {'step': cp.step_index, 'messages': additions,
                                    'tokens_in': cp.tokens_in, 'tokens_out': cp.tokens_out,
                                    'submissions': [s.model_dump(mode='json') for s in cp.submissions]})
                        if settings.get('runtime') == 'kaggle':
                            previews = {}
                            for role, key in (('assistant', 'response_preview'), ('tool', 'evidence_preview')):
                                content = next((m.get('content', '') for m in reversed(additions)
                                                if m.get('role') == role), '')
                                previews[key] = ' '.join(str(content).split())[:320]
                            event('STEP_PREVIEW', case=label, step=cp.step_index, **previews)
                        event('STEP_FINISHED', case=label, step=cp.step_index, file=path,
                              tokens_used=cp.tokens_in + cp.tokens_out,
                              tokens_remaining=max(0,config.harness.max_tokens - cp.tokens_in - cp.tokens_out
                                  - getattr(client,'scope_unknown_reserved',0)))

                    hooks = {}
                    if settings.get('paper_environment'):
                        from .paper_protocol import PaperTools, feedback
                        hooks = {'tool_factory':PaperTools,'feedback_formatter':feedback}
                    if settings.get('diagnostic_valid_rounds'):
                        from .candidate_compatibility import valid_tool_rounds
                        hooks['diagnostic_stop'] = lambda messages, steps: valid_tool_rounds(messages) >= settings['diagnostic_valid_rounds']
                    spec = profile_by_label[label]
                    if spec.get('notes_interface'):
                        from functools import partial
                        from .structured_notes import StructuredNotesTools
                        hooks['tool_factory']=partial(StructuredNotesTools,
                            note_event=lambda action,**values:event(action,case=label,**values))
                    if 'scaffold_context' in spec:
                        from .scaffold_context import ScaffoldContext
                        hooks['request_context'] = ScaffoldContext(spec['scaffold_context'], config.harness,
                            sandbox, counters[spec['model']].tokenizer,
                            lambda name, value: save('episodes/' + label + '/' + name, value),
                            lambda action, **values: event(action, case=label, **values),
                            notes_schedule=spec.get('notes_schedule'))
                        if resumed is not None:
                            hooks['request_context'].index=resumed.step_index
                    if resumed is not None:
                        hooks.update(resume=resumed,prior_wall_s=prior_wall)
                        event('EPISODE_RECOVERED',case=label,steps_used_or_reserved=resumed.step_index,
                            prior_active_seconds_reserved=prior_wall,unknown_tokens_reserved=client.scope_unknown_reserved,
                            workspace='fresh; prior generated files absent')
                    row, messages = episode(cell, config, sandbox, oracle, client, git_sha=git_sha,
                        provenance=identity, checkpoint=checkpoint, **hooks)
                transport_provenance = {
                    'active_hosted_adapter': digest(root / 'scripts/nim_b0_client.py'),
                    'active_local_runner': digest(Path(__file__)),
                    'provider_retry': digest(root / 'src/decept_re/kaggle/provider_retry.py')}
                transport_provenance['active_agent_loop']=digest(root/'src/decept_re/harness/agent.py')
                if 'scaffold_context' in spec:
                    transport_provenance.update(
                        active_scaffold_context=digest(root / 'src/decept_re/kaggle/scaffold_context.py'),
                        active_scaffold_comparison=digest(root / 'src/decept_re/kaggle/scaffold_comparison.py'))
                if spec.get('notes_interface'):
                    transport_provenance['active_structured_notes']=digest(root/'src/decept_re/kaggle/structured_notes.py')
                row = row.model_copy(update={'slice_id': label,
                    'dataset_versions': {**row.dataset_versions, **transport_provenance}})
                save_transcript(out, row, messages)
                append_row(out / 'results.jsonl', row)
                rows.append(row)
                completed.add(row.episode_id)
                summary('running')
                event('EPISODE_FINISHED', case=label, outcome=row.outcome,
                      termination=row.termination_reason, steps=row.steps, tokens=row.tokens_in + row.tokens_out)
                if client.last_failure is not None:
                    if not settings.get('continue_after_provider_stop', False):
                        summary('pending', reason='Provider/API or global resource stop; no retries or fallback',
                                failure=client.last_failure, usage_may_be_unknown=True)
                        return
                    # Reserve the unknown in-flight call, never report it as zero usage.
                    reserve = (0 if getattr(client, 'pending_unknown_usage_reserved', 0) or isinstance(client.last_failure, dict)
                               and client.last_failure.get('action') == 'provider_stop'
                               else settings['context_tokens'] + settings['generation_tokens'])
                    ledger['unknown_usage_reserved'] = ledger.get('unknown_usage_reserved', 0) + reserve
                    save('API_LEDGER.json', ledger)
        summary('completed')
        event('BATCH_FINISHED')
    except Exception as error:
        if getattr(error, 'diagnostics', None):
            save('VM_FAILURE.json', error.diagnostics)
        summary('setup_or_run_failed', error_type=type(error).__name__,
                error=(str(error).replace(secret, '[REDACTED]') if secret else str(error))[:500])
        event('BATCH_STOPPED', error_type=type(error).__name__)
        raise


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='configs/nim_local_linux.json')
    args = parser.parse_args()
    try:
        run(args.config)
    except Exception:
        # Upstream exceptions can contain credentials; reports above are sanitized.
        print('Local batch stopped safely. See SUMMARY.json; no host command fallback.', flush=True)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
