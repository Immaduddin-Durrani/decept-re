"""Final-roster 180/60/900 SSE adapter; historical clients stay unmodified.

Compose the existing admission, parsing, exposure, accounting and pacing layers.
Each complete() may use primary and at most one backup transport attempt.
"""
import copy
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import time
import urllib.error
import urllib.request

from mistral_progress900_transport import POLICY, read_stream, open_request
from tier1_emh_prepare import MODELS


def raw_client_class():
    # A private module instance keeps the experimental reader and HTTP opener
    # out of the historical module's globals and all other models' clients.
    path = Path(__file__).with_name('step5_stream_client.py')
    spec = importlib.util.spec_from_file_location('_emh_progress900_base', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.read_stream = lambda response, *, deadline, event, save, name, stamp: read_stream(
        response, stamp=stamp, absolute_deadline=deadline, event=event,
        save=lambda n, v: save(name + '-' + n, v))
    module.urllib = SimpleNamespace(error=urllib.error, request=SimpleNamespace(Request=urllib.request.Request,
        urlopen=lambda request, timeout: open_request(request, timeout=min(timeout, POLICY['first_token_seconds']))))

    class Streamed(module.NimClient):
        def __init__(self, key, model, *args, **kwargs):
            if model.model_id not in MODELS:
                raise ValueError('Stream adapter is restricted to the final three models')
            options = copy.deepcopy(kwargs.get('profile_options') or {})
            if options.get('native_tools') or options.get('stream_control'):
                raise ValueError('Unexpected transport options')
            options.pop('streaming', None)
            kwargs['profile_options'] = options
            kwargs['request_timeout'] = 180
            super().__init__(key, model, *args, **kwargs)
            self.profile_options = dict(options, streaming=True)
            self.request_timeout = 900

    return Streamed


def failover_class(parent, backup, *, sleep=time.sleep, clock=time.monotonic):
    class Failover(parent):
        def complete(self, messages, *, seed, timeout, remaining_tokens):
            from decept_re.llm.local import ModelUnavailable
            primary = self.key
            if not backup or primary == backup:
                raise ValueError('Distinct backup credential required')
            started, reserved = clock(), self.scope_unknown_reserved
            try:
                for index, key in enumerate((primary, backup)):
                    self.key = key
                    left = min(timeout - (clock() - started), self.deadline - clock() - 5)
                    tokens = remaining_tokens - (self.scope_unknown_reserved - reserved)
                    if left <= 6 or tokens <= self.model.max_context:
                        raise ModelUnavailable('Backup attempt cannot fit original episode allowance')
                    self.last_failure = None
                    self.event('CREDENTIAL_ATTEMPT', credential='primary' if index == 0 else 'backup', attempt=index + 1)
                    try:
                        return super().complete(messages, seed=seed, timeout=left, remaining_tokens=tokens)
                    except ModelUnavailable:
                        failure = self.last_failure
                        if index or not isinstance(failure, dict) or failure.get('request_timeout') is not True:
                            raise
                        if min(timeout - (clock() - started), self.deadline - clock() - 5) <= 21:
                            raise
                        self.event('BACKUP_AFTER_TIMEOUT', backoff_s=15, budgets_reset=False)
                        sleep(15)
            finally:
                self.key = primary
    return Failover


def factory(pacer, backup, *, allow_failover=True):
    from high_protocol import protocol_client_class
    from high_retry_runtime import checked_client_class
    from high_telemetry import measured_transport_class
    from serving_validation import accounted_client_class
    from tier1_request_pacing import paced_transport_class
    def build(ledger, limits, save_ledger):
        single = accounted_client_class(measured_transport_class(paced_transport_class(raw_client_class(), pacer)),
                                        ledger, limits, save_ledger)
        return checked_client_class(protocol_client_class(failover_class(single, backup) if allow_failover else single))
    return build


def make_client(record, key, counter, save, event, deadline, ledger, limits, save_ledger, *, observer, pacer,
                credential_index=0, allow_failover=True):
    import post60_format_episode as episode
    from mistral_stream_probe import credentials, redacted
    if record['model_id'] not in MODELS:
        raise ValueError('Only frozen final roster enabled')
    keys = credentials()
    if credential_index not in (0,1) or key != keys[credential_index] or keys[0] == keys[1]:
        raise ValueError('Distinct primary/backup credentials required')
    previous = episode.client_class
    episode.client_class = lambda *a, **kw: factory(pacer, keys[1-credential_index],allow_failover=allow_failover)
    try:
        return episode.make_client(record, key, counter, lambda n,v:save(n,redacted(v,keys)), event,
            deadline,ledger,limits,save_ledger,observer=observer,pacer=pacer)
    finally:
        episode.client_class = previous
