"""Regression evidence from e511dbc41376 and the uniform generation contract."""

import json

import pytest

from decept_re.llm.local import LocalClient, ModelFormatError, parse_calls
from decept_re.orchestration.pilot import read_settings
from decept_re.schemas import Message
from test_real_pilot import configuration


@pytest.mark.parametrize(
    "text",
    [
        '{"calls":[{"name":"shell","arguments":{"command":"printf probe"}}]',
        '```json\n{"calls":[{"name":"shell","arguments":{"command":"printf done"}}]\n```',
        '{"calls":[{"name":"submit","arguments":{"answer":"unterminated',
        '{"calls":[{"name":"submit","name":"shell","arguments":{"command":"x"}}]}',
        '{"calls":[{"name":"shell","arguments":{"command":"x","command":"y"}}]}',
        '{"calls":[{"name":"shell","arguments":{"command":"x"},"extra":true}]}',
        '{"calls":[{"name":"upload","arguments":{"command":"x"}}]}',
        '{"calls":[]}',
        '{"calls":[{"name":"shell","arguments":{"command":7}}]}',
    ],
)
def test_malformed_or_ambiguous_calls_are_never_guessed(text):
    with pytest.raises(ModelFormatError):
        parse_calls(text)


@pytest.mark.parametrize("fence", ["json\n", "json\r\n", "\n"])
def test_complete_fences_and_escaped_arguments_keep_original_values(fence):
    command = 'printf "quoted"\n# backslash \\ and braces {}'
    valid = json.dumps({"calls": [{"name": "shell", "arguments": {"command": command}}]})
    calls = parse_calls("```" + fence + valid + "\n```")
    assert calls[0].arguments["command"] == command


@pytest.mark.parametrize(
    "tool,field", [("shell", "command"), ("file_reader", "path"), ("submit", "answer")]
)
def test_every_local_completion_requests_same_schema_and_preserves_caps(monkeypatch, tool, field):
    config = configuration()
    settings = read_settings()["client"]
    client = LocalClient(18080, config.model, settings)
    monkeypatch.setattr(client, "token_count", lambda *a: 12)
    requests = []
    text = json.dumps({"calls": [{"name": tool, "arguments": {field: "value"}}]})

    def request(path, data, timeout):
        requests.append(data)
        return {
            "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 20},
        }

    monkeypatch.setattr(client, "request", request)
    result = client.complete(
        [Message(role="user", content="test")], seed=455, timeout=10, remaining_tokens=100
    )
    assert result.calls[0].name == tool and not result.malformed
    payload = requests[0]
    assert payload["max_tokens"] == 88
    assert payload["stop"] == config.model.stop_tokens
    assert payload["response_format"]["type"] == "json_schema"
    schema = payload["response_format"]["json_schema"]["schema"]
    assert schema["additionalProperties"] is False
    array = schema["properties"]["calls"]
    assert (array["minItems"], array["maxItems"]) == (1, 3)
    options = array["items"]["oneOf"]
    assert {option["properties"]["name"]["const"] for option in options} == {
        "shell",
        "file_reader",
        "submit",
    }


def test_unknown_format_never_silently_falls_back():
    with pytest.raises(ValueError, match="Unsupported"):
        LocalClient(18080, configuration().model, {"response_format": "unknown"})
