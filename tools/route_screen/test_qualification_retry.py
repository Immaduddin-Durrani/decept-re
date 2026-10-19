"""Offline regression checks; fake transport and clocks, no provider calls."""

from pathlib import Path
from types import SimpleNamespace
import sys
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import qualification_pipeline as original
from qualification_retry import POLICY, retry_after, retry_client_class
import qualification_retry_pipeline as continuation

ROOT = Path(__file__).resolve().parents[2]
plan = original.sealed_plan(ROOT / continuation.PREVIOUS / 'PLAN.json')
original.dependencies(Path(plan['code_root']))
from decept_re.llm.local import ModelUnavailable, ModelDeadlineExceeded, AdapterStop  # noqa: E402
from serving_validation import accounted_client_class  # noqa: E402


def setup(failures, *, seconds=600, tokens=200000):
    state = SimpleNamespace(now=0., waits=[], calls=[], saved=[], events=[])
    ledger = dict(requests=0, tokens=0, reasoning=0, unknown_usage_reserved=0)

    class Fake:
        def __init__(self, *args, **kwargs):
            assert kwargs['request_timeout'] == 180
            self.model = SimpleNamespace(max_context=16384, model_id="fake")
            self.scope_unknown_reserved = self.pending_unknown_usage_reserved = 0
            self.sequence = self.total_tokens = self.reasoning_tokens = 0
            self.deadline = 2000
            self.scope = 'fake'
            self.save = lambda name, value: state.saved.append((name, value))
            self.event = lambda name, **kw: state.events.append((name, kw))

        def complete(self, messages, **kwargs):
            state.calls.append(kwargs)
            self.sequence += 1
            index = len(state.calls) - 1
            failure = failures[index] if index < len(failures) else None
            if isinstance(failure, Exception):
                raise failure
            if failure:
                self.last_failure = failure
                state.now += failure.get('elapsed', 0)
                raise ModelUnavailable('temporary error')
            self.total_tokens += 100
            return 'ok'

    def sleep(amount):
        state.waits.append(amount)
        state.now += amount

    accounted = accounted_client_class(Fake, ledger, dict(max_api_tokens=3000000, max_requests=360), lambda: None)
    client = retry_client_class(accounted, clock=lambda: state.now, sleep=sleep)()
    def call():
        return client.complete([], seed=123, timeout=seconds, remaining_tokens=tokens)
    return client, state, ledger, call


def test_exponential_wait_reaches_120_and_accounts_each_attempt_once():
    client, state, ledger, call = setup([dict(http_status=429)] * 4)
    assert call() == 'ok'
    assert client.request_timeout == 300
    assert [kw['backoff_s'] for name, kw in state.events if name == 'PROVIDER_RETRY'] == [15, 30, 60, 120]
    assert sum(state.waits) == 225
    assert ledger == dict(requests=5, tokens=100, reasoning=0, unknown_usage_reserved=4 * 16384)
    assert [x['remaining_tokens'] for x in state.calls] == [200000 - i * 16384 for i in range(5)]
    assert [x['timeout'] for x in state.calls] == [600, 585, 555, 495, 375]


def test_retry_after_and_original_deadline_are_respected():
    _, state, _, call = setup([dict(http_status=429, retry_after='90')])
    assert call() == 'ok'
    assert sum(state.waits) == 90
    _, state, ledger, call = setup([dict(http_status=429, retry_after='90')], seconds=52)
    with pytest.raises(ModelUnavailable):
        call()
    assert not state.waits and ledger['requests'] == 1


@pytest.mark.parametrize('status', [400, 401, 403, 404, 410, 422])
def test_permanent_http_errors_are_not_retried(status):
    _, state, ledger, call = setup([dict(http_status=status)])
    with pytest.raises(ModelUnavailable):
        call()
    assert len(state.calls) == ledger['requests'] == 1
    assert not state.waits


@pytest.mark.parametrize('status', [429, 500, 502, 503, 504])
def test_transient_status_recovers(status):
    _, state, ledger, call = setup([dict(http_status=status)])
    assert call() == 'ok'
    assert ledger['requests'] == 2 and len(state.calls) == 2


def test_timeout_retries_only_once_and_keeps_time_charged():
    _, state, ledger, call = setup([dict(request_timeout=True, elapsed=200)] * 2)
    with pytest.raises(ModelUnavailable):
        call()
    assert ledger['requests'] == 2
    assert state.calls[1]['timeout'] == 385
    assert ledger['unknown_usage_reserved'] == 32768


@pytest.mark.parametrize('error', [ModelDeadlineExceeded('deadline'), AdapterStop('guard')])
def test_deadlines_and_admission_guards_never_retry(error):
    _, state, _, call = setup([error])
    with pytest.raises(type(error)):
        call()
    assert len(state.calls) == 1 and not state.waits


def test_stop_after_four_retries():
    _, state, ledger, call = setup([dict(http_status=429)] * 8)
    with pytest.raises(ModelUnavailable):
        call()
    assert ledger['requests'] == 5 and sum(state.waits) == 225


def test_retry_after_longer_than_wait_cap_is_not_shortened():
    _, state, ledger, call = setup([dict(http_status=429, retry_after='3600')])
    with pytest.raises(ModelUnavailable):
        call()
    assert not state.waits and ledger['requests'] == 1
    assert retry_after('nan') == retry_after('garbage') == 0


def test_actual_checkpoint_read_only_history_and_remaining_budget():
    retained, recovery = continuation.validate_checkpoint(ROOT / continuation.PREVIOUS, plan)
    assert len(retained) == 1 and retained[0]['outcome'] is False
    assert recovery['sequence'] == 4 and recovery['unknown_usage_reserved'] == 16384
    assert 51 < 600 - recovery['prior_wall_s'] < 53
    assert recovery['reasoning_tokens'] > 0


def test_unchanged_original_caps_and_retry_policy():
    assert plan['limits']['max_requests'] == 360
    assert plan['limits']['max_api_tokens'] == 3000000
    assert plan['config']['budget_seconds'] == 27000
    assert POLICY['minimum_request_spacing_seconds'] == 3


def test_continuation_rejects_changed_allowance(tmp_path):
    original.SAVE(tmp_path / 'ALLOWANCE.json', dict(changed=True))
    candidate = dict(continuation=dict(previous=str(tmp_path), original_allowance={},
                     allowance_sha256='bad', charged_s=1508))
    with pytest.raises(ValueError, match='allowance changed'):
        continuation.reviewed_continuation(candidate, tmp_path, tmp_path)


def test_existing_unknown_scope_is_not_charged_twice_on_next_turn():
    client, state, ledger, _ = setup([dict(http_status=429)])
    client.scope_unknown_reserved = 16384
    assert client.complete([], seed=123, timeout=600, remaining_tokens=180000) == 'ok'
    assert [x['remaining_tokens'] for x in state.calls] == [180000, 180000-16384]
    assert ledger['unknown_usage_reserved'] == 16384
