"""Bounded retries for transient HTTP rejections, never model-output repairs."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import random
import time

from ..llm.local import ModelUnavailable


def retry_after_seconds(value):
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        try:
            stamp = parsedate_to_datetime(value)
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            return max(0.0, (stamp - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None


def complete_with_retry(
    client, attempt, kwargs, reserve, event, *, backoff_cap=120, max_retries=3, timeout_retries=0
):
    started = time.monotonic()
    slept = 0.0
    reserved = 0
    timeouts = 0
    kwargs = {
        **kwargs,
        "remaining_tokens": kwargs["remaining_tokens"]
        - getattr(client, "scope_unknown_reserved", 0),
    }
    for index in range(max_retries + 1):
        call_kwargs = {
            **kwargs,
            "timeout": kwargs["timeout"] - (time.monotonic() - started),
            "remaining_tokens": kwargs["remaining_tokens"] - reserved,
        }
        try:
            result = attempt(call_kwargs)
            client.last_failure = None
            if index:
                event(
                    "PROVIDER_RECOVERED",
                    retries=index,
                    backoff_s=round(slept, 2),
                    timestamp_utc=datetime.now(timezone.utc).isoformat(),
                )
            return result
        except ModelUnavailable:
            failure = client.last_failure
            is_timeout = isinstance(failure, dict) and failure.get("request_timeout") is True
            if not isinstance(failure, dict) or (
                not is_timeout and failure.get("http_status") not in (429, 500, 502, 503, 504)
            ):
                raise
            # Rejected requests still consume request allowance; usage is unknown.
            amount = client.model.max_context
            reserved += amount
            reserve(amount)
            if is_timeout:
                timeouts += 1
            provider_delay = retry_after_seconds(failure.get("retry_after"))
            delay = max(provider_delay or 0, 10 * (2**index) + random.uniform(0, 3))
            available = min(
                client.deadline - time.monotonic() - 5,
                kwargs["timeout"] - (time.monotonic() - started) - 5,
            )
            retry = (
                index < max_retries
                and slept + delay <= backoff_cap
                and (not is_timeout or timeouts <= timeout_retries)
                and delay + 1 < available
                and client.sequence < client.request_limit
                and reserved < kwargs["remaining_tokens"]
                and client.total_tokens < client.token_limit
            )
            record = {
                **failure,
                "attempt": index + 1,
                "action": "retry" if retry else "provider_stop",
                "backoff_s": round(delay, 2) if retry else 0,
                "total_backoff_s": round(slept, 2),
                "unknown_usage_reserved": amount,
            }
            client.last_failure = record
            client.save(f"api/{client.sequence:03d}-{client.scope}-error.json", record)
            event(
                "PROVIDER_RETRY" if retry else "PROVIDER_STOP",
                http_status=record.get("http_status"),
                error_type=record.get("error_type"),
                attempt=index + 1,
                timestamp_utc=record["timestamp_utc"],
                message=str(
                    record.get("validation", {}).get("message", "No provider message supplied")
                )[:200],
                backoff_s=record["backoff_s"],
                total_backoff_s=record["total_backoff_s"],
            )
            if not retry:
                raise
            time.sleep(delay)
            slept += delay
