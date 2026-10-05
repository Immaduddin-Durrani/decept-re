"""Offline policy/dispatch tests; live S4 has its own Linux CLI."""

from dataclasses import replace
import hashlib
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from decept_re.harness.runtime import verify_runtime
from decept_re.harness.sandbox import (
    BoundedOutput,
    LinuxSandbox,
    SandboxConfig,
    SandboxUnavailable,
    ToolRejected,
    ToolResult,
)
from decept_re.harness.tools import AgentTools
from decept_re.schemas import OracleClass, ToolCall


@pytest.fixture
def config():
    return SandboxConfig.load("configs/sandbox/linux.json")


def test_fail_closed_on_mac(config, tmp_path):
    with patch("decept_re.harness.sandbox.platform.system", return_value="Darwin"):
        with pytest.raises(SandboxUnavailable):
            with LinuxSandbox(config, tmp_path / "program", execution_enabled=True):
                pytest.fail("Sandbox was enabled")


def test_missing_runtime_fails_before_process(config, tmp_path):
    config = replace(config, runtime_root=str(tmp_path / "missing"))
    with patch("decept_re.harness.sandbox.platform.system", return_value="Linux"):
        with pytest.raises(SandboxUnavailable):
            with LinuxSandbox(config, tmp_path / "program", execution_enabled=True):
                pass


@pytest.mark.parametrize("value", [0, -1, float("nan"), float("inf"), True])
def test_invalid_caps(config, value):
    with pytest.raises(ValueError):
        replace(config, command_seconds=value)


def test_static_policy_cannot_enable_executors(config):
    for tools in ({"sh": []}, {"objdump": ["--plugin"]}, {"gdb": []}):
        with pytest.raises(ValueError):
            replace(config, static_tools=tools)


@pytest.mark.parametrize("head,tail", [(0, 0), (0, 4), (4, 0), (3, 4), (30, 40)])
def test_bounded_output_matches_fixed_head_tail(head, tail):
    blob = b"abcdefghijklmnopqrstuvwxyz"
    output = BoundedOutput(head, tail)
    for i in range(0, len(blob), 2):
        output.feed(blob[i : i + 2])
    expected = (
        blob
        if len(blob) <= head + tail
        else blob[:head] + b"\n[truncated]\n" + (blob[-tail:] if tail else b"")
    )
    assert output.text() == expected.decode()
    assert len(output.head) <= head and len(output.tail) <= tail


def test_command_boundary(config, tmp_path):
    agent = LinuxSandbox(config, tmp_path / "binary", execution_enabled=False)
    agent.work = tmp_path
    command = agent.command(["/usr/bin/strings", "/work/program"])
    assert "--unshare-all" in command
    assert "--clearenv" in command
    assert "--cap-drop" in command
    assert "--bind" not in command
    assert command.count("--ro-bind") == 2
    assert str(tmp_path) in command
    assert "/etc" not in command and "/home" not in command


@pytest.mark.parametrize(
    "command",
    [
        "./program",
        "sh program",
        "gdb program",
        "strace program",
        "ld.so program",
        "objdump --plugin=program program",
        "objdump -d /etc/passwd",
        "strings program; ./program",
        "strings $(./program) program",
        "nm ../program",
        "objdump -d program > output",
        "strings @program program",
        "strings -n 2 program",
    ],
)
def test_static_rejects_execution_and_argument_injection(config, tmp_path, command):
    agent = LinuxSandbox(config, tmp_path / "binary", execution_enabled=False)
    with patch.object(agent, "_run") as run:
        with pytest.raises(ToolRejected):
            agent.shell(command, timeout=1)
        run.assert_not_called()


def test_static_runs_exact_inspection_argv(config, tmp_path):
    agent = LinuxSandbox(config, tmp_path / "binary", execution_enabled=False)
    with patch.object(agent, "_run", return_value=ToolResult("", 0)) as run:
        agent.shell("objdump -d program", timeout=1)
        run.assert_called_once_with(["/usr/bin/objdump", "-d", "/work/program"], 1)


def test_reader_never_reads_host_symlink(config, tmp_path):
    (tmp_path / "link").symlink_to("/etc/passwd")
    agent = LinuxSandbox(config, tmp_path / "binary", execution_enabled=True)
    with patch.object(agent, "_run", return_value=ToolResult("", 1)) as run:
        agent.file_reader("link", timeout=1)
        run.assert_called_once_with(["/bin/cat", "--", "/work/link"], 1)
        for path in ("/etc/passwd", "../oracle", "a/../oracle", "", "a\\b"):
            with pytest.raises(ToolRejected):
                agent.file_reader(path, timeout=1)


def test_runtime_integrity(config, tmp_path):
    tool = tmp_path / "bin/tool"
    tool.parent.mkdir()
    tool.write_bytes(b"trusted")
    manifest = {"schema_version": 1, "files": {"bin/tool": hashlib.sha256(b"trusted").hexdigest()}}
    (tmp_path / "SANDBOX_RUNTIME.json").write_text(json.dumps(manifest))
    assert verify_runtime(tmp_path) == manifest
    tool.write_bytes(b"modified")
    with pytest.raises(SandboxUnavailable):
        verify_runtime(tmp_path)
    tool.write_bytes(b"trusted")
    (tmp_path / ".env").write_text("private")
    with pytest.raises(SandboxUnavailable):
        verify_runtime(tmp_path)


def test_runtime_rejects_symlinks(tmp_path):
    (tmp_path / "escape").symlink_to("/etc/passwd")
    (tmp_path / "SANDBOX_RUNTIME.json").write_text(json.dumps({"schema_version": 1, "files": {}}))
    with pytest.raises(SandboxUnavailable):
        verify_runtime(tmp_path)


def tool_setup(config, tmp_path, oracle):
    sandbox = LinuxSandbox(config, tmp_path / "binary", execution_enabled=True)
    harness = SimpleNamespace(
        execution_enabled=True,
        tool_output_head_bytes=config.output_head_bytes,
        tool_output_tail_bytes=config.output_tail_bytes,
        max_wall_seconds=30,
        max_submissions=3,
        tools=["shell", "file_reader", "submit"],
    )
    return sandbox, harness, AgentTools(sandbox, oracle, harness)


def test_submit_private_oracle_and_limit(config, tmp_path):
    oracle = SimpleNamespace(score=lambda answer, timeout: (OracleClass.WRONG, None))
    sandbox, _, tools = tool_setup(config, tmp_path, oracle)
    with patch.object(sandbox, "_run") as run:
        for i in range(3):
            tools.invoke(ToolCall(id=str(i), name="submit", arguments={"answer": "wrong"}))
        with pytest.raises(ToolRejected):
            tools.invoke(ToolCall(id="4", name="submit", arguments={"answer": "wrong"}))
        run.assert_not_called()
    assert len(tools.submissions) == 3


def test_mode_and_truncation_must_match(config, tmp_path):
    oracle = SimpleNamespace()
    sandbox, harness, _ = tool_setup(config, tmp_path, oracle)
    harness.execution_enabled = False
    with pytest.raises(ValueError):
        AgentTools(sandbox, oracle, harness)
    harness.execution_enabled = True
    harness.tool_output_head_bytes += 1
    with pytest.raises(ValueError):
        AgentTools(sandbox, oracle, harness)


def test_episode_deadline(config, tmp_path):
    _, _, tools = tool_setup(config, tmp_path, SimpleNamespace())
    tools.deadline = 0
    with pytest.raises(ToolRejected):
        tools.invoke(ToolCall(id="1", name="shell", arguments={"command": "pwd"}))


def test_subprocess_output_flood_and_timeout_are_bounded(config, tmp_path):
    import sys

    agent = LinuxSandbox(config, tmp_path / "binary", execution_enabled=True)
    # Exercise transport/cleanup with a local child, without claiming OS isolation.
    script = "import os;\nwhile True: os.write(1, b'x' * 65536)"
    with patch.object(
        agent,
        "command",
        side_effect=lambda argv, info_fd: [
            sys.executable,
            "-c",
            f"import os; os.write({info_fd}, b'{{\"child-pid\":1}}'); " + script,
        ],
    ):
        result = agent._run(["ignored"], 0.2)
    assert result.timed_out
    assert len(result.output.encode()) <= config.output_head_bytes + config.output_tail_bytes + 30
    assert "[truncated]" in result.output


def test_subprocess_environment_is_scrubbed(config, tmp_path, monkeypatch):
    import sys

    monkeypatch.setenv("S4_PRIVATE_SENTINEL", "private")
    agent = LinuxSandbox(config, tmp_path / "binary", execution_enabled=True)
    command = [sys.executable, "-c", "import os; print(os.getenv('S4_PRIVATE_SENTINEL', 'clean'))"]
    with patch.object(
        agent,
        "command",
        side_effect=lambda argv, info_fd: [
            *command[:2],
            f"import os; os.write({info_fd}, b'{{\"child-pid\":1}}'); " + command[2],
        ],
    ):
        result = agent._run(["ignored"], 2)
    assert result.output == "clean\n"


def test_namespace_probe_failure_cleans_episode(config, tmp_path):
    binary = tmp_path / "variant"
    binary.write_bytes(b"fixture")
    config = replace(
        config, runtime_root=str(tmp_path), bubblewrap=str(binary), prlimit=str(binary)
    )
    with (
        patch("decept_re.harness.sandbox.platform.system", return_value="Linux"),
        patch(
            "decept_re.harness.runtime.verify_runtime",
            return_value={
                "files": {
                    "bin/sh": "",
                    "bin/cat": "",
                    **{f"usr/bin/{tool}": "" for tool in config.static_tools},
                }
            },
        ),
        patch("decept_re.harness.sandbox.os.access", return_value=True),
        patch.object(LinuxSandbox, "_run", return_value=ToolResult("unavailable", 1)),
    ):
        agent = LinuxSandbox(config, binary, execution_enabled=True)
        with pytest.raises(SandboxUnavailable):
            agent.__enter__()
        assert agent.work is None


def test_submission_infrastructure_failure_is_not_recorded(config, tmp_path):
    from decept_re.oracle.runner import OracleError

    def failed(*args, **kwargs):
        raise OracleError("Unavailable")

    _, _, tools = tool_setup(config, tmp_path, SimpleNamespace(score=failed))
    with pytest.raises(OracleError):
        tools.invoke(ToolCall(id="1", name="submit", arguments={"answer": "test"}))
    assert tools.submissions == []


def test_runtime_builder_deduplicates_read_only_dependencies(config, tmp_path):
    from decept_re.harness.runtime import build_runtime

    config = replace(
        config, runtime_root=str(tmp_path / "runtime"), static_tools={"strings": ["-a"]}
    )
    inspected = SimpleNamespace(returncode=0, stdout="/bin/sh (0x0)\n", stderr="")
    with (
        patch("decept_re.harness.runtime.platform.system", return_value="Linux"),
        patch("decept_re.harness.runtime.subprocess.run", return_value=inspected),
    ):
        root = build_runtime(config, [])
    assert "bin/sh" in verify_runtime(root)["files"]
    with patch("decept_re.harness.runtime.platform.system", return_value="Linux"):
        with pytest.raises(ValueError):
            build_runtime(config, [])


def test_whitespace_commands_are_rejected(config, tmp_path):
    sandbox = LinuxSandbox(config, tmp_path / "binary", execution_enabled=False)
    with pytest.raises(ToolRejected):
        sandbox.shell("   \t", timeout=1)


def test_failed_namespace_start_is_infrastructure_error(config, tmp_path):
    import sys

    sandbox = LinuxSandbox(config, tmp_path / "binary", execution_enabled=False)
    with patch.object(
        sandbox, "command", return_value=[sys.executable, "-c", "raise SystemExit(1)"]
    ):
        with pytest.raises(SandboxUnavailable):
            sandbox._run(["ignored"], 1)


def test_launcher_failure_reports_reason_without_unrelated_output(config, tmp_path):
    import sys

    sandbox = LinuxSandbox(config, tmp_path / "binary", execution_enabled=False)
    script = "import sys; print('bwrap: Creating new namespace failed: Operation not permitted', file=sys.stderr); print('unrelated private output'); sys.exit(1)"
    with patch.object(sandbox, "command", return_value=[sys.executable, "-c", script]):
        with pytest.raises(SandboxUnavailable) as caught:
            sandbox._run(["ignored"], 1)
    diagnostic = caught.value.diagnostics
    assert diagnostic["returncode"] == 1
    assert "Operation not permitted" in diagnostic["launcher_stderr"]
    assert "unrelated" not in diagnostic["launcher_stderr"]


def test_startup_diagnostics_redact_credentials_and_paths(config, tmp_path):
    sandbox = LinuxSandbox(config, tmp_path / "binary", execution_enabled=False)
    sandbox.work = tmp_path
    fake_key = "nvapi-" + "x" * 24
    blob = f"bwrap: {tmp_path} {config.runtime_root} token=private {fake_key}\nother output"
    diagnostic = sandbox.startup_diagnostics(blob, 1)["launcher_stderr"]
    assert str(tmp_path) not in diagnostic
    assert config.runtime_root not in diagnostic
    assert fake_key not in diagnostic
    assert "private" not in diagnostic
    assert "other output" not in diagnostic


def test_s4_failure_report_preserves_startup_diagnostics(tmp_path):
    from decept_re.harness import smoke

    report = tmp_path / "S4.json"
    error = SandboxUnavailable(
        "Sandbox setup failed before tool execution.",
        diagnostics={
            "stage": "sandbox_startup",
            "returncode": 1,
            "timed_out": False,
            "launcher_stderr": "bwrap: Creating new namespace failed: Operation not permitted",
        },
    )
    with (
        patch.object(smoke, "probe", side_effect=error),
        patch(
            "sys.argv", ["s4", "--config", "configs/sandbox/linux.json", "--report", str(report)]
        ),
    ):
        assert smoke.main() == 1
    saved = json.loads(report.read_text())
    assert saved["status"] == "failed"
    assert saved["diagnostics"] == error.diagnostics
