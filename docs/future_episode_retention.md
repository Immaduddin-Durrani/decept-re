# Future episode retention policy

Recorded at the user's direction on 2026-10-21. Design requirement for future
changes and audits; no current cleanup, deletion, runtime or sealed-manifest
change is authorized by this note.

Retention depends on the termination cause and recovery needs, not merely a
`completed` status or a true/false outcome.

| Episode state | Retention |
|---|---|
| Active, paused or interrupted | Keep the latest consistent VM snapshots and all checkpoint/evidence files needed for exact resume. |
| Successful, with no unresolved infrastructure or cleanup error | Keep the compact evidence bundle. Per-episode VM snapshots may be retired after validated evidence finalization. |
| Valid failure that exhausted the allowed turn/time/token budget, with no unresolved infrastructure error | Same compact evidence retention; a failure alone does not require permanent VM snapshots. |
| Unexpected early stop, unknown error, infrastructure failure or inconsistent result | Keep available VM snapshots, checkpoints and full evidence pending investigation and an explicit recovery/retirement decision, even if the runner labels the episode completed or failed. |
| Known early terminal failure whose recovery/disposition is still under review | Keep recovery state until review determines it is no longer needed. Do not infer eligibility from an outcome label. |

The compact evidence bundle includes full transcripts, actual fitted requests
and responses (including reasoning/usage where supplied), tool commands and
outputs, results and termination causes, checkpoint metadata, budget ledgers,
task binaries and hashes, seeds, source/configuration identities, model and
software versions, environment/build recipes, and validation/isolation evidence.
Keep generated files or other artifacts referenced by those results when needed
to audit or reconstruct the work. A hash does not replace the underlying artifact.

Retain one verified shared base copy per required environment role/version,
with its build recipe and dependencies, rather than duplicate full environment
images for every completed episode. Preserve existing one-active-VM parking
and memory limits. Shared evidence must not be retired while retained runs
still depend on it.

Before retiring a snapshot, finalize and verify the compact bundle, confirm no
unresolved failure or resume dependency, and record the original snapshot hash,
retirement reason, bundle identity and intentional loss of exact VM-state
recovery. Keep historical sealed manifests unchanged; introduce a versioned
retirement manifest and compatible verification policy. Do not silently omit
missing files or treat their old hashes as content verification.

Future startup verification should check the compact completed-episode bundles,
shared environment evidence and snapshots still needed for active/unresolved
episodes. It should avoid rereading retired historical VM snapshots. Archive
verification, where retained externally, can be a separate explicit operation.
Exact future model outputs are not guaranteed by rebuilding an environment.


## Research evidence protection, 24 November 2026

Full prompt/request payloads, returned responses/reasoning, conversations, streams, tool/oracle records and accounting are protected originals across Tier 1 and both follow-ups, including discontinued, failed and diagnostic attempts. Audits must retain these files and existing backups. A compact bundle retains original records by reference or as verified retained bytes. A summary or hash alone cannot replace them. Follow the [research evidence retention rule](research_evidence_retention.md) before proposing any deletion or replacement.

## Audit precheck

Before proposing retirement or cleanup, follow root `AGENTS.md` and run `python -B scripts/check_evidence_retention.py <candidate-path>` from the repository root. Review referenced state/qualification dependencies separately. A passing classification does not authorize deletion. Preserve original captures even after completion or exclusion; future progress publications report coverage, manifest hashes, verification scope/time and approved exceptions.
