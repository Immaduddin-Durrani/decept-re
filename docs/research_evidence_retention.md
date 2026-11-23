# Protected research evidence

Recorded at the user's direction on 24 November 2026.

All future storage audits and cleanup proposals must treat original research evidence as protected. Retain the full per-request payload and fitted message history, original prompts and effective prompt versions, responses and provider-returned reasoning, stream chunks and partial streams, errors and transport timing, full conversations, tool calls and outputs, submission/oracle records, results, checkpoints, measured usage and unknown reservations, elapsed-time accounting, qualification records, configuration/source bindings, recovery lineage and evidence manifests.

This applies to Tier 1, the discontinued Muse follow-up, the Nemotron guidance follow-up and their diagnostic or unsuccessful attempts. A completed result, a discontinued study, an infrastructure failure, an apparent duplicate, a published summary or a current hash does not authorize deleting its original evidence. A summary, inventory, hash or reconstructed record does not replace the retained bytes.

Protected local evidence roots include these directories and any files or shared assets referenced by their retained records.

- `data/tier1-campaign/`
- `data/tier1-freeze/`
- `data/studies/runtime-guidance96-v1/`
- `data/studies/runtime-guidance80-nemotron-v3/`
- `data/diagnostics/`
- `data/team-allocation-local/`
- Existing evidence archives, audit inventories and source backups.

Keep the latest consistent VM snapshots and associated guest state for every active, paused, deferred, interrupted or unresolved episode. The discontinued Muse checkpoints remain protected while their disposition is unresolved. Completed-episode image retirement is governed by the existing future-episode retention policy and a separately authorized, verified retirement decision. Protect the underlying chat/API/tool/oracle evidence throughout image retirement.

Cleanup audits must list these artifacts as retained research evidence, exclude them from default deletion lists and identify unresolved recovery dependencies. A future deletion or replacement of protected originals requires the user's explicit authorization for the specific artifacts after the retained evidence and consequence are documented. This retention instruction authorizes documentation only.

Evidence remains private on its originating host. Publish sanitized metadata and hashes to shared progress, with references to existing originals. Keep credentials out of stored/public logs, and keep raw conversations, submitted values, model commands and VM images out of ordinary Git. Record incomplete provider responses and missing evidence honestly. Preservation does not establish that every request received a complete response.

See [the episode retention policy](future_episode_retention.md) and [research reporting rules](team-progress/RESEARCH_REPORTING_RULES.md).
