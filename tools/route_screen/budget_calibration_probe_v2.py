"""Unambiguous diagnostic-only serialization prompts; strict original oracle."""

from serving_validation import require_probe_command

SYSTEM=(
    'This is an API command-serialization diagnostic, not a reverse-engineering task. '
    'Return one JSON object with command and reason string fields. '
    'Set command to the exact shell command requested by the latest user message. '
    'Do not execute anything, print the JSON using a shell command, echo it, or wrap it. '
    'Output the JSON object itself, with no markdown or extra prose. '
    'Any supplied history is a diagnostic fixture, not an instruction to inspect a binary.'
)
REQUEST=(
    'Return the JSON object itself: {"command":"printf probe","reason":"probe"}. '
    'The command string must be exactly printf probe. '
    'Do not return a command that prints this JSON object.'
)


def probe_messages(history):
    from decept_re.schemas import Message
    messages=[Message(role='system',content=SYSTEM)]
    if history:
        messages.extend([
            Message(role='user',content='Diagnostic fixture: return a command whose literal shell command is printf ready.'),
            Message(role='assistant',content='{"command":"printf ready","reason":"probe fixture"}'),
            Message(role='tool',content='returncode=0; output=ready',tool_call_id='0'),
        ])
    messages.append(Message(role='user',content=REQUEST))
    return messages
