"""Loopback-only llama.cpp paper-protocol adapter with server token counts."""

import json
from datetime import datetime, timezone
import time
import urllib.error
import urllib.request

from ..llm.local import AdapterStop, Completion, ModelFormatError, ModelUnavailable
from .paper_protocol import REPAIR, parse_paper


class LlamaCompatibilityClient:
    port = 18091

    def __init__(self, key, model, save, event, deadline, **options):
        if key:
            raise ValueError("Local serving must receive no hosted credential")
        self.model, self.save, self.event, self.deadline = model, save, event, deadline
        self.base = f"http://127.0.0.1:{self.port}"
        self.sequence = self.total_tokens = self.reasoning_tokens = 0
        self.scope_unknown_reserved = 0
        self.pending_unknown_usage_reserved = 0
        self.reasoning_history = {}
        self.scope = "probes"
        self.last_failure = self.last_context_failure = None
        self.reasoning_observed = False
        self.format_repair_message = REPAIR
        self.request_limit = options["request_limit"]
        self.token_limit = options["token_limit"]
        self.max_generation = options["max_generation"]
        self.request_timeout = options.get("request_timeout", 180)
        self.schema = options.get("schema")
        self.profile_options = options.get('profile_options') or {}
        self.request_fields = self.profile_options.get('request_fields', {})
        if set(self.request_fields) - {'temperature','top_p','top_k','min_p',
                'presence_penalty','repeat_penalty','chat_template_kwargs'}:
            raise ValueError('Unsupported GPU profile request field')

    def reset(self, scope):
        self.scope = scope
        self.last_failure = self.last_context_failure = None
        self.scope_unknown_reserved = 0
        self.reasoning_history = {}

    def request(self, path, body, timeout):
        request = urllib.request.Request(self.base + path,
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        try:
            if timeout <= 0:
                raise TimeoutError('Local request deadline exhausted')
            with urllib.request.urlopen(request, timeout=max(.1, timeout)) as response:
                blob = response.read(1_048_577)
            if len(blob) > 1_048_576:
                raise ModelUnavailable("Oversized local server response")
            return json.loads(blob)
        except urllib.error.HTTPError as error:
            self.last_failure = {"http_status": error.code,
                "retry_after": error.headers.get('Retry-After'),
                "timestamp_utc": datetime.now(timezone.utc).isoformat()}
            raise ModelUnavailable("Loopback server rejected request") from None
        except (TimeoutError, OSError) as error:
            self.last_failure = {"request_timeout": isinstance(error, TimeoutError),
                "error_type": type(error).__name__,
                "timestamp_utc": datetime.now(timezone.utc).isoformat()}
            raise ModelUnavailable("Loopback server unavailable") from None
        except (ValueError, TypeError):
            self.last_failure = {'error_type':'MalformedServerJSON',
                'timestamp_utc':datetime.now(timezone.utc).isoformat()}
            raise ModelUnavailable('Local server JSON contract unavailable') from None

    def count(self, wire, deadline):
        body = {'messages':wire, 'add_generation_prompt':True}
        if self.request_fields.get('chat_template_kwargs'):
            body['chat_template_kwargs'] = self.request_fields['chat_template_kwargs']
        rendered = self.request('/apply-template', body, deadline-time.monotonic())
        if not isinstance(rendered.get('prompt'),str):
            raise ModelUnavailable('Server template contract unavailable')
        value = self.request('/tokenize', {'content': rendered['prompt'], 'add_special': False},
                             deadline-time.monotonic())
        if not isinstance(value.get('tokens'), list):
            raise ModelUnavailable("Server tokenizer contract unavailable")
        return len(value['tokens'])

    def complete(self, messages, *, seed, timeout, remaining_tokens):
        try:
            from nim_b0_client import conversation, fit_history
        except ModuleNotFoundError:
            from scripts.nim_b0_client import conversation, fit_history
        self.last_failure = self.last_context_failure = None
        deadline = min(self.deadline-5, time.monotonic()+timeout)
        original = conversation(messages)
        if self.profile_options.get('preserve_reasoning', True):
            turn = 0
            for message in original:
                if message['role'] == 'assistant':
                    reasoning = self.reasoning_history.get(turn)
                    if reasoning:
                        message['reasoning_content'] = reasoning
                    turn += 1
        def count(wire):
            return self.count(wire,min(deadline,time.monotonic()+30))
        limit = min(remaining_tokens-64, self.model.max_context-self.max_generation-64)
        wire, bound, dropped = fit_history(original, limit, counter=count)
        incoming_count = count(wire)
        allowance = min(self.max_generation, remaining_tokens-bound)
        admission = {'policy':'llama-server-tokenizer-whole-round-output-reserving-v1',
            'original_wire':original, 'fitted_wire':wire, 'local_tokenizer_count':incoming_count,
            'admission_token_estimate':bound, 'dropped_oldest_rounds':dropped,
            'remaining_tokens':remaining_tokens, 'reserved_context_output_tokens':self.max_generation}
        self.save(f'admission/{self.scope}-{self.sequence+1:03d}.json', admission)
        if bound > limit or allowance <= 0:
            self.last_context_failure = {'stop_class':'adapter_guard_stop', **admission}
            raise AdapterStop("Protected history cannot fit fixed context/output reserve")
        if self.sequence >= self.request_limit or self.total_tokens+bound+allowance > self.token_limit:
            self.last_failure = 'global_request_or_token_reserve'
            raise AdapterStop("Diagnostic request/token reserve reached")
        self.sequence += 1
        name = f'api/{self.sequence:03d}-{self.scope}'
        payload = {'model':self.model.model_id, 'messages':wire, 'stream':False,
            'seed':seed, 'temperature':self.model.temperature, 'top_p':self.model.top_p,
            'max_tokens':allowance}
        payload.update(self.request_fields)
        if self.schema:
            payload['response_format'] = {'type':'json_schema', 'json_schema':{
                'name':'paper_command', 'strict':True, 'schema':self.schema}}
        self.save(name+'-request.json', {'payload':payload, **admission})
        self.event('MODEL_REQUEST_STARTED', scope=self.scope, request=self.sequence,
                   max_tokens=allowance, prompt_upper_estimate=bound)
        try:
            data = self.request('/v1/chat/completions', payload,
                                min(self.request_timeout, deadline-time.monotonic()))
        except ModelUnavailable:
            failure = self.last_failure or {}
            if not (isinstance(failure,dict) and (failure.get('request_timeout') or
                    failure.get('http_status') in (429,500,502,503,504))):
                self.pending_unknown_usage_reserved += bound+allowance
                self.scope_unknown_reserved += bound+allowance
            raise
        self.save(name+'-response.json', {'body':data, 'headers':{}})
        usage = data.get('usage', {})
        incoming, outgoing = usage.get('prompt_tokens'), usage.get('completion_tokens')
        if type(incoming) is not int or type(outgoing) is not int or min(incoming,outgoing) < 0:
            self.pending_unknown_usage_reserved += bound+allowance
            self.scope_unknown_reserved += bound+allowance
            self.last_failure = {'error_type':'MissingServerUsage',
                'timestamp_utc':datetime.now(timezone.utc).isoformat()}
            raise ModelUnavailable("Missing exact server token usage")
        self.total_tokens += incoming+outgoing
        self.save(name+'-token-audit.json', {'actual_provider_prompt_tokens':incoming,
            'actual_provider_completion_tokens':outgoing, 'local_tokenizer_count':incoming_count,
            'local_vs_provider_delta':incoming-incoming_count})
        if abs(incoming-incoming_count) > 64:
            raise AdapterStop("Server template/tokenizer drift exceeds validated margin")
        choice = data['choices'][0]
        message = choice['message']
        reasoning = message.get('reasoning_content') or message.get('reasoning')
        self.reasoning_observed |= bool(reasoning)
        subset = (usage.get('completion_tokens_details') or {}).get('reasoning_tokens')
        if subset is not None:
            if type(subset) is not int or not 0 <= subset <= outgoing:
                raise ModelUnavailable("Invalid reasoning-token subset")
            self.reasoning_tokens += subset
            self.reasoning_observed |= subset > 0
        self.save(name+'-reasoning-audit.json', {'reasoning_tokens':subset,
            'reasoning_field_present':bool(reasoning), 'completion_tokens_including_reasoning':outgoing,
            'double_counted':False})
        text = message.get('content')
        if text is None and choice.get('finish_reason') == 'length':
            text = ''
        if not isinstance(text,str) or message.get('tool_calls'):
            raise ModelUnavailable("Unexpected local response protocol")
        if reasoning:
            self.reasoning_history[sum(m['role']=='assistant' for m in original)] = reasoning
        try:
            calls = parse_paper(text)
        except ModelFormatError:
            calls = []
        return Completion(text,incoming,outgoing,calls,not calls,choice.get('finish_reason','unknown'))
