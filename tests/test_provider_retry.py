from types import SimpleNamespace

import pytest

from decept_re.kaggle import provider_retry as retry
from decept_re.llm.local import ModelUnavailable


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
