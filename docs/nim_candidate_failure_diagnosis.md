# Completed NIM compatibility batch — 12 October 2026

Source: `data/nim-local-linux/candidate-compatibility-v1/SUMMARY.json` and the saved per-profile API requests, responses, errors and checkpoints. These are diagnostic results, not paper runs or capability rankings.

All 20 scheduled profiles were attempted: **14 passed compatibility and six failed checks**. The saved batch status remains `pending` because retryable failures remain; the original process has finished. Two profiles (Kimi low/high) submitted correct answers. The other 12 passing profiles reached the deliberate three-valid-tool-round cutoff. A false solve flag at that cutoff does not mean incompatible or incapable of solving with more steps.

| Failed profiles | Observed cause | Suggested next check |
| --- | --- | --- |
| DeepSeek medium | HTTP 400 before any tool action; a separate exact-request recheck reproduced it. | Investigate the hosted mode transport; increasing turns cannot fix a rejected request. No confirmed medium fix yet. |
| Gemma thinking on/off | Both initial requests reached the 180-second response timeout, then their single allowed retry timed out too. | Separate bounded retry with a longer request timeout, within the campaign limits. This tests response latency; logs do not establish unsupported modes or a model-solving failure. |
| GPT-OSS low/medium/high | HTTP 200 with usage, but final `content` was null and native `tool_calls` empty. A different command schema appeared only in reasoning. The adapter stopped on its response contract. | Route this recognizable missing-final-output case to the existing bounded format-repair path, then retest. Never execute commands extracted from reasoning. Recovery is not yet demonstrated. |

GPT-OSS low and medium each completed one valid `file /task/program` command before the next response failed the contract. High failed on its first response. All three problematic responses stopped at token ID 200012, which the pinned vendor tokenizer names `<|call|>`; that observation alone does not prove why the serving stack failed to return a usable final action.

DeepSeek high passed compatibility with three valid tool rounds, but used four assistant turns because one output needed JSON-format repair. Its unsolved cutoff is separate from medium's request rejection.

## DeepSeek medium request probe

Saved separately in `data/nim-local-linux/deepseek-medium-request-diagnosis-v1/`. The original low/medium/high first-request payloads were verified identical except for top-level `reasoning_effort`. Three single requests reused that same initial rich-task prompt; no guest commands were executed and no task-solving claim follows from this probe.

| Setting | Result |
| --- | --- |
| String `medium` | HTTP 400, generic `Invalid request`, 52.95 seconds. |
| Integer `62` (vendor template's medium value) | HTTP 400: gateway expected a string or map, 64.89 seconds. Sending the integer directly at the top level is not a valid workaround. |
| String `high`, control | HTTP 200, 61.8 seconds, 1,056 total tokens. Returned content was not valid command JSON, so this establishes request acceptance only. |

The probe took 179.66 seconds. Missing usage on rejected requests is recorded as unknown with 40,960 reserved tokens, rather than zero. The endpoint's current [NVIDIA inference schema](https://docs.api.nvidia.com/nim/reference/nvidia-deepseek-v4_1-flash-infer) does not document an effort field or a numeric forwarding route. Vendor-template support does not establish hosted gateway support. Do not silently replace medium with high or call an accepted request proof that a mode was honored.

Original attempts, completed-profile fingerprints and token/time ledgers remain unchanged. Suggested fixes above have not been deployed or verified in a new batch.

## Official-source follow-up research — 12 October 2026

### DeepSeek: conflicting aliases, no verified hosted medium route

The vendor's [encoding reference](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/blob/main/encoding/README.md) names only low=50, high=75 and max=100. Its [encoder tests](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/blob/main/encoding/test_encoding.py) explicitly require `medium` to raise an assertion. In contrast, the [exact pinned Jinja file used by our counter](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/blob/2cba9e42aa026125f3ed06c6d98c1db82f7ca027/chat_template.jinja) accepts medium=62. These vendor implementations disagree. The earlier description of medium as an unqualified documented hosted preset was too strong.

This is consistent with our reproduced rejection, but the generic hosted HTTP400 does not identify the precise server implementation. Fix the coverage classification: medium is a requested, unverified/rejected transport case, not an established portable preset. Keep low/high/max/off results unchanged. Numeric62 in `chat_template_kwargs`, omitting top-level effort, is a possible isolated transport experiment, not a documented fix for this exact hosted endpoint. HTTP200 alone would not establish honored effort62; silently falling back to default high would invalidate the medium label. Do not alter the task prompt to inject a numeric prefix or substitute another model/provider as if it were the same run.

### Gemma: correct mode controls, response lifecycle needs testing

The [exact Gemma hosted API](https://docs.api.nvidia.com/nim/reference/google-gemma-4-31b-it-infer) confirms our `chat_template_kwargs.enable_thinking` booleans. It supports streaming and documents asynchronous HTTP202 responses. [The status endpoint](https://docs.api.nvidia.com/nim/reference/google-gemma-4-31b-it-statuspolling) retrieves a pending result using its request ID. Our saved failures are timeouts, not observed HTTP202; asynchronous handling is therefore a client capability to add/test, not the demonstrated cause.

Prefer a bounded streaming diagnostic to distinguish no first-token response from slow generation. Streaming is not guaranteed to fix a slow first token. Handle HTTP202 only when actually returned, retain the request ID and use bounded result retrieval rather than duplicate generation requests. A longer response timeout is another controlled test, but the existing client explicitly rejects values above180 seconds; implementation must amend that guard and compatible config validation, keep the episode/batch deadlines and checkpoint accounting, and record the source/config amendment. Keep the prompt, tools, 4096 output cap and thinking flags fixed. No arbitrary timeout change is yet proven to recover these two cases.

### GPT-OSS: Harmony tool handoff versus missing final response

[Official OpenAI Harmony documentation](https://developers.openai.com/cookbook/articles/openai-harmony) identifies token200012 (`<|call|>`) as a tool-handoff marker. It separates analysis, final output and function calls. This strengthens the protocol diagnosis: the model attempted a tool handoff, but our HTTP response had neither a usable final JSON command nor a parsed tool call.

[NVIDIA's own troubleshooting account](https://docs.nvidia.com/nemo/datadesigner/dev-notes/deep-research-trajectories) reports a similar wrong-channel/empty-content problem for GPT-OSS120B on self-hosted vLLM0.15.1. That is corroborating evidence, not proof that hosted20B uses that version or has the identical bug. NVIDIA's [parser documentation](https://docs.nvidia.com/dynamo/v1.2.0/user-guides/parsing/reasoning-parsing-dynamo) pairs `gpt_oss` reasoning parsing with `harmony` tool parsing for self-hosted Dynamo. We cannot set backend parser flags on NVIDIA's managed hosted endpoint.

For our unchanged prompt-schema run, the smallest reversible client fix is to recognize charged reasoning-only responses with no parsed calls as malformed output and invoke the existing bounded format repair. Never extract or execute commands from reasoning. If this cannot recover final commands, a separate native-tool transport diagnostic can supply the same rich command schema through the [documented hosted tools interface](https://docs.api.nvidia.com/nim/reference/openai-gpt-oss-20b-infer), preserve tool IDs/history and validate calls before dispatch. That changes transport and must have its own recorded configuration; it must not overwrite original prompt-schema results or broaden available tools. No backend upgrade or native-tool recovery has been performed here.

All proposed recovery changes remain unimplemented and unverified. Research explains the observed failure classes; it does not convert the six failed checks into passes.

### Subsequent user-approved deployment

The user chose to exclude DeepSeek medium, test Gemma default without mode
controls, and retry GPT-OSS's three efforts with bounded missing-final repair.
That GPT-OSS-only option is now implemented and launched in a separate four-check
output directory; original results remain intact. Gemma streaming/longer timeout
and GPT-OSS native-tool transport were not selected. Live recovery remains
unverified. See [the retry runbook](candidate_compatibility_runbook.md#user-approved-targeted-retry--12-october-2026).

## Completed targeted retry and endpoint research — 12 October 2026

The four-check retry completed: GPT-OSS low/medium passed three valid tool rounds;
high failed after two format repairs, and Gemma default timed out twice at180s.
Original failures remain preserved. The new summary reports1257.89s,14requests,
15675tokens. GPT-OSS low had one missing-final response and medium had two;
both recovered. High's three responses had null final content, no tool calls,
finish_reason=stop, stop_reason200012, and104/53/85completion tokens. They did
not approach the4096output cap, so output-budget exhaustion is not supported.
High may trigger the handoff/channel mismatch more consistently, but one run
per effort cannot establish a systematic difference or isolate parser vs model.

Firsthand [Hermes issue44285](https://github.com/NousResearch/hermes-agent/issues/44285)
includes July2026 logs for the same Gemma model/NVIDIA endpoint hitting180s
timeouts. Those involve longer ongoing conversations, unlike our first request;
its proposed context-compression change is not an established fix for our case.
A [September2026 NVIDIA forum report](https://forums.developer.nvidia.com/t/request-to-enable-public-api-endpoints-for-personal-organization-v1-models-works-but-v1-chat-completions-times-out/382648)
also reports Gemma and another model hanging, without a confirmed root cause.
These corroborate an endpoint symptom, not an acknowledged Gemma-specific bug.
No official guarantee or verified exact-model fix was found. NVIDIA's
[hosted-endpoint guidance](https://docs.nvidia.com/aiq-blueprint/2.2.0/customization/swapping-models.html)
recognizes availability limits and suggests longer timeouts for504failures;
ours is a client timeout without an observed504, so that is a diagnostic option.

Next bounded Gemma test: streaming short-prompt control followed by original
prompt, record first-byte/token timing; consider longer deadline within existing
campaign caps. Enable HTTP202 polling only if actually returned. Next OSShigh
test: documented native-tools transport with the same command tool/environment,
strict parsed-call validation and correct tool-call IDs/history. The NVIDIA
wrong-channel report concerns self-hosted120B/vLLM0.15.1, not proven hosted20B.
These suggestions remain unimplemented; no model request or deployment here.
