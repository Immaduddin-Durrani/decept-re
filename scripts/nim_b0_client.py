"""Bounded hosted text-JSON adapter for exploratory B0 calibration only."""

import json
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
                 request_timeout=90, reserve_output=False):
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

    def reset(self, scope):
        self.scope = scope
        self.previous_wire = self.previous_tokens = None
        self.last_context_failure = self.last_failure = None
        self.scope_unknown_reserved = 0

    def complete(self, messages, *, seed, timeout, remaining_tokens):
        self.last_context_failure = None
        original_wire = conversation(messages)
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
        self.save(name + "-request.json", {
            "payload": payload, "prompt_byte_upper_estimate": bound if self.counter is None else None,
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
                     "Accept": "application/json"},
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
                if response.status != 200:
                    raise ModelUnavailable("Asynchronous response unsupported; request stopped")
                blob = response.read(1048577)
                headers = {k: response.headers[k] for k in
                           ("x-request-id", "x-model-version", "retry-after") if k in response.headers}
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
            if self.effort == 'none' and (reasoning or reasoning_count):
                raise ModelUnavailable("Unexpected reasoning despite none; accounting gate failed")
            subset_reported = 'reasoning_tokens' in details
            if self.effort != 'none' and not subset_reported and self.require_reasoning_usage:
                raise ModelUnavailable('Reasoning usage missing; accounting gate failed')
            if self.effort != 'none' and not subset_reported and not reasoning:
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
            if text is None and self.effort != 'none' and choice.get('finish_reason') == 'length':
                text = ''  # Valid charged truncated generation, handled as malformed output.
            if not isinstance(text, str) or message.get("tool_calls"):
                raise ModelUnavailable("Unexpected provider response protocol")
            if incoming > bound or outgoing > allowance:
                raise AdapterStop("Provider exceeded admission estimate/generation cap")
            if incoming + outgoing > remaining_tokens or incoming + outgoing + 64 > self.model.max_context:
                raise AdapterStop("Observed provider usage exceeded configured task/context cap")
            self.previous_wire, self.previous_tokens = wire, incoming
            try:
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
            if error.code in (400,422,429,500,502,503,504):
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
