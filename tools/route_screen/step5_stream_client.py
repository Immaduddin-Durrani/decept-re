"""Versioned Step5 streaming adapter; final text alone is executable."""

import json
import hashlib
import re
import threading
import time
import urllib.error
import urllib.request

from decept_re.llm.local import (
    AdapterStop, Completion, ModelFormatError, ModelDeadlineExceeded, ModelUnavailable, parse_calls,
)


def safe_validation_error(blob, secret):
    """Extract bounded JSON validation fields; never save whole bodies/headers."""
    try:
        data = json.loads(blob)
        error = data.get('error', data)
        if isinstance(error, str):
            error = {'message':error}
        result = {k:str(error[k]) for k in ('message','type','code','param','detail') if k in error}
    except (ValueError, TypeError, AttributeError):
        return {'message':'Non-JSON provider error; body withheld'}
    return {name:re.sub(r'(?:nvapi-|KGAT_|sk-)[A-Za-z0-9_-]+','[REDACTED]',
                       value.replace(secret,'[REDACTED]'))[:1000] for name,value in result.items()}


def conversation(messages):
    """Keep content/order; join adjacent user/tool results for NIM alternation."""
    wire = []
    for message in messages:
        role = "user" if message.role == "tool" else message.role
        if wire and wire[-1]["role"] == role and role == "user":
            wire[-1]["content"] += "\n\n" + message.content
        else:
            wire.append({"role": role, "content": message.content})
    if not wire or wire[-1]["role"] != "user":
        raise ModelUnavailable("Conversation must end with user/tool feedback")
    return wire


NATIVE_COMMAND_TOOL = {'type':'function', 'function':{'name':'shell',
    'description':'Run one shell command in the existing offline Linux sandbox.',
    'parameters':{'type':'object','properties':{'command':{'type':'string'},
        'reason':{'type':'string'}},'required':['command','reason'],
        'additionalProperties':False}}}


def native_conversation(messages, reasoning_history):
    """Preserve actual call IDs and tool roles; no actions derived from reasoning."""
    wire = []
    occurrences = {}
    for message in messages:
        entry = {'role':message.role, 'content':message.content}
        if message.role == 'assistant' and message.tool_calls:
            if len(message.tool_calls) != 1 or message.tool_calls[0].name != 'shell':
                raise ModelUnavailable('Invalid native command history')
            args = json.loads(message.content)
            entry['content'] = ''
            entry['tool_calls'] = [{'id':message.tool_calls[0].id,'type':'function',
                'function':{'name':'shell','arguments':json.dumps(args)}}]
            index = occurrences.get(message.content, 0)
            occurrences[message.content] = index + 1
            prior = reasoning_history.get(message.content, [])
            if index < len(prior):
                entry['reasoning_content'] = prior[index]
        elif message.role == 'tool':
            entry['tool_call_id'] = message.tool_call_id
        wire.append(entry)
    if not wire or wire[-1]['role'] not in ('user','tool'):
        raise ModelUnavailable('Native conversation needs user/tool feedback')
    return wire


def native_command(message, prior_ids=()):
    """Only one strictly validated server-parsed shell call is executable."""
    from decept_re.kaggle.paper_protocol import unique, parse_paper
    calls = message.get('tool_calls')
    if not isinstance(calls, list) or len(calls) != 1 or message.get('function_call'):
        raise ModelFormatError('Exactly one native tool call required')
    call = calls[0]
    if not isinstance(call,dict):
        raise ModelFormatError('Invalid native call object')
    identifier = call.get('id')
    if (not isinstance(identifier,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',identifier)
            or identifier in prior_ids or call.get('type') != 'function'):
        raise ModelFormatError('Invalid/repeated native call ID')
    function = call.get('function', {})
    if not isinstance(function,dict):
        raise ModelFormatError('Invalid native function object')
    if function.get('name') != 'shell' or not isinstance(function.get('arguments'),str):
        raise ModelFormatError('Undeclared native tool')
    try:
        args = json.loads(function['arguments'], object_pairs_hook=unique)
        text = json.dumps(args)
        parsed = parse_paper(text)
        if set(args) != {'command','reason'}:
            raise ModelFormatError('Wrong native arguments')
        parsed[0] = parsed[0].model_copy(update={'id':identifier})
        return text, parsed
    except (ValueError, TypeError, KeyError) as error:
        raise ModelFormatError('Invalid native arguments') from error


def read_stream(response, *, deadline, event, save, name, stamp):
    """Bounded SSE assembly; retain timing/partial evidence, require real usage."""
    content, reasoning, chunks, buffer = [], [], [], b''
    usage = None
    finish = None
    total_bytes = 0
    done = False
    timing = {}
    metadata = {}
    try:
        while not done:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('Streaming total request deadline')
            # urllib HTTPResponse socket: bound every read by the absolute deadline.
            try:
                response.fp.raw._sock.settimeout(remaining)
            except AttributeError:
                raise ModelUnavailable('Cannot enforce streaming socket deadline') from None
            blob = response.read1(4096)
            if not blob:
                break
            if 'first_byte_s' not in timing:
                timing['first_byte_s'] = round(time.monotonic()-stamp,3)
                event('STREAM_FIRST_BYTE', request_name=name, **timing)
            total_bytes += len(blob)
            if total_bytes > 1048576:
                raise ModelUnavailable('Oversized streaming response')
            buffer += blob
            while b'\n' in buffer:
                line, buffer = buffer.split(b'\n',1)
                line = line.rstrip(b'\r')
                if not line.startswith(b'data:'):
                    continue
                value = line[5:].strip()
                if value == b'[DONE]':
                    done = True
                    break
                chunk = json.loads(value)
                chunks.append(chunk)
                for field in ('id','model','created','object'):
                    if field in chunk:
                        if field in ('id','model') and field in metadata and metadata[field]!=chunk[field]:
                            raise ModelUnavailable('Provider stream identity changed')
                        metadata.setdefault(field,chunk[field])
                if chunk.get('error'):
                    raise ModelUnavailable('Provider streaming error; see saved evidence')
                if chunk.get('usage'):
                    usage = chunk['usage']
                choices = chunk.get('choices', [])
                if not choices:
                    continue
                if len(choices) != 1 or choices[0].get('index',0) != 0:
                    raise ModelUnavailable('Unexpected stream choices')
                choice = choices[0]
                delta = choice.get('delta', {})
                if delta.get('tool_calls') or delta.get('function_call'):
                    raise ModelUnavailable('Unexpected native tool call in text-JSON stream')
                for key, target in (('content',content),('reasoning_content',reasoning),('reasoning',reasoning)):
                    fragment = delta.get(key)
                    if fragment is not None:
                        if not isinstance(fragment,str):
                            raise ModelUnavailable('Non-text stream fragment')
                        target.append(fragment)
                        timing_key='first_final_s' if key=='content' else 'first_reasoning_s'
                        if fragment and timing_key not in timing:
                            timing[timing_key]=round(time.monotonic()-stamp,3)
                            event('STREAM_FINAL_STARTED' if key=='content' else 'STREAM_REASONING_STARTED',request_name=name,**timing)
                        if fragment and 'first_token_s' not in timing:
                            timing['first_token_s'] = round(time.monotonic()-stamp,3)
                            event('STREAM_FIRST_TOKEN', request_name=name, **timing)
                if choice.get('finish_reason') is not None:
                    finish = choice['finish_reason']
        if not done or finish is None or usage is None:
            raise ModelUnavailable('Incomplete stream or missing provider usage')
        metadata.pop('object',None)
        return dict(metadata,choices=[{'index':0,'finish_reason':finish,'message':{
            'role':'assistant','content':''.join(content) or None,'reasoning_content':''.join(reasoning)}}],
            usage=usage)
    finally:
        save(name+'-stream.json', {'chunks':chunks,'timing':timing,
            'bytes':total_bytes,'done':done,'usage_reported':usage is not None})


def prompt_bound(wire, previous_wire=None, previous_tokens=None):
    """Conservative byte admission guard; provider usage is the actual charge.

    Exact remote tokenization/template is unavailable. With an unchanged
    prefix, anchor to the previous provider count and bound added UTF-8 bytes.
    This is deliberately labelled an estimate, never an observed ContextFull.
    """
    if previous_wire and wire[:len(previous_wire)] == previous_wire:
        added = wire[len(previous_wire):]
        return previous_tokens + sum(len(m["content"].encode()) + 128 for m in added)
    return 512 + sum(len(m["content"].encode()) + 128 for m in wire)


def fit_history(wire, limit, previous_wire=None, previous_tokens=None, counter=None):
    """Keep system/task and latest action/feedback; drop whole oldest rounds.

    Original history is never mutated. Use a pinned local tokenizer plus margin
    when provided, otherwise legacy byte estimates. Provider counts remain
    authoritative. Recompute from scratch after any removal.
    """
    fitted = [dict(message) for message in wire]
    dropped = 0
    while True:
        bound = counter(fitted) + 64 if counter else prompt_bound(fitted, previous_wire, previous_tokens)
        if bound <= limit:
            return fitted, bound, dropped
        starts = [i for i, m in enumerate(fitted) if m['role'] == 'assistant']
        if len(starts) < 2:
            return fitted, bound, dropped
        # First system/task messages and latest complete round stay intact.
        first, following = starts[:2]
        del fitted[first:following]
        dropped += 1
        previous_wire = previous_tokens = None


class NimClient:
    endpoint = "https://integrate.api.nvidia.com/v1/chat/completions"

    def __init__(self, key, model, save, event, deadline, *, counter=None, schema=None,
                 effort='none', reasoning_budget=0, max_generation=1024,
                 request_limit=60, token_limit=150000, extra_tools=None,
                 schema_transport='guided_json', response_parser=None, require_reasoning_usage=True,
                 request_timeout=90, reserve_output=False, profile_options=None):
        self.key, self.model = key, model
        self.save, self.event, self.deadline = save, event, deadline
        self.sequence = 0
        self.last_request = 0.0
        self.total_tokens = 0
        self.scope = "probes"
        self.previous_wire = self.previous_tokens = None
        self.last_context_failure = None
        self.last_failure = None
        self.counter, self.schema = counter, schema
        if (effort not in ('none', 'low', 'medium', 'high') or not 1 <= max_generation <= 32768
                or (reasoning_budget is not None and not 0 <= reasoning_budget < max_generation)
                or schema_transport not in ('guided_json','response_format')):
            raise ValueError('Invalid reasoning/generation profile')
        self.effort, self.reasoning_budget = effort, reasoning_budget
        self.max_generation, self.request_limit, self.token_limit = max_generation, request_limit, token_limit
        self.extra_tools = extra_tools or {}
        self.schema_transport = schema_transport
        self.reasoning_tokens = 0
        self.response_parser = response_parser or parse_calls
        self.require_reasoning_usage = require_reasoning_usage
        self.reasoning_observed = False
        if not 1 <= request_timeout <= 180:
            raise ValueError('Invalid request timeout')
        self.request_timeout = request_timeout
        self.reserve_output = reserve_output
        self.scope_unknown_reserved = 0
        self.profile_options = profile_options
        self.reasoning_history = {}
        if profile_options is not None:
            allowed = {'request_fields', 'omit_fields', 'reasoning_policy', 'preserve_reasoning',
                       'repair_missing_final', 'native_tools', 'streaming', 'stream_control'}
            if set(profile_options) - allowed:
                raise ValueError('Unknown explicit provider profile option')
            if 'repair_missing_final' in profile_options:
                if type(profile_options['repair_missing_final']) is not bool:
                    raise ValueError('Missing-final repair must be boolean')
                if profile_options['repair_missing_final'] and model.model_id != 'openai/gpt-oss-20b':
                    raise ValueError('Missing-final repair is restricted to GPT-OSS20B')
            fields = profile_options.get('request_fields', {})
            if not isinstance(fields, dict) or set(fields) & {'model', 'messages', 'max_tokens', 'stream'}:
                raise ValueError('Profile cannot replace protected request fields')
            if profile_options.get('reasoning_policy', 'legacy') not in ('legacy', 'optional', 'required', 'forbidden'):
                raise ValueError('Invalid profile reasoning policy')
            for option, model_id in (('native_tools','openai/gpt-oss-20b'),
                                    ('streaming','google/gemma-4-31b-it'),
                                    ('stream_control','google/gemma-4-31b-it')):
                if option in profile_options and type(profile_options[option]) is not bool:
                    raise ValueError('Transport option must be boolean')
                if profile_options.get(option) and model.model_id not in ((model_id, 'stepfun-ai/step-5-preview') if option=='streaming' else (model_id,)):
                    raise ValueError('Diagnostic transport restricted to exact model')
            if profile_options.get('stream_control') and not profile_options.get('streaming'):
                raise ValueError('Streaming control needs streaming transport')
            if profile_options.get('native_tools') and counter is None:
                raise ValueError('Native transport requires pinned tool-aware tokenizer')
        self.control_attempted = False
        self.pending_unknown_usage_reserved = 0

    def reset(self, scope):
        self.scope = scope
        self.previous_wire = self.previous_tokens = None
        self.last_context_failure = self.last_failure = None
        self.scope_unknown_reserved = 0
        self.reasoning_history = {}

    def complete(self, messages, *, seed, timeout, remaining_tokens):
        options = self.profile_options or {}
        if options.get('stream_control') and not self.control_attempted:
            from decept_re.schemas import Message
            self.control_attempted = True
            old = self.scope, self.max_generation, self.response_parser
            before = self.sequence, self.total_tokens
            self.scope += '-stream-control'
            self.max_generation = 32
            self.response_parser = lambda text, **kwargs: []
            self.event('STREAM_CONTROL_STARTED', scope=self.scope)
            control_started = time.monotonic()
            try:
                probe = self.complete([Message(role='user',content='Reply exactly OK.')],
                    seed=seed,timeout=min(180,timeout),remaining_tokens=remaining_tokens)
                self.save('STREAM_CONTROL.json', {'completed':True,'text':probe.text,
                    'expected_reply':probe.text.strip()=='OK','tokens':probe.tokens_in+probe.tokens_out})
                self.event('STREAM_CONTROL_FINISHED', completed=True)
            except (ModelUnavailable, ModelFormatError) as error:
                unknown = self.model.max_context if self.sequence>before[0] and self.total_tokens==before[1] else 0
                self.pending_unknown_usage_reserved += unknown
                self.save('STREAM_CONTROL.json', {'completed':False,
                    'error_type':type(error).__name__,'unknown_usage_reserved':unknown})
                self.event('STREAM_CONTROL_FINISHED', completed=False)
            finally:
                self.scope, self.max_generation, self.response_parser = old
                self.previous_wire = self.previous_tokens = None
                self.last_failure = None
            spent = self.total_tokens-before[1]
            remaining_tokens -= spent + self.pending_unknown_usage_reserved
            timeout -= time.monotonic()-control_started
        self.last_context_failure = None
        native = options.get('native_tools', False)
        original_wire = native_conversation(messages,self.reasoning_history) if native else conversation(messages)
        if self.profile_options and self.profile_options.get('preserve_reasoning'):
            occurrences = {}
            for message in original_wire:
                if message['role'] == 'assistant' and not message.get('tool_calls'):
                    content = message['content']
                    index = occurrences.get(content, 0)
                    occurrences[content] = index + 1
                    prior = self.reasoning_history.get(content, [])
                    if index < len(prior):
                        message['reasoning_content'] = prior[index]
        limit = min(remaining_tokens, self.model.max_context - 64) - (64 if self.counter else 1024)
        if self.reserve_output:
            # Context and cumulative allowances are separate: reserve full output
            # against context, while retaining the existing cumulative-token guard.
            limit = min(limit, self.model.max_context - self.max_generation - 64)
        wire, bound, dropped = fit_history(original_wire, limit, self.previous_wire, self.previous_tokens, self.counter)
        local_count = self.counter(wire) if self.counter else None
        admission = {
            'policy': 'pinned-tokenizer-whole-round-v3' if self.counter else 'whole-round-byte-estimate-v2',
            'prompt_byte_upper_estimate': bound if self.counter is None else None, 'actual_next_prompt_tokens': None,
            'local_tokenizer_count': local_count, 'admission_token_estimate': bound,
            'byte_estimate_only': self.counter is None,
            'previous_provider_prompt_tokens': self.previous_tokens,
            'dropped_oldest_rounds': dropped,
            'original_wire': original_wire, 'fitted_wire': wire,
            'remaining_tokens': remaining_tokens, 'context_cap': self.model.max_context,
            'reserved_context_output_tokens': self.max_generation if self.reserve_output else 0,
        }
        self.save(f'admission/{self.scope}-{self.sequence + 1:03d}.json', admission)
        allowance = min(self.max_generation, remaining_tokens - bound, self.model.max_context - bound - 64)
        if bound > limit or allowance <= 0:
            self.last_context_failure = {
                "reason": "conservative_admission_guard",
                "prompt_upper_estimate": bound,
                "remaining_tokens": remaining_tokens,
                "context_cap": self.model.max_context,
                "actual_next_prompt_tokens": None,
                "not_proof_of_actual_budget_exhaustion": True,
                "stop_class": "adapter_guard_stop",
                "dropped_oldest_rounds": dropped,
                "local_tokenizer_count": local_count,
            }
            self.save(f"budget-diagnostics/{self.scope}.json", self.last_context_failure)
            self.event("ADMISSION_STOP", scope=self.scope, **self.last_context_failure)
            raise AdapterStop("Admission estimate cannot fit protected history; actual next count unknown")
        if self.sequence >= self.request_limit or self.total_tokens + bound + allowance > self.token_limit:
            self.last_failure = "global_request_or_token_reserve"
            raise AdapterStop("Global diagnostic API reserve reached")
        spacing = max(0.0, 3.0 - (time.monotonic() - self.last_request))
        batch_available = self.deadline - time.monotonic() - 5
        episode_deadline_binding = timeout <= batch_available and timeout - spacing <= self.request_timeout
        available = min(timeout, batch_available) - spacing
        if available <= 1:
            raise ModelUnavailable("Insufficient request time reserve")
        if spacing:
            time.sleep(spacing)
        self.sequence += 1
        name = f"api/{self.sequence:03d}-{self.scope}"
        payload = {
            "model": self.model.model_id, "messages": wire,
            "temperature": self.model.temperature, "top_p": self.model.top_p,
            "seed": seed, "max_tokens": allowance, "stream": False,
            "reasoning_effort": self.effort,
        }
        if self.effort != 'none' and self.reasoning_budget is not None:
            payload['reasoning_budget'] = min(self.reasoning_budget, max(0, allowance-64))
        if self.schema is not None:
            if self.schema_transport == 'guided_json':
                payload['guided_json'] = self.schema
            else:
                payload['response_format'] = {'type':'json_schema',
                    'json_schema':{'name':'react_tools','schema':self.schema,'strict':True}}
        if self.profile_options is not None:
            for field in self.profile_options.get('omit_fields', []):
                if field in ('model', 'messages', 'max_tokens', 'stream'):
                    raise ValueError('Profile cannot omit protected request fields')
                payload.pop(field, None)
            payload.update(self.profile_options.get('request_fields', {}))
        if native:
            payload.pop('response_format',None)
            payload.pop('guided_json',None)
            payload['tools'] = [NATIVE_COMMAND_TOOL]
            payload['tool_choice'] = {'type':'function','function':{'name':'shell'}}
        if options.get('streaming'):
            payload['stream'] = True
            if self.model.model_id!='stepfun-ai/step-5-preview':
                payload['stream_options'] = {'include_usage':True}
        self.save(name + "-request.json", {
            "payload": payload,
            "payload_sha256":hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest(),
            "message_wire_sha256":hashlib.sha256(json.dumps(wire,sort_keys=True).encode()).hexdigest(),
            "prompt_byte_upper_estimate": bound if self.counter is None else None,
            "local_tokenizer_count": local_count, "admission_token_estimate": bound,
            "actual_prompt_tokens": None, "dropped_oldest_rounds": dropped,
            "remaining_tokens": remaining_tokens,
            "request_timeout_s": min(self.request_timeout, available),
            "episode_deadline_binding": episode_deadline_binding,
            "conversation_policy": "tool-to-user; whole oldest rounds fitted; original history saved, no dedup",
        })
        request = urllib.request.Request(
            self.endpoint, data=json.dumps(payload).encode(),
            headers={"Authorization": "Bearer " + self.key, "Content-Type": "application/json",
                     "Accept": "text/event-stream" if payload['stream'] else "application/json"},
        )
        self.event("MODEL_REQUEST_STARTED", scope=self.scope, request=self.sequence,
                   max_tokens=allowance, prompt_upper_estimate=bound)
        done = threading.Event()

        def heartbeat():
            while not done.wait(15):
                self.event("MODEL_REQUEST_WAITING", scope=self.scope, request=self.sequence)

        worker = threading.Thread(target=heartbeat, daemon=True)
        worker.start()
        stamp = time.monotonic()
        self.last_request = stamp
        try:
            with urllib.request.urlopen(request, timeout=min(self.request_timeout, available)) as response:
                headers = {k: response.headers[k] for k in
                           ('x-request-id','x-model-version','retry-after','NVCF-REQID') if k in response.headers}
                if options.get('streaming') or native:
                    self.save(name+'-http.json', {'status':response.status,'headers':headers,
                        'time_to_headers_s':round(time.monotonic()-stamp,3)})
                self.event('MODEL_HTTP_HEADERS', scope=self.scope, request=self.sequence,
                           status=response.status,duration_s=round(time.monotonic()-stamp,3))
                if response.status != 200:
                    raise ModelUnavailable("Asynchronous response unsupported; request stopped")
                if payload['stream']:
                    data = read_stream(response,deadline=stamp+min(self.request_timeout,available),
                        event=self.event,save=self.save,name=name,stamp=stamp)
                else:
                    blob = response.read(1048577)
                    if len(blob) > 1048576:
                        raise ModelUnavailable("Oversized provider response")
                    data = json.loads(blob)
            self.save(name + "-response.json", {"body": data, "headers": headers})
            usage = data["usage"]
            incoming, outgoing = usage["prompt_tokens"], usage["completion_tokens"]
            if type(incoming) is not int or type(outgoing) is not int or min(incoming, outgoing) < 1:
                raise ModelUnavailable("Missing/invalid provider token usage")
            self.total_tokens += incoming + outgoing
            self.save(name + '-token-audit.json', {
                'actual_provider_prompt_tokens':incoming, 'actual_provider_completion_tokens':outgoing,
                'local_tokenizer_count':local_count, 'admission_token_estimate':bound,
                'local_vs_provider_delta':incoming-local_count if local_count is not None else None,
            })
            if local_count is not None and abs(incoming-local_count) > 64:
                raise AdapterStop('Hosted tokenizer/template drift exceeds validated margin')
            choice = data["choices"][0]
            message = choice["message"]
            reasoning = message.get("reasoning_content") or message.get("reasoning")
            details = usage.get("completion_tokens_details") or {}
            reasoning_count = details.get('reasoning_tokens', 0)
            if type(reasoning_count) is not int or not 0 <= reasoning_count <= outgoing:
                raise ModelUnavailable('Invalid reasoning token subset')
            policy = (self.profile_options or {}).get('reasoning_policy', 'legacy')
            if (policy == 'forbidden' or policy == 'legacy' and self.effort == 'none') and (reasoning or reasoning_count):
                raise ModelUnavailable("Unexpected reasoning despite none; accounting gate failed")
            subset_reported = 'reasoning_tokens' in details
            if policy == 'legacy' and self.effort != 'none' and not subset_reported and self.require_reasoning_usage:
                raise ModelUnavailable('Reasoning usage missing; accounting gate failed')
            if (policy == 'required' or policy == 'legacy' and self.effort != 'none') and not subset_reported and not reasoning:
                raise ModelUnavailable('Neither reasoning usage nor reasoning text returned')
            self.reasoning_observed = self.reasoning_observed or bool(reasoning) or reasoning_count > 0
            # Subset of completion_tokens, never added again to the task charge.
            self.reasoning_tokens += reasoning_count
            self.save(name + '-reasoning-audit.json', {'effort':self.effort,
                'reasoning_tokens':reasoning_count if subset_reported else None,
                'reasoning_subset_reported':subset_reported, 'provider_completion_tokens':outgoing,
                'completion_tokens_including_reasoning':outgoing,
                'reasoning_field_present':bool(reasoning), 'double_counted':False})
            text = message.get("content")
            native_calls = None
            if native:
                try:
                    text, native_calls = native_command(message,
                        {call.id for m in messages for call in m.tool_calls})
                except ModelFormatError:
                    text, native_calls = '', []
                    self.event('NATIVE_TOOL_FORMAT_REPAIR',scope=self.scope,request=self.sequence)
            if isinstance(text, str) and reasoning and self.profile_options and self.profile_options.get('preserve_reasoning'):
                self.reasoning_history.setdefault(text, []).append(reasoning)
            if (text is None and choice.get('finish_reason') == 'length'
                    and not message.get('tool_calls') and not message.get('function_call')
                    and (self.effort != 'none' or
                         (policy == 'optional' and isinstance(reasoning, str) and reasoning))):
                # A permitted reasoning response can exhaust its cap without a final.
                # Charge the exact usage and apply the existing bounded format path.
                # Never interpret reasoning as an executable action.
                text = ''
                self.event('TRUNCATED_FINAL_FORMAT_REPAIR', scope=self.scope, request=self.sequence)
            if (text is None and isinstance(reasoning, str) and reasoning
                    and not message.get('tool_calls') and not message.get('function_call')
                    and (self.profile_options or {}).get('repair_missing_final')
                    and choice.get('finish_reason') == 'stop'):
                # Preserve the saved response and usage, but never parse reasoning as actions.
                # Empty final text invokes the agent's existing bounded format-repair path.
                text = ''
                self.event('MISSING_FINAL_FORMAT_REPAIR', scope=self.scope,
                           request=self.sequence, stop_reason=choice.get('stop_reason'))
            if not isinstance(text, str) or message.get("tool_calls") and not native:
                raise ModelUnavailable("Unexpected provider response protocol")
            if incoming > bound or outgoing > allowance:
                raise AdapterStop("Provider exceeded admission estimate/generation cap")
            if incoming + outgoing > remaining_tokens or incoming + outgoing + 64 > self.model.max_context:
                raise AdapterStop("Observed provider usage exceeded configured task/context cap")
            self.previous_wire, self.previous_tokens = wire, incoming
            try:
                if native:
                    calls, malformed = native_calls, not bool(native_calls)
                else:
                    calls, malformed = self.response_parser(text, extra_tools=self.extra_tools), False
            except ModelFormatError:
                calls, malformed = [], True
            self.event("MODEL_REQUEST_FINISHED", scope=self.scope, request=self.sequence,
                       duration_s=round(time.monotonic() - stamp, 2), tokens_in=incoming,
                       tokens_out=outgoing, malformed=malformed,
                       finish_reason=choice.get("finish_reason"), actual_prompt_tokens=incoming)
            return Completion(text, incoming, outgoing, calls, malformed, choice.get("finish_reason", "unknown"))
        except urllib.error.HTTPError as error:
            # Validation details only, bounded/redacted; no whole error bodies.
            safe = {"http_status": error.code, "retry_after": error.headers.get("Retry-After") if error.headers else None,
                    "timestamp_utc": __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),
                    "action": "stopped; no retries/fallback"}
            if error.code in (400,410,422,429,500,502,503,504):
                try:
                    safe['validation'] = safe_validation_error(error.read(16384),self.key)
                except (OSError, AttributeError, TypeError):
                    safe['validation'] = {'message':'Validation detail unavailable'}
            self.last_failure = safe
            self.save(name + "-error.json", safe)
            raise ModelUnavailable(f"NIM rejected request (HTTP {error.code}); see API error report") from None
        except ModelUnavailable as error:
            self.last_failure = str(error)
            self.save(name + "-error.json", {"error": str(error)})
            raise
        except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
            elapsed = time.monotonic() - stamp
            timed_out = isinstance(error, TimeoutError) or (
                isinstance(error, urllib.error.URLError) and isinstance(error.reason, TimeoutError))
            if timed_out and episode_deadline_binding and elapsed >= available - 1:
                self.last_failure = "episode_deadline_timeout"
                self.save(name + "-error.json", {
                    "error": "Episode deadline expired awaiting model output",
                    "error_type": type(error).__name__, "stop_class": "budget_time",
                    "request_timeout_s": min(self.request_timeout, available), "duration_s": round(elapsed, 2),
                    "usage_unknown": True})
                raise ModelDeadlineExceeded(self.last_failure) from None
            diagnostic = {"error": "Provider connection or response contract failed",
                          "error_type": type(error).__name__, "usage_unknown": True,
                          "request_timeout": timed_out,
                          "timestamp_utc": __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()}
            self.last_failure = diagnostic
            self.save(name + "-error.json", diagnostic)
            raise ModelUnavailable(diagnostic['error']) from None
        finally:
            done.set()
            worker.join(timeout=1)
