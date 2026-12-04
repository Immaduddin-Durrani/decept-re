import copy
import json
from types import SimpleNamespace
import urllib.error

import pytest
import mistral_stream_transport as transport
from mistral_stream_probe import redacted


def original():
    return dict(model=transport.MODEL, messages=[dict(role='user', content='unchanged')],
                temperature=0.0, top_p=1, max_tokens=8192, stream=False,
                response_format=dict(type='json_schema', json_schema={'name': 'fixture'}))


def chunk(delta=None, finish=None, usage=None):
    value = dict(id='req1', model=transport.MODEL, choices=[] if usage else [
        dict(index=0, delta=delta or {}, finish_reason=finish)])
    if usage:
        value['usage'] = usage
    return ('data: ' + json.dumps(value) + '\n\n').encode()


USAGE = dict(prompt_tokens=100, completion_tokens=20, completion_tokens_details=dict(reasoning_tokens=15))


class Stream:
    def __init__(self, frames):
        self.frames = iter(frames)
        self.now = 0
        self.timeout = None
        self.fp = SimpleNamespace(raw=SimpleNamespace(_sock=self))

    def settimeout(self, timeout):
        self.timeout = timeout

    def read1(self, size):
        delay, blob = next(self.frames, (0, b''))
        if delay > self.timeout:
            self.now += self.timeout
            raise TimeoutError('fixture stalled')
        self.now += delay
        return blob


def read(frames):
    stream = Stream(frames)
    saved, events = {}, []
    result = transport.read_stream(stream, stamp=0, clock=lambda: stream.now,
        event=lambda action, **kw: events.append((action, kw)), save=lambda n, v: saved.update({n: v}))
    return result, events, saved


def test_payload_changes_only_streaming_and_usage_option():
    before = original()
    result = transport.payload_for(before)
    assert result['stream'] and result['stream_options'] == {'include_usage': True}
    result.pop('stream_options')
    result['stream'] = False
    assert result == before and before['stream'] is False


def test_reasoning_counts_as_progress_and_only_final_content_is_returned_as_final():
    result, events, saved = read([(170, chunk({'reasoning_content': 'thinking'})),
        (50, chunk({'reasoning_content': 'more'})),
        (50, chunk({'content': '{"command":"printf probe",'})),
        (50, chunk({'content': '"reason":"probe"}'}, finish='stop')),
        (1, chunk(usage=USAGE)), (1, b'data: [DONE]\n\n')])
    assert result['choices'][0]['message']['content'] == '{"command":"printf probe","reason":"probe"}'
    assert result['usage'] == USAGE and result['usage']['completion_tokens'] == 20
    assert any(a == 'STREAM_REASONING_STARTED' for a, _ in events)
    assert saved['stream.json']['partial_content_executable'] is False


def test_keepalive_and_empty_role_chunks_do_not_reset_first_token_deadline():
    stream = Stream([(100, b': keepalive\n\n'), (70, chunk({'role': 'assistant', 'content': ''})),
                     (20, chunk({'content': 'too late'}))])
    saved = {}
    with pytest.raises(TimeoutError):
        transport.read_stream(stream, stamp=0, clock=lambda: stream.now, event=lambda *a, **k: None,
                              save=lambda n, v: saved.update({n: v}))
    assert stream.now == 180 and saved['stream.json']['done'] is False


def test_partial_final_followed_by_stall_is_saved_but_never_returned():
    stream = Stream([(1, chunk({'content': '{"command":'})), (61, b': keepalive\n\n')])
    saved = {}
    with pytest.raises(TimeoutError):
        transport.read_stream(stream, stamp=0, clock=lambda: stream.now, event=lambda *a, **k: None,
                              save=lambda n, v: saved.update({n: v}))
    assert stream.now == 61 and saved['stream.json']['chunks']


def test_absolute_cap_stops_continuous_reasoning():
    stream = Stream([(50, chunk({'reasoning_content': 'x'})) for _ in range(12)])
    with pytest.raises(TimeoutError):
        transport.read_stream(stream, stamp=0, clock=lambda: stream.now,
                              event=lambda *a, **k: None, save=lambda *a: None)
    assert stream.now == 540


@pytest.mark.parametrize('ending', [b'data: [DONE]\n\n', b''])
def test_missing_usage_or_incomplete_stream_fails(ending):
    with pytest.raises(ValueError):
        read([(1, chunk({'content': '{}'}, finish='stop')), (1, ending)])


def test_timeout_switches_once_and_preserves_identical_request():
    seen, reserves, sleeps = [], [], []
    before = original()
    def perform(payload, key, **kw):
        seen.append((copy.deepcopy(payload), key))
        if len(seen) == 1:
            raise urllib.error.URLError(TimeoutError('fixture'))
        return dict(usage=USAGE)
    data, used = transport.with_backup(before, ['first-secret', 'second-secret'],
        event=lambda *a, **kw: None, save=lambda *a: None,
        reserve=lambda *a: reserves.append(a), perform=perform, sleep=sleeps.append)
    assert used == 'backup' and len(seen) == 2 and seen[0][0] == seen[1][0]
    assert [key for _, key in seen] == ['first-secret', 'second-secret']
    assert reserves == [(1, 'primary'), (2, 'backup')] and sleeps == [15]
    assert before == original() and data['usage'] == USAGE


def test_two_timeouts_stop_without_third_attempt():
    calls = []
    def perform(*args, **kwargs):
        calls.append(1)
        raise TimeoutError('fixture')
    with pytest.raises(TimeoutError):
        transport.with_backup(original(), ['one', 'two'], event=lambda *a, **k: None,
            save=lambda *a: None, reserve=lambda *a: None, perform=perform, sleep=lambda *a: None)
    assert len(calls) == 2


@pytest.mark.parametrize('error', [ValueError('invalid schema'), urllib.error.HTTPError('https://example.invalid', 429, 'limited', {}, None)])
def test_non_timeout_failure_never_switches_credentials(error):
    calls = []
    def perform(*args, **kwargs):
        calls.append(1)
        raise error
    with pytest.raises(type(error)):
        transport.with_backup(original(), ['one', 'two'], event=lambda *a, **k: None,
            save=lambda *a: None, reserve=lambda *a: None, perform=perform, sleep=lambda *a: None)
    assert len(calls) == 1


def test_saves_redact_both_credentials():
    assert redacted(dict(value='secret-primary secret-backup nvapi-example'),
                    ['secret-primary', 'secret-backup']) == dict(value='[REDACTED] [REDACTED] [REDACTED]')
