# Research evidence retention

Before any audit, recovery, cleanup, compaction, deduplication or disk-space
operation, read [the retention policy](docs/research_evidence_retention.md)
and [reporting rules](docs/team-progress/RESEARCH_REPORTING_RULES.md).

Audits are read-only with respect to original scientific evidence. Preserve
complete per-request model payloads, responses and streams, transcripts,
contexts, checkpoints, accounting, oracle evidence, manifests, ledgers and
qualification evidence. Completion, failure, exclusion from analysis or a
published summary/hash never makes an original evidence file disposable.
Do not remove captures from the Nemotron80 study or historical Muse/Tier 1
records during an audit. Preserve referenced continuation snapshots.

Before any proposed cleanup, run:

    python -B scripts/check_evidence_retention.py <candidate-path> [more-paths]

The read-only guard checks targets AND ancestors against protected evidence
roots and evidence filenames. Inspect referenced dependencies separately;
classification is not a complete dependency audit. A refusal is not permission
to work around the guard. A pass is not deletion authorization. Do not silently
edit the policy, move evidence elsewhere, or change scientific records to make
cleanup pass. Follow an explicit later user instruction for any exception,
documenting exact targets, retained byte-verified copies and the decision.

Place audit scratch outside protected study/run directories. Keep raw evidence
private; publish sanitized inventories, coverage and hashes only. Record
missing, inaccessible and not-searched evidence honestly. Never reconstruct
missing originals and represent them as recovered originals.

# Study monitoring format

For this study's episode monitors, preserve the user-approved scrolling event format in docs/external-study-milestones870-20261211/MONITORING_STANDARD.md across all workers. Keep the field order, per-turn stream events and timers; do not replace the default with repeated dashboards. Live readers must use append-only events rather than locking atomically replaced status/ledger/checkpoint snapshots.

