# Protected research evidence

Recorded at the user's direction on 24 November 2026.

All future storage audits and cleanup proposals must treat original research evidence as protected. Retain the full per-request payload and fitted message history, original prompts and effective prompt versions, responses and provider-returned reasoning, stream chunks and partial streams, errors and transport timing, full conversations, tool calls and outputs, submission/oracle records, results, checkpoints, measured usage and unknown reservations, elapsed-time accounting, qualification records, configuration/source bindings, recovery lineage and evidence manifests.

This applies to Tier 1, the discontinued Muse follow-up, the Nemotron guidance follow-up and their diagnostic or unsuccessful attempts. A completed result, a discontinued study, an infrastructure failure, an apparent duplicate, a published summary or a current hash does not authorize deleting its original evidence. A summary, inventory, hash or reconstructed record does not replace the retained bytes.

Protected local evidence roots include these directories and any files or shared assets referenced by their retained records.

- `data/tier1-campaign/`
- `data/tier1-freeze/`
- `data/studies/runtime-guidance96-v1/`
- `data/studies/runtime-guidance80-nemotron-v3/`
- `data/external-episodes/` (including readable `turn-logs`, fitted requests, responses and partial streams)
- `data/diagnostics/`
- `data/team-allocation-local/`
- Existing evidence archives, audit inventories and source backups.

Keep the latest consistent VM snapshots and associated guest state for every active, paused, deferred, interrupted or unresolved episode. The discontinued Muse checkpoints remain protected while their disposition is unresolved. Completed-episode image retirement is governed by the existing future-episode retention policy and a separately authorized, verified retirement decision. Protect the underlying chat/API/tool/oracle evidence throughout image retirement.

Cleanup audits must list these artifacts as retained research evidence, exclude them from default deletion lists and identify unresolved recovery dependencies. A future deletion or replacement of protected originals requires the user's explicit authorization for the specific artifacts after the retained evidence and consequence are documented. This retention instruction authorizes documentation only.

Evidence remains private on its originating host. Publish sanitized metadata and hashes to shared progress, with references to existing originals. Keep credentials out of stored/public logs, and keep raw conversations, submitted values, model commands and VM images out of ordinary Git. Record incomplete provider responses and missing evidence honestly. Preservation does not establish that every request received a complete response.

See [the episode retention policy](future_episode_retention.md) and [research reporting rules](team-progress/RESEARCH_REPORTING_RULES.md).

## Operational audit and progress requirements

### Protected record inventory

Preserve the original evidence for each episode, turn and provider attempt:

- Complete outgoing provider payloads: effective system/task prompts, guidance,
  message history, tool feedback, context/budget/notes additions and settings.
- Incoming responses, provider-returned reasoning, SSE chunks, partial streams,
  errors, transport timing, response headers and usage records.
- Complete conversation transcripts, context/admission snapshots, checkpoints,
  tool/command outputs, oracle submissions/results and acceptance receipts.
- Configuration, binary/source/prompt hashes, exact-byte evidence manifests,
  accounting, unknown-usage reservations, ledgers and attempt/continuation links.
- Original qualification evidence and every source record referenced by a
  qualification cache or scientific result. Retain VM snapshots needed for
  paused/deferred continuation and their receipt/seal files.

This includes the raw captures under
data/studies/runtime-guidance80-nemotron-v3/<worker>/ and historical Muse/Tier 1
records. All four instruction/runtime conditions and both trials are covered.
Solved, unsolved, completed, failed, interrupted, excluded and superseded
attempts receive the same retention protection. Context fitting does not
justify deleting older history: preserve both full history and actual fitted
requests. A provider failure may yield only a partial response; retain it and
its error, without claiming unavailable content was captured.

## Audit and cleanup rule

Auditing is not authorization to delete originals. Do not remove or overwrite
scientific evidence because it is old, large, completed, unsuccessful,
duplicated in an export, excluded from the paper, or represented by a hash,
summary, result table or reconstructed file. Git metadata and checksum lists
do not replace raw originals. Never assume OneDrive has a recoverable version.

Use scripts/check_evidence_retention.py before proposing cleanup. Protected
targets and ancestor directories must fail the check. AGENTS.md requires
future agents to follow this policy; the guard is not an OS deletion lock.
It cannot prevent manual deletion or arbitrary tools that ignore instructions.

Use separate scratch directories outside protected roots for extraction,
rendering and derived audit intermediates. Rebuildable downloads/caches and
owned temporary VM working images may be considered separately, only after
checking that no paused state, qualification or result depends on them.
Existing runtime lifecycle cleanup of its disposable working images is not
permission to delete study records or continuation bundles.

No blanket prohibition on deleting redundant scratch copies is intended.
An exception for archived evidence requires an explicit user decision for
the exact targets, an exact-byte inventory, verified readable retained copies
with a tested restoration route, and a documented before/after record. Do not
infer such authorization from a generic audit or disk-space request.

## Shared progress and privacy

Each future progress publication must include evidence-retention and capture
coverage status. Identify missing/inaccessible/unverified records explicitly;
do not assert complete coverage merely because a result exists. Report the
private evidence-manifest/receipt hashes, referenced archive identity where
applicable, last verification scope/time and any approved retention exception.

Raw messages, commands, private candidates/submissions, credentials and VM
images stay private. Shared files contain policy, sanitized per-ID coverage,
hashes and storage/verification metadata. Preservation does not authorize
uploading raw evidence or starting experiments.

The Nemotron80 scientific freeze, prompts, budgets, dispatch state and outcome
records are unchanged by this operational policy. Its progress directory can
carry the policy notice without rewriting frozen study files.
