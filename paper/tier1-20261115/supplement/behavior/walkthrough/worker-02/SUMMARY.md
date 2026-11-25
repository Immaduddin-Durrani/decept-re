# Worker-02 original result receipt

**2026-11-22 · No additional final originals located.** All four outcomes
remain summary-supported (three solved, one unsolved). The lookup yielded zero
final-result hash matches, zero mismatches and zero new original hashes. No
final result or final accounting file was available to hash.

| Episode | Reported outcome | Reported turns | Reported submissions | Expected original SHA-256 | Evidence status |
| --- | --- | ---: | ---: | --- | --- |
| `4dac6bfa6257ad8d` | Unsolved | 24 | 0 | `b912ea1205cd6d3bae1ec52b939eb425e5b45f3534fff499d6405ec152452e5b` | Summary and index only. |
| `9c783bca87cf8125` | Solved | 19 | 1 | `abaa27099d8d391d42f281523bcc77b33ff33d8f7fac52a60574ca8fe889c638` | Summary and index support the final outcome. The prior audit verified an earlier interrupted attempt against its own published hash. |
| `c348f2c77fbb3a59` | Solved | 9 | 1 | `f56ba1e769e63b7a13b5b78a60189f19d2430229b26e147151b9ecb5597f6f69` | Summary and index support the final outcome. The prior audit found an in-progress checkpoint and six API requests and responses from the final attempt. |
| `f52dee405952cf31` | Solved | 20 | 1 | `f584a7c3e501ecf4237c99c557d00bc48b36bbcc13d7cc08edcb355e79721f91` | Summary and index support the final outcome. The prior audit verified an earlier interrupted attempt against its own published hash. |

The published task, outcome export and prior inventory agree on all four
expected result hashes. The table's outcomes and counts come from the outcome
export for run `20261114-115122`. Original-level verification of episode
identity, outcome, turns, submissions and accounting remains open for each
episode. The export lists an expected accounting hash for each episode.

The lookup used `origin/main` at `1672b69621f42c4d43d622410da1f0ac6ab21a73`.
An exact ID and hash lookup in published evidence, including the later recovery
inventory and provenance addendum, yielded no additional final original. The
prior audit documents the two snapshots, recovered rows and carved files it
checked. The saved Windows recovery stores were inaccessible from this host,
and the inventory's local export and final-run locations were absent here.

## Sources

- [Published task, Four summary-supported outcomes](../../VERIFY_WORKER01_RETRY_20261122.md#four-summary-supported-outcomes)
- [Published worker-02 recovery audit](../../../worker-02/20261114T110000Z-evidence-recovery-audit.md) and [per-episode inventory](../../../worker-02/20261114T110000Z-evidence-recovery-inventory.json) at `14444f7`
- [Published worker-02 outcome export](../../../worker-02/20261114T085218Z-research-outcomes.json)
- [Later recovery inventory](../../../worker-02/20261116-runtime-trace-recovery/EPISODE_INVENTORY.csv) and [provenance addendum](../../../worker-02/20261116-runtime-trace-recovery/PROVENANCE_ADDENDUM.md)
