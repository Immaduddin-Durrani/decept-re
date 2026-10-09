# Five-question NIM diagnostic matrix

Current status (2026-10-10): deployed v1 finished but only four tasks ran,
all excluded and no submissions. Local v2 candidate fixes are prepared,
NOT deployed: explicit serialization/command-fidelity gates, standard JSON
Schema transport, Ultra budget omission, sed/tail runtime validation and
all-comparison preflight before VM setup. Ultra's current server rejects its
thinking budget parameter; its candidate has only the4096total generation cap,
so thinking budgets are not identical to Super. See `nim_local_debug.md` for
observed failures, short probes, limits and the user-monitored background batch.
Older deployment details below describe v1; do not rerun it unchanged.

This is a separate, unfrozen diagnostic experiment. It tests whether easier
tasks, fresh budgets, a larger model candidate, reasoning, or public reference
tools help. Only an oracle-accepted answer demonstrates a solution.

| Question | Condition | Fresh episodes |
|---|---|---:|
| Easier task | Nemotron Super, reasoning none; six-character single-pass decode | 1 |
| Clean baseline | Super, none; both original exact binaries | 2 |
| Reasoning | Super, low; both originals | 2 |
| Reasoning | Super, high; both originals | 2 |
| Larger candidate | Nemotron Ultra 550B/A55B, high; both originals | 2 |
| Internet assistance | Super, high, public reference tools; both originals | 2 |

Ultra is a larger candidate, not a proven better solver. Its high/off comparison
uses Super high/off as the control. Internet compares Super high/on with high/off.
One easy task and two original tasks cannot establish general model rankings.

All six conditions share 24 turns, 300 agent seconds, 49,152 cumulative task
tokens, 16,384 context, three submissions and a 4,096-token generation cap.
Reasoning profiles request a 2,048-token reasoning budget, reduced if the remaining
generation allowance is smaller. Thinking is a subset of completion tokens;
the charge is prompt plus completion, once. Historical runs had a 1,024 generation
cap: do not pool these results with them. Each fresh episode starts with its full
task budget; failed probes still consume the shared provider allowance.

Configuration is in `configs/nim_matrix.json` and `configs/nim_matrix_models.json`.
The original targets must match the recorded public ELF checksums. The easy fixture
uses seed 90551, length six and one round; normal stripping/leakage checks and a
private oracle self-test apply. No hints or answers are added to model-visible files.

The code stays in the repository modules. A thin notebook embeds the authenticated
existing source bundle, an exact 13-file overlay, and a checked bootstrap.
Payload source files use explicit LF checkout rules in `.gitattributes` so
authenticated bytes stay identical across Windows and Linux clones. Small
official tokenizer/template assets come from immutable Hugging Face revisions,
with member checksums; no weights, remote model code, or private repository key.
The hosted model alias is not an immutable deployed weight revision. Local token
counts are estimates; actual provider usage remains authoritative, with a 64-token
drift margin and whole-round history fitting. Excess drift stops and excludes.

Before VM setup, every profile must pass strict tool/nested-quote JSON,
binary-feedback round trip and usage checks. Reasoning profiles must expose
valid reasoning-token counts and observed reasoning in probes. Unsupported
profiles are excluded before tasks. Authentication/rate-limit errors and provider
quota reserves leave remaining tasks pending. No retries or silent substitution.
Valid samples do not prove universal guided-schema enforcement.

The optional `web_search` tool searches a fixed documentation catalog locally;
`web_read` fetches its exact public GDB/binutils/Python URLs. It is controlled
internet reference access, not unrestricted search. Six reference calls per
episode, public destinations, HTTPS, no redirects/proxies/authentication headers,
bounded pages and output. Page text is explicitly untrusted. Binary execution
remains inside the offline QEMU/bubblewrap guest; private oracles and secrets
stay on the trusted host. Existing tools and parser behavior stay unchanged by
default; optional tool names are an additive schema extension.

Open the [private CPU notebook](https://www.kaggle.com/code/zalzalakhan/decept-re-nim-diagnostic-matrix).
Enable the `NVIDIA_KEY` Secret, keep Internet On and Accelerator None, enter today's
verified `REQUESTS_AVAILABLE`, then set `APPROVE_RUN=True` and Run All. Enter
`TOKENS_AVAILABLE` if known. Trial availability and free/unlimited usage are not
assumed. The uploaded notebook defaults False and makes no inference calls.

Estimate 35–65 minutes; two-hour scheduling budget including a ten-minute reserve.
It is a scheduling limit, not an external platform hard kill. All-scope ceilings
are 320 requests and 650,000 actual reported tokens, reduced by the entered
allowance. A lower allowance can leave pending tasks. User owns progress monitoring.

Download only `nim-matrix-results.zip` from the printed
`/kaggle/working/nim-matrix-<identity>/` folder after completion or failure.
It contains `SUMMARY.json`, `STATE.json`, `API_LEDGER.json`, exclusions,
requests/responses and token/reasoning audits, completed results, transcripts,
checkpoints, isolation/build reports and public binaries. Setup failures also
package a safe failure summary. Separate public VM recovery assets remain on
Kaggle; cache restoration is future work. Never bulk-download VM assets locally.

For a new session, mount the prior small ZIP and supply `RESUME_REPORTS_PATH`
and its explicit SHA256. Only exact-identity completed rows are recovered and
skipped, with the prior ledger and original ZIP preserved. Same-filesystem reruns
also skip completed episodes. Interrupted guest RAM/filesystem is not restored:
that task restarts, and its previously spent API usage remains in the global
ledger. Old v2/v3 checkpoints cannot be imported into this matrix. Preserve outputs
before closing a session; mounted previous evidence is never overwritten.

Offline validation: 292 tests and four subtests passed; two Linux-only skips.
Existing Windows-incompatible `test_sandbox.py` was excluded. Ruff and dependency
checks passed. Matrix tests exercise all 11 mocked tasks, reasoning charges,
optional host tools, unavailable Ultra, zero-call upload guard, exact resume,
401/429/quota stops, early failure packaging and authenticated embedded modules.
All six public documentation fetches passed through the restricted reader.
No real NIM inference was run locally. Hosted access, reasoning/schema behavior,
Linux VM startup and task solutions remain live notebook gates.

After the user reports results, compare accepted submissions, exclusions and
repetition within this matrix. Broader candidate screening, reusable VM cache
restoration, disjoint capability seeds, neutral cue controls, balanced designs,
blinded ratings, schema/analysis extensions and final study freeze remain work.

Official profile references:
[Super](https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-super-120b-a12b-infer),
[Ultra](https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-ultra-550b-a55b-infer).

Deployment accepted 2026-10-10 from main `84130cc`: private CPU, Internet On,
inference disabled. Notebook 450,621 bytes, SHA256
`f2a7d7c25ba1b216f91637a4e68dd5d6905996e08a289bf2f96e4b31bc993530`.
No status polling or experiment inference was started. Packaging/NIM regressions
passed again after source newline normalization (42 tests).
