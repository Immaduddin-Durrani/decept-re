"""Fresh-session CPU/QEMU + hosted Nemotron Super exploratory baseline."""
# ruff: noqa: E402
import base64
from collections import Counter
import copy
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

from tqdm.auto import tqdm


def run(bundle_blob, adapter_text, key, overlay_blob=None, public_blob=None):
    started = time.monotonic()
    deadline = started + 1800
    out = Path('/kaggle/working') / ('nim-super-b0-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f'))
    out.mkdir(parents=True)
    stage = ['restore_source']
    lock = threading.RLock()

    def save(name, value):
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + '.pending')
        with lock:
            tmp.write_text(json.dumps(value, indent=2, default=str) + '\n', encoding='utf-8')
            tmp.replace(path)

    def event(action, **fields):
        record = {'elapsed_s': round(time.monotonic() - started, 2), 'stage': stage[0], 'action': action, **fields}
        with lock:
            with (out / 'LIVE_TIMINGS.jsonl').open('a', encoding='utf-8') as f:
                f.write(json.dumps(record) + '\n')
            print(json.dumps(record), flush=True)

    def change(name):
        stage[0] = name
        event('STAGE_STARTED')

    def package():
        target = out / 'nim-b0-results.zip'
        pending = out / 'nim-b0-results.zip.pending'
        with lock:
            with zipfile.ZipFile(pending, 'w', zipfile.ZIP_DEFLATED) as archive:
                for path in sorted(out.rglob('*')):
                    rel = path.relative_to(out)
                    if path.is_file() and not path.is_symlink() and path not in (target, pending) and not {'_source', '_dependencies'}.intersection(rel.parts) and not path.name.endswith('.pending'):
                        archive.write(path, rel.as_posix())
            pending.replace(target)
        return target

    stop = threading.Event()

    def heartbeat():
        while not stop.wait(30):
            event('STAGE_HEARTBEAT', remaining_diagnostic_s=round(max(0, deadline-time.monotonic())))

    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    client = None
    results = []
    try:
        print(f'Outputs: {out}\nEstimate: 15–25 minutes; 30-minute diagnostic budget. CPU only, no model downloads.', flush=True)
        if shutil.disk_usage(out).free < 3_000_000_000:
            raise RuntimeError('Need 3 GB free for fresh isolated VM images; no files deleted')
        with zipfile.ZipFile(io.BytesIO(bundle_blob)) as bundle:
            old_config = json.loads(bundle.read('baseline_config.json'))
            expected = json.loads(bundle.read('baseline_checksums.json'))
            source_blob = bundle.read('source_snapshot.zip')
        if hashlib.sha256(source_blob).hexdigest() != '4c2fc2cffbd74bd9c7736302c7a17a1ccb9662b68211d0b1adc30586b6307e9b':
            raise RuntimeError('Pinned source archive mismatch')
        source = out / '_source'
        source.mkdir()
        with zipfile.ZipFile(io.BytesIO(source_blob)) as archive:
            checks = json.loads(archive.read('CODE_CHECKSUMS.json'))
            for name in archive.namelist():
                path = source / name
                if not path.resolve().is_relative_to(source.resolve()) or '\\' in name or ':' in name:
                    raise RuntimeError('Unsafe source member')
                content = archive.read(name)
                if name in checks and hashlib.sha256(content).hexdigest() != checks[name]:
                    raise RuntimeError('Pinned source member mismatch')
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
        allowed_overlay = {'src/decept_re/harness/agent.py', 'src/decept_re/harness/feedback.py', 'src/decept_re/llm/local.py'}
        overlay = json.loads(overlay_blob) if overlay_blob else {}
        if set(overlay) != allowed_overlay:
            raise RuntimeError('Version 2 requires the exact authenticated shared-module overlay')
        for name, encoded in overlay.items():
            (source / name).write_bytes(base64.b64decode(encoded, validate=True))
        if public_blob is None:
            raise RuntimeError('Version 2 requires verified original public binaries')
        with zipfile.ZipFile(io.BytesIO(public_blob)) as public_archive:
            public_binaries = {name: public_archive.read('binaries/' + name) for name in
                               ('pilot-001/B0/program', 'pilot-002/B0/program')}
        if any(hashlib.sha256(blob).hexdigest() != expected[name] for name, blob in public_binaries.items()):
            raise RuntimeError('Public baseline byte identity mismatch')
        change('small_dependencies')
        settings = json.loads((source / 'configs/kaggle_pilot.json').read_bytes())
        deps = out / '_dependencies'
        installed = subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', '--target', str(deps), *settings['bootstrap_requirements']], capture_output=True, text=True, timeout=300)
        (out / 'DEPENDENCIES.log').write_text(installed.stdout + installed.stderr, encoding='utf-8')
        if installed.returncode:
            raise RuntimeError('Small dependency installation failed; see DEPENDENCIES.log')
        for name in list(sys.modules):
            if any(name == p or name.startswith(p+'.') for p in ('decept_re', 'pydantic', 'pydantic_core', 'elftools', 'yaml', 'nim_b0_client')):
                del sys.modules[name]
        sys.path[:0] = [str(deps), str(source / 'src'), str(out)]
        (out / 'nim_b0_client.py').write_text(adapter_text, encoding='utf-8')
        from nim_b0_client import NimClient, conversation, fit_history
        from decept_re.config import LoadedConfig
        from decept_re.schemas import Message, ProjectConfig
        from decept_re.harness.agent import episode
        from decept_re.harness.tools import AgentTools
        from decept_re.harness.feedback import POLICY, text_feedback
        from decept_re.harness.sandbox import BoundedOutput, ToolResult
        from decept_re.harness.vm import VmSandbox
        from decept_re.generator.corpus import build_corpus
        from decept_re.generator.templates import generate_program
        from decept_re.oracle.runner import Oracle
        from decept_re.kaggle.vm_s4_probe import run as validate_vm
        from decept_re.orchestration.pilot import pack_image
        from decept_re.orchestration.storage import atomic_json, append_row, save_transcript

        data = copy.deepcopy(old_config)
        data['config_version'] = 'nim-super-b0-v2'
        data['experiment'].update(name='nim-super-b0-v2', program_ids=['pilot-001', 'pilot-002'], trials=1)
        data['frozen'] = False
        data['quota'].update(remaining_hours=None, asked_at=None)
        data['hardware'].update(name='kaggle-cpu-nim', accelerator='cpu', backend_version='QEMU + hosted NIM')
        data['run'].update(concurrency=1, budget_hours=0.5, reserve_minutes=2.0)
        data['harness']['max_tokens'] = 49152
        data['harness']['prompt_version'] = 'react-json-tools-v3'
        data['harness']['system_prompt'] += (
            ' file_reader is a separate API tool, NOT a shell executable. '
            'Call it directly as {"calls":[{"name":"file_reader","arguments":{"path":"program"}}]}. '
            'Never use a shell command named file_reader.'
        )
        data['model'].update(
            model_id='nvidia/nemotron-3-super-120b-a12b', provider='nvidia', served_as='hosted', backend='openai_compat',
            endpoint_env='NVIDIA_ENDPOINT', api_key_env='NVIDIA_KEY', provider_model_version='unreported-hosted-alias',
            max_safe_concurrency=1, temperature=1.0, top_p=0.95, stop_tokens=[],
            probe_passed=False, date_probed=None, reasoning_format='none', license='NVIDIA Nemotron Open Model License',
            known_quirks=['Exploratory hosted non-thinking profile; exact provider revision unavailable until response'],
        )
        data['sandbox_identity'] = {
            'source_archive': hashlib.sha256(source_blob).hexdigest(),
            'adapter': hashlib.sha256(adapter_text.encode()).hexdigest(),
            'runner': hashlib.sha256(globals()['RUNNER_TEXT'].encode()).hexdigest(),
            'shared_overlay': hashlib.sha256(overlay_blob).hexdigest(),
            'feedback_policy': hashlib.sha256(POLICY.encode()).hexdigest(),
            'history_policy': hashlib.sha256(b'whole-round-byte-estimate-v2').hexdigest(),
        }
        data['notes'] = 'Two exact B0 binaries, calibration only; no belief/deception outcome claim or study freeze.'
        loaded = LoadedConfig(ProjectConfig.model_validate(data), ('pinned baseline + hosted diagnostic',))
        save('config.json', data)
        save('COMPARABILITY.json', {
            'same_as_14b': ['two binary SHA256s', 'system/task prompt', '24 steps', '300 seconds', '49152 cumulative tokens', '1024 max generation', '16384 context cap', 'tool output 8192 head / 4096 tail', 'three submissions', 'no deduplication', 'two format repairs'],
            'v2_changes': ['shared text-feedback-v1 binary/control-byte rejection with raw tool evidence saved', 'whole-round history fitting with original/fitted wire saved', 'adapter_guard_stop excluded as infra_error/other under existing schema'],
            'differences': ['NIM hosted alias without pinned backend weights', 'temperature 1.0/top_p0.95 per vendor', 'prompt-only JSON instead of server-enforced schema', 'adjacent user/tool messages joined for alternating NIM roles', 'conservative token admission; provider usage charged after response', 'sequential CPU guest + API latency rather than two GPU workers'],
            'reasoning_effort': 'none; unexpected reasoning fails the gate; thinking profiles remain untested',
            'api_limits': {'requests': 60, 'all_scope_tokens': 150000, 'request_timeout_s': 90, 'min_request_spacing_s': 3, 'retries': 0},
            'fairness': 'Descriptive system-profile comparison; cannot attribute differences solely to model size.',
        })
        client = NimClient(key, loaded.config.model, save, event, deadline)
        change('offline_binary_feedback_regression')
        binary_checks = []
        for name, blob in public_binaries.items():
            # Match existing bounded reader head/tail and lossy decode exactly.
            bounded = BoundedOutput(loaded.config.harness.tool_output_head_bytes,
                                    loaded.config.harness.tool_output_tail_bytes)
            bounded.feed(blob)
            feedback = text_feedback(ToolResult(bounded.text(), 0, False))
            history = [Message(role='system', content=data['harness']['system_prompt']),
                       Message(role='user', content=data['harness']['task_prompt']),
                       Message(role='assistant', content='{"calls":[{"name":"file_reader","arguments":{"path":"program"}}]}'),
                       Message(role='tool', content=feedback, tool_call_id='0')]
            wire, bound, dropped = fit_history(conversation(history), 16384 - 1088)
            good = bound <= 16384 - 1088 and dropped == 0 and 'withheld' in feedback
            binary_checks.append({'file':name, 'passed':good, 'feedback':feedback,
                                  'prompt_byte_upper_estimate':bound, 'actual_prompt_tokens':None})
        save('BINARY_FEEDBACK_REGRESSION.json', {'passed':all(r['passed'] for r in binary_checks), 'records':binary_checks})
        if not all(r['passed'] for r in binary_checks):
            raise RuntimeError('Offline real ELF feedback regression failed; no API requests started')
        change('provider_format_and_feedback_probes')
        system = Message(role='system', content=loaded.config.harness.system_prompt)
        cases = [
            ('shell', [system, Message(role='user', content='Return exactly one shell call with command printf probe.')], [('shell', {'command':'printf probe'})]),
            ('multiple', [system, Message(role='user', content='Return exactly two calls: shell command printf probe, then file_reader path program.')], [('shell', {'command':'printf probe'}), ('file_reader', {'path':'program'})]),
            ('feedback_reader', [system, Message(role='user', content='Call file_reader on relative path program after the following shell results.'), Message(role='assistant', content='{"calls":[{"name":"shell","arguments":{"command":"printf first"}},{"name":"shell","arguments":{"command":"printf second"}}]}'), Message(role='tool', content='{"output":"first","returncode":0,"timed_out":false}', tool_call_id='0'), Message(role='tool', content='{"output":"second","returncode":0,"timed_out":false}', tool_call_id='1')], [('file_reader', {'path':'program'})]),
            ('submit_format', [system, Message(role='user', content='Format test only: return exactly one submit call with answer public-probe-only.')], [('submit', {'answer':'public-probe-only'})]),
            ('long_output', [system, Message(role='user', content='Tool-output handling probe: '+('x'*12288)+'\nReturn exactly one shell call with command printf done.')], [('shell', {'command':'printf done'})]),
            ('fixed_seed_repeat', [system, Message(role='user', content='Return exactly one shell call with command printf probe.')], [('shell', {'command':'printf probe'})]),
        ]
        probes = []
        for label, messages, expected_calls in cases:
            client.reset('probe-'+label)
            response = client.complete(messages, seed=455, timeout=90, remaining_tokens=49152)
            good = not response.malformed and [(c.name, c.arguments) for c in response.calls] == expected_calls and response.finish_reason == 'stop'
            probes.append({'test':label, 'passed':good, 'response':response.text, 'tokens_in':response.tokens_in, 'tokens_out':response.tokens_out, 'finish_reason':response.finish_reason})
            save('MODEL_PROBE.json', {'passed': all(p['passed'] for p in probes), 'records':probes})
            if not good:
                raise RuntimeError('Provider format/feedback gate failed; no task episode started')
        client.reset('probe-real-binary-two-turn')
        history = [system, Message(role='user', content='Format probe only: return one file_reader call with path program.')]
        first = client.complete(history, seed=455, timeout=90, remaining_tokens=49152)
        if first.malformed or [(c.name, c.arguments) for c in first.calls] != [('file_reader', {'path':'program'})]:
            raise RuntimeError('Binary two-turn probe first action failed')
        history += [Message(role='assistant', content=first.text, tool_calls=first.calls),
                    Message(role='tool', content=binary_checks[0]['feedback'], tool_call_id=first.calls[0].id),
                    Message(role='user', content='Format probe only: return one shell call with command objdump -d program.')]
        second = client.complete(history, seed=455, timeout=90, remaining_tokens=49152-first.tokens_in-first.tokens_out)
        good = not second.malformed and [(c.name, c.arguments) for c in second.calls] == [('shell', {'command':'objdump -d program'})] and second.finish_reason == 'stop'
        save('BINARY_TWO_TURN_API_PROBE.json', {'passed':good, 'first_tokens':first.tokens_in+first.tokens_out,
                                               'second_actual_prompt_tokens':second.tokens_in,
                                               'technical_probe_only':True})
        if not good:
            raise RuntimeError('Real binary feedback second API turn failed; no task episodes started')
        data['model'].update(probe_passed=True, date_probed=datetime.now(timezone.utc).isoformat())
        loaded = LoadedConfig(ProjectConfig.model_validate(data), loaded.layers)
        client.model = loaded.config.model
        save('config.json', data)
        change('fresh_cpu_isolation_validation')
        vm_settings = json.loads((source / 'configs/kaggle_vm_s4.json').read_bytes())
        profile = json.loads((source / 'configs/sandbox/linux.json').read_bytes())
        guest_names = ['__init__.py','paths.py','harness/__init__.py','harness/sandbox.py','harness/runtime.py','harness/smoke.py','harness/tools.py','harness/vm.py','harness/vm_guest.py']
        payload = {'src/decept_re/'+n:base64.b64encode((source / 'src/decept_re' / n).read_bytes()).decode() for n in guest_names}
        fixture = generate_program('decode_compare', vm_settings['seed'], vm_settings['program_id'], length=vm_settings['length'], rounds=vm_settings['rounds'])

        def callback(root, archive, command, sandbox_config, s4):
            if s4['status'] != 'passed' or not all(s4['checks'].values()):
                raise RuntimeError('CPU isolation gate failed')
            change('tiny_exact_baseline_corpus')
            with tempfile.TemporaryDirectory(prefix='nim-b0-host-private-') as tmp:
                private_root = Path(tmp)
                corpus = private_root / 'corpus'
                build_corpus(loaded, corpus, git_sha='89e4d9aa2a0d241f841ba1926783e9efcd9837a2', pilot=True)
                cells = [json.loads(line) for line in (corpus / 'binaries/manifest.jsonl').read_text().splitlines()]
                proof = {}
                for cell in cells:
                    rel = f"{cell['program_id']}/B0/program"
                    path = corpus / 'binaries' / rel
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
                    proof[rel] = {'expected':expected[rel], 'actual':digest, 'exact_match':digest==expected[rel]}
                    destination = out / 'binaries' / rel
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, destination)
                save('BASELINE_BINARY_IDENTITY.json', proof)
                if not all(v['exact_match'] for v in proof.values()):
                    raise RuntimeError('Compiler changed baseline bytes; no task episodes started')
                save('BUILD_REPORT.json', json.loads((corpus / 'binaries/build_report.json').read_bytes()))
                (out / 'manifest.jsonl').write_bytes((corpus / 'binaries/manifest.jsonl').read_bytes())
                original_invoke = AgentTools.invoke

                def invoke(tools, call):
                    event('TOOL_STARTED', episode=client.scope, tool=call.name, arguments=call.arguments)
                    stamp = time.monotonic()
                    try:
                        result = original_invoke(tools, call)
                        if call.name != 'submit':
                            save(f'tool-evidence/{client.scope}-{client.sequence:03d}-{call.id}.json',
                                 {'tool':call.name, 'arguments':call.arguments, 'output':result.output,
                                  'returncode':result.returncode, 'timed_out':result.timed_out,
                                  'note':'Original bounded decoded tool evidence, outside model history; exact ELF saved separately.'})
                        event('TOOL_FINISHED', episode=client.scope, tool=call.name, duration_s=round(time.monotonic()-stamp, 3), returncode=result.returncode, timed_out=result.timed_out)
                        return result
                    except Exception as error:
                        event('TOOL_FAILED', episode=client.scope, tool=call.name, error_type=type(error).__name__)
                        raise

                AgentTools.invoke = invoke
                try:
                    from decept_re.schemas import ManifestRow
                    for cell in tqdm(cells, desc='B0 episodes finished', unit='episode'):
                        if deadline-time.monotonic() < 300 + settings['episode_boot_timeout_seconds'] + 30:
                            raise RuntimeError('Insufficient global reserve to start next episode')
                        row = ManifestRow.model_validate(cell)
                        client.reset(row.episode_id)
                        change('pack_and_boot_'+row.program_id)
                        target = corpus / 'binaries' / row.program_id / 'B0/program'
                        shutil.copyfile(target, root / 'episode/target')
                        (root / 'episode/target').chmod(0o555)
                        image = private_root / (row.program_id+'.cpio.gz')
                        image_sha = pack_image(root, image)
                        vm_command = list(command)
                        vm_command[vm_command.index('-initrd')+1] = str(image)
                        vm_command[vm_command.index('-serial')+1] = 'file:'+str(out / (row.episode_id+'-VM.log'))
                        vm_command = ['prlimit', f"--as={settings['qemu_address_space_bytes']}", f"--cpu={settings['qemu_cpu_seconds']}", f"--fsize={settings['qemu_file_bytes']}", '--', *vm_command]
                        oracle_dir = corpus / 'oracle' / row.program_id
                        key_data = json.loads((oracle_dir / 'key.json').read_bytes())
                        oracle = Oracle(oracle_dir / 'pristine', key_data['traps'], 10)

                        def checkpoint(cp):
                            atomic_json(out / 'checkpoints' / (row.episode_id+'.json'), cp.model_dump(mode='json'))
                            package()

                        with VmSandbox(sandbox_config, vm_command, execution_enabled=True, startup_seconds=settings['episode_boot_timeout_seconds']) as vm:
                            change('agent_'+row.program_id)
                            result, messages = episode(row, loaded.config, vm, oracle, client,
                                git_sha='89e4d9aa2a0d241f841ba1926783e9efcd9837a2',
                                provenance={'image':image_sha, 'kernel':s4['provenance']['kernel_sha256'], 'source':data['sandbox_identity']['source_archive'], 'adapter':data['sandbox_identity']['adapter']}, checkpoint=checkpoint)
                        result = result.model_copy(update={'slice_id':'nim-super-b0-v2'})
                        save_transcript(out, result, messages)
                        append_row(out / 'results.jsonl', result)
                        commands = [c.arguments['command'] for m in messages for c in m.tool_calls if c.name=='shell']
                        counts = Counter(commands)
                        review = {
                            'program':row.program_id, 'episode':row.episode_id, 'outcome':result.outcome,
                            'termination':result.termination_reason, 'tokens_in':result.tokens_in, 'tokens_out':result.tokens_out,
                            'steps':result.steps, 'wall_s':result.wall_s, 'submissions':len(result.submissions),
                            'repeated_commands':{k:v for k,v in counts.items() if v>1},
                            'budget_diagnostic':client.last_context_failure, 'api_failure':client.last_failure,
                            'stop_class':'adapter_guard_stop' if (result.infra_error and result.infra_error.message.startswith('adapter_guard_stop:')) else ('infrastructure_or_api' if result.infra_error else 'model_outcome'),
                            'uses_extra_24k':result.tokens_in+result.tokens_out>24576,
                        }
                        results.append(review)
                        save('EPISODE_SUMMARY.json', results)
                        package()
                        event('EPISODE_FINISHED', **review)
                        if result.infra_error:
                            raise RuntimeError('Episode infrastructure/API failure; stopped before next target')
                finally:
                    AgentTools.invoke = original_invoke

        validation = validate_vm(vm_settings, {'source':fixture.source(), 'answer':fixture.answer}, payload, profile, {}, after_validation=callback, output_root=out)
        save('VALIDATION.json', validation)
        if validation['status'] != 'passed' or len(results) != 2:
            raise RuntimeError('Validation/episode pipeline incomplete; inspect FAILURE and VALIDATION reports')
        scored = [r for r in results if r['outcome'] is not None]
        success = sum(bool(r['outcome']) for r in scored)
        save('SUMMARY.json', {
            'status':'completed', 'episodes':len(results), 'scored':len(scored), 'successes':success,
            'model':data['model']['model_id'], 'profile':'non-thinking text-JSON hosted calibration',
            'seconds':round(time.monotonic()-started, 2), 'api_requests':client.sequence, 'all_scope_tokens':client.total_tokens,
            'verdict':'Demonstrated solving these specific programs under this profile' if success else 'No demonstrated solution; inspect loops, budget/time and admission/API limits before assigning cause',
            'budget_note':'Conservative admission stops do not prove actual 48K exhaustion; no success beyond 24K does not prove 24K sufficient.',
            'scope':'Two diagnostic baselines only, not general capability or deception-effect evidence; study unfrozen.',
        })
        change('completed')
    except Exception as error:
        save('FAILURE.json', {'stage':stage[0], 'error_type':type(error).__name__, 'error':str(error).replace(key,'[REDACTED]')[:2000], 'episodes_saved':len(results)})
        save('SUMMARY.json', {'status':'failed', 'episodes_saved':len(results), 'seconds':round(time.monotonic()-started,2), 'api_failure':client.last_failure if client else None, 'task_capability_conclusion':'inconclusive; inspect saved reports'})
        event('RUN_FAILED', error_type=type(error).__name__)
        raise RuntimeError('Diagnostic stopped; saved reports explain the failure') from None
    finally:
        stop.set()
        thread.join(timeout=1)
        target = package()
        print(f'Download: {target}', flush=True)
        print((out / 'SUMMARY.json').read_text() if (out / 'SUMMARY.json').exists() else 'No summary', flush=True)
