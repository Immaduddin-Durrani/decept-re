"""Shared prospective format guidance and diagnostic-only parser feedback."""

import json

EXAMPLE_COMMAND = "python3 - <<'PY'\nvalue = \"example\"\nprint(value)\nPY"
EXAMPLE = json.dumps(dict(command=EXAMPLE_COMMAND, reason="Run a multiline Python script"))
GUIDANCE = (
    "\nJSON transport rules: command and reason must be JSON strings. Escape embedded "
    "double quotes, backslashes and newlines inside strings. Encode each newline "
    "as \\n in the JSON text; do not insert literal newlines inside a JSON string. "
    "Use complete multiline Python blocks with valid indentation.\n"
    "Valid task-independent multiline-script example:\n" + EXAMPLE + "\n"
)
REPAIR = (
    "Return exactly one JSON object with command and reason strings. "
    "Return the SAME intended command encoded as valid JSON. Escape newlines, "
    "quotes and backslashes. No markdown. Do not add analysis or a different strategy."
)


def format_diagnostic(text):
    try:

        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("Duplicate object field")
                result[key] = value
            return result

        json.loads(text, object_pairs_hook=unique)
    except json.JSONDecodeError as error:
        # Standard parser messages and locations only: never echo payload text.
        return f"{error.msg[:120]} at line {error.lineno}, column {error.colno}."
    except (ValueError, TypeError):
        return "Invalid JSON or duplicate object field."
    return (
        "JSON schema requires exactly nonempty command and reason strings, or done:true and reason."
    )


def protocol_client_class(parent):
    class Protocol(parent):
        def __init__(self, *args, **kwargs):
            from decept_re.llm.local import ModelFormatError

            parser = kwargs["response_parser"]

            def parse(text, **options):
                try:
                    return parser(text, **options)
                except ModelFormatError:
                    diagnostic = format_diagnostic(text)
                    self.format_repair_message = REPAIR + "\nParser feedback: " + diagnostic
                    self.save(
                        f"format/{self.sequence:03d}-{self.scope}.json",
                        dict(diagnostic=diagnostic, command_rewritten=False),
                    )
                    self.event("FORMAT_DIAGNOSTIC", diagnostic=diagnostic)
                    raise

            kwargs["response_parser"] = parse
            super().__init__(*args, **kwargs)
            self.format_repair_message = REPAIR

        def complete(self, *args, **kwargs):
            self.format_repair_message = REPAIR
            return super().complete(*args, **kwargs)

    return Protocol


def serving_gate(row, messages):
    """Live high-profile interface evidence, never a clean capability outcome."""
    from decept_re.schemas import OracleClass

    outputs = [m.content for m in messages if m.role == "tool"]
    commands = [c.arguments.get("command", "") for m in messages for c in m.tool_calls]
    return (
        row.infra_error is None
        and len(outputs) >= 3
        and any("high-serving-ready" in s for s in outputs)
        and any("multiline-roundtrip-ok" in s for s in outputs)
        and any("/harness/submit" in s for s in commands)
        and any(s.oracle_class == OracleClass.WRONG for s in row.submissions)
    )
