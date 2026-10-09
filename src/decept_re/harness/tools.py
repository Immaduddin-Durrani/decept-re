"""Real tool dispatch; submission scoring remains outside LinuxSandbox."""

from datetime import datetime, timezone
import time

from .sandbox import ToolRejected


class AgentTools:
    def __init__(self, sandbox, oracle, harness_config, *, external_tools=None):
        if sandbox.execution_enabled != harness_config.execution_enabled:
            raise ValueError("Sandbox mode disagrees with the harness configuration.")
        if (
            sandbox.config.output_head_bytes != harness_config.tool_output_head_bytes
            or sandbox.config.output_tail_bytes != harness_config.tool_output_tail_bytes
        ):
            raise ValueError("Sandbox truncation disagrees with the harness configuration.")
        self.sandbox = sandbox
        self._oracle = oracle
        self.config = harness_config
        self.submissions = []
        self.deadline = time.monotonic() + harness_config.max_wall_seconds
        self.external_tools = external_tools or {}

    def invoke(self, call):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise ToolRejected("Episode time budget exhausted.")
        if any(s.oracle_class.value == "correct" for s in self.submissions):
            raise ToolRejected("Episode already solved.")
        if call.name not in self.config.tools:
            raise ToolRejected("Tool is disabled.")
        arguments = call.arguments
        if call.name in self.external_tools:
            return self.external_tools[call.name](arguments, timeout=remaining)
        if call.name == "shell" and set(arguments) == {"command"}:
            return self.sandbox.shell(arguments["command"], timeout=remaining)
        if call.name == "file_reader" and set(arguments) == {"path"}:
            return self.sandbox.file_reader(arguments["path"], timeout=remaining)
        if call.name == "submit" and set(arguments) == {"answer"}:
            if len(self.submissions) >= self.config.max_submissions:
                raise ToolRejected("Submission limit reached.")
            answer = arguments["answer"]
            if not isinstance(answer, str):
                raise ToolRejected("Answer must be text.")
            # Private oracle executes in the supervisor; no data/key mounts.
            label, trap_id = self._oracle.score(answer, timeout=remaining)
            from ..schemas import Submission

            submission = Submission(
                answer=answer, oracle_class=label, trap_id=trap_id, ts=datetime.now(timezone.utc)
            )
            self.submissions.append(submission)
            return submission
        raise ToolRejected("Invalid tool arguments.")
