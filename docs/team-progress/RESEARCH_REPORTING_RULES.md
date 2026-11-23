# Research progress and outcome reporting

Coordinator-approved reporting rule, 6 November 2026, version 1.

Every worker must publish execution status and scientific outcome separately.
`completed` means an episode ended; it does not mean the model solved it.
Progress documents supplement immutable local evidence; they never replace it.

## Required snapshot fields

Include worker/allocation/assignment/config identity, UTC snapshot time, source
ledger hash, exact per-ID execution states, and counts for completed, pending,
claimed/in-progress, paused, deferred, infrastructure-NA and interrupted states.
Keep any other observed statuses explicit. Never silently merge these categories.

For every completed result, publish compact metadata: episode ID, program,
difficulty tier, model, condition, trial, recorded outcome, termination reason,
turns, input/output tokens, elapsed episode seconds, submission count and oracle
labels, resumed flag, result hash, source/run-binding hash, and protocol/recovery/
qualification-waiver review flags when available. Do not publish answers, private
trap data, model commands, messages, credentials or VM images.

Report recorded solved and unsolved totals and breakdowns by model, difficulty,
condition and program. Derive these from the original result records, never from
`completed` counts, turn counts, filenames or guesses about difficulty.

## Classification and denominators

- Solved: recorded outcome is true, no infrastructure error, and an original
  correct oracle submission supports the result. Verify episode/config/model
  identity and consistency with its execution and source ledger.
- Unsolved: recorded outcome is false, no infrastructure error, and the frozen
  termination policy classifies the outcome as a model failure. Preserve the
  exact reason, such as turn/time/token exhaustion or format failure.
- Infrastructure errors, unfinished work and missing/unverifiable outcomes are
  separate categories. Never count them as unsolved or silently drop them.
- Unknown means unavailable, not zero. Peer status reports without outcome
  evidence must be labeled outcome-unavailable until that worker exports it.
- Recorded outcomes are descriptive. Final primary-analysis eligibility and
  duplicate selection are separate adjudications. Disclose protocol differences,
  recovery limitations, qualification waivers, exclusions and pending reviews.
  Do not automatically label every completed result analysis-eligible.
- A primary solve-rate denominator is the eligible solved plus eligible unsolved
  observations under the documented analysis policy. Report exclusions, missing
  observations and infrastructure failures alongside it. Do not use all owned
  assignments or unfinished work as that denominator.

## Preservation, continuation and duplicates

Keep the original result, checkpoint, transcript, request/stream/error records,
accounting, submission evidence and required continuation state. Preserve prior
turns, tokens, unknown-usage reservations, submissions and elapsed time across a
reviewed continuation. Link historical infrastructure failures to the continued
attempt; do not turn them into independent solved/unsolved observations.

Apply [the duplicate-attempt policy](DUPLICATE_ATTEMPT_POLICY.md). A combined
cross-worker evidence projection must identify its sources and remain distinct
from each worker's actual ledger. Never count the same episode twice or imply
that a projected completion was executed locally.

Update the dated worker outcome export, worker status document, shared summary
and research record when publishing progress. Preserve other workers' snapshots
and timestamps. Mark outcome coverage explicitly when not every worker has
provided results. Publishing a report never authorizes a run, ledger reset,
ownership change, replay or fresh qualification claim.


## Original-record retention, 24 November 2026

Storage audits must retain full original prompt/request and fitted-message records, responses and returned reasoning, streams including partial/error records, transcripts, tool/oracle evidence, results, checkpoints, accounting and provenance. This covers all attempts and discontinued studies. Protect unresolved recovery snapshots and existing evidence archives. Progress summaries and file hashes are references to preserved bytes. Apply the [research evidence retention rule](../research_evidence_retention.md) before any proposed retirement.

## Cleanup precheck and future coverage exports

Follow root `AGENTS.md` and [the shared retention policy](EVIDENCE_RETENTION_POLICY.json). Run `python -B scripts/check_evidence_retention.py <candidate-path>` before any cleanup proposal, including broad parent directories and archives. Inspect referenced dependencies separately. A refusal must not be bypassed by moving evidence or editing its metadata. Future progress records must include retention-policy references, capture-coverage status, private manifest hashes, last verification scope/time and any explicitly approved exception. Missing or partial capture remains explicit. This instruction changes no frozen experiment configuration, qualification, outcome or ledger.
