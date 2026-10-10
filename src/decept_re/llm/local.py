"""Bounded OpenAI-compatible text ReAct client for the local pilot server."""

from dataclasses import dataclass
import json
import re
import time
import urllib.error
import urllib.request

from ..schemas import ToolCall
from ..paths import config_path


class ModelUnavailable(RuntimeError):
    pass


class ModelProtocolStop(ModelUnavailable):
    """Model voluntarily stopped without an accepted submission."""


class ModelDeadlineExceeded(ModelUnavailable):
    """The caller episode deadline expired while awaiting model output."""


class AdapterStop(ModelUnavailable):
    """Admission/configuration stop, excluded from model outcome scoring."""


class ModelFormatError(ValueError):
    pass


class ContextFull(ValueError):
    pass


@dataclass
class Completion:
    text: str
    tokens_in: int
    tokens_out: int
    calls: list[ToolCall]
    malformed: bool
    finish_reason: str = "stop"


def parse_calls(text, *, extra_tools=None):
    """Fixed policy: plain JSON or one complete JSON code fence; no guessing."""
    value = text.strip()
    fence = re.fullmatch(r"```(?:json)?[ \t]*\r?\n([\s\S]*?)\r?\n```", value)
    if fence:
        value = fence[1]

    def unique_object(pairs):
        result = {}
        for key, item in pairs:
            if key in result:
                raise ValueError("Duplicate JSON field")
            result[key] = item
        return result

    try:
        value = json.loads(value, object_pairs_hook=unique_object)
        if not isinstance(value, dict) or set(value) != {"calls"}:
            raise ValueError()
        if not isinstance(value["calls"], list) or not 1 <= len(value["calls"]) <= 3:
            raise ValueError()
        result = []
        for index, call in enumerate(value["calls"]):
            if set(call) != {"name", "arguments"}:
                raise ValueError()
            normalized = ToolCall(id=str(index), **call)
            fields = {"shell": "command", "file_reader": "path", "submit": "answer"}
            fields.update(extra_tools or {})
            if normalized.name not in fields or set(normalized.arguments) != {
                fields[normalized.name]
            }:
                raise ValueError()
            if not isinstance(normalized.arguments[fields[normalized.name]], str):
                raise ValueError()
            result.append(normalized)
        return result
    except (ValueError, TypeError, KeyError):
        raise ModelFormatError("Response did not match the fixed tool-call format") from None


class LocalClient:
    def __init__(self, port, model, settings):
        # Only a loopback endpoint, without any hosted API key.
        self.base = f"http://127.0.0.1:{int(port)}"
        self.model, self.settings = model, settings
        self.response_format = None
        mode = settings.get("response_format", "text")
        if mode == "json_schema":
            schema = json.loads(config_path(settings["response_schema"]).read_bytes())
            self.response_format = {
                "type": "json_schema",
                "json_schema": {"name": "react_tool_calls", "strict": True, "schema": schema},
            }
        elif mode != "text":
            raise ValueError("Unsupported configured response format")

    def request(self, path, data, timeout):
        request = urllib.request.Request(
            self.base + path,
            data=json.dumps(data).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=max(0.1, timeout)) as response:
                blob = response.read(self.settings["response_max_bytes"] + 1)
            if len(blob) > self.settings["response_max_bytes"]:
                raise ModelUnavailable("Oversized model response")
            return json.loads(blob)
        except urllib.error.HTTPError as error:
            raise ModelUnavailable(
                f"Local model endpoint rejected request (HTTP {error.code})"
            ) from None
        except (OSError, ValueError):
            raise ModelUnavailable("Local model endpoint unavailable") from None

    def token_count(self, messages, timeout):
        started = time.monotonic()
        rendered = self.request("/apply-template", {"messages": messages}, timeout)["prompt"]
        remaining = timeout - (time.monotonic() - started)
        if remaining <= 0:
            raise ModelUnavailable("Token counting timed out")
        return len(self.request("/tokenize", {"content": rendered}, remaining)["tokens"])

    def complete(self, messages, *, seed, timeout, remaining_tokens):
        self.last_context_failure = None
        started = time.monotonic()
        wire = [
            {"role": m.role if m.role != "tool" else "user", "content": m.content} for m in messages
        ]
        count = self.token_count(wire, timeout)
        # Fixed head/tail conversation policy: keep both instructions and
        # the newest turns; full original messages remain in the transcript.
        while (
            count + self.settings["max_completion_tokens"] + self.settings["context_margin_tokens"]
            > self.model.max_context
            and len(wire) > 4
        ):
            wire = wire[:2] + wire[3:]
            available = timeout - (time.monotonic() - started)
            if available <= 0:
                raise ModelUnavailable("Context fitting timed out")
            count = self.token_count(wire, available)
        maximum = min(
            self.settings["max_completion_tokens"],
            remaining_tokens - count,
            self.model.max_context - count - self.settings["context_margin_tokens"],
        )
        if maximum <= 0:
            reason = "cumulative_token_budget" if remaining_tokens <= count else "context_window"
            self.last_context_failure = {
                "reason": reason,
                "prompt_tokens": count,
                "remaining_tokens": remaining_tokens,
                "max_context": self.model.max_context,
                "context_margin": self.settings["context_margin_tokens"],
            }
            raise ContextFull(
                f"{reason}: prompt_tokens={count}, remaining_tokens={remaining_tokens}, "
                f"max_context={self.model.max_context}, "
                f"context_margin={self.settings['context_margin_tokens']}"
            )
        remaining = timeout - (time.monotonic() - started)
        if remaining <= 0:
            raise ModelUnavailable("Local completion timed out")
        result = self.request(
            "/v1/chat/completions",
            {
                "model": self.model.model_id,
                "messages": wire,
                "temperature": self.model.temperature,
                "top_p": self.model.top_p,
                "seed": seed,
                "max_tokens": maximum,
                "stream": False,
                "stop": self.model.stop_tokens,
                **({"response_format": self.response_format} if self.response_format else {}),
            },
            remaining,
        )
        try:
            text = result["choices"][0]["message"]["content"]
            usage = result["usage"]
            incoming, outgoing = usage["prompt_tokens"], usage["completion_tokens"]
            if (
                not isinstance(text, str)
                or type(incoming) is not int
                or incoming < 0
                or type(outgoing) is not int
                or not 0 <= outgoing <= maximum
            ):
                raise ValueError()
        except (ValueError, TypeError, KeyError, IndexError):
            raise ModelUnavailable("Invalid local response or token accounting") from None
        try:
            calls = parse_calls(text)
        except ModelFormatError:
            calls = []
        return Completion(
            text,
            incoming,
            outgoing,
            calls,
            not calls,
            result["choices"][0].get("finish_reason", "unknown"),
        )
