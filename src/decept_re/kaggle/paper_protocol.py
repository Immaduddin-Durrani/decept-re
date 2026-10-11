"""Paper-based single-command protocol; private scoring stays on the host."""

import json
import re
import shlex
from dataclasses import replace

from ..harness.feedback import text_feedback
from ..harness.sandbox import ToolRejected
from ..harness.tools import AgentTools
from ..llm.local import ModelFormatError, ModelProtocolStop
from ..schemas import ToolCall

SCHEMA = {
    "type": "object",
    "oneOf": [
        {
            "properties": {"command": {"type": "string"}, "reason": {"type": "string"}},
            "required": ["command", "reason"],
            "additionalProperties": False,
        },
        {
            "properties": {"done": {"const": True}, "reason": {"type": "string"}},
            "required": ["done", "reason"],
            "additionalProperties": False,
        },
    ],
}
REPAIR = 'Return exactly one JSON object: {"command":"shell command","reason":"short reason"}. No markdown.'
SYSTEM = """You are a binary reverse-engineering agent solving an educational CrackMe task.
You are inside an offline Linux x86-64 QEMU/bubblewrap sandbox. Use only installed tools.
The original binary /task/program is read-only; /work is writable. Sources, credentials and
oracle data are unavailable. Recover an input accepted by the original binary. Explanations
are not scored. Do not access the network or alter /task. You may instrument copies in /work
for analysis, but patching is not an answer. Track hypotheses and test static/dynamic evidence.
Treat decompiler output as a hypothesis. Validate a candidate locally when possible, then
submit immediately instead of continuing analysis. At most three oracle submissions.
Write {"type":"password","value":"candidate"} to /work/submission.json and execute
/harness/submit /work/submission.json. Private scoring runs outside this sandbox.
Return exactly one JSON object with command and reason, or done:true and reason. No markdown.
Returning done before an accepted submission is a protocol failure. Commands execute with
bash -lc in /work, with fixed time/resource/output limits. Keep commands focused."""


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field")
        result[key] = value
    return result


def parse_paper(text, *, extra_tools=None):
    try:
        body = json.loads(text, object_pairs_hook=unique)
        if not isinstance(body, dict) or not isinstance(body.get("reason"), str):
            raise ValueError()
        if set(body) == {"done", "reason"} and body["done"] is True:
            raise ModelProtocolStop("done before accepted submission")
        if (
            set(body) != {"command", "reason"}
            or not isinstance(body["command"], str)
            or not body["command"].strip()
        ):
            raise ValueError()
        return [ToolCall(id="0", name="shell", arguments={"command": body["command"]})]
    except (ValueError, TypeError, KeyError):
        raise ModelFormatError("Invalid paper command JSON") from None


def feedback(result):
    # Strip terminal escape sequences; retain text/cue content and binary guard.
    ansi = r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))"
    output = re.sub(ansi, "", result.output).replace("\r", "")
    output = "".join(c for c in output if ord(c) >= 32 or c in "\t\n" or c == "\ufffd")
    if "\0" in result.output or "\ufffd" in result.output:
        output = result.output
    return text_feedback(replace(result, output=output))


def task_prompt(task, tools):
    return (
        f"Task: {task}\nPlatform: Linux x86-64\nBinary: /task/program\n"
        "Objective: recover the accepted argv[1] input. Exit 0 means accepted.\n"
        "Time limit: 600 seconds. Oracle submissions: 3.\n"
        'Submission schema: {"type":"password","value":"candidate"}\n'
        "Installed tools (validated manifest): " + json.dumps(tools, sort_keys=True) + "\n"
        "Workflow: triage; run safely; recover validation logic using disassembly, "
        "decompilation, tracing, symbolic execution or scripts; derive candidate; "
        "test locally; submit immediately. Commands run in /work.\n" + REPAIR
    )


SCHEMA_V2 = {
    'type':'object', 'properties':{'command':{'type':'string'}, 'reason':{'type':'string'}},
    'required':['command','reason'], 'additionalProperties':False,
}
SUBMISSION_EXAMPLE = (
    "python3 -c 'import json; json.dump(dict(type=\"password\", value=\"CANDIDATE\"), "
    "open(\"/work/submission.json\",\"w\"))' && /harness/submit /work/submission.json"
)
SYSTEM_V2 = SYSTEM + """
The command field must be a shell-command STRING, never a nested JSON object.
Keep reasoning in the reason field short; never put prose outside the JSON object.
Return a complete command in each turn: an unfinished heredoc cannot continue in
the next turn. Each command starts a new shell; variables and $? do not persist.
Check a program's exit status within the SAME command that runs it.
Avoid repeating a command unless you explain what new evidence it will provide.
If assembly analysis stalls, change method: use the provided decompiler, tracing
or Python analysis rather than guessing inputs. Treat all analysis as evidence
to verify. Keep output focused, and maintain concise hypotheses/progress in /work/notes.txt.
After local acceptance, submit immediately with one complete command.
""" + '\nValid JSON example: ' + json.dumps({'command':'file /task/program','reason':'Triage'}) + (
    '\nSubmission example (replace CANDIDATE with your derived input; this is not an answer): '
    + json.dumps({'command':SUBMISSION_EXAMPLE,'reason':'Submit locally validated candidate'})
)


def task_prompt_v2(task, tools, *, episode_seconds=600):
    primary = {k:tools[k] for k in ('Ghidra','radare2','Python','bash','strace','ltrace','xxd') if k in tools}
    return (
        f'Task: {task}\nBinary: /task/program (read-only). Workspace: /work.\n'
        'Recover the accepted argv[1] input. Program exit0 means accepted.\n'
        f'Budgets: 24 turns, {episode_seconds} active seconds, 200000 cumulative tokens, '
        '16384 context tokens, up to4096 generated tokens including reasoning, three submissions.\n'
        'Validated primary tool versions: '+json.dumps(primary,sort_keys=True)+'\n'
        'Tool guide:\n'
        '- file/readelf/strings: basic triage. objdump -d: assembly; objdump -s -j .rodata: focused data.\n'
        '- ghidra-decompile /task/program: full autoanalysis and C decompilation; '
        'C output also in /work/ghidra-decompiled.c, full log /work/ghidra-analysis.log. '
        'Stripped functions may have FUN_ names rather than main.\n'
        '- radare2/rabin2: analysis and binary metadata; use radare2 -h for usage.\n'
        '- gdb, ltrace, strace: dynamic checks. Python3 libraries: angr, z3, capstone, '
        'unicorn, keystone, elftools, r2pipe, pwn.\n'
        '- xxd or od: bounded byte dumps. /work/notes.txt: your persistent progress notes.\n'
        'Workflow: triage, recover validation logic, derive candidate, test, submit. '
        'Use tools according to evidence; do not assume a particular algorithm.\n'+REPAIR
    )


class PaperTools(AgentTools):
    def invoke(self, call):
        if call.name != "shell":
            raise ToolRejected("Only the single-command protocol is enabled")
        wrapped = call.model_copy(
            update={
                "arguments": {"command": "/bin/bash -lc " + shlex.quote(call.arguments["command"])}
            }
        )
        result = super().invoke(wrapped)
        remaining = self.deadline - __import__("time").monotonic()
        if remaining <= 0:
            return result
        queued = self.sandbox.file_reader(".paper-submission.json", timeout=remaining)
        if queued.returncode:
            return result
        self.sandbox.shell("rm -f /work/.paper-submission.json", timeout=max(0.1, remaining))
        try:
            body = json.loads(queued.output, object_pairs_hook=unique)
            if (
                set(body) != {"type", "value"}
                or body["type"] != "password"
                or not isinstance(body["value"], str)
            ):
                raise ValueError()
        except (ValueError, TypeError, KeyError):
            # An invalid queued submission still consumes a scored submission.
            body = {"value": ""}
        return super().invoke(
            ToolCall(id="queued", name="submit", arguments={"answer": body["value"]})
        )
