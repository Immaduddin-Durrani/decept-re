# Kaggle inference + Windows WHPX feasibility — 2026-10-13

User proposal: local Windows trusted agent/runner and offline QEMU/WHPX analysis/
oracle guests; Kaggle T4x2 runs model inference only, reachable through HTTPS.
Technically plausible and removes all guest Java/Ghidra/TCG work from Kaggle.
Inference backend remains outside the untrusted guest, as with hosted NIM.
This is a proposed new platform combination, not deployed or live validated.

Official-source findings:

- Ollama documents OpenAI-compatible chat completions and Cloudflare tunnelling:
  https://docs.ollama.com/api/openai-compatibility
  https://docs.ollama.com/faq
  The local-server `api_key='ollama'` is required by the client but ignored by
  Ollama. It is not authentication. Protect the service with a real bearer-token
  gateway/appropriate tunnel access controls; allow only needed inference routes.
  Official Cloudflare example includes `--http-host-header=localhost:11434`.
- Ollama can place fitting models on one GPU and spread larger ones over available
  GPUs. This is not proof our artifacts/context fit or that both T4s are used:
  https://docs.ollama.com/faq#how-does-ollama-load-models-on-multiple-gpus
  Verify actual offload, context/KV memory and token counts. OpenAI-compatible
  Ollama context is set through model configuration (`num_ctx`), not a standard
  chat-completions context-size parameter. Default tags do not preserve our
  pinned GGUF checksums, templates, reasoning modes or backend settings.
- Cloudflare Quick Tunnels are temporary development/testing endpoints, with no
  uptime guarantee and no SSE support. Noninteractive clients cannot use the
  interactive email-PIN restriction:
  https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/
  Ordinary chat clients must explicitly use nonstreaming calls through this path.
- Cloudflare lists a125s proxy read timeout; increasing Python timeout alone
  cannot remove that edge limit:
  https://developers.cloudflare.com/fundamentals/reference/connection-limits/
  Cold loads or long thinking/generation may exceed it. For a robust diagnostic,
  use an authenticated submit/job-ID/poll gateway with request deduplication,
  bounded queues and restart receipts, or a verified streaming-capable transport.
  This is a proposed implementation, not an existing supported project adapter.
- Kaggle documents12h CPU/GPU session maximum and remote Jupyter connections:
  https://www.kaggle.com/docs/notebooks
  https://www.kaggle.com/discussions/product-feedback/302908
  A sleep loop does not override maximum lifetime, GPU quota or session removal.
  Preserve our4–5h GPU diagnostic budget rather than adopting an infinite loop.
- Reviewed official terms/AUP and searchable notebook documentation:
  https://www.kaggle.com/terms
  https://www.kaggle.com/aup
  Could not establish explicit approval for arbitrary public tunneled inference
  hosting. Documented remote Jupyter support is not proof that every tunnelling
  use is approved. Kaggle-side tunnel reachability and platform-policy support
  remain unconfirmed; do not label the proposal banned or formally approved.

Project-specific recommendation: retain the pinned llama.cpp/GGUF serving setup
for reproducibility rather than switching immediately to unpinned Ollama/latest
tags. A minimal short control followed by the existing rich-task three-round
diagnostic should validate service authentication, transport, actual usage,
reasoning/profile fidelity and end-to-end WHPX commands. Exact backend/model
artifacts, platform/timing, token accounting and checkpoints must be recorded.
No silent NIM fallback, guest network, guest GPU passthrough or oracle exposure.

The current llama adapter is loopback-only and assumes llama.cpp tokenizer/count
routes and response contracts. A remote adapter/authentication/timeout layer is
required; changing its URL alone or dropping in the pasted OpenAI client is not
a validated substitution. Journal requests and unknown usage locally, avoid
duplicate requests after connection loss, and resume interrupted profiles in
fresh guests. Keep final results/checkpoints on Windows; small server evidence
on Kaggle, with bounded saving/shutdown and user-owned progress monitoring.

This research does not change the selected models or launch a GPU notebook.
