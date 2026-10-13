# Four 16GB-tier local candidates: mode compatibility research

Research checked against current primary model cards, canonical templates, artifact publisher pages, and llama.cpp documentation on 11 October 2026 (Asia/Karachi). This is an operational smoke-test plan, not a paper evaluation. No 24GB-tier candidate is included. Every base model name exists in its developer's current repository; instruction-tuned Gemma is explicitly selected for the agent harness.

## Documented mode/profile matrix

| Candidate | Operational profiles | Request/template controls | Sampling |
| --- | --- | --- | --- |
| Devstral Small 2 24B | instruct/default (one) | No documented thinking toggle or effort levels; omit them | temperature 0.15 from official example |
| Gemma 4 26B-A4B IT | non-thinking; thinking (two) | `chat_template_kwargs.enable_thinking=false/true` | temperature 1.0, top_p 0.95, top_k 64 |
| Granite 4.2 8B | non-thinking; low-effort thinking; full thinking (three) | false; true plus `low_effort=true`; true plus `low_effort=false` | temperature 1.0, top_p 0.95 |
| Qwen3.5-9B | non-thinking general; non-thinking reasoning; thinking coding; thinking general (four) | `chat_template_kwargs.enable_thinking=false/true` plus below sampling | Four documented recipes below |

Devstral's exact upstream identity is `mistralai/Devstral-Small-2-24B-Instruct-2512`, an Apache-2.0 instruction model distributed as FP8. Its official card links llama.cpp GGUF publishers and a Mistral attention-factor correctness fix. Use a current backend containing that fix. Do not invent a reasoning mode or replace the common project system prompt with Mistral Vibe's example prompt. [Mistral model card](https://huggingface.co/mistralai/Devstral-Small-2-24B-Instruct-2512), [merged correctness fix](https://github.com/ggml-org/llama.cpp/pull/17945).

Gemma's developer card lists Apache-2.0, 256K context, thinking enabled by a system-start `<|think|>` control token, and empty thought blocks when disabled. The current canonical Google template injects that token through `enable_thinking`, which defaults false. This permits the project prompt text to remain identical between profiles. Preserve reasoning during ongoing tool-call turns; discard completed older user-turn reasoning. The canonical template was published 9 July 2026 and fixes tool loops and turn closures. [Google model card](https://huggingface.co/google/gemma-4-26B-A4B-it), [Google canonical template](https://huggingface.co/google/gemma-4-26B-A4B-it/raw/main/chat_template.jinja).

Granite's official card dates release to 25 August 2026 and identifies a dense Apache-2.0 model with 128K native context. It explicitly documents full, disabled, and low-effort thinking. `low_effort` causes the template to append `{reasoning effort: low}` to the user message; record this as a documented mode control rather than pretending the rendered prompt is byte-identical. Historical reasoning truncation defaults true. Its vLLM example requires v0.20+ and a repository parser plugin, with qwen3_coder tool parsing; that example is not the selected T4 backend. [IBM model card](https://huggingface.co/ibm-granite/granite-4.2-8b).

Qwen's Apache-2.0 checkpoint thinks by default; disable with `enable_thinking=false`. `/think` and `/nothink` are unsupported. All four recipes use min_p=0 and repetition_penalty=1.0. Thinking-general: temperature1.0/top_p0.95/top_k20/presence1.5. Thinking-coding: 0.6/0.95/20/0.0. Non-thinking-general: 0.7/0.8/20/1.5. Non-thinking-reasoning: 1.0/1.0/40/2.0, following the final Best Practices section. The earlier API section conflicts on that last recipe (0.95/20/1.5); retain this discrepancy in provenance. Strip historical reasoning. [Qwen model card](https://huggingface.co/Qwen/Qwen3.5-9B).

## Immutable weight selections

Official base-model docs determine behavior and licensing. Quantization publishers below are the primary sources for their own downloadable artifacts, not the base-model developers. Devstral and Qwen quantizations are Unsloth; exact plain Gemma IQ4_XS is Bartowski, not Unsloth's distinct UD-IQ4_XS. Granite uses IBM's official GGUF. No substituted model or modified/uncensored checkpoint is selected.

| Candidate | Publisher repository | Immutable revision | Exact filename | Displayed size |
| --- | --- | --- | --- | --- |
| Devstral | `unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF` | `6e458b8add42681bfd023de5eab93637694aaf82` | `Devstral-Small-2-24B-Instruct-2512-Q4_K_M.gguf` | 14.3GB |
| Gemma | `bartowski/google_gemma-4-26B-A4B-it-GGUF` | `10f3b41bcf8d3047f4e136e7197ffc2dd1654c9d` | `google_gemma-4-26B-A4B-it-IQ4_XS.gguf` | 14.2GB |
| Granite | `ibm-granite/granite-4.2-8b-GGUF` | `93f3f6a8938ee922b784cf4e5b4203cd3428df8f` | `granite-4.2-8b-Q8_0.gguf` | 9.35GB |
| Qwen | `unsloth/Qwen3.5-9B-GGUF` | `3885219b6810b007914f3a7950a8d1b469d598a5` | `Qwen3.5-9B-Q8_0.gguf` | 9.53GB |

Granite precision was unspecified in the user's shortlist; Q8_0 is an explicit operational selection. Sizes are rounded publisher values, not verified VRAM demand. Devstral's quant repository metadata says `license: other` although upstream explicitly says Apache-2.0; preserve upstream license provenance and this metadata mismatch.

SHA-256 values published on each file page:

- Devstral: `d14ba9edee1bb4c4996a726deb81e49ae81800a3216f0774634238c380aee496`. [File](https://huggingface.co/unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF/blob/main/Devstral-Small-2-24B-Instruct-2512-Q4_K_M.gguf), [revision](https://huggingface.co/unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF/commit/6e458b8add42681bfd023de5eab93637694aaf82).
- Gemma: `86f0f6ca5f622bca4506f7849eee3459d0cac867b919630132145efd452ee8b9`. [File](https://huggingface.co/bartowski/google_gemma-4-26B-A4B-it-GGUF/blob/main/google_gemma-4-26B-A4B-it-IQ4_XS.gguf), [revision](https://huggingface.co/bartowski/google_gemma-4-26B-A4B-it-GGUF/commit/10f3b41bcf8d3047f4e136e7197ffc2dd1654c9d).
- Granite: `fb66ad5750680c77c76b9dc095961375f14fc88ba15fd5fc084ef6e6701bad77`. [File](https://huggingface.co/ibm-granite/granite-4.2-8b-GGUF/blob/main/granite-4.2-8b-Q8_0.gguf), [revision](https://huggingface.co/ibm-granite/granite-4.2-8b-GGUF/commit/93f3f6a8938ee922b784cf4e5b4203cd3428df8f).
- Qwen: `809626574d0cb43d4becfa56169980da2bb448f2299270f7be443cb89d0a6ae4`. [File](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/blob/main/Qwen3.5-9B-Q8_0.gguf), [revision](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/commit/3885219b6810b007914f3a7950a8d1b469d598a5).

Download using `/resolve/<immutable revision>/<filename>` and verify the hash before loading. File pages above intentionally remain human-readable provenance links.

## T4 serving and bounded execution recommendations

Use the root task's verified current rolling llama.cpp b11557 CUDA12.8 Ubuntu artifact, released 11 October 2026, rather than recompiling or assuming the semantic stable release is newest. Stable v0.6.0 is dated 5 October and points to older nightly b11429. Backend freshness is not proof of model-specific T4 correctness: launch must check CUDA device visibility, reported compute capability, model loading, request parsing, and tool round-trip behavior. [Stable release API](https://api.github.com/repos/ggml-org/llama.cpp/releases/latest), [pinned server docs](https://raw.githubusercontent.com/ggml-org/llama.cpp/b11557/tools/server/README.md).

Server controls: `--jinja` for native function calling; `chat_template_kwargs` forwards reasoning controls; `--split-mode layer --tensor-split 1,1` distributes layers and KV across the two actual devices. This is explicit partitioning, not treating T4x2 as a single 32GB GPU. Devstral/Gemma single-card fit is tight after cache/scratch allocations. Begin with one model/server at a time, one slot, bounded 8K context, modest batches, and record actual placement/memory and all fallback changes. Text-only task does not need a vision projector. Verify rendered template thinking on/off; accepting an unused JSON key does not prove that mode works. [Pinned server docs](https://raw.githubusercontent.com/ggml-org/llama.cpp/b11557/tools/server/README.md).

The four files total about47.4GB; preserve only the active model on the notebook working disk unless space is positively verified. Sequential downloading/serving is safer than starting four servers. Never erase results or recovery artifacts to free model-cache space.

Ten profiles are research candidates: 1 Devstral, 2 Gemma, 3 Granite, 4 Qwen. They are not a guaranteed five-hour completion promise. Start the global clock at notebook entry, including package setup, downloads, TCG boot (previously37–38min), server startup and retries. Keep a shutdown/export reserve. Check measured generation time and remaining budget before each profile. Mark every unstarted profile `deferred_deadline`; mark interrupted transport separately from model/tool/parser failure. Recommended initial coverage order is a direct profile for each model, then low/full thinking modes, then Qwen's extra sampling recipes. Use per-profile ceilings and a global watchdog to end the entire notebook within five hours.

Checkpoint after each profile to durable notebook output: immutable artifact/backend identity, model/mode and effective controls, prompt/environment/task hashes, retry counts, transport/parser/tool outcomes, timing and generated-token totals. Restore that manifest in a later Kaggle session and skip only matching completed profiles. A normal tool round trip and orderly final response is operational success even if the easy task's answer is wrong. Reasoning-only truncation is not orderly completion. Profiles left out by the deadline are pending coverage, not failures, and all smoke data remains excluded from academic runs.
