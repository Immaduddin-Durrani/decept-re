"""Resumable, profile-isolated compatibility diagnostics; never paper results."""

import json
from pathlib import Path
import re
import time
import threading

from ..orchestration.storage import atomic_json
from ..paths import project_root
from .local_linux import digest, run as run_binary


def valid_tool_rounds(messages):
    """Count actual parsed assistant commands followed by tool feedback."""
    count = 0
    command_pending = False
    for message in messages:
        role = message.get('role') if isinstance(message, dict) else message.role
        content = message.get('content', '') if isinstance(message, dict) else message.content
        if role == 'assistant':
            try:
                command = json.loads(content)
                command_pending = (isinstance(command, dict) and set(command) == {'command', 'reason'}
                                   and isinstance(command['command'], str) and bool(command['command'].strip())
                                   and isinstance(command['reason'], str))
            except (ValueError, TypeError):
                command_pending = False
        elif role == 'tool' and command_pending:
            if content != 'Tool request rejected.':
                count += 1
            command_pending = False
    return count


def classify_report(report, rounds=3):
    """Correctness is a separate observation, never the compatibility criterion."""
    rows = report.get('records', [])
    if not rows:
        return {'compatibility': 'pending' if report.get('status') == 'pending' else 'failed',
                'reason': report.get('error_type', report.get('reason', 'No completed episode')), 'solve': None}
    row = rows[-1]
    if row.get('termination_reason') == 'infra_error':
        status = 'failed'
    elif row.get('termination_reason') == 'model_format_error_limit':
        status = 'failed'
    else:
        status = 'passed' if row.get('submissions') or row.get('termination_reason') in ('submitted_correct', 'submitted_wrong', 'submitted_trap') or report.get('valid_tool_rounds', 0) >= rounds else 'inconclusive'
    return {'compatibility': status, 'solve': row.get('outcome'),
            'termination': row.get('termination_reason'), 'valid_tool_rounds': report.get('valid_tool_rounds', 0)}


def child_settings(settings, spec):
    child = {k: v for k, v in settings.items() if k not in ('runner', 'candidates', 'profiles', 'excluded_models')}
    child.update(profiles=[spec], fresh_task=settings['fresh_task'],
                 output=settings['output'] + '/' + spec['id'],
                 skip_serialization_preflight=True, continue_after_provider_stop=True,
                 compatibility_retry_pending=True)
    child['shared_api_ledger'] = settings['output'] + '/SHARED_API_LEDGER.json'
    child['shared_max_requests'] = settings['max_requests']
    child['shared_max_api_tokens'] = settings['max_api_tokens']
    return child


def pending_reason(root, settings, spec, registry, *, injected_counter=False):
    if spec.get('pending_reason'):
        return spec['pending_reason']
    model = registry.get(spec['model'])
    if not model or not model.get('model_id'):
        return 'Official provider model ID unresolved; no substitution'
    if not injected_counter:
        path = settings.get('tokenizers', {}).get(spec['model'])
        if spec['model'] == 'super' and not path:
            path = 'notebooks/nim-tokenizer.zip'
        if not path or not (root / path).is_file():
            return 'Pinned exact tokenizer/template unavailable; byte estimates forbidden'
    return None


def run(path, *, batch_deadline=None, client_class=None, counter_factory=None, secret_override=None,
        accept_source_fix=False):
    root = project_root()
    settings = json.loads(Path(path).read_bytes())
    out = (root / settings['output']).resolve()
    if not out.is_relative_to((root / 'data').resolve()):
        raise ValueError('Compatibility output must stay inside project data')
    profiles = settings['profiles']
    names = [spec['id'] for spec in profiles]
    if len(set(names)) != len(names) or any(not re.fullmatch('[a-z0-9-]+', name) for name in names):
        raise ValueError('Invalid or duplicate compatibility profile identifiers')
    if any(spec['model'] in settings.get('excluded_models', []) for spec in profiles):
        raise ValueError('Excluded model in active compatibility plan')
    out.mkdir(parents=True, exist_ok=True)
    identity = {'settings': digest(path), 'runner': digest(Path(__file__)),
                'local_runner': digest(root / 'src/decept_re/kaggle/local_linux.py'),
                'adapter': digest(root / 'scripts/nim_b0_client.py')}
    for key, source in (('agent_loop', 'src/decept_re/harness/agent.py'),
                        ('paper_protocol', 'src/decept_re/kaggle/paper_protocol.py'),
                        ('token_counter', 'scripts/nim_token_counter.py')):
        if (root / source).exists():
            identity[key] = digest(root / source)
    if settings.get('model_registry'):
        identity['registry'] = digest(root / settings['model_registry'])
    if settings.get('custom_runtime'):
        identity['custom_runtime'] = digest(root / settings['custom_runtime'])
    identity_path = out / 'IDENTITY.json'
    if identity_path.exists() and json.loads(identity_path.read_bytes()) != identity:
        if not accept_source_fix:
            raise ValueError('Compatibility source/config identity changed; use new output or explicit source-fix amendment')
        saved_summary = json.loads((out / 'SUMMARY.json').read_bytes())
        saved_fingerprints = out / 'PROFILE_FINGERPRINTS.json'
        fingerprints = json.loads(saved_fingerprints.read_bytes()) if saved_fingerprints.exists() else {}
        active_registry = json.loads((root / settings.get('model_registry', 'configs/nim_matrix_models.json')).read_bytes())
        for row in saved_summary.get('records', []):
            if row.get('completed'):
                spec = next((item for item in profiles if item['id'] == row['id']), None)
                current = {'child': child_settings(settings, spec), 'registry': active_registry[spec['model']]} if spec else None
                if fingerprints.get(row['id']) != current:
                    raise ValueError('Source-fix amendment cannot change completed profile fingerprint')
        amendments_path = out / 'SOURCE_FIX_AMENDMENTS.json'
        amendments = json.loads(amendments_path.read_bytes()) if amendments_path.exists() else []
        amendments.append({'original_identity': json.loads(identity_path.read_bytes()), 'active_identity': identity,
                           'completed_fingerprints_preserved': True})
        atomic_json(amendments_path, amendments)
    atomic_json(identity_path, identity)
    ledger_path = out / 'SHARED_API_LEDGER.json'
    if not ledger_path.exists():
        atomic_json(ledger_path, {'requests': 0, 'tokens': 0, 'reasoning': 0, 'unknown_usage_reserved': 0})
    summary_path = out / 'SUMMARY.json'
    previous = json.loads(summary_path.read_bytes()) if summary_path.exists() else {}
    records = {row['id']: row for row in previous.get('records', [])}
    started = time.monotonic()
    prior_seconds = previous.get('elapsed_s', 0)
    deadline = started + max(0, settings['batch_seconds'] - prior_seconds)
    if batch_deadline is not None:
        deadline = min(deadline, batch_deadline)
    registry = json.loads((root / settings.get('model_registry', 'configs/nim_matrix_models.json')).read_bytes())
    fingerprint_path = out / 'PROFILE_FINGERPRINTS.json'
    fingerprints = json.loads(fingerprint_path.read_bytes()) if fingerprint_path.exists() else {}

    state_lock = threading.RLock()
    last_state = {'status': 'running'}
    def summary(status=None, **extra):
        with state_lock:
            if status is not None:
                last_state.update(status=status, **extra)
            atomic_json(summary_path, {'purpose': 'compatibility-only-not-paper',
                'elapsed_s': round(prior_seconds + time.monotonic() - started, 2),
                **json.loads(ledger_path.read_bytes()), 'records': [records[name] for name in names if name in records], **last_state})

    heartbeat_stop = threading.Event()
    def heartbeat():
        while not heartbeat_stop.wait(15):
            summary()
    heartbeat_thread = threading.Thread(target=heartbeat, daemon=True)
    heartbeat_thread.start()

    try:
        summary('running')
        for spec in profiles:
            name = spec['id']
            if records.get(name, {}).get('completed'):
                continue
            reason = pending_reason(root, settings, spec, registry, injected_counter=counter_factory is not None)
            if reason:
                records[name] = {'id': name, 'model': spec['model'], 'compatibility': 'pending', 'reason': reason,
                                 'completed': False, 'solve': None}
                summary('running', stage=name)
                continue
            if deadline - time.monotonic() <= settings.get('boot_seconds', 420) + settings.get('episode_seconds', 600) + 60:
                summary('pending', reason='Global batch reserve reached')
                return 0
            child_path = out / (name + '-settings.json')
            child = child_settings(settings, spec)
            if child_path.exists():
                if json.loads(child_path.read_bytes()) != child:
                    if not accept_source_fix:
                        raise ValueError('Saved compatibility child settings changed')
                    atomic_json(child_path, child)
            else:
                atomic_json(child_path, child)
            summary('running', stage=name)
            try:
                run_binary(child_path, batch_deadline=deadline, client_class=client_class,
                           counter_factory=counter_factory, secret_override=secret_override,
                           accept_source_fix=accept_source_fix)
            except Exception as error:
                # Full sanitized error evidence belongs to child; no secret-bearing exception here.
                atomic_json(out / name / 'COMPATIBILITY_FAILURE.json', {'error_type': type(error).__name__})
            report_path = out / name / 'SUMMARY.json'
            report = json.loads(report_path.read_bytes()) if report_path.exists() else {'status': 'setup_or_run_failed'}
            row = classify_report(report, settings.get('diagnostic_valid_rounds', 3))
            terminal = bool(report.get('records')) and report['records'][-1].get('termination_reason') != 'infra_error'
            # Explicit API validation rejection is a terminal incompatibility, never silently rescued.
            errors = list((out / name / 'episodes').glob('*/api/*-error.json'))
            if errors:
                terminal = terminal or any(json.loads(error.read_bytes()).get('http_status') in (400, 422) for error in errors)
            row.update(id=name, model=spec['model'], completed=terminal)
            if terminal:
                fingerprints[name] = {'child': child, 'registry': registry[spec['model']]}
                atomic_json(fingerprint_path, fingerprints)
            records[name] = row
            atomic_json(out / name / 'COMPATIBILITY.json', row)
            summary('running', stage=name)
        summary('completed' if all(records[name].get('completed') for name in names) else 'pending')
        return 0
    finally:
        heartbeat_stop.set()
        heartbeat_thread.join(timeout=2)



def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--accept-source-fix', action='store_true')
    args = parser.parse_args()
    return run(args.config, accept_source_fix=args.accept_source_fix)


if __name__ == '__main__':
    raise SystemExit(main())
