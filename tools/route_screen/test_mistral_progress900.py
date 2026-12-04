import copy
import json
from types import SimpleNamespace
import time

import pytest
import candidate_integration as base
from tier1_freeze import CODE_ROOT
base.dependencies(CODE_ROOT)

import mistral_progress900_transport as transport
import mistral_progress900_client as client
import mistral_turn26 as continuation
from test_mistral_stream_transport import Stream, chunk, USAGE


def test_progress_may_continue_beyond540_but_never_beyond900():
    stream = Stream([(50, chunk({'reasoning_content': 'progress'})) for _ in range(20)])
    with pytest.raises(TimeoutError):
        transport.read_stream(stream, stamp=0, clock=lambda: stream.now, event=lambda *a, **kw: None, save=lambda *a: None)
    assert stream.now == 900


def test_remaining_episode_deadline_overrides900():
    stream = Stream([(50, chunk({'reasoning_content': 'progress'})), (50, b': ping\n\n')])
    with pytest.raises(TimeoutError):
        transport.read_stream(stream, stamp=0, absolute_deadline=70, clock=lambda: stream.now,
                              event=lambda *a, **kw: None, save=lambda *a: None)
    assert stream.now == 70


def test_real_raw_client_streams_and_preserves_schema_without_changing_original_modules(monkeypatch):
    import step5_stream_client as original
    from decept_re.schemas import ProjectConfig, Message
    cfg = ProjectConfig.model_validate(continuation.read(continuation.SOURCE / 'episodes' / continuation.OLD_ID / 'EPISODE_CONFIGURATION.json'))
    frames = [(0, chunk({'reasoning_content': 'reason'})),
              (0, chunk({'content': '{"command":"printf probe","reason":"probe"}'}, finish='stop')),
              (0, chunk(usage=USAGE)), (0, b'data: [DONE]\n\n')]
    response = Stream(frames)
    response.status = 200
    response.headers = {}
    response.__class__.__enter__ = lambda self: self
    response.__class__.__exit__ = lambda self, *args: None
    sent = []
    def opener(request, **kw):
        sent.append(json.loads(request.data))
        return response
    monkeypatch.setattr(client, 'open_request', opener)
    raw = client.raw_client_class()
    reader = original.read_stream
    from decept_re.kaggle.paper_protocol import parse_paper, SCHEMA
    c = raw('fixture', cfg.model, lambda *a: None, lambda *a, **kw: None, time.monotonic() + 300,
        counter=lambda wire: 100, schema=SCHEMA, effort='none', max_generation=8192,
        token_limit=100000, request_limit=10, schema_transport='response_format', response_parser=parse_paper,
        reserve_output=True, profile_options=dict(reasoning_policy='optional', omit_fields=['seed','reasoning_effort','reasoning_budget']))
    result = c.complete([Message(role='user', content='fixture')], seed=1, timeout=250, remaining_tokens=100000)
    assert result.tokens_in == 100 and result.tokens_out == 20 and len(result.calls) == 1
    assert sent[0]['stream'] is True and sent[0]['response_format']['json_schema']['schema'] == SCHEMA
    assert original.read_stream is reader and c.request_timeout == 900


def test_failover_keeps_unknown_spending_and_retries_once_only():
    from decept_re.llm.local import ModelUnavailable
    calls = []
    class Parent:
        def complete(self, messages, **kw):
            calls.append((self.key, kw['remaining_tokens']))
            self.scope_unknown_reserved += 20480
            self.last_failure = dict(request_timeout=True)
            raise ModelUnavailable('fixture')
    cls = client.failover_class(Parent, 'backup-fixture', sleep=lambda _: None)
    obj = cls()
    obj.key = 'primary-fixture'
    obj.scope_unknown_reserved = 184320
    obj.deadline = time.monotonic() + 1000
    obj.model = SimpleNamespace(max_context=20480)
    obj.event = lambda *a, **kw: None
    with pytest.raises(ModelUnavailable):
        obj.complete([], seed=1, timeout=900, remaining_tokens=600000)
    assert calls == [('primary-fixture', 600000), ('backup-fixture', 579520)]
    assert obj.key == 'primary-fixture' and obj.scope_unknown_reserved == 225280


def test_resume_keeps_turn25_transcript_and_stops_after_five_more_responses():
    from decept_re.schemas import ProjectConfig, episode_id
    from decept_re.study_v2 import StudyCell
    from decept_re.harness.agent import episode
    old = continuation.read(continuation.SOURCE / 'episodes' / continuation.OLD_ID / 'RESULT_V2.json')
    assignment = copy.deepcopy(old['assignment'])
    assignment['config_hash'] = 'e' * 64
    assignment['episode_id'] = episode_id(assignment['config_hash'], assignment['model_id'], assignment['program_id'],
                                         assignment['variant'], assignment['trial'], assignment['seed'])
    cell = StudyCell.model_validate(assignment)
    cp = continuation.continued_checkpoint(cell, dict(notice=continuation.NOTICE))
    assert cp.step_index == 25 and cp.tokens_in + cp.tokens_out == 231867
    cfg = ProjectConfig.model_validate(continuation.read(continuation.SOURCE / 'episodes' / continuation.OLD_ID / 'EPISODE_CONFIGURATION.json'))
    responses = []
    class Tools:
        def __init__(self, sandbox, oracle, h):
            self.deadline = time.monotonic() + h.max_wall_seconds
            self.submissions = []
    def complete(*a, **kw):
        responses.append(kw)
        return SimpleNamespace(tokens_in=1, tokens_out=1, text='{}', calls=[], malformed=False)
    row, _ = episode(cell.execution_cell(), cfg, SimpleNamespace(cleanup_seconds=5), None,
        SimpleNamespace(complete=complete, scope_unknown_reserved=184320), git_sha=old['execution']['git_sha'], provenance={},
        checkpoint=lambda _: None, resume=cp, prior_wall_s=old['execution']['wall_s'], tool_factory=Tools)
    assert row.steps == 30 and len(responses) == 5
    assert responses[0]['remaining_tokens'] == 683813
    assert row.wall_s >= old['execution']['wall_s'] and row.resumed
