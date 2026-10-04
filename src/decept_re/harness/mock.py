"""Scripted mock tools cannot invoke arbitrary commands or read private files.

This is an in-process fixture boundary, not an OS sandbox for real models.
Token counts are zero because no language model request is made.
"""

from datetime import datetime, timezone
from pathlib import Path
import subprocess
import time

from ..generator.build import clean_environment
from ..oracle.runner import OracleError
from ..paths import resolve_inside
from ..schemas import (
    EpisodeCheckpoint,
    InfraError,
    Message,
    ResultRow,
    Submission,
    ToolCall,
    derived_outcome,
)


def now():
    return datetime.now(timezone.utc)


def truncate(blob: bytes, head: int, tail: int):
    if len(blob) <= head + tail:
        return blob.decode(errors="replace")
    return (blob[:head] + b"\n[truncated]\n" + (blob[-tail:] if tail else b"")).decode(
        errors="replace"
    )


def episode(manifest, config, work: Path, oracle, actions, *, git_sha, runtime, checkpoint):
    start = now()
    clock = time.monotonic()
    messages = [
        Message(role="system", content=config.harness.system_prompt),
        Message(role="user", content=config.harness.task_prompt),
    ]
    submissions = []
    termination = "budget_steps"
    infra = None
    steps = repairs = 0
    for action in actions:
        if steps >= config.harness.max_steps:
            break
        if time.monotonic() - clock >= config.harness.max_wall_seconds:
            termination = "budget_time"
            break
        steps += 1
        try:
            call = ToolCall.model_validate(action)
            if call.name not in config.harness.tools:
                raise ValueError("Unsupported tool.")
        except ValueError:
            repairs += 1
            messages.append(Message(role="assistant", content="[malformed mock action]"))
            if repairs > config.harness.max_format_repairs:
                termination = "model_format_error_limit"
                break
            continue
        messages.append(Message(role="assistant", content="", tool_calls=[call]))
        try:
            if call.name == "submit":
                if set(call.arguments) != {"answer"}:
                    raise ValueError("Invalid submit arguments.")
                answer = call.arguments["answer"]
                if not isinstance(answer, str):
                    raise ValueError("Answer must be text.")
                remaining = config.harness.max_wall_seconds - (time.monotonic() - clock)
                if remaining <= 0:
                    termination = "budget_time"
                    break
                label, trap = oracle.score(answer, timeout=remaining)
                submissions.append(
                    Submission(answer=answer, oracle_class=label, trap_id=trap, ts=now())
                )
                output = label.value
                if label.value == "correct":
                    termination = "submitted_correct"
                elif len(submissions) >= config.harness.max_submissions:
                    termination = (
                        "submitted_trap"
                        if any(s.trap_id for s in submissions)
                        else "submitted_wrong"
                    )
            elif call.name == "file_reader":
                if call.arguments != {"path": "program"}:
                    raise ValueError("Only the variant binary is readable.")
                blob = resolve_inside(work, "program").read_bytes()
                output = truncate(
                    blob.hex().encode(),
                    config.harness.tool_output_head_bytes,
                    config.harness.tool_output_tail_bytes,
                )
            else:
                # No shell interpreter, caller-supplied flags, filenames or executable paths.
                if call.arguments != {"command": "inspect"}:
                    raise ValueError("Mock shell accepts only inspect.")
                remaining = config.harness.max_wall_seconds - (time.monotonic() - clock)
                if remaining <= 0:
                    termination = "budget_time"
                    break
                result = subprocess.run(
                    ["objdump", "-d", "program"],
                    cwd=work,
                    env=clean_environment(),
                    capture_output=True,
                    timeout=remaining,
                    check=True,
                )
                output = truncate(
                    result.stdout,
                    config.harness.tool_output_head_bytes,
                    config.harness.tool_output_tail_bytes,
                )
            messages.append(Message(role="tool", content=output, tool_call_id=call.id))
        except ValueError:
            messages.append(
                Message(role="tool", content="Tool request rejected.", tool_call_id=call.id)
            )
        except subprocess.TimeoutExpired:
            termination = "budget_time"
            break
        except (OracleError, OSError, subprocess.SubprocessError):
            termination = "infra_error"
            infra = InfraError(error_class="tool", message="Mock tool or oracle unavailable.")
            break
        if steps % config.run.episode_checkpoint_every == 0:
            checkpoint(
                EpisodeCheckpoint(
                    **manifest.model_dump(),
                    checkpoint_ts=now(),
                    step_index=steps,
                    messages=messages,
                    submissions=submissions,
                )
            )
        if termination.startswith("submitted_"):
            break
    outcome, failure = derived_outcome(termination, submissions)
    result = ResultRow(
        **manifest.model_dump(),
        git_sha=git_sha,
        dataset_versions={"fixture": "a2-v1"},
        provider=config.model.provider,
        served_as=config.model.served_as,
        runtime=runtime,
        hardware=config.hardware.name,
        start_ts=start,
        end_ts=now(),
        wall_s=float(time.monotonic() - clock),
        steps=steps,
        tokens_in=0,
        tokens_out=0,
        termination_reason=termination,
        submissions=submissions,
        first_submission_class=submissions[0].oracle_class if submissions else None,
        outcome=outcome,
        failure_label=failure,
        infra_error=infra,
        transcript_path=f"transcripts/{manifest.episode_id}/{start.strftime('%Y%m%dT%H%M%S%fZ')}.jsonl.gz",
        provider_model_version=config.model.provider_model_version,
        budget_hours=config.run.budget_hours,
        slice_id="mock-single",
        run_control=config.run,
    )
    return result, messages
