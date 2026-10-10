"""Matched local Windows/QEMU easy-ELF budget diagnostics, never host execution."""

import base64
import gzip
import hashlib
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
from ..harness.agent import episode
from ..harness.sandbox import SandboxUnavailable
from ..harness.windows_vm import WindowsVmSandbox
from ..llm.local import ModelUnavailable
from ..oracle.runner import OracleError
from ..orchestration.storage import append_row, atomic_json, read_results, save_transcript
from ..paths import project_root
from ..schemas import OracleClass
from .nim_matrix import Condition, Suite, cells_for, condition_config, technical_probe_system, validate_easy_solve
from .vm_s4_probe import GDB_PROBE_COMMAND


def digest(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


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
        condition = Condition(id=label, question=1, model=spec['model'], effort=effort, task_set='easy', web=False)
        loaded = condition_config(baseline, suite, condition, registry, identity)
        config = loaded.config.model_copy(update={
            'config_version': settings['version'] + '-' + label,
            'hardware': loaded.config.hardware.model_copy(update={'name': 'windows-qemu-nim', 'runtime': 'local'}),
            'harness': loaded.config.harness.model_copy(update={'max_tokens': budget,
                'max_steps': settings['episode_steps'], 'max_wall_seconds': float(settings['episode_seconds'])}),
            'model': loaded.config.model.model_copy(update={'max_context': settings['context_tokens'], 'probe_passed': True})})
        loaded = type(loaded)(config, loaded.layers)
        cell = cells_for(loaded, condition, suite)[0]
        if 'trial' in spec:
            from ..config import config_hash
            from ..schemas import episode_id
            cell = cell.model_copy(update={'trial': spec['trial'], 'episode_id': episode_id(
                config_hash(config), config.model.model_id, cell.program_id, 'B0', spec['trial'], cell.seed)})
        plans.append((label, effort, config, cell))
    return profiles, profile_by_label, plans


def run(settings_path):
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
    secret = load_secret('NVIDIA_KEY', 'local')

    def save(name, value):
        # Credentials are never part of these records; redact any accidental echo.
        clean = json.loads(json.dumps(value, ensure_ascii=True).replace(secret, '[REDACTED]'))
        atomic_json(out / name, clean)

    def event(action, **values):
        record = {'elapsed_s': round(time.monotonic() - started, 2), 'action': action, **values}
        text = json.dumps(record, ensure_ascii=True).replace(secret, '[REDACTED]')
        with (out / 'PROGRESS.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(text + '\n')
        print(text, flush=True)

    rows = read_results(out / 'results.jsonl')
    ledger = json.loads((out / 'API_LEDGER.json').read_bytes()) if (out / 'API_LEDGER.json').exists() else {
        'requests': 0, 'tokens': 0, 'reasoning': 0}
    prior_seconds = json.loads((out / 'SUMMARY.json').read_bytes()).get('elapsed_s', 0) if (out / 'SUMMARY.json').exists() else 0
    deadline = started + max(0, settings['batch_seconds'] - prior_seconds)

    def summary(status, **extra):
        save('SUMMARY.json', {'status': status, 'elapsed_s': round(time.monotonic() - started + prior_seconds, 2),
             **ledger, 'records': [r.model_dump(mode='json') for r in rows], **extra})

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
        if not Path(settings['qemu']).is_file():
            raise ValueError('Configured QEMU executable missing')
        suite_data = json.loads((root / 'configs/nim_easy_positive.json').read_bytes())
        suite = Suite.model_validate(suite_data)
        registry = json.loads((root / 'configs/nim_matrix_models.json').read_bytes())
        with zipfile.ZipFile(root / 'notebooks/qwen14-portable-bundle.zip') as bundle:
            baseline = json.loads(bundle.read('baseline_config.json'))
        counter = TokenCounter((root / 'notebooks/nim-tokenizer.zip').read_bytes())
        counters = {'super': counter}
        for model_name, tokenizer_path in settings.get('tokenizers', {}).items():
            counters[model_name] = TokenCounter((root / tokenizer_path).read_bytes())
        schema = json.loads((root / 'configs/llm/react_json_schema.json').read_bytes())
        identity = {'guest': proof['files']['base.cpio.gz'], 'kernel': proof['files']['kernel'],
                    'binary': binary_sha, 'local_runner': digest(Path(__file__)),
                    'windows_transport': digest(root / 'src/decept_re/harness/windows_vm.py'),
                    'local_settings': digest(settings_path), 'tokenizer': hashlib.sha256(
                        (root / 'notebooks/nim-tokenizer.zip').read_bytes()).hexdigest()}
        identity['agent_loop'] = digest(root / 'src/decept_re/harness/agent.py')
        identity['model_contract'] = digest(root / 'src/decept_re/llm/local.py')
        identity['matrix_runner'] = digest(root / 'src/decept_re/kaggle/nim_matrix.py')
        identity['hosted_adapter'] = digest(root / 'scripts/nim_b0_client.py')
        for name, path in settings.get('tokenizers', {}).items():
            identity['tokenizer_' + name] = digest(root / path)
        git_sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
        if (out / 'IDENTITY.json').exists() and json.loads((out / 'IDENTITY.json').read_bytes()) != identity:
            raise ValueError('Existing outputs belong to different source/config/assets; use a new output path')
        save('IDENTITY.json', identity)
        save('SETTINGS.json', settings)
        target_image = out / 'easy.cpio.gz'
        event('PREPARING_GUEST', binary_sha256=binary_sha)
        raw = gzip.decompress((assets / 'base.cpio.gz').read_bytes())
        patched = replace_target(raw, binary)
        with target_image.open('wb') as stream:
            stream.write(gzip.compress(patched, compresslevel=1, mtime=0))
        del raw, patched
        guest_profile = json.loads((root / 'configs/sandbox/linux.json').read_bytes())
        # Transport only uses output/time limits; Linux path validation runs inside the guest.
        profile = SimpleNamespace(**{**guest_profile, 'runtime_root': '/runtime'})

        def vm(label, lifetime=600):
            command = [settings['qemu'], '-accel', 'tcg', '-m', str(settings['memory_mb']),
                       '-smp', '1', '-nodefaults', '-no-reboot', '-display', 'none',
                       '-monitor', 'none', '-serial', 'file:' + str(out / (label + '-console.log')),
                       '-nic', 'none', '-kernel', str(assets / 'kernel'), '-initrd', str(target_image),
                       '-append', 'console=ttyS0 rdinit=/init panic=-1 quiet']
            return WindowsVmSandbox(profile, command, execution_enabled=True,
                startup_seconds=settings['boot_seconds'], memory_bytes=settings['process_memory_bytes'],
                cpu_seconds=settings['process_cpu_seconds'], lifetime_seconds=lifetime)

        profiles, profile_by_label, plans = local_plans(settings, baseline, suite, registry, identity)
        for label, _, config, _ in plans:
            save('configs/' + label + '.json', config.model_dump(mode='json'))
        save('MANIFEST.json', [c.model_dump(mode='json') for _, _, _, c in plans])
        completed = {r.episode_id for r in rows}
        if not completed.issubset({c.episode_id for _, _, _, c in plans}):
            raise ValueError('Results do not match current plan')

        class AccountedClient(NimClient):
            def complete(self, *args, **kwargs):
                self.request_limit = self.sequence + max(0, settings['max_requests'] - ledger['requests'])
                self.token_limit = self.total_tokens + max(0, settings['max_api_tokens'] - ledger['tokens']
                                                          - ledger.get('unknown_usage_reserved', 0))
                before = self.sequence, self.total_tokens, self.reasoning_tokens
                try:
                    return super().complete(*args, **kwargs)
                finally:
                    ledger['requests'] += self.sequence - before[0]
                    ledger['tokens'] += self.total_tokens - before[1]
                    ledger['reasoning'] += self.reasoning_tokens - before[2]
                    save('API_LEDGER.json', ledger)
                    summary('running')

        def client_for(label, effort, config):
            spec = profile_by_label.get(label, {})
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
            return AccountedClient(secret, config.model, client_save,
                lambda action, **values: event(action, case=label, **values), deadline,
                counter=lambda wire: counters[spec.get('model','super')].count(wire, effort=effort),
                schema=None if spec.get('schema') == 'prompt' else schema,
                effort=effort, reasoning_budget=spec.get('reasoning_budget', settings['reasoning_tokens']),
                max_generation=settings['generation_tokens'], schema_transport=registry[spec.get('model','super')].get('schema_transport', 'guided_json'),
                request_limit=settings['max_requests'], token_limit=settings['max_api_tokens'],
                require_reasoning_usage=spec.get('require_reasoning_usage', True))

        # Cheap API validation before booting guests, at most three calls per profile.
        for spec in profiles:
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
            records = []
            for messages in cases:
                response = client.complete(messages, seed=90552, timeout=90, remaining_tokens=100000)
                records.append(record_command_probe(response, expected, 'local-transport', 'record-only'))
            if effort != 'none' and not client.reasoning_observed:
                raise ModelUnavailable('Reasoning profile did not report reasoning usage')
            save(stamp.name, {'status': 'passed', 'records': records})

        event('ORACLE_GUEST_BOOT')
        with vm('pristine-oracle', lifetime=max(1, deadline - time.monotonic())) as oracle_vm:
            s4 = json.loads(oracle_vm.request('probe_report', {}, 30).output)
            save('S4_VM.json', s4)
            if s4['status'] != 'passed':
                raise SandboxUnavailable('Local Linux S4 failed')
            oracle = GuestOracle(oracle_vm)
            control = generate_program('decode_compare', 90552, 'linux-positive-easy-001', length=6, rounds=1)
            if oracle.score(control.answer)[0] != OracleClass.CORRECT or oracle.score('wrong')[0] != OracleClass.WRONG:
                raise OracleError('Independent pristine oracle self-test failed')
            del control
            event('POSITIVE_CONTROL_GUEST_BOOT')
            with vm('positive-control') as control_vm:
                validate_easy_solve(control_vm, oracle, save)
                validate_local_tools(control_vm, save)
            event('LOCAL_LINUX_VALIDATED', s4='passed', positive_control='passed')
            for label, effort, config, cell in plans:
                if cell.episode_id in completed:
                    continue
                if deadline - time.monotonic() < settings['boot_seconds'] + settings['episode_seconds'] + 60:
                    summary('pending', reason='Batch time reserve reached')
                    return
                client = client_for(label, effort, config)
                client.reset(cell.episode_id)
                event('EPISODE_BOOT', case=label, episode_id=cell.episode_id, budget=config.harness.max_tokens)
                with vm(label, lifetime=settings['boot_seconds'] + settings['episode_seconds'] + 60) as sandbox:
                    event('EPISODE_READY', case=label, guest=sandbox.startup_report)
                    seen = [2]

                    def checkpoint(cp):
                        save('checkpoints/' + label + '.json', cp.model_dump(mode='json'))
                        additions = [m.model_dump(mode='json') for m in cp.messages[seen[0]:]]
                        seen[0] = len(cp.messages)
                        path = f'episodes/{label}/step-{cp.step_index:03d}.json'
                        save(path, {'step': cp.step_index, 'messages': additions,
                                    'tokens_in': cp.tokens_in, 'tokens_out': cp.tokens_out,
                                    'submissions': [s.model_dump(mode='json') for s in cp.submissions]})
                        event('STEP_FINISHED', case=label, step=cp.step_index, file=path,
                              tokens_used=cp.tokens_in + cp.tokens_out,
                              tokens_remaining=config.harness.max_tokens - cp.tokens_in - cp.tokens_out)

                    row, messages = episode(cell, config, sandbox, oracle, client, git_sha=git_sha,
                        provenance=identity, checkpoint=checkpoint)
                row = row.model_copy(update={'slice_id': label})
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
                    reserve = settings['context_tokens'] + settings['generation_tokens']
                    ledger['unknown_usage_reserved'] = ledger.get('unknown_usage_reserved', 0) + reserve
                    save('API_LEDGER.json', ledger)
        summary('completed')
        event('BATCH_FINISHED')
    except Exception as error:
        if getattr(error, 'diagnostics', None):
            save('VM_FAILURE.json', error.diagnostics)
        summary('setup_or_run_failed', error_type=type(error).__name__,
                error=str(error).replace(secret, '[REDACTED]')[:500])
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
