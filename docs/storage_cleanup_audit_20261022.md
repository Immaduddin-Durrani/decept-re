# Read-only project storage audit — 22 October 2026

Completed after the calibrated Tier 1 seal and source-only publication
`d2ec321`. No cleanup, model request or VM launch was performed.

Inventory: 296,601 files, 45.21 GiB logical project size, 49.54 GiB free on the
containing drive, no traversal errors or skipped links. Directory totals are
logical sizes. Allocated sizes were queried for large files and VM-state files
to account for NTFS compression/sparsity. Results are an inventory snapshot,
not a duplicate-content proof or exhaustive dependency certification.

| Category | Measured size | Recommendation |
|---|---:|---|
| Old test outputs and caches | 788.65 MiB logical, across 125 candidate directories | First cleanup candidate, subject to referenced-fixture/current test-receipt exclusions |
| Legacy `paper-rich-v1/downloads` installers | 826.76 MiB logical | Consider separately after checking offline reconstruction requirements and exact replacement availability; not automatically disposable |
| Per-episode VM-state files, including tiny synthetic fixtures | 32.08 GiB logical / 29.96 GiB allocated | Large real files belong to failed/interrupted runs and are pinned; protect in initial cleanup |
| Exact historical snapshot archive | About 3.38 GiB directory | Keep: supports existing historical full-byte verification/restoration |
| Shared guest environments | About 2.36 GiB directory | Keep required role/version bases, kernels, recipes, manifests and dependencies |
| Latest completed original calibration | 52.35 MiB | Keep compact research evidence |
| Completed five-rerun output | 9.36 MiB | Keep compact research evidence |

Potential scratch plus installer space is approximately 1.58 GiB before
exclusions. This is an upper-bound candidate inventory, not a promise that all
can be removed. Do not delete the entire test-output category: the current
freeze's test receipt links to a report under `data/local-unit-checks`, and
other frozen fixtures, validation evidence or unique investigations may also
be required. Preserve all such references and their dependency closure.

The largest snapshots are from earlier infrastructure stops, rather than
successful or ordinary turn-budget-completed episodes. Some folders lack a
direct result at the snapshot's episode path, so they require investigation,
not an assumption of completion. Current manifests explicitly pin the large
files. D-164 therefore protects them until reviewed recovery/retirement
disposition. If more space is needed later, consider a separate verified
compression/off-drive archive or versioned retirement plan; never delete a
pinned snapshot and merely keep its hash as if its bytes were still verified.

Keep original results, fitted requests/replies, transcripts, tool outputs,
private scoring controls, binaries/seeds, ledgers, source/configuration and
version identities, validation reports and shared environment assets. No
whole-run deletion is proposed. The separate secondary `venv` is small and
is not included in the initial cleanup recommendation.

Recommended authorization scope: **prepare and perform only the verified,
unreferenced scratch/cache cleanup first**. Treat installer removal and large
snapshot archiving/retirement as separate decisions after their dependencies
and restoration requirements are checked. No deletion is authorized by this
audit or by publishing it.

Local detailed inventory (excluded from Git):
`data/storage-audit/root-20261022/INVENTORY.json`, `ALL_FILES.jsonl` and
`SCRATCH_CANDIDATES.json`. The audit records selected manifest references and
does not hash large candidate content or assert that every reference has been
discovered. A deletion allowlist and fresh path/reference checks are still
required after the user authorizes a cleanup scope.
