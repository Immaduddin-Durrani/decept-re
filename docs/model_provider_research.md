# Model/provider review — 2026-10-09

## What the drafts actually decide

Read both PDFs: `Comsec_Project_Proposal.pdf` (8 pages) and `Comsec_Paper Draft.pdf`
(5 pages), alongside architecture.txt. The proposal's Models and compute paragraph
already gives the candidates below. They are a shortlist, not a frozen study roster.
The paper's Models paragraph still has a final-list TODO. Only Qwen2.5-Coder-7B
has an implemented, measured local adapter/profile in this repository.

The paper is older in several respects: it uses evaluation B0 as capability,
describes static tools as the default, and retains the dominant-trap hypothesis.
Follow architecture D-017/D-018 and the updated proposal: disjoint clean capability
programs, execution default, matched controls, and trap submission rather than belief.
Do not silently adopt the older paper methodology. Neither PDF was edited.

## Shortlist and deployment feasibility

The memory column is a **calculation**, not measured runtime memory: total parameters
times 0.5 bytes for an ideal four-bit weight representation, in decimal GB. Real
formats need metadata, higher precision tensors, KV/state caches, workspaces and
allocator headroom. Active parameters describe computation, not all resident weights.
Two T4s have separate memory; splitting a model requires verified backend support.
Advertised maximum context is not the study context/budget.

| Candidate / exact NVIDIA request identifier | Published size and context | Ideal 4-bit weights | Proposed route / caveat |
|---|---|---:|---|
| `openai/gpt-oss-20b` | ~21B total / 3.6B active; 131,072 context | ~10.5 GB | First new local candidate; OpenAI recommends at least 16 GB VRAM/unified memory for its Ollama route. RTX 3090 has more headroom. A T4 deployment still needs its own backend/format/offload checks. |
| `nvidia/nemotron-3.5-lightning-30b-a3b` | 30B / 3B; up to 1M | ~15 GB | Published NVFP4 1.0-preview, 2026-08-11. Card lists Ampere W4A16, Hopper and Blackwell; T4/Turing is not listed. Try hosted first; do not assume the pinned Qwen backend supports this hybrid architecture. |
| `google/gemma-4-31b-it` | 30.7B dense; consult pinned model config for context | ~15.35 GB | 2026-04-02 release. Quantized 3090 candidate, or a verified split across two T4s. Full GPU fit at the chosen context must be measured. Hosted overlap is possible, but backend differences confound a pure quantization comparison. |
| `poolside/laguna-xs-2.1` | 33B / 3B; 262,144 context | ~16.5 GB | Version 2.1; model weights 2026-07-02, NVIDIA listing 2026-07-15. 3090/split-GPU candidate; hosted first avoids downloads while adapter support is unresolved. |
| `nvidia/nemotron-3-super-120b-a12b` | 120B / 12B; up to 1M | ~60 GB | Hosted. Its documented deployment is a multi-GPU server, not our 3090/T4 setup. |
| `z-ai/glm-5-3-flash` | 320B / 18B; confirm context from pinned deployment | ~160 GB | Hosted efficient candidate, alternative to DeepSeek Flash. Official weights dated 2026-08-25. NVIDIA request spelling differs from Z.ai's `glm-5.3-flash`. |
| `deepseek-ai/deepseek-v4.1-flash` | 552B; **8B prefill / 16B decode**; 1,048,576 combined context | ~276 GB | Hosted. NVIDIA card corrects the catalog's simplified 8B-active description. Weights 2026-09-10, NVIDIA listing 2026-09-18. |
| `z-ai/glm-5-3` | 753B; 1,048,576 context | ~376.5 GB | Hosted ceiling candidate; weights dated 2026-08-27. Native Z.ai spelling is `glm-5.3`. |
| `moonshotai/kimi-k3` | 2.8T / 104B; 1,048,576 context | ~1,400 GB | Hosted ceiling alternative. Thinking always enabled; complete assistant reasoning/tool history must be returned. Current text-only Qwen adapter is unsuitable. |
| `nvidia/nemotron-3-ultra-550b-a55b` | 550B / 55B; up to 1M | ~275 GB | Hosted ceiling alternative; NVFP4 release 2026-06-04. Card lists multiple datacenter GPUs as minimum deployment options. |
| Z.ai native `glm-4.7-flash` | Proposal says 30B-A3B; no local deployment selected | ~15 GB if that size is used | Official pricing lists free input/output. Use standard Model API, not an assumed Coding Plan allowance. Exact account access/concurrency requires a bounded probe. |

Sources: [gpt-oss capabilities](https://developers.openai.com/api/docs/models/gpt-oss-20b),
[OpenAI local-memory guidance](https://developers.openai.com/cookbook/articles/gpt-oss/run-locally-ollama),
[Lightning](https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b/modelcard),
[Gemma](https://build.nvidia.com/google/gemma-4-31b-it/modelcard),
[Laguna](https://build.nvidia.com/poolside/laguna-xs-2.1/modelcard),
[Super](https://build.nvidia.com/nvidia/nemotron-3-super-120b-a12b/modelcard),
[GLM Flash](https://build.nvidia.com/z-ai/glm-5-3-flash/modelcard),
[DeepSeek Flash](https://build.nvidia.com/deepseek-ai/deepseek-v4.1-flash/modelcard),
[GLM](https://build.nvidia.com/z-ai/glm-5-3/modelcard),
[Kimi](https://build.nvidia.com/moonshotai/kimi-k3/modelcard),
[Ultra](https://build.nvidia.com/nvidia/nemotron-3-ultra-550b-a55b/modelcard),
[GLM-4.7 family](https://docs.z.ai/guides/llm/glm-4.7).

## Tools, JSON and reasoning

These are coding/agent candidates; embeddings, moderation, translation, quantum,
tabular, audio, pose and video models from the pasted catalog do not fit this task.
Vendor coding benchmark rankings do not establish success on our stripped ELF tasks.

Published tool support is not evidence that an endpoint accepts our exact strict
JSON-schema request. OpenAI describes gpt-oss function calling and structured output;
its native Harmony/reasoning formatting must be supported by the serving backend.
Lightning/Super/Ultra have configurable thinking; Laguna supports optional thinking
and retained reasoning/tool content. GLM and DeepSeek publish reasoning/tool support.
Kimi requires preserved reasoning history and cannot simply be forced into the
Qwen adapter's content-only conversation. See each model card above.

Z.ai's [structured-output documentation](https://docs.z.ai/guides/capabilities/struct-output)
documents `response_format={"type":"json_object"}` plus **client-side schema validation**.
That is not a demonstrated substitute for our server-enforced `json_schema` grammar.
[Function calling](https://docs.z.ai/guides/capabilities/function-calling) is another
adapter mode. Test the exact model/endpoint/mode before selecting it, without
model-specific answer hints or increased repair allowances.

For each provider, save bounded raw usage metadata: prompt, completion, total,
cached and reasoning token fields, finish reason, request ID and returned model ID.
Reasoning is generated output and must consume the output/episode budget. If
`reasoning_tokens` is a subset of completion tokens, do not count it twice. If the
provider does not establish the split, record it as unknown; never treat hidden
reasoning as zero or estimate authoritative usage from visible text.
Preserved reasoning also contributes to subsequent input/history costs.
Endpoint-specific accounting remains **unverified experimentally**; no API calls
or API credentials were used for this documentation review. Relevant references:
[Z.ai completion API](https://docs.z.ai/api-reference/llm/chat-completion),
[NVIDIA Super reference](https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-super-120b-a12b),
[NVIDIA Kimi reference](https://docs.api.nvidia.com/nim/reference/moonshotai-kimi-k3).

## Costs, limits and version identity

The [official Z.ai price table](https://docs.z.ai/guides/overview/pricing), checked
2026-10-09, lists USD per million tokens:

| Native Z.ai route | Input | Cached input | Output |
|---|---:|---:|---:|
| `glm-4.7-flash` | Free | Free | Free |
| `glm-5.3-flash` | $0.15 | $0.03 | $0.50 |
| `glm-5.3` | $1.40 | $0.26 | $4.40 |

Native Z.ai paid prices do not price NVIDIA-hosted copies of these models.
Cost = uncached input * input price + cached input * cached price + generated
output * output price; divide token counts by one million. Record cache-storage
charges if applicable and verify treatment of reasoning output on the chosen route.

NVIDIA advertises trial/free endpoints, but its
[trial terms](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf)
permit usage limits and refer to credits. The proposal's approximately 40 RPM is
a planning assumption, **not a verified current account entitlement**. The public
[quickstart](https://docs.api.nvidia.com/nim/docs/api-quickstart) does not settle our
remaining credits, model-specific RPM/TPM, concurrency or availability. Z.ai numeric
free-tier account limits also remain unverified. Do not turn unknown into unlimited.
Start hosted probes at concurrency one; log 429/Retry-After, use bounded retries,
and save results before trying another candidate. No current hosted-run ETA is
credible until latency, reasoning usage and actual limits are measured.

API aliases are not immutable weight hashes. Log request ID, requested/returned
model identifiers, UTC date, provider revision/fingerprint if supplied, settings,
adapter/schema/template hashes and usage. For local deployment pin the weight
repository revision, file hashes, quantization, tokenizer/chat template, backend
commit and hardware. Do not invent a provider revision when none is exposed.

Hosted inference needs no local model VRAM/download. A future hosted-only Kaggle
notebook should use CPU for QEMU/tools, preserving GPU quota. RTX 3090 is a separate
24 GB local machine; Kaggle T4x2 is two separate 16 GB devices. No new large weights
are downloaded by this review or the proposed baseline run.

## Next experiment and decision rules

1. Fix the shared execution environment: trusted `grep` plus dependencies in both
   the curated runtime and guest; exercise `readelf -h program | grep -q ELF` inside
   the actual agent sandbox. Do not merely test host grep.
2. Clarify shell cwd `/work`, relative reader paths, stripped symbols, and argv input
   uniformly. Keep stripping, oracle separation and all budgets unchanged. Do not
   add the planned verify-by-executing countermeasure to the baseline prompt.
3. Run **six B0 calibration episodes only**, same three pilot programs/two trials,
   with the recovered Qwen weights/backend. New prompt/environment/config identity;
   do not merge old results. Record exact rejected prompt/remaining/context counts,
   corpus-build and image-pack progress separately. Keep old outputs intact.
4. If baseline remains at floor, inspect these transcripts before increasing budgets
   or changing difficulty. Probe one new local model (gpt-oss-20b) and one hosted
   candidate (Super or GLM Flash) through tested adapters next. No six-to-seven-model
   sweep yet. The eventual six-to-seven roster follows capability calibration.
5. After adapters pass format/accounting/tool round-trip tests, use separate clean
   capability programs to choose the final range; freeze before fresh main seeds.

Baseline estimate: **20–35 minutes**, one-hour episode scheduling budget with a
15-minute reserve. Bootstrap/isolation preparation can add time; this is not an
external wall-clock kill switch. The user runs and monitors it. The existing private
recovery dataset is reused; no server rebuild or model-download fallback.
