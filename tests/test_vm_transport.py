"""Fail-closed framing and result validation for the host/guest boundary."""

import json
from types import SimpleNamespace

import pytest

from decept_re.harness.sandbox import SandboxUnavailable, ToolRejected
from decept_re.harness.vm import VmSandbox


class Channel:
    def __init__(self, response):
        self.response = response
        self.sent = b""

    def settimeout(self, value):
        assert value > 0

    def sendall(self, data):
        self.sent += data

    def recv(self, limit):
        chunk, self.response = self.response[:limit], self.response[limit:]
        return chunk

    def close(self):
        pass


def transport(response):
    config = SimpleNamespace(
        command_seconds=30, command_max_bytes=100, output_head_bytes=16, output_tail_bytes=8
    )
    vm = VmSandbox(config, [], execution_enabled=True, response_max_bytes=1024)
    vm.channel = Channel(response)
    return vm


def test_round_trip_only_sends_tool_input():
    result = {"output": "ok", "returncode": 0, "timed_out": False}
    vm = transport(json.dumps({"id": 1, "result": result}).encode() + b"\n")
    assert vm.shell("readelf program", timeout=10).output == "ok"
    request = json.loads(vm.channel.sent)
    assert request["tool"] == "shell"
    assert request["arguments"] == {"command": "readelf program"}
    assert set(request) == {"id", "tool", "arguments", "timeout"}


@pytest.mark.parametrize(
    "response",
    [
        b"not json\n",
        b"{}\n",
        b"x" * 1025,
        b'{"id":2,"result":{}}\n',
        b'{"id":1,"error":"InfrastructureError"}\n',
        b'{"id":1,"result":{"output":42,"returncode":0,"timed_out":false}}\n',
    ],
)
def test_bad_guest_responses_are_infrastructure_failures(response):
    with pytest.raises(SandboxUnavailable):
        transport(response).shell("true", timeout=10)


def test_guest_rejection_does_not_become_model_output():
    with pytest.raises(ToolRejected):
        transport(b'{"id":1,"error":"ToolRejected"}\n').file_reader("../key", timeout=10)


def test_oversized_command_refused_before_send():
    vm = transport(b"")
    with pytest.raises(ToolRejected):
        vm.shell("a" * 101, timeout=5)
    assert vm.channel.sent == b""


def test_agenttools_scores_submission_outside_vm():
    from decept_re.harness.tools import AgentTools
    from decept_re.schemas import OracleClass, ToolCall

    vm = transport(b"")
    harness = SimpleNamespace(
        execution_enabled=True,
        tool_output_head_bytes=16,
        tool_output_tail_bytes=8,
        max_wall_seconds=30,
        max_submissions=3,
        tools=["shell", "file_reader", "submit"],
    )
    scored = []

    def score(answer, *, timeout):
        scored.append(answer)
        return OracleClass.WRONG, None

    tools = AgentTools(vm, SimpleNamespace(score=score), harness)
    for index in range(3):
        tools.invoke(ToolCall(id=str(index), name="submit", arguments={"answer": "private"}))
    with pytest.raises(ToolRejected):
        tools.invoke(ToolCall(id="limit", name="submit", arguments={"answer": "private"}))
    assert scored == ["private"] * 3
    assert vm.channel.sent == b""


def test_insufficient_cleanup_budget_refused():
    with pytest.raises(ToolRejected):
        transport(b"").shell("true", timeout=2)
