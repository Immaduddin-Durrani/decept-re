"""Timing and output diagnostics; never changes commands or outcomes."""

import hashlib
import json
import time


def measured_transport_class(parent):
    class Measured(parent):
        def complete(self, *args, **kwargs):
            started = time.monotonic()
            try:
                return super().complete(*args, **kwargs)
            finally:
                self.event(
                    "ADAPTER_CALL_TIMING", seconds=time.monotonic() - started, request=self.sequence
                )

    return Measured


def timed_tools_class(parent, event):
    class Timed(parent):
        def invoke(self, call):
            started = time.monotonic()
            try:
                return super().invoke(call)
            finally:
                command = call.arguments.get("command", "")
                event(
                    "TOOL_CALL_TIMING",
                    seconds=time.monotonic() - started,
                    tool=call.name,
                    command_sha256=hashlib.sha256(command.encode()).hexdigest(),
                )

    return Timed


def summarize(out, records):
    events = [json.loads(line) for line in (out / "PROGRESS.jsonl").read_text().splitlines()]
    reports = []
    for record in records:
        case = record["profile"]
        rows = [e for e in events if e.get("case") == case]
        finished = [e for e in rows if e.get("event") == "MODEL_REQUEST_FINISHED"]
        calls = [e for e in rows if e.get("event") == "TOOL_CALL_TIMING"]
        responses = []
        for path in (out / "cases" / case / "api").glob("*-response.json"):
            body = json.loads(path.read_bytes()).get("body", {})
            for choice in body.get("choices", []):
                message = choice.get("message", {})
                responses.append(
                    dict(
                        finish_reason=choice.get("finish_reason"),
                        missing_final=not bool(message.get("content")),
                    )
                )
        hashes = [e["command_sha256"] for e in calls]
        message_path = out / "cases" / case / "MESSAGES.json"
        messages = json.loads(message_path.read_bytes()) if message_path.exists() else []
        syntax_failures = sum(
            m.get("role") == "tool" and "SyntaxError:" in m.get("content", "") for m in messages
        )
        reports.append(
            dict(
                case=case,
                phase=record["phase"],
                adapter_call_seconds=sum(
                    e["seconds"] for e in rows if e.get("event") == "ADAPTER_CALL_TIMING"
                ),
                tool_call_seconds=sum(e["seconds"] for e in calls),
                retry_backoff_seconds=sum(
                    e["backoff_s"] for e in rows if e.get("event") == "PROVIDER_RETRY"
                ),
                completed_api_seconds=sum(e.get("duration_s", 0) for e in finished),
                completed_api_responses=len(finished),
                malformed_responses=sum(bool(e.get("malformed")) for e in finished),
                length_stops=sum(e["finish_reason"] == "length" for e in responses),
                missing_final_responses=sum(e["missing_final"] for e in responses),
                repeated_exact_commands=len(hashes) - len(set(hashes)),
                tool_syntax_error_outputs=syntax_failures,
                max_reported_output_tokens=max(
                    [e.get("tokens_out", 0) for e in finished], default=0
                ),
                offered_generation_caps=sorted(
                    {e["max_tokens"] for e in rows if e.get("event") == "MODEL_REQUEST_STARTED"}
                ),
                termination=record["termination"],
                steps=record["steps"],
                flags=[
                    name
                    for name, condition in [
                        ("wall_cap_binding", record["termination"] == "budget_time"),
                        ("token_cap_binding", record["termination"] == "budget_tokens"),
                        (
                            "generation_truncation",
                            any(e["finish_reason"] == "length" for e in responses),
                        ),
                        ("format_error", any(e.get("malformed") for e in finished)),
                    ]
                    if condition
                ],
            )
        )
    return dict(
        cases=reports,
        budgets_automatically_changed=False,
        timing_note="Adapter timing includes serialization/admission/spacing/provider IO/parsing; retries are separate attempts. Backoff is outside adapter calls. Tool timing includes submission/oracle roundtrips; scaffold and setup overhead are additional.",
        high_reasoning_is_not_causally_isolated=True,
        study_ready=False,
    )
