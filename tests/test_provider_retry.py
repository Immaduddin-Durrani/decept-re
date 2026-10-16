from types import SimpleNamespace

import pytest

from decept_re.kaggle import provider_retry as retry
from decept_re.llm.local import ModelDeadlineExceeded, ModelUnavailable


def test_prior_unknown_reserve_is_already_deducted_by_agent(monkeypatch):
    client, fail, clock, events, reserves = setup(monkeypatch)
    client.scope_unknown_reserved = 16384
    admitted = []

    def attempt(kwargs):
        admitted.append(kwargs['remaining_tokens'])
        if len(admitted) == 1:
            fail(kwargs)
        return 'ok'

    retry.complete_with_retry(client, attempt, {'timeout': 600, 'remaining_tokens': 181024},
                              reserves.append, lambda *a, **k: None)
    assert admitted == [181024, 165024]


def test_episode_deadline_reserves_unknown_usage_without_retry(monkeypatch):
    client, _, clock, events, reserves = setup(monkeypatch)
    client.scope_unknown_reserved = 0

    def attempt(kwargs):
        client.sequence += 1
        client.last_failure = 'episode_deadline_timeout'
        raise ModelDeadlineExceeded('episode_deadline_timeout')

    with pytest.raises(ModelDeadlineExceeded):
        retry.complete_with_retry(client, attempt, {'timeout': 101, 'remaining_tokens': 181024},
                                  reserves.append, lambda *a, **k: events.append((a, k)))
    assert reserves == [16000] and client.sequence == 1 and clock[0] == 0
    assert client.last_failure['action'] == 'provider_stop'
    assert client.last_failure['stop_class'] == 'budget_time'


def test_agent_budget_feedback_retry_and_next_turn_use_the_same_net_allowance(monkeypatch):
    import json
    from decept_re.kaggle.scaffold_context import ScaffoldContext
    from decept_re.harness.agent import episode
    from decept_re.llm.local import Completion
    from decept_re.schemas import OracleClass, ToolCall
    from test_real_pilot import configuration, cell, fake_sandbox

    client, fail, clock, events, reserves = setup(monkeypatch)
    config = configuration()
    config = config.model_copy(update={'harness': config.harness.model_copy(update={
        'max_tokens': 200000, 'max_wall_seconds': 600.0})})
    sandbox = fake_sandbox(config)
    client.scope_unknown_reserved = 0
    client.max_generation = 4096
    admitted, snapshots = [], []

    def reserve(amount):
        client.scope_unknown_reserved += amount
        reserves.append(amount)

    def complete(messages, **kwargs):
        snapshots.append(json.loads(messages[2].content.split('): ', 1)[1]))

        def attempt(call_kwargs):
            admitted.append(call_kwargs['remaining_tokens'])
            if len(admitted) == 1:
                fail(call_kwargs)
            client.sequence += 1
            client.total_tokens += 20
            call = (ToolCall(id='0', name='shell', arguments={'command': 'readelf -h program'})
                    if len(admitted) == 2 else ToolCall(id='0', name='submit', arguments={'answer': 'candidate'}))
            return Completion('command', 10, 10, [call], False)

        return retry.complete_with_retry(client, attempt, kwargs, reserve, lambda *a, **k: None)

    client.complete = complete
    hook = ScaffoldContext(dict(notes=False, budgets=True, notes_max_bytes=4096,
        notes_max_tokens=512, notes_read_seconds=5), config.harness, sandbox, None,
        lambda *a: None, lambda *a, **k: None)
    row, _ = episode(cell(config), config, sandbox,
        SimpleNamespace(score=lambda *a, **k: (OracleClass.CORRECT, None)), client,
        git_sha='a'*40, provenance={}, checkpoint=lambda cp: None, request_context=hook)
    assert admitted == [200000, 184000, 183980]
    assert [s['cumulative_tokens_remaining_after_reserve'] for s in snapshots] == [200000, 183980]
    assert [s['unknown_usage_reserved'] for s in snapshots] == [0, 16000]
    assert row.tokens_in + row.tokens_out == 40 and sum(reserves) == 16000


def setup(monkeypatch, status=503):
    clock = [0.0]
    monkeypatch.setattr(retry.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(
        retry.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds)
    )
    monkeypatch.setattr(retry.random, "uniform", lambda *args: 0)
    client = SimpleNamespace(
        last_failure=None,
        model=SimpleNamespace(max_context=16000),
        deadline=1000,
        sequence=0,
        request_limit=100,
        total_tokens=0,
        token_limit=500000,
        save=lambda *args: None,
        scope="probes",
    )
    events, reserves = [], []

    def fail(kwargs):
        client.sequence += 1
        client.last_failure = {
            "http_status": status,
            "retry_after": None,
            "timestamp_utc": "2026-10-10T00:00:00+00:00",
        }
        raise ModelUnavailable("provider failure")

    return client, fail, clock, events, reserves


def test_retry_cap_and_attempts(monkeypatch):
    client, fail, clock, events, reserves = setup(monkeypatch)
    with pytest.raises(ModelUnavailable):
        retry.complete_with_retry(
            client,
            fail,
            {"timeout": 600, "remaining_tokens": 200000},
            reserves.append,
            lambda *a, **k: events.append((a, k)),
        )
    assert client.sequence == 4 and clock[0] == 70
    assert len(events) == 4 and sum(reserves) == 64000
    assert client.last_failure["action"] == "provider_stop"


def test_success_clears_failure_and_preserves_same_call(monkeypatch):
    client, fail, clock, events, reserves = setup(monkeypatch)
    calls = []

    def attempt(kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            fail(kwargs)
        return "ok"

    assert (
        retry.complete_with_retry(
            client,
            attempt,
            {"timeout": 600, "remaining_tokens": 200000},
            reserves.append,
            lambda *a, **k: events.append(a),
        )
        == "ok"
    )
    assert client.last_failure is None
    assert calls[1] == {"timeout": 590, "remaining_tokens": 184000}


@pytest.mark.parametrize("status", [400, 401, 403])
def test_no_retry_nontransient(monkeypatch, status):
    client, fail, clock, events, reserves = setup(monkeypatch, status)
    with pytest.raises(ModelUnavailable):
        retry.complete_with_retry(
            client,
            fail,
            {"timeout": 600, "remaining_tokens": 200000},
            reserves.append,
            lambda *a, **k: events.append(a),
        )
    assert client.sequence == 1 and clock[0] == 0 and reserves == []


def test_retry_after_exceeding_cap_stops_without_early_retry(monkeypatch):
    client, fail, clock, events, reserves = setup(monkeypatch)

    def attempt(kwargs):
        try:
            fail(kwargs)
        finally:
            client.last_failure["retry_after"] = "121"

    with pytest.raises(ModelUnavailable):
        retry.complete_with_retry(
            client,
            attempt,
            {"timeout": 600, "remaining_tokens": 200000},
            reserves.append,
            lambda *a, **k: events.append(a),
        )
    assert client.sequence == 1 and clock[0] == 0


def test_timeout_retried_once_and_deadline_kept(monkeypatch):
    client, fail, clock, events, reserves = setup(monkeypatch)

    def timeout(kwargs):
        client.sequence += 1
        clock[0] += 180
        client.last_failure = {
            "request_timeout": True,
            "error_type": "TimeoutError",
            "timestamp_utc": "2026-10-11T00:00:00+00:00",
        }
        raise ModelUnavailable("timeout")

    with pytest.raises(ModelUnavailable):
        retry.complete_with_retry(
            client,
            timeout,
            {"timeout": 600, "remaining_tokens": 200000},
            reserves.append,
            lambda *a, **k: events.append((a, k)),
            timeout_retries=1,
        )
    assert client.sequence == 2 and clock[0] == 370
    assert sum(reserves) == 32000 and events[-1][0] == ("PROVIDER_STOP",)


@pytest.mark.parametrize("retry_after,expected_wait", [(None, 10), ("45", 45)])
def test_429_recovers_with_exponential_backoff_and_retry_after(
    monkeypatch, retry_after, expected_wait
):
    client, fail, clock, events, reserves = setup(monkeypatch, 429)
    calls = []

    def attempt(kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            try:
                fail(kwargs)
            finally:
                client.last_failure["retry_after"] = retry_after
        return "ok"

    result = retry.complete_with_retry(
        client,
        attempt,
        {"timeout": 600, "remaining_tokens": 200000},
        reserves.append,
        lambda *a, **k: events.append((a, k)),
    )
    assert result == "ok" and clock[0] == expected_wait
    assert events[0][0] == ("PROVIDER_RETRY",)
    assert events[0][1]["http_status"] == 429
    assert events[-1][0] == ("PROVIDER_RECOVERED",)
    assert calls[1]["remaining_tokens"] == 184000


def test_429_stops_at_attempt_cap_and_logs_every_attempt(monkeypatch):
    client, fail, clock, events, reserves = setup(monkeypatch, 429)
    with pytest.raises(ModelUnavailable):
        retry.complete_with_retry(
            client,
            fail,
            {"timeout": 600, "remaining_tokens": 200000},
            reserves.append,
            lambda *a, **k: events.append((a, k)),
        )
    assert client.sequence == 4 and clock[0] == 70
    assert [e[1]["backoff_s"] for e in events] == [10, 20, 40, 0]
    assert events[-1][0] == ("PROVIDER_STOP",)


def test_429_does_not_exceed_two_minute_cap(monkeypatch):
    client, fail, clock, events, reserves = setup(monkeypatch, 429)

    def attempt(kwargs):
        try:
            fail(kwargs)
        finally:
            client.last_failure["retry_after"] = "60"

    with pytest.raises(ModelUnavailable):
        retry.complete_with_retry(
            client,
            attempt,
            {"timeout": 600, "remaining_tokens": 200000},
            reserves.append,
            lambda *a, **k: events.append((a, k)),
        )
    assert clock[0] == 120 and client.sequence == 3


@pytest.mark.parametrize("timeout,retry_after", [(15, None), (600, "121")])
def test_429_respects_deadline_and_provider_delay(monkeypatch, timeout, retry_after):
    client, fail, clock, events, reserves = setup(monkeypatch, 429)

    def attempt(kwargs):
        try:
            fail(kwargs)
        finally:
            client.last_failure["retry_after"] = retry_after

    with pytest.raises(ModelUnavailable):
        retry.complete_with_retry(
            client,
            attempt,
            {"timeout": timeout, "remaining_tokens": 200000},
            reserves.append,
            lambda *a, **k: events.append((a, k)),
        )
    assert clock[0] == 0 and client.sequence == 1
