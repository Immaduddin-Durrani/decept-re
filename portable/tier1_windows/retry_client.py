"""Final roster:all models300 initial,60 inactivity,900 absolute SSE adapter.

Compose the existing admission, parsing, exposure, accounting and pacing layers.
At most4attempts per turn/visit;backoff30/60/120s or60/60/120s with one key. All attempts accounted.
"""
import copy
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import importlib.util
import math
import re
from pathlib import Path
from types import SimpleNamespace,FunctionType
import time
import urllib.error
import urllib.request

from mistral_progress900_transport import POLICY, read_stream
from portable.tier1_windows.transport_trace import open_request
from tier1_emh_prepare import MODELS


STREAM_BYTE_CAP = 4 * 1024 * 1024


def repair_safe_messages(messages):
    """Omit only empty text-only assistant turns immediately before existing repair feedback.

    The checkpoint/response/usage remain unchanged. No placeholder or reasoning is
    substituted. This wire-only omission lets the pinned template render feedback.
    """
    from high_protocol import REPAIR
    omitted=[i for i,m in enumerate(messages[:-1])
        if m.role=='assistant' and m.content=='' and not m.tool_calls
        and messages[i+1].role=='user' and messages[i+1].content.startswith(REPAIR)]
    return [m for i,m in enumerate(messages) if i not in omitted],omitted


def initial_timeout(model_id):return 300

def is_provider_degraded(failure):
    """Match NVIDIA's deployment-state error without retrying other HTTP400s."""
    if not isinstance(failure, dict) or failure.get('http_status') != 400:
        return False
    validation = failure.get('validation')
    detail = validation.get('detail') if isinstance(validation, dict) else None
    return isinstance(detail, str) and re.fullmatch(
        r"Function id '[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}': DEGRADED function cannot be invoked",
        detail,
    ) is not None

def transient_failure(failure):
    return isinstance(failure,dict) and (failure.get('http_status') in (404,502) or is_inference_connection_500(failure) or is_screening_unavailable(failure) or any(failure.get(k) is True for k in ('request_timeout','empty_response','incomplete_stream','remote_disconnected')))


def is_screening_unavailable(failure):
    if not isinstance(failure, dict) or failure.get('http_status') != 503:
        return False
    validation = failure.get('validation')
    return isinstance(validation, dict) and validation.get('message') == 'content safety screening is temporarily unavailable'


def screening_retry_delay(failure, default, *, now=None):
    """Honor server retry timing without shortening the existing backoff."""
    value = failure.get('retry_after')
    if value is None:
        return default
    try:
        seconds = float(value)
        if not math.isfinite(seconds) or seconds < 0:
            return default
    except (TypeError, ValueError):
        try:
            date = parsedate_to_datetime(str(value))
            if date.tzinfo is None:
                return default
            seconds = (date - (now or datetime.now(timezone.utc))).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return default
    return max(default, seconds)


def is_inference_connection_500(failure):
    if not isinstance(failure,dict) or failure.get('http_status')!=500:return False
    validation=failure.get('validation')
    return (isinstance(validation,dict)
        and validation.get('type')=='urn:inference-connection:problem-details:internal-server-error'
        and validation.get('detail')=='Inference connection error while making inference request')


def is_empty_stream(report):
    return (isinstance(report,dict) and report.get('bytes')==0
            and report.get('done') is False and report.get('chunks')==[]
            and report.get('usage') is None)


def audited_read_stream(response, *, stamp, event, save, clock=time.monotonic, absolute_deadline=None,reader=None):
    captured=[]
    def keep(name,value):
        captured.append((name,value))
        save(name,value)
    try:
        return (reader or read_stream)(response,stamp=stamp,event=event,save=keep,clock=clock,absolute_deadline=absolute_deadline)
    except (ValueError,ConnectionResetError,ConnectionAbortedError) as error:
        # Never serialize arbitrary exception text or relax framing validation.
        eof=type(error) is ValueError and str(error)=='Incomplete SSE response'
        reset=isinstance(error,(ConnectionResetError,ConnectionAbortedError))
        if captured and (eof or reset):
            name,report=captured[-1]
            if report.get('done') is False:
                save(name,dict(report,transport_failure='premature_eof' if eof else 'connection_reset',
                    exception_type=type(error).__name__,partial_content_executable=False))
        raise


def raw_client_class():
    # A private module instance keeps the experimental reader and HTTP opener
    # out of the historical module's globals and all other models' clients.
    import tier1_emh_stream_client as legacy
    path = Path(legacy.__file__).with_name('step5_stream_client.py')
    spec = importlib.util.spec_from_file_location('_emh_progress900_base', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    original_conversation=module.conversation
    current_empty_audit=lambda indices:None
    def repair_conversation(messages):
        fitted,omitted=repair_safe_messages(messages)
        if omitted:current_empty_audit(omitted)
        return original_conversation(fitted)
    module.conversation=repair_conversation
    current_initial=180
    current_reader=read_stream
    module.read_stream = lambda response, *, deadline, event, save, name, stamp: audited_read_stream(
        response, stamp=stamp, absolute_deadline=deadline, event=event,
        save=lambda n, v: save(name + '-' + n, v),reader=current_reader)
    module.urllib = SimpleNamespace(error=urllib.error, request=SimpleNamespace(Request=urllib.request.Request,
        urlopen=lambda request, timeout: open_request(request, timeout=min(timeout, getattr(request,'_first_output_timeout',180)))))

    original_request=urllib.request.Request
    def traced_request(*args,**kwargs):
        request=original_request(*args,**kwargs)
        request._first_output_timeout=current_initial
        request._transport_trace_save=lambda value:current_save(value)
        return request
    # Save callback is bound by each complete invocation; this private module is per client.
    current_save=lambda value:None
    module.urllib.request.Request=traced_request

    class Streamed(module.NimClient):
        def complete(self, *args, **kwargs):
            from decept_re.llm.local import ModelUnavailable
            nonlocal current_save,current_initial,current_reader,current_empty_audit
            current_initial=initial_timeout(getattr(getattr(self,'model',None),'model_id',None))
            current_reader=FunctionType(read_stream.__code__,dict(read_stream.__globals__,POLICY=dict(POLICY,first_token_seconds=current_initial,max_response_bytes=STREAM_BYTE_CAP)),closure=read_stream.__closure__)
            current_reader.__kwdefaults__=read_stream.__kwdefaults__
            reports=[]
            previous_save=self.save
            def empty_audit(indices):
                if (self.profile_options or {}).get('preserve_reasoning'):
                    raise ValueError('Empty-assistant wire amendment does not authorize dropping preserved reasoning')
                previous_save(f'format/{self.scope}-{self.sequence+1:03d}-empty-assistant-wire.json',
                    dict(policy='omit-empty-assistant-before-existing-repair-v1',omitted_message_indices=indices,
                         checkpoint_mutated=False,reasoning_used_as_action=False,budgets_unchanged=True))
                self.event('EMPTY_ASSISTANT_WIRE_OMITTED',count=len(indices),checkpoint_mutated=False)
            current_empty_audit=empty_audit
            current_save=lambda value:previous_save(getattr(self,"_trace_name","api/transport") ,value)
            def saved(name,value):
                if name.endswith('-request.json'):
                    self._trace_name=name[:-len('-request.json')]+'-transport.json'
                if name.endswith('-stream.json'):
                    reports.append(value)
                return previous_save(name,value)
            self.save=saved
            try:
                return super().complete(*args,**kwargs)
            except ModelUnavailable:
                if isinstance(self.last_failure,dict) and self.last_failure.get('error_type')=='RemoteDisconnected':
                    self.last_failure=dict(self.last_failure,remote_disconnected=True)
                    self.event('REMOTE_DISCONNECT_REJECTED',usage_unknown=True,partial_content_executable=False)
                if reports and is_empty_stream(reports[-1]) and isinstance(self.last_failure,dict) and self.last_failure.get('error_type')=='ValueError':
                    self.last_failure=dict(self.last_failure,empty_response=True)
                    self.event('EMPTY_STREAM_REJECTED',usage_unknown=True)
                elif reports and reports[-1].get('transport_failure') in ('premature_eof','connection_reset') and reports[-1].get('done') is False and isinstance(self.last_failure,dict):
                    self.last_failure=dict(self.last_failure,incomplete_stream=True)
                    self.event('INCOMPLETE_STREAM_REJECTED',usage_unknown=True,partial_content_executable=False)
                raise
            finally:
                self.save=previous_save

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
            if not primary:
                raise ValueError('Primary credential required')
            self.transient_attempts_exhausted=False
            self.provider_degraded=False
            self.provider_unavailable=False
            started, reserved = clock(), self.scope_unknown_reserved
            try:
                prior=getattr(self,"reviewed_prior_turn_attempts",0)
                if not isinstance(prior,int) or not 0<=prior<4:raise ValueError("Invalid reviewed attempt carry-in")
                self.reviewed_prior_turn_attempts=0
                for index in range(prior,4):
                    used_backup = bool(backup) and index % 2 == 1
                    key = backup if used_backup else primary
                    self.key = key
                    left = min(timeout - (clock() - started), self.deadline - clock() - 5)
                    tokens = remaining_tokens - (self.scope_unknown_reserved - reserved)
                    if left <= 6 or tokens <= self.model.max_context:
                        raise ModelUnavailable('Backup attempt cannot fit original episode allowance')
                    self.last_failure = None
                    self.event('CREDENTIAL_ATTEMPT', credential='backup' if used_backup and backup else 'primary', attempt=index + 1)
                    try:
                        return super().complete(messages, seed=seed, timeout=left, remaining_tokens=tokens)
                    except ModelUnavailable:
                        failure = self.last_failure
                        if is_provider_degraded(failure):
                            self.provider_degraded = True
                            self.event('PROVIDER_DEGRADED', defer_immediately=True,
                                       model_cooldown='remainder_of_window', budgets_reset=False)
                            raise
                        screening = is_screening_unavailable(failure)
                        if screening and index >= 3:
                            self.provider_unavailable = True
                        if index>=3 and transient_failure(failure):self.transient_attempts_exhausted=True
                        if not isinstance(failure, dict) or index >= 3:
                            raise
                        if screening:
                            delay = (30,60,120)[index]
                            action = 'RETRY_AFTER_SCREENING_HTTP503'
                        elif failure.get('remote_disconnected') is True:
                            delay=(30,60,120)[index];action='RETRY_AFTER_REMOTE_DISCONNECT'
                        elif failure.get('incomplete_stream') is True:
                            delay = (30,60,120)[index]
                            action = 'RETRY_AFTER_INCOMPLETE_STREAM'
                        elif failure.get('empty_response') is True:
                            delay = (30,60,120)[index]
                            action = 'RETRY_AFTER_EMPTY_RESPONSE'
                        elif is_inference_connection_500(failure):
                            delay = (30,60,120)[index]
                            action = 'RETRY_AFTER_INFERENCE_HTTP500'
                        elif failure.get('http_status') == 404:
                            delay = (30,60,120)[index]
                            action = 'RETRY_AFTER_HTTP404'
                        elif failure.get('http_status') == 502:
                            delay = (30,60,120)[index]
                            action = 'RETRY_AFTER_HTTP502'
                        elif failure.get('request_timeout') is True:
                            delay = (30,60,120)[index]
                            action = 'BACKUP_AFTER_TIMEOUT'
                        else:
                            raise
                        if not backup:
                            delay = (60,60,120)[index]
                        if screening:
                            delay = screening_retry_delay(failure, delay)
                        if min(timeout - (clock() - started), self.deadline - clock() - 5) <= delay + 6:
                            if screening:
                                self.provider_unavailable = True
                                self.transient_attempts_exhausted = True
                                self.event('SCREENING_HTTP503_DEFERRED', retry_wait_s=delay,
                                           reason='retry_cannot_fit_original_budget', budgets_reset=False)
                            raise
                        self.event(action, backoff_s=delay, budgets_reset=False, max_attempts=4)
                        sleep(delay)
                raise ModelUnavailable('Bounded transport attempts exhausted')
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
    if credential_index not in range(len(keys)) or key != keys[credential_index]:
        raise ValueError('Distinct primary/backup credentials required')
    previous = episode.client_class
    episode.client_class = lambda *a, **kw: factory(pacer, (keys[1-credential_index] if len(keys)==2 else None),allow_failover=allow_failover)
    try:
        return episode.make_client(record, key, counter, lambda n,v:save(n,redacted(v,keys)), event,
            deadline,ledger,limits,save_ledger,observer=observer,pacer=pacer)
    finally:
        episode.client_class = previous
