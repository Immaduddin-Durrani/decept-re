# Obsolete VM snapshot retirement — 24 October 2026

The user authorized removal of obsolete per-episode VM snapshots after
verification of their retained evidence, while preserving all results, required
shared environments and the existing scientific Tier 1 freeze. No Tier 1 run,
model request or VM launch is part of this operation.

## Scope and disposition

The implementation has an exact 17-file allowlist under the old calibration
run directories. It cannot select arbitrary VM images or directories. The
targets are 14 analysis/oracle state files from seven superseded interrupted
attempts and three small state files from failed startup/preflight attempts.
Each interrupted task is matched to a later terminal result with the same
program, seed, variant, trial and binary hash. The old Nemotron 3 case explicitly
records the prospective 3.5 substitution; this is not same-model equivalence.
The two unmapped preflight failures had zero completed model episodes and are
reviewed through their error/progress records. The other small startup file is
mapped to its task's later terminal result. Original infrastructure NAs and
their costs remain unchanged.

This is intentional **loss of exact old VM-state resume**, not compression,
reconstruction or conversion of a snapshot into a JSON equivalent. The compact
evidence supports research auditing and fresh environment reconstruction; it
does not recreate the exact old RAM/filesystem state or guarantee identical
future hosted-model responses.

## Verification and preservation

Before any unlink, verify the retained JSON/JSONL evidence, checkpoints,
transcripts, API requests/replies, tool/runtime logs and results in the affected
and final run folders. Match existing historical content pins where present;
pin other retained evidence freshly with its provenance unchanged. Verify the
canonical task binaries/build receipt/private controls and required shared
bases/kernels against their expected identities. Verify all 17 original
snapshot hashes before deleting any. Refuse active VM work, nonterminal current
campaigns, changed targets, linked/outside paths, missing or changed evidence.

Preserve the original 60 results, five diagnostic results, configuration,
seeds, binary identities, logs, checkpoints, token/time/request ledgers and
historical seals. After removal, recheck the retained content. No recursive
directory deletion, base-image removal, cache cleanup or archive removal is
performed. The earlier exact snapshot archive remains in place.

The authoritative local retirement record is
`data/snapshot-retirement/20261024-v1/RETIREMENT.json` with its SHA sidecar,
deletion journal and terminal `SUMMARY.json`. Completion and space measurements
must be taken from that receipt, not inferred from the candidate allowlist.
The manifest retains the original snapshot hashes, later dispositions and
retained evidence identities. It does not claim missing snapshot content is
still verified or restorable.

**Completed result:** 17 snapshots retired; 34,446,902,784 logical bytes removed,
32,169,731,584 allocated bytes removed (29.96 GiB). Observed drive free-space
increase was 32,167,809,024 bytes (29.959 GiB); other drive activity and receipt
files can make this differ slightly from allocated sizes. The operation verified
31,070 retained files before and after removal. The unchanged Tier 1 identity
is `05619a189c1f954ce114c7190161b18da8fbcb2d200e91553cd83b7f3e960539`.
The operation's exact executed source is retained locally alongside its receipt.
The fresh retained-research verification command passed after cleanup;
`POST_CLEANUP_VERIFICATION.json` records that result and the current verifier
source identities. Six offline tests also passed. Tier 1 remains unlaunched.

## Integrity after retirement

Use the versioned retained-evidence entrypoint:

```powershell
& 'D:\Comsec\Project\scripts\verify_retained_research.ps1'
```

It verifies the retained evidence and unchanged calibrated Tier 1 release,
and acknowledges only manifest-listed snapshot retirements with matching old
hashes. A missing result, checkpoint, shared base, unexpected missing file or
changed digest still fails. Six focused offline tests check path scope,
changed evidence, mismatched retirement identities and missing-file handling.

Existing frozen verifiers and historical manifests are not edited to pretend
the deleted bytes still exist. Old exact-resume launchers requiring these
snapshots are obsolete and may fail their strict historical checks. The new
retained-evidence verifier explicitly distinguishes preserved content from
authorized storage retirement. Scientific settings, allocation, main results
and the sealed Tier 1 configuration identity remain unchanged.
