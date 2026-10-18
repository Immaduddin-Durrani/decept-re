Latest recovery 2026-10-18: Nano Omni and Laguna both passed later unchanged-request checks (2.234s and 1.343s). Nano reproduced a provider worker-capacity error inside HTTP200 SSE; the checker now retains bounded credential-redacted details and classifies capacity exhaustion. Laguna's original cause remains unknown. Separate diagnostics:3requests/132tokens+32768unknown reservation within4requests/131072tokens/480s. Original failed observations stay unchanged. Availability does not establish serving compatibility or eligibility. See [recovery evidence and handoff](D:/Comsec/Project/docs/tier0_step5_serving.md).

Original scan2026-10-18: User authorized a live scan of all14candidate IDs;10correct replies,2deadline stops,2processing errors.15HTTPrequests/1219tokens+131072unknown reservation/260.859seconds,within separate caps. See [shared setup reference](D:/Comsec/Project/docs/shared_setup_reference.md) and architecture0.34. Earlier not-run statements below describe preparation history.

---

# Reusable NIM endpoint smoke checker

Saved for future use; **no live catalogue/API probes have been launched with this checker**. Five offline tests passed. It does not change the study roster, study adapter or issued budgets.

The script [check_nim_endpoints.py](D:/Comsec/Project/scripts/check_nim_endpoints.py) uses [nim_endpoint_health.json](D:/Comsec/Project/configs/nim_endpoint_health.json) for the candidate families supplied by the user. Exact IDs are discovered through `/v1/models`; punctuation-normalized family matching handles catalogue/API differences without substituting unrelated versions. Missing families and all unmatched API IDs are retained for review. This curated family list is not an exhaustive semantic classification of every present or future agentic model.

NVIDIA's [catalogue](https://build.nvidia.com/models?api-key=false&label=Chat), checked 2026-10-18, advertised these families as free endpoints and displayed a deprecation warning for the full GLM-5.3 model. That observation does not establish account entitlement, remaining credits or future prices. NVIDIA's [API reference](https://docs.api.nvidia.com/nim/reference/llm-apis) also uses different API identifiers from some catalogue slugs. The registry retains dated sources rather than unsupported benchmark rankings.

## Preview without network access

```powershell
& 'D:\Comsec\Project\.venv\Scripts\python.exe' -B 'D:\Comsec\Project\scripts\check_nim_endpoints.py'
```

## Future bounded run

After authorizing the separate smoke workload, this example limits it to **30 total HTTP requests, 600,000 reported-plus-reserved tokens and 3,600 seconds**, with one request at a time. This is a proposed health-check allowance, not reuse of the serving/study allowance. No run has been issued yet.

```powershell
& 'D:\Comsec\Project\.venv\Scripts\python.exe' -B 'D:\Comsec\Project\scripts\check_nim_endpoints.py' --run --max-requests 30 --max-tokens 600000 --max-seconds 3600 --workers 1 --update-architecture
```

Estimated execution: **1–10 minutes if endpoints respond promptly; up to the declared 60-minute cap** when many requests stall. Each request has a **180-second total subprocess deadline**, including connection/headers/body. A stream cannot run indefinitely by sending occasional bytes. At most two workers are allowed; one is the default to avoid bursts and reduce rate-limit interference. There are no automatic retries or provider/model fallbacks.

Each invocation creates a new UUID directory under `data/nim-endpoint-health/` and refuses an existing output directory. `REGISTRY.json`, numbered per-request observations, `LEDGER.json` and `SUMMARY.json` preserve history. The discovery request counts against the request cap. Each inference reserves 32,768 unknown-use tokens **before** dispatch; this is an accounting reservation, not a claim about model context size. Known usage settles the reservation; missing usage, errors and killed requests keep it. Unexpected usage beyond the reservation is recorded and stops new requests. A forced termination may leave only partial evidence and its conservative ledger; preserve that directory rather than resetting it.

The only model prompt is `Return only the decimal product of 17 * 23.` with 512 output tokens and streaming usage requested. There are no binary/source/answer-key/trap-table/study-history payloads or VM launches. The key is loaded locally from `NVIDIA_KEY` in the environment or ignored `.env`. It is not saved or printed. Redirects are refused; request headers, raw error bodies and reasoning text are not exported. No new dependency was added; existing pinned python-dotenv is used.

## Interpreting observations

HTTP 200 alone is insufficient. A completed stream with final `391` is `responded_correct`; truncation, absent final text, wrong arithmetic and incomplete streams are distinct. A profile/request rejection, authentication/access problem, rate limit, HTTP 410 and total deadline are distinct statuses. None alone proves permanent model unavailability. The generic profile may not suit a model that requires special parameters or a larger reasoning allowance; test its documented profile separately before excluding it.

Time to headers, first reasoning-or-content and first final content are separate. They are one-shot health observations, not a comparable coding benchmark or reliable latency ranking across reasoning defaults. Smoke success does not establish native tool calling, multi-turn study compatibility, open-weight eligibility or clean-program capability.

`--update-architecture` prepends a dated health observation under section 0, retaining older observations and the mandatory final section. It does not change roster/configuration/freeze decisions. Without this flag the architecture file is not edited. Review results and the unmatched list before expanding the registry; do not silently substitute versions or select the fastest model as the study roster.

## Z.AI key and pricing

The user reports adding `Z.AI_API_KEY` to the local `.env`; it was not read, printed, tested or sent by this work. This NIM-only checker does not use it.

[Z.AI official pricing](https://docs.z.ai/guides/overview/pricing), checked 2026-10-18, lists GLM-5.3 at **$1.40 input / $4.40 output per million tokens** and GLM-5.3-Flash at **$0.15 / $0.50**. Free cached storage does not make inference free. GLM-4.7-Flash and GLM-4.5-Flash have free input/output, but they are different models. Account-specific credits or promotions have not been verified.

Z.AI's [quick start](https://docs.z.ai/guides/overview/quick-start) documents a different endpoint, `https://api.z.ai/api/paas/v4/chat/completions`; its Coding Plan uses a dedicated route. A future switch requires explicit provider/profile identity, payload/usage/reasoning/tokenizer checks and bounded serving validation. Completed NVIDIA outcomes remain NVIDIA outcomes. No provider substitution or paid API calls were made.

User decision (2026-10-18): ignore the Z.AI key and continue NVIDIA NIM. No Z.AI provider integration or requests are scheduled.
