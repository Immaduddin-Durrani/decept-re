"""Prospective connection retries within the original accounted retry allowance."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import math
import time

POLICY = dict(request_timeout_seconds=360, max_retries=4, timeout_retries=1,
              backoff_seconds=[15, 30, 60, 120], max_total_backoff_seconds=300,
              minimum_request_spacing_seconds=3,
              retry_http_statuses=[429, 500, 502, 503, 504], connection_retries=2,
              retry_connection_types=['RemoteDisconnected','ConnectionResetError','ConnectionAbortedError','BrokenPipeError'])


def retry_after(value):
    try:
        seconds = float(value)
    except (ValueError, TypeError):
        try:
            stamp = parsedate_to_datetime(value)
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            seconds = (stamp - datetime.now(timezone.utc)).total_seconds()
        except (ValueError, TypeError, OverflowError):
            return 0.0
    return max(0.0, seconds) if math.isfinite(seconds) else 0.0


def retry_client_class(accounted, *, clock=time.monotonic, sleep=time.sleep):
    """Wrap OUTSIDE accounted transport so every attempt settles exactly once."""
    class Retrying(accounted):
        def __init__(self, *args, **kwargs):
            # The sealed legacy constructor accepts <=180. Its actual transport
            # already bounds reads by min(request_timeout, episode, batch).
            kwargs['request_timeout'] = 180
            super().__init__(*args, **kwargs)
            self.request_timeout = POLICY['request_timeout_seconds']

        def complete(self, messages, *, seed, timeout, remaining_tokens):
            from decept_re.llm.local import ModelUnavailable

            started = clock()
            scope_before = self.scope_unknown_reserved
            slept = 0.0
            timeouts = connections = 0
            for index in range(POLICY['max_retries'] + 1):
                remaining = min(timeout - (clock() - started), self.deadline - clock() - 5)
                tokens = remaining_tokens - (self.scope_unknown_reserved - scope_before)
                if remaining <= 1 or tokens <= 0:
                    raise ModelUnavailable('Transient retry cannot fit original episode allowance')
                # Do not allow stale HTTP metadata to make an unrelated error retryable.
                self.last_failure = None
                try:
                    result = super().complete(messages, seed=seed, timeout=remaining,
                                              remaining_tokens=tokens)
                    if index:
                        self.event('PROVIDER_RECOVERED', retries=index, backoff_s=slept)
                    return result
                except ModelUnavailable:
                    failure = self.last_failure
                    if not isinstance(failure, dict):
                        raise
                    timed_out = failure.get('request_timeout') is True
                    connection = failure.get('error_type') in POLICY['retry_connection_types'] and not failure.get('http_status') and not timed_out
                    if not timed_out and not connection and failure.get('http_status') not in POLICY['retry_http_statuses']:
                        raise
                    timeouts += int(timed_out)
                    connections += int(connection)
                    if index >= POLICY['max_retries'] or timeouts > POLICY['timeout_retries'] or connections > POLICY['connection_retries']:
                        raise
                    delay = max(POLICY['backoff_seconds'][index], retry_after(failure.get('retry_after')))
                    remaining = min(timeout - (clock() - started), self.deadline - clock() - 5)
                    tokens = remaining_tokens - (self.scope_unknown_reserved - scope_before)
                    if slept + delay > POLICY['max_total_backoff_seconds'] or delay + 6 >= remaining or tokens <= 0:
                        self.event('PROVIDER_STOP', reason='retry_does_not_fit_original_allowance')
                        raise
                    record = dict(attempt=index + 1, http_status=failure.get('http_status'),
                                  timeout=timed_out, connection=connection, error_type=failure.get('error_type'), backoff_s=delay,
                                  total_backoff_s=slept + delay, budgets_reset=False)
                    self.save(f'retry/{self.sequence:03d}-{self.scope}.json', record)
                    self.event('PROVIDER_RETRY', **record)
                    # Short sleeps keep supervision responsive during a long backoff.
                    until = clock() + delay
                    while clock() < until:
                        sleep(min(5, until - clock()))
                    slept += delay
    return Retrying
