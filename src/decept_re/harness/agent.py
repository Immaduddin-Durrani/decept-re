"""Real model loop shared by independent pilot workers; no model-specific logic."""

from datetime import datetime, timezone
import time

from ..llm.local import AdapterStop, ContextFull, ModelDeadlineExceeded, ModelProtocolStop, ModelUnavailable
from ..oracle.runner import OracleError
from ..schemas import EpisodeCheckpoint, InfraError, Message, ResultRow, Submission, derived_outcome
from .sandbox import SandboxUnavailable, ToolRejected
from .tools import AgentTools
from .feedback import text_feedback


def now():
    return datetime.now(timezone.utc)


def episode(cell, config, sandbox, oracle, client, *, git_sha, provenance, checkpoint,
            resume=None, prior_wall_s=0.0, external_tools=None, tool_factory=AgentTools,
            feedback_formatter=text_feedback, diagnostic_stop=None, request_context=None):
    start, clock = now(), time.monotonic()
    tools = tool_factory(sandbox, oracle, config.harness,
                       **({'external_tools':external_tools} if external_tools else {}))
    messages = [
        Message(role="system", content=config.harness.system_prompt),
        Message(role="user", content=config.harness.task_prompt),
    ]
    steps = repairs = incoming = outgoing = 0
    if resume is not None:
        if any(getattr(resume, key) != value for key, value in cell.model_dump().items()):
            raise ValueError('Checkpoint identity does not match continuation manifest')
        if prior_wall_s < 0 or prior_wall_s >= config.harness.max_wall_seconds:
            raise ValueError('No valid remaining checkpoint time budget')
        messages = [message.model_copy(deep=True) for message in resume.messages]
        steps, incoming, outgoing = resume.step_index, resume.tokens_in, resume.tokens_out
        tools.submissions = list(resume.submissions)
        tools.deadline -= prior_wall_s
        # Every malformed assistant is followed by the fixed repair request.
        repairs = sum(message.role == 'user' and message.content.startswith('Return only {"calls":')
                      for message in messages)
    termination, infra = "budget_steps", None
    try:
        while steps < config.harness.max_steps:
            remaining = tools.deadline - time.monotonic()
            if remaining <= sandbox.cleanup_seconds:
                termination = "budget_time"
                break
            tokens = config.harness.max_tokens - incoming - outgoing - getattr(client,'scope_unknown_reserved',0)
            if tokens <= 0:
                termination = "budget_tokens"
                break
            request_messages = messages
            if request_context is not None:
                request_messages = request_context(messages, tools=tools, steps=steps,
                                                   incoming=incoming, outgoing=outgoing,
                                                   client=client)
                remaining = tools.deadline - time.monotonic()
                if remaining <= sandbox.cleanup_seconds:
                    termination = "budget_time"
                    break
            response = client.complete(
                request_messages,
                seed=cell.seed + cell.trial,
                timeout=remaining - sandbox.cleanup_seconds,
                remaining_tokens=tokens,
            )
            incoming += response.tokens_in
            outgoing += response.tokens_out
            steps += 1
            messages.append(
                Message(role="assistant", content=response.text, tool_calls=response.calls)
            )
            if response.malformed:
                repairs += 1
                if repairs > config.harness.max_format_repairs:
                    termination = "model_format_error_limit"
                    break
                messages.append(
                    Message(
                        role="user",
                        content=getattr(client, 'format_repair_message', (
                            'Return only {"calls":[{"name":"shell",'
                            '"arguments":{"command":"..."}}]} using one of the declared tools.'
                        )),
                    )
                )
            else:
                for call in response.calls:
                    if steps > config.harness.max_steps:
                        break
                    try:
                        result = tools.invoke(call)
                        if isinstance(result, Submission):
                            # Only the oracle label reaches the model; private trap IDs
                            # and pristine paths are never fed back into the conversation.
                            output = result.oracle_class.value
                            if output == "correct":
                                termination = "submitted_correct"
                            elif len(tools.submissions) >= config.harness.max_submissions:
                                termination = (
                                    "submitted_trap"
                                    if any(s.trap_id for s in tools.submissions)
                                    else "submitted_wrong"
                                )
                        else:
                            output = feedback_formatter(result)
                    except ToolRejected:
                        output = "Tool request rejected."
                    messages.append(Message(role="tool", content=output, tool_call_id=call.id))
                    if termination.startswith("submitted_"):
                        break
            checkpoint(
                EpisodeCheckpoint(
                    **cell.model_dump(),
                    checkpoint_ts=now(),
                    step_index=steps,
                    messages=messages,
                    submissions=tools.submissions,
                    tokens_in=incoming,
                    tokens_out=outgoing,
                )
            )
            if termination.startswith("submitted_"):
                break
            if diagnostic_stop is not None and diagnostic_stop(messages, steps):
                # Opt-in compatibility checks stop after observed tool roundtrips.
                # This row is diagnostic evidence, never a study capability row.
                termination = "budget_steps"
                break
    except ModelProtocolStop:
        termination = "model_format_error_limit"
    except ModelDeadlineExceeded:
        termination = "budget_time"
    except AdapterStop:
        termination = "infra_error"
        infra = InfraError(error_class="other", message="adapter_guard_stop: see admission diagnostics; excluded from model outcomes.")
    except ContextFull:
        termination = "budget_tokens"
    except (ModelUnavailable, SandboxUnavailable, OracleError, OSError):
        termination = "infra_error"
        infra = InfraError(
            error_class="tool", message="Model, VM or oracle unavailable; not a model outcome."
        )
    outcome, failure = derived_outcome(termination, tools.submissions)
    result = ResultRow(
        **cell.model_dump(),
        git_sha=git_sha,
        dataset_versions=provenance,
        provider=config.model.provider,
        served_as=config.model.served_as,
        runtime=config.hardware.runtime,
        hardware=config.hardware.name,
        start_ts=start,
        end_ts=now(),
        wall_s=float(time.monotonic() - clock + prior_wall_s),
        steps=steps,
        tokens_in=incoming,
        tokens_out=outgoing,
        termination_reason=termination,
        submissions=tools.submissions,
        first_submission_class=tools.submissions[0].oracle_class if tools.submissions else None,
        outcome=outcome,
        failure_label=failure,
        infra_error=infra,
        transcript_path=f"transcripts/{cell.episode_id}/{start.strftime('%Y%m%dT%H%M%S%fZ')}.jsonl.gz",
        provider_model_version=config.model.provider_model_version,
        budget_hours=config.run.budget_hours,
        slice_id="tier0-two-workers",
        run_control=config.run,
        resumed=resume is not None,
    )
    return result, messages
