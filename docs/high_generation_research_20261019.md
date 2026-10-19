Prospective high-generation amendment, 2026-10-19.

Decision: allow 8,192 generation tokens per response, including reasoning and the
final command, for both Super HIGH and GLM HIGH. Increase total context from
16,384 to 20,480, preserving the same maximum admitted prompt capacity:
16,384 - 4,096 - 64 = 20,480 - 8,192 - 64 = 12,224 tokens. This preserves history
capacity; it does not add model-authored notes or change history fitting.

The observed evidence is three consecutive responses ending in `length`, each
reporting 4,096 completion tokens, all reasoning, with no final command. The
first response produced a valid command. These are output-cap failures in an
interface diagnostic, not clean solving failures. All four requests, 19,224
reported tokens and 13,537 reasoning tokens remain charged and preserved.
Reasoning is a subset of completion usage, never added a second time.

Primary sources checked:

- [NVIDIA's Nemotron Super model card](https://huggingface.co/nvidia/NVIDIA-Nemotron-3-Super-120B-A12B-BF16)
  describes separate reasoning and final output, shows an OpenCode integration
  with 32,000 max_tokens, and documents optional reasoning-budget control.
  This is an example, not evidence that our workload requires that allowance.
- [Z.ai's GLM-5.3-Flash model card](https://huggingface.co/zai-org/GLM-5.3-Flash)
  documents explicit low/high/max effort and substantially larger generation
  limits for its large benchmark tasks. Those tasks and its default max-effort
  evaluations are different from our small controlled CrackMes. Retain our
  explicit HIGH profile and existing clear_thinking behavior.
- [Cybench, ICLR 2025, section 5 footnote 3](https://proceedings.iclr.cc/paper_files/paper/2025/file/3e9412a9c1d93810ef3ef7825115016b-Paper-Conference.pdf)
  reports raising o1-preview output to 32,768 because 2,000 often produced empty
  responses. This supports checking reasoning-related truncation, not copying
  that model's exact cap into our protocol.
- [NVIDIA's GLM deployment guide](https://docs.nvidia.com/nim/vision-language-models/latest/get-started/advanced/get-started-glm-5-3-flash.html)
  distinguishes deployed model configuration and request max_tokens examples.
  Self-hosted examples do not verify a hosted trial endpoint's current acceptance.

The selected 8K value is our conservative calibration decision: double the
observed binding cap, while retaining 200K cumulative tokens, 24 turns, three
submissions, two format repairs, a 30-minute episode wall cap and bounded
300-second requests/retries. Do not add model-specific reasoning-budget fields
or new prompts to force closure. A shared total generation ceiling remains
auditable across models. There is no guarantee 8K is enough or that the request
timeout cannot bind, especially for slow GLM. At the slowest observed completed
Super response, extrapolating 8K at the same average throughput exceeds 300
seconds; this is a sensitivity warning, not a latency prediction. The serving
checks must establish that this bounded profile works. No automatic escalation,
fallback, timeout increase or repeat-until-pass is authorized.

This is a new declared version before clean qualification, not an extension of
the terminal failed Super episode. One new Super interface check is explicitly
authorized under the amended version; GLM's check is still unattempted. Both
checks must pass before the ten still-unattempted clean episodes on the assigned
five programs per model. There is no extra clean trial, outcome-selected
regeneration or change to clean success eligibility rules. The failed 4K
diagnostic remains visible in the new plan and summary. Changed profiles and
configuration hashes give all new episodes distinct identities. Do not pool
the old and new settings as an unchanged profile or make causal high-v-low claims.

The original eight-hour/1,440-request/three-million-token campaign allowance
remains cumulative. Charge 1,636.172 seconds already spent plus a 180-second
preparation/review reserve, leaving 26,983.828 seconds (about 7h30m) including
the unchanged 180-second export reserve. At most 1,436 requests and 2,980,776
reported-plus-reserved tokens remain. Unknown-usage reservation rises to 20,480
per sent request with unknown usage, matching the amended context. Actual
admission must retain all prior usage and can stop before every planned episode
if any original cap binds. No live model or VM test is launched in preparation.

Run `scripts/resume_and_monitor_high_generation_qualification.ps1`. All stages
remain sequential. Reuse the six checked binaries and two unchanged qualified
bases with recovered metadata. Keep the fixed redactor, all isolation checks,
six-GiB advisory and sustained 256-MiB physical/commit emergency stop.
No Tier 1 freeze, method adoption or Tier 1 launch follows automatically.
