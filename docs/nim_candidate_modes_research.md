# NIM candidate modes research — 11 October 2026

Scope: exploratory infrastructure compatibility on one fixed easy task, one episode per profile; task correctness is recorded separately and is not the compatibility gate. Six active candidates. Nemotron Super and Ultra remain documented historical anchors and are excluded from this batch per user steering.

## Exact hosted identities and modes

All requests target `https://integrate.api.nvidia.com/v1/chat/completions`. Catalog availability does not establish access for this account; actual HTTP requests must establish that. No similarly named model is a replacement.

| Candidate | Exact API model ID | Canonical modes | Request control | Primary source |
| --- | --- | --- | --- | --- |
| Kimi K3 | `moonshotai/kimi-k3` | low, high, max | top-level `reasoning_effort` | [NIM inference API](https://docs.api.nvidia.com/nim/reference/moonshotai-kimi-k3-infer) |
| DeepSeek V4.1 Flash | `deepseek-ai/deepseek-v4.1-flash` | vendor template: numeric effort 1 through 100, named presets; chat off | Hosted string low/high/max and off passed the diagnostic; medium returned HTTP400. Top-level integer62 was rejected by gateway type validation. Numeric forwarding is unverified. | [official model card](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash), [NIM inference API](https://docs.api.nvidia.com/nim/reference/nvidia-deepseek-v4_1-flash-infer) |
| GLM 5.3 Flash | `z-ai/glm-5.3-flash` | low, high, max | top-level `reasoning_effort` | [NIM model reference](https://docs.api.nvidia.com/nim/reference/z-ai-glm-5-3-flash) |
| Muse Glimmer 30B | `meta/muse-glimmer-30b` | low, medium, high, xhigh | `chat_template_kwargs.reasoning_strength` | [NIM model card](https://docs.api.nvidia.com/nim/reference/meta-muse-glimmer-30b), [NIM inference API](https://docs.api.nvidia.com/nim/reference/meta-muse-glimmer-30b-infer) |
| Gemma 4 31B IT | `google/gemma-4-31b-it` | thinking on, thinking off | `chat_template_kwargs.enable_thinking` boolean | [NIM inference API](https://docs.api.nvidia.com/nim/reference/google-gemma-4-31b-it-infer) |
| GPT OSS 20B | `openai/gpt-oss-20b` | low, medium, high | top-level `reasoning_effort` | [NIM inference API](https://docs.api.nvidia.com/nim/reference/openai-gpt-oss-20b-infer) |

The catalog slug `glm-5-3-flash` differs from the API ID, which uses `glm-5.3-flash`. DeepSeek's NVIDIA reference title uses the NVIDIA namespace, but its actual request schema and catalog example both specify the DeepSeek namespace. These discrepancies are resolved using the request schema, not the page title.

## Model-specific transport and conversation requirements

**Kimi:** thinking is always enabled; no off or medium profile. Default effort is max. Preserve complete prior assistant messages including `reasoning_content` and `tool_calls`. NIM allows max_tokens up to 65,536, recommends temperature 1.0, and states top_p and other sampling controls are fixed and not exposed: omit them. This is a serialization requirement, not a change to the task prompt. [NIM API](https://docs.api.nvidia.com/nim/reference/moonshotai-kimi-k3-infer), [Moonshot reasoning guide](https://platform.kimi.ai/docs/guide/use-reasoning-effort).

**DeepSeek:** effort supports the numeric continuum 1–100. The user explicitly selected the four documented named presets low/medium/high/max plus thinking off for this compatibility batch; numeric exhaustiveness is outside its scope. NIM docs omit the effort field in their generated schema while the primary model card documents it. Record whether the endpoint honors it; accepted HTTP status alone cannot prove semantic mode activation. The card recommends temperature 1.0 and top_p 0.95 or 1.0, with very large generation budgets for capability evaluations; the fixed compatibility budget is deliberately smaller and any truncation must be classified separately. [Official card](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash).

**12 October correction:** the four-preset selection was based on the pinned Jinja template, which accepts medium=62. The vendor's separate reference encoder and tests accept only low/high/max aliases and explicitly reject medium. Calling all four unqualified documented hosted presets was too strong. The requested medium check remains recorded as rejected/unverified, with no silent substitution; see [follow-up research and proposed recovery paths](nim_candidate_failure_diagnosis.md#official-source-follow-up-research--12-october-2026).

**GLM:** low/high/max with max default; no documented medium effort. NIM model reference says `clear_thinking` defaults false and recommends explicitly true for chat scenarios. Keep tool calls and reasoning distinct. Generated NIM inference schema does not expose these extensions, so their hosted acceptance requires live validation. [Reference](https://docs.api.nvidia.com/nim/reference/z-ai-glm-5-3-flash).

**Muse:** primary canonical reasoning strengths are low/medium/high/xhigh. NIM generated API separately advertises top-level effort aliases none/minimal/low/medium/high/max (default high), while documenting `chat_template_kwargs` forwarding with a `reasoning_strength` example. Their mapping is not established by the docs: never assume max equals xhigh or that none disables native reasoning. Compatibility sweep may test these six API aliases as additional distinctly labeled transport cases. API recommends temperature .95/top_p 1, whereas model card recommends 1/.95/top_k64. Choose one disclosed sampling pair per model and hold it fixed across its profiles. Reasoning and answer share max_tokens. [API](https://docs.api.nvidia.com/nim/reference/meta-muse-glimmer-30b-infer), [model card](https://docs.api.nvidia.com/nim/reference/meta-muse-glimmer-30b).

**Gemma:** use the documented boolean transport control to hold the semantic task prompt fixed. The model card describes `<|think|>` in the system prompt; historical model outputs should retain only final answer. Off can still produce an empty thought-channel delimiter. The generated API role enum lists user/assistant while its prose also discusses system; a system-role rejection is an endpoint issue to record. Max generation 32,768. [API](https://docs.api.nvidia.com/nim/reference/google-gemma-4-31b-it-infer), [card](https://build.nvidia.com/google/gemma-4-31b-it/modelcard).

**GPT OSS:** low/medium/high with medium default; no documented none mode. Hosted generation ceiling is 4,096 in current NIM API. Harmony serialization includes distinct channels; do not use a Nemotron chat template/tokenizer to count it. Structured-output and tools support still needs verification in this harness. [API](https://docs.api.nvidia.com/nim/reference/openai-gpt-oss-20b-infer), [model reference](https://docs.api.nvidia.com/nim/reference/openai-gpt-oss-20b).

## Archived already-tested families

Super's primary template modes: `enable_thinking=false`, thinking true with `low_effort=true`, thinking true default/full. Ultra: off, thinking with `medium_effort=true`, default/full thinking. Coding examples recommend `force_nonempty_content=true`. This avoids claiming that arbitrary top-level string efforts are a universal cross-family standard. Excluded from current run. [Super](https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-super-120b-a12b), [Ultra](https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-ultra-550b-a55b).

## Freshness and tokenizer provenance

Research checked on 11 October 2026 against current NVIDIA reference/catalog and vendor-owned Hugging Face repositories. NVIDIA displayed updates: Kimi about one month; GLM 25 days; DeepSeek reference 10 days and inference schema 18 days; Muse/Gemma/GPT OSS schemas about two months. These relative labels are not exact publication timestamps.

Vendor repository metadata reports these exact current commits and last modification timestamps:

| Repository | Commit | Last modification (UTC) |
| --- | --- | --- |
| `moonshotai/Kimi-K3` | `f831ab66814297da540d832a5235f8e904f29d06` | 2026-09-02 02:22:41 |
| `deepseek-ai/DeepSeek-V4.1-Flash` | `2cba9e42aa026125f3ed06c6d98c1db82f7ca027` | 2026-10-01 05:56:24 |
| `zai-org/GLM-5.3-Flash` | `eb9eb208eb0d988989d07a6a12d0fdeb5f52574a` | 2026-09-07 12:13:47 |
| `meta-models/Muse-Glimmer-30B` | `a4e59da52a7bc87ae7251dd5545c0dd437c44b68` | 2026-08-11 19:23:35 |
| `google/gemma-4-31B-it` | `842da3794eaa0b77d5f08bae87a17459d91ff475` | 2026-07-20 16:42:18 |
| `openai/gpt-oss-20b` | `6cee5e81ee83917806bbde320786a8fb61efebee` | 2025-08-26 17:25:47 |

Metadata source: public `https://huggingface.co/api/models/{repository}` reads, with exact filenames and hashes recorded in `nim_candidate_tokenizer_research.json`. Public source token counts remain estimates of hosted serialization; provider usage is authoritative. Do not claim exact hosted-tokenizer identity without a provider version attestation.

Kimi uses custom encoding/tokenization code and does not supply the three files expected by the existing Nemotron TokenCounter. The latest DeepSeek repository now includes a chat_template.jinja, contradicting the older NVIDIA modelcard statement that there is none. Use the pinned current file after inspecting behavior; do not rely on that outdated restriction. The four remaining repositories include the standard tokenizer JSON/config/template assets.

## Compatibility gate

Keep task seed, executable, Linux disk image, rich tool schema, prompt version, checks, and retry policy fixed. Profile-specific serialization is logged and permitted only to activate the documented mode. Record API acceptance, assistant final-content parsing, executable rich tool actions, continued conversation after tool feedback, terminal state, elapsed time, provider usage, reasoning usage availability, errors, retries, task correctness, and mode-activation evidence separately. Missing reasoning-usage metadata must be labeled unknown, not automatically treated as transport failure or zero reasoning.

The original TokenCounter assumed exactly three tokenizer files, forced Nemotron enable_thinking/low_effort parameters, and truncated historical thoughts. Model-specific counters and request options were added for this batch. Initial research did not establish live coverage; the completed-batch results and limitations are recorded in [the failure diagnosis](nim_candidate_failure_diagnosis.md).

## Current pinned source inspection (latest October repository files)

Consolidated complete-file SHA256 pins are in `nim_candidate_tokenizer_pins.json`. Files are downloaded in `data/nim-local-linux/assets/candidate-tokenizers/{HF-model-name}`. Full tokenizer JSON sizes: GLM 20,217,442 bytes, Muse 28,129,897, Gemma 32,169,626, GPT OSS 27,868,174; raise the inherited 20 MB asset ceiling appropriately. All template/config files and DeepSeek tokenizer fit the previous ceiling.

DeepSeek's pinned October 1 template confirms `thinking_mode` thinking/chat, accepts `enable_thinking` as alias, accepts numeric effort 1–100 and aliases low=50, medium=62, high=75, max=100. Default template effort high. `drop_thinking` defaults true, but presence of tools disables thought dropping. The current approved sweep tests four named presets plus thinking off, not every numeric value. Together with the other five candidates, this is 20 active profiles. Hosted forwarding remains to be checked.

Kimi's tokenizer uses the vendor `tiktoken.model` rank file plus configuration `added_tokens_decoder`, 256 reserved special-token slots, and the vendor regex `pat_str`. `encoding_k3.build_chat_segments(messages, tools=[], add_generation_prompt=True, thinking=True, thinking_effort=effort)` preserves history and separates structural markers from ordinary input text. Pure encoder code has been inspected; importing the Transformers subclass is unnecessary for a small counter. Dependencies for a direct implementation are tiktoken, standard base64/JSON helpers, and the inspected encoder helper. `reasoning_effort` is the hosted field, but `thinking_effort` is the local encoder parameter. Never substitute ordinary string/BPE byte counts for this protocol.

Muse template directly uses `reasoning_strength` (default high); it does not itself map the top-level API aliases, so those mappings belong to serving transport. Gemma template supports `enable_thinking` and deliberately strips historical thoughts by default. GPT OSS template uses `reasoning_effort` and stores historical analysis in `thinking`, separate from final `content`; mapping API `reasoning_content` to this local serialization field is needed for accurate public-template estimation.
