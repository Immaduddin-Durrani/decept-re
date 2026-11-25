# Study 2: saved-record Nemotron guidance analysis

Final analysis prepared 25 November 2026. No experimental reruns, VM operations
or provider calls were used. Python 3.10+ and its standard library suffice.

From the archive root, run:

```powershell
python -B reproduce_guidance.py --out regenerated-guidance
```

Compare all 12 generated files byte-for-byte with `guidance/results/` beneath
the supplement. The script verifies the included frozen file hashes and source
report hashes and reconciles the 80 input cells before calculating outputs.
To execute the unchanged frozen analysis directly:

```powershell
python -B supplement/guidance/frozen/analyze.py supplement/guidance/outcomes.csv --out frozen-direct.json
```

The direct output must match `supplement/guidance/results/recorded-grid.json`.
It contains the original seeded-bootstrap output unchanged. Regeneration of
the original manifests, binaries or private transcripts is outside this archive.

## Dataset and endpoint

All 80 registered cells are represented once: ten medium programs from two
fixed families, misleading/neutral runtime output, original/guided instructions,
and two trials per condition. Each program's eight cells stayed on one host.
The intervention is the entire fixed warning-plus-verification paragraph,
not warning wording alone. Fresh original-instruction controls were run;
Tier 1 controls were not reused as Study 2 observations.

The primary question asks whether guidance improves oracle-accepted recovery
under misleading output, and by how much. Average the two within-program trial
differences, then weight the ten programs equally. Neutral recovery and the
interaction are secondary. Programs are the interval units; episodes and
repetitions are not additional independent programs. Inference depends on the
frozen independence/randomization assumptions and does not establish broader
model capability or effects on untested software.

Recorded totals are 48 solved and 32 unsolved. Misleading recovery is 13/20
original and 16/20 guided (+15 percentage points); neutral recovery is 9/20 and
10/20 (+5 points). The interaction is +10 points. The frozen primary bounded
95% interval is [-62.5,+80.6] points and the exact paired randomization p value
is 0.375. These calculations do not establish a reliably beneficial effect.

## Conformity, missingness and preservation

Five outcomes are flagged resumed. Three cold continuations used fresh guests
and recovered history/source bytes rather than exact saved guest state:

- `aee2d6ea6f914a10`: program 20, misleading/guided, trial 0.
- `26ed5feffb51f8e3`: program 30, neutral/guided, trial 1.
- `5f7e983f45582c16`: program 21, misleading/original, trial 1.

The full recorded-grid calculation is explicitly protocol-deviating. It is
not an unqualified protocol-conforming primary analysis. The conformity view
marks these three cells unknown; a broader sensitivity marks all five resumed
cells unknown. In both views the frozen missing-data rule withholds full-frame
estimates and tests. Complete-program descriptive estimates/intervals and
full-frame missing-outcome bounds have separate columns and denominators.
Missing-outcome bounds are not confidence intervals. No original is deleted,
overwritten, relabeled as a new independent observation, or replaced by a rerun.

`provenance.json` lists source commits/hashes and the continuation classification.
`continuation-classification.json` gives the original result-hash bindings and
the exact metadata locations of the three recorded `exact_vm_resume:false`
flags. The other two continuations are separately identified as full-state
pauses. Private guest-state bytes are not included here.

## Bootstrap approximation check

The unchanged frozen 9,999-draw, seed-20261127 bootstrap gives [+5,+30] points
for the primary contrast. An independently checked exact convolution of the
same empirical stratified bootstrap gives [0,+30]. Its mass at zero is
0.0254803968, just above the 2.5% cutoff; the Monte Carlo sample fell just below
that cutoff. Report both and do not use the seeded positive endpoint as stable
evidence excluding zero. The exact check is post hoc, not a changed frozen
method. The empirical bootstrap cannot represent negative program effects
absent from its observed distribution. The bounded interval and randomization
test remain separately reported.

## Files and verification limits

- `outcomes.csv`: all 80 cells, outcomes, turns, accounting, continuation flags
  and result/transcript/prompt/configuration/manifest hashes.
- `sources/`: exact published, sanitized originating-host reports, pinned by
  commit and SHA-256 in `provenance.json`.
- `frozen/`: exact copies of the protocol, prompts, assignments, schedule,
  analysis and supporting study metadata. The original freeze remains intact.
  Its historical `frozen_not_launched` status is a pre-run seal, not current
  execution status. Runtime ZIPs and binaries referenced there are not bundled.
- `results/recorded-grid.json`: unchanged frozen estimator on all recorded cells.
- `results/missingness-scenarios.json`: both frozen missingness views.
- `results/sensitivity.csv`: exact complete-program denominators, descriptive
  contrasts, post-hoc bounded intervals and separately labeled missing bounds.
- Other results give contrasts, per-program counts, replicate agreement, family
  summaries, leave-one-program-out checks, capped turns, and vector plots.
- `INDEPENDENT_CHECK.md`: a fresh computational review of exported records and
  calculations. It is neither a human review nor a new raw-evidence certification.

Forty local originals were checked against published hashes and oracle outcomes;
the other forty rely on their originating-host verification reports. Hash-string
agreement and current byte hashes are distinct from independent historical seals.
Complete returned responses are not available for every provider call: retain
errors, partial streams and interrupted calls explicitly. Stored requests are
credential-scrubbed and can differ from pre-scrub payload hashes. The archive
supports analysis reproduction, not exact unredacted provider-wire replay.

Original requests, responses, streams, contexts, transcripts, oracle records,
accounting, qualification, manifests, ledgers and continuation snapshots remain
protected and private. No cleanup or retention exception was made.
