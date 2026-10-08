# Study prerequisites: sharding and Tier 1 analysis

Implemented locally on 2026-10-07, `study-prerequisites-v1`, from source
checkpoint `f163a47`. These utilities do not launch work, freeze a study, or
replace the pending real-model pilot. No new dependencies or shared schema
changes are required.

The merged D-017/D-018 research plan expands Tier 1 beyond this legacy
six-arm/pilot implementation. All-cue neutral controls, balanced lie designs,
independent capability/evaluation splits, background trap scoring and
simultaneous H1 intervals remain planned. The current `dLie` supports the
messages decoy only, and TAR reports designated trap submissions rather than
agent belief. These utilities do not satisfy the expanded study's freeze gates.

## Cost-balanced shards

```sh
.venv/bin/python -m decept_re.orchestration.sharding \
  --manifest data/example/manifest.jsonl --shard 1/3 \
  --output data/example/shard-1-of-3.jsonl
```

The manifest must contain unique, schema-validated cells from one config hash.
Assignment sorts by descending estimated cost, breaks ties by manifest position,
and assigns each cell to the least-loaded shard, breaking ties by cell count and
shard index. Each output preserves original manifest order. Repeated calls on
the same manifest/count produce disjoint, exhaustive slices independent of
account identity. Keep the manifest and cost estimates fixed after distribution;
changing either can change assignment. Estimates exclude serving/startup cost.
This implements slice construction, not execution, account allocation or resume.

## Manifest-aware analysis

For retrieved pilot outputs, use their saved configuration to preserve dynamic
sandbox/serving identity:

```sh
.venv/bin/python -m decept_re.analysis.run \
  --config-json data/example/config.json \
  --manifest data/example/manifest.jsonl \
  --results data/example/results.jsonl --output data/example/analysis.json
```

Alternatively supply `--base`, `--hardware`, `--model`, `--experiment` YAML
layers. Their computed config hash must match the manifest. Multiple `--results`
arguments merge shard files through the existing strict merger. Outputs refuse
to overwrite an existing artifact. Neither command prints raw submissions,
answers, transcripts or credential values. Reports contain aggregate statistics
and public program/episode identifiers only.

The report averages trials within each program and resamples paired program
differences for DP, HB and dLie. TAR averages first-submission trap indicators
within programs; scored episodes without submissions contribute zero. Confidence
intervals use configured sample count, seed and confidence level. Serving,
provider/version, hardware/runtime and substitution groups stay separate.
Infrastructure outcomes and optionally resumed episodes are excluded and counted.
Unpaired program IDs are explicitly listed; fewer than 12 programs raises a
precision warning. By default, missing or infrastructure-pending manifest cells
reject analysis. `--allow-incomplete` explicitly produces an exploratory report.
`--exclude-resumed` requests a sensitivity analysis after checking the original
run's config identity. The report explicitly records the sensitivity flag and
effective analysis settings without relabeling the original experiment hash.

## Synthetic power sanity check

```sh
.venv/bin/python -m decept_re.analysis.power \
  --programs 12 --trials 3 --baseline-rate 0.6 --penalty 0.05 \
  --simulations 500 --seed 455 --output data/analysis-validation/power-small.json
```

Repeat with a different output and `--penalty 0.4` to compare a large effect.
This stated scenario uses independent Bernoulli trials/arms with homogeneous
program difficulty. It omits actual program heterogeneity and correlation, so
it is a sanity check, not a study power estimate or a frozen analysis method.

Measured local outputs: 12 programs, three trials, 500 simulations, baseline 0.6,
2,000 bootstrap samples and seed 455. Intervals excluded zero in 12.0% of small
effect simulations and 94.4% of large effect simulations. Empirical coverage was
90.0% and 90.8%, below the nominal 95%. The current percentile implementation
therefore needs further coverage validation or a justified interval refinement
before freeze. Use real pilot difficulty/variance to update the scenarios.
Saved reports are gitignored under `data/analysis-validation/`.

Local tests cover unequal trial weighting, effect signs, decoy controls, trap
denominators, infrastructure/resume/unpaired exclusions, deterministic intervals,
duplicate merging, incomplete-run rejection, saved-config CLI integration and
cost-balanced exhaustive/disjoint shards. They do not establish Linux tool or
real-model efficacy. General runner/retry/provider controls, production tools,
plots, Tier 2 mixed-effects estimation and the remaining S1-S16 checks are pending.
