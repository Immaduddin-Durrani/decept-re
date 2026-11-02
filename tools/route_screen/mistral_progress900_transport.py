"""Progress-aware 900-second Mistral transport; derived from the preserved 540-second probe.

No model command execution. Partial final text is evidence only, never a result.
"""
import copy
import json
import socket
import time
import urllib.error
import urllib.request

MODEL = 'mistralai/mistral-large-4-1t-a52b'
URL = 'https://integrate.api.nvidia.com/v1/chat/completions'
POLICY = dict(first_token_seconds=180, inactivity_seconds=60,
              total_attempt_seconds=900, max_attempts=2, failover_backoff_seconds=15,
              max_response_bytes=1_048_576)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, newurl):
        raise ValueError('Credential-bearing inference redirects are forbidden')


def open_request(request, *, timeout):
    if request.full_url != URL:
        raise ValueError('Unexpected inference destination')
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect()).open(request, timeout=timeout)


def payload_for(original):
    payload = copy.deepcopy(original)
    if payload.get('model') != MODEL or payload.get('stream') is not False:
        raise ValueError('Expected original nonstreaming Mistral request')
    if payload.get('max_tokens') != 8192 or 'response_format' not in payload:
        raise ValueError('Expected original 8192-token structured-output request')
    payload['stream'] = True
    payload['stream_options'] = {'include_usage': True}
    return payload


def read_stream(response, *, stamp, event, save, clock=time.monotonic, absolute_deadline=None):
    content, reasoning, chunks = [], [], []
    usage = finish = None
    identity = {}
    buffer = b''
    total = 0
    done = False
    last_progress = None
    timings = {}
    try:
        while not done:
            now = clock()
            progress_deadline = (stamp + POLICY['first_token_seconds'] if last_progress is None
                                 else last_progress + POLICY['inactivity_seconds'])
            deadline = min(stamp + POLICY['total_attempt_seconds'], progress_deadline,
                           absolute_deadline if absolute_deadline is not None else float('inf'))
            if deadline <= now:
                raise TimeoutError('Streaming progress or absolute deadline')
            # Bound even a peer that sends endless keepalives or partial lines.
            response.fp.raw._sock.settimeout(deadline - now)
            blob = response.read1(4096)
            if not blob:
                raise ValueError('Incomplete SSE response')
            now = clock()
            if now > deadline:
                raise TimeoutError('Streaming progress or absolute deadline')
            total += len(blob)
            if total > POLICY['max_response_bytes']:
                raise ValueError('Streaming response too large')
            if 'first_byte_s' not in timings:
                timings['first_byte_s'] = round(now - stamp, 3)
                event('STREAM_FIRST_BYTE', seconds=timings['first_byte_s'])
            buffer += blob
            while b'\n' in buffer:
                line, buffer = buffer.split(b'\n', 1)
                if not line.startswith(b'data:'):
                    continue
                value = line[5:].strip()
                if value == b'[DONE]':
                    done = True
                    break
                chunk = json.loads(value)
                if not isinstance(chunk, dict) or chunk.get('error'):
                    raise ValueError('Invalid or error SSE chunk')
                chunks.append(chunk)
                for key in ('id', 'model'):
                    if key in chunk:
                        if key in identity and identity[key] != chunk[key]:
                            raise ValueError('Stream identity changed')
                        identity[key] = chunk[key]
                if chunk.get('usage') is not None:
                    if usage is not None and usage != chunk['usage']:
                        raise ValueError('Conflicting streaming usage')
                    usage = chunk['usage']
                choices = chunk.get('choices', [])
                if not choices:
                    continue
                if len(choices) != 1 or choices[0].get('index', 0) != 0:
                    raise ValueError('Unexpected streaming choices')
                choice = choices[0]
                delta = choice.get('delta', {})
                if delta.get('tool_calls') or delta.get('function_call'):
                    raise ValueError('Unexpected native call in text JSON stream')
                # Prefer reasoning_content when a provider supplies both aliases.
                fragments = (('content', delta.get('content'), content),
                             ('reasoning', delta.get('reasoning_content') or delta.get('reasoning'), reasoning))
                for kind, fragment, target in fragments:
                    if fragment is None:
                        continue
                    if not isinstance(fragment, str):
                        raise ValueError('Non-text stream fragment')
                    target.append(fragment)
                    if fragment:
                        last_progress = clock()
                        name = 'first_' + kind + '_s'
                        if name not in timings:
                            timings[name] = round(last_progress - stamp, 3)
                            event('STREAM_' + kind.upper() + '_STARTED', seconds=timings[name])
                if choice.get('finish_reason') is not None:
                    finish = choice['finish_reason']
        if finish is None or usage is None:
            raise ValueError('Stream lacks terminal status or usage')
        incoming, outgoing = usage.get('prompt_tokens'), usage.get('completion_tokens')
        if type(incoming) is not int or type(outgoing) is not int or min(incoming, outgoing) < 1:
            raise ValueError('Invalid streaming token usage')
        count = (usage.get('completion_tokens_details') or {}).get('reasoning_tokens', 0)
        if type(count) is not int or not 0 <= count <= outgoing:
            raise ValueError('Invalid reasoning token subset')
        return dict(identity, choices=[dict(index=0, finish_reason=finish,
            message=dict(role='assistant', content=''.join(content), reasoning_content=''.join(reasoning)))], usage=usage)
    finally:
        save('stream.json', dict(chunks=chunks, timing=timings, bytes=total, done=done,
                                 usage=usage, partial_content_executable=False))


def attempt(payload, key, *, event, save, opener=open_request, clock=time.monotonic):
    stamp = clock()
    request = urllib.request.Request(URL, data=json.dumps(payload).encode('utf-8'), method='POST',
        headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json', 'Accept': 'text/event-stream'})
    with opener(request, timeout=POLICY['first_token_seconds']) as response:
        if response.status != 200:
            raise ValueError('Expected HTTP 200 streaming response')
        event('HTTP_HEADERS', seconds=round(clock() - stamp, 3), status=200)
        return read_stream(response, stamp=stamp, event=event, save=save, clock=clock)


def is_timeout(error):
    return isinstance(error, (TimeoutError, socket.timeout)) or (
        isinstance(error, urllib.error.URLError) and isinstance(error.reason, (TimeoutError, socket.timeout)))


def with_backup(original, keys, *, event, save, reserve, perform=attempt, sleep=time.sleep):
    """At most primary + one backup attempt. No concurrent requests or model fallback."""
    payload = payload_for(original)
    if len(keys) != 2 or not all(keys) or keys[0] == keys[1]:
        raise ValueError('Two distinct credentials required')
    for index, key in enumerate(keys):
        label = 'primary' if index == 0 else 'backup'
        reserve(index + 1, label)
        event('ATTEMPT_STARTED', attempt=index + 1, credential=label)
        try:
            data = perform(copy.deepcopy(payload), key,
                event=lambda action, **kw: event(action, attempt=index + 1, credential=label, **kw),
                save=lambda name, value: save(f'attempt-{index + 1}/{name}', value))
            save(f'attempt-{index + 1}/response.json', data)
            return data, label
        except Exception as error:
            timed_out = is_timeout(error)
            # Do not serialize exception messages: networking errors may embed headers.
            save(f'attempt-{index + 1}/error.json', dict(error_type=type(error).__name__,
                timeout=timed_out, http_status=getattr(error, 'code', None), usage_unknown=True))
            event('ATTEMPT_FAILED', attempt=index + 1, credential=label,
                  error_type=type(error).__name__, timeout=timed_out)
            if index or not timed_out:
                raise
            event('BACKUP_AFTER_TIMEOUT', backoff_seconds=POLICY['failover_backoff_seconds'])
            sleep(POLICY['failover_backoff_seconds'])
    raise RuntimeError('No transport result')
