# Nemotron guidance follow-up: final saved-record analysis

25 November 2026. All 80 registered episodes have recorded outcomes: 48 solved,
32 unsolved, zero pending. Worker totals remain 13/24, 13/16 and 22/40 solved.
The frozen design, prompts, assignments, configuration, budgets and source
records were not amended. No experimental reruns, VM operations, API calls or
cleanup were performed for this analysis.

The question is whether a pre-warning plus verification guidance improves
Nemotron's oracle-accepted recovery under misleading runtime output, and by
how many percentage points. Ten medium programs, two fixed families, four
conditions and two trials per condition constitute the 80 registered cells.
The analysis averages trial differences within program, then weights programs
equally. Neutral recovery and the interaction are secondary.

| Runtime condition | Original solved | Guided solved | Recorded difference |
| --- | ---: | ---: | ---: |
| Misleading | 13/20 (65%) | 16/20 (80%) | +15 points |
| Neutral | 9/20 (45%) | 10/20 (50%) | +5 points |

The recorded interaction is +10 points. The frozen primary bounded 95% interval
is [-62.5,+80.6] points, and the exact paired sharp-null test gives p=0.375.
There are four guided-only and one original-only misleading solves among 20
program/trial pairs. The observed increase does not establish a reliably
beneficial effect, equivalence, general capability improvement or selective
mitigation of misleading clues.

## Protocol conformity and numerical check

Five episodes resumed. Three cold continuations depart from the frozen
same-state requirement: `aee2d6ea6f914a10`, `26ed5feffb51f8e3`, and
`5f7e983f45582c16`. The full recorded-grid calculation is explicitly
protocol-deviating. The conformity analysis marks those three outcomes unknown
and withholds full-frame estimates/tests under the unchanged missingness rule.
A separate sensitivity excludes all five resumed outcomes. Complete-program
descriptive effects use explicit denominators and are separate from full-frame
missing-outcome bounds. Original outcomes and accounting remain preserved.

The unchanged seeded bootstrap gives [+5,+30] points for the primary contrast.
An independent exact calculation of the same empirical stratified distribution
gives [0,+30]: mass at zero is 0.0254803968, just above the 2.5% boundary.
The seeded positive lower endpoint is Monte Carlo quantile instability, not
stable evidence excluding zero. Both computations are retained and explained.

## Manuscript and reproduction

- [Single-file Overleaf manuscript](../../../../../paper/tier1-20261115/overleaf-main.tex)
- [Analysis and input inventory](../../../../../paper/tier1-20261115/supplement/guidance/README.md)
- [Independent computational review](../../../../../paper/tier1-20261115/supplement/guidance/INDEPENDENT_CHECK.md)
- [Exact effects and uncertainty](../../../../../paper/tier1-20261115/supplement/guidance/results/contrasts.csv)
- [Continuation sensitivities](../../../../../paper/tier1-20261115/supplement/guidance/results/sensitivity.csv)

The manuscript adds Study 2 design, equations, guidance wording, recovery
tables, a per-program figure, repetition/family summaries, capped-turn
descriptions, conformity checks and limitations. Tier 1's 900 selected outcomes,
70-pair behavioral review and earlier evidence limitations remain separate.
The combined artifact archive reproduces the exported calculations offline;
it does not itself provide raw transcript access or replace original evidence.

## Verification and retention

All 80 identities, outcomes and source hash fields reconcile against the three
published originating-host reports, pinned to commit
`5c92463f4fd04c5c1c0c57db8cc7b12a35bc8a66`. Forty local result/transcript/accounting
records and their oracle consistency were rechecked; the other forty rely on
their originating-host reports. A separate fresh computational session checked
the exported numbers and frozen interval inversion; it is not a human review
or independent re-certification of all private original files.

All original requests, responses, streams, transcripts, contexts, checkpoints,
accounting, oracle evidence, manifests, qualification and snapshots stay
protected and private. Stored payloads are credential-scrubbed and can differ
from pre-scrub payload hashes. Errors, partial streams and unanswered calls
remain explicit. No exact unredacted wire-replay or complete-response claim is
made. For the local 40, the existing capture audit covers 803 saved requests,
743 responses, 57 errors and three calls with no response/error across attempt
segments, with ten partial streams. Private capture-manifest SHA-256:
`0bc0f4061a597575c0d82b12eb3586caaed8ec08cc66b075b6c53f6660438e61`.
No retention exception or deletion was made. Peer capture coverage retains the
scope and limits recorded in each original host report.

This is analysis/manuscript readiness, not venue acceptance or a public
artifact-access approval. Venue-specific formatting, anonymization and the
actual reviewer access route remain submission tasks.
