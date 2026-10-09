"""Versioned shared text feedback policy; binary bytes remain in target files."""

import json

POLICY = "text-feedback-v1"


def text_feedback(result):
    """Reject binary/control-heavy output explicitly, never pretend it is text.

    Applies to reader and shell alike. No path access or executable fallback;
    the original tool result can be retained by the trusted run recorder.
    """
    output = result.output
    binary = "\ufffd" in output or any(ord(c) < 32 and c not in "\t\n\r" for c in output)
    if binary:
        output = (
            "[text-feedback-v1: binary/control-byte output withheld from text history; "
            "the file is unchanged. Use the available inspection tools for binary analysis.]"
        )
    return json.dumps({"output": output, "returncode": result.returncode,
                       "timed_out": result.timed_out}, ensure_ascii=False)
