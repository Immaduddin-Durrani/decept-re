Superseded for new runs by [v3 continuation](nim_b0_v3.md). This page describes historical v2.

# Nemotron baseline diagnostic, version 2

The version 1 reader placed decoded ELF bytes in the model history, expanding
about 13 KB into 70 KB of escaped JSON. Its admission guard stopped the next
request and the common episode handler incorrectly scored that as model failure.
The original archive and results remain unchanged and excluded from capability
comparisons.

Version 2 uses the same Nemotron Super non-thinking profile and the same two
public binaries. The shared `text-feedback-v1` policy marks output containing
binary control characters or Unicode replacement characters as unsuitable for
text history. It preserves return status and explicitly reports withholding.
It applies to reader and shell output across arms. The runner saves original
bounded decoded tool results separately; exact ELF bytes are saved separately.
Decoded output is not a byte-preserving copy of the original binary.

Hosted admission uses a provider-count anchor for an unchanged prefix plus
UTF-8 byte estimates for added content and framing allowances. It labels these
as estimates, never exact tokenizer counts. If needed it removes complete oldest
action/feedback rounds while preserving system/task messages and the latest
action/feedback. Original and fitted histories and removal counts are saved.
It reserves 1,024 completion tokens and 64 context tokens. If the protected
history cannot fit this conservative estimate, it stops with `AdapterStop`.
The exact remote tokenizer is unavailable; this policy can still conservatively
stop a request that would actually fit. Actual provider usage is charged and
checked after each response, without double-counting reasoning-token subsets.

Adapter stops use the existing schema's `infra_error`, `error_class=other`,
with an explicit `adapter_guard_stop` message, null outcome/failure label and a
separate diagnostic summary class. API errors also remain infrastructure errors.
Local client `ContextFull` behavior is unchanged. No old rows are relabelled.

The notebook authenticates its pinned base source, shared-module overlay,
adapter, runner and public binaries separately. The overlay is allowlisted,
embedded and hashed into a new experiment identity; it is not an unrecorded
edit to the old source archive. Private oracle material is regenerated and
validated on the trusted host. Rebuilt target hashes must match the salvaged
public bytes before task episodes; guest isolation remains mandatory.

Before episodes it runs offline checks using both exact ELF files, the existing
six API probes, a new two-turn reader-feedback API probe, and fresh QEMU/S4
checks. The new API probe supplies format instructions and is a technical
gate, not task success or a capability measurement. The task prompt and model
profile stay the same; feedback and history policies are the explicit changes.

Open the private notebook:
https://www.kaggle.com/code/zalzalakhan/decept-re-nemotron-super-b0-capability-check

Keep Accelerator **None** and Internet **On**. Add and enable `NVIDIA_KEY`
in Kaggle Secrets, then set `APPROVE_RUN=True`. Deployment defaults to False;
uploading the notebook does not start inference or VM setup. Check current
provider access/request allowance before starting. Maximum 60 requests and
150,000 reported all-scope tokens; 90-second request timeout, no API retries.
Estimate 15–25 minutes, 30-minute scheduling budget; each task has a 300-second
agent limit, 24 turns, 49,152 cumulative tokens and 16,384 context cap.
The scheduling budget is not an external whole-notebook kill switch.

Outputs are in `/kaggle/working/nim-super-b0-<timestamp>/`. Download the small
`nim-b0-results.zip` after completion or failure, especially before closing the
session. It includes API requests/responses, admission histories, original tool
evidence, results, checkpoints, transcripts and failure reports; excludes private
oracles, source material and dependencies. A stopped run starts a new diagnostic
attempt on rerun; completed artifacts remain separate. Cross-session guest RAM
resume is unsupported. User monitors; assistants do not poll.

Only an oracle-accepted submission establishes success. Guarded deployment and
offline regression passes do not establish live API compatibility or solving
ability. The study remains unfrozen; version 1/2 outcomes must not be pooled.
