# Independent computational check of the Nemotron guidance study

This is a fresh independent computational session on 25 November 2026. It is an automated offline recomputation, not a human review or a blind trace coding study. The session read AGENTS.md and the evidence-retention and reporting policies, then used saved records only. No experiment, model/API call, VM operation, cleanup, source-record edit, or frozen-script modification was performed. Only this report was written; calculations ran in memory with Python `-B`.

## Reconciliation and provenance

All 80 unique outcome IDs reconcile one-to-one with all 80 frozen assignments and schedule slots and with the three saved published source reports: worker-01 has 24 records, worker-02 has 16, and worker-03 has 40. Program, worker, runtime, guidance and trial match in every row; family and model match the frozen assignment. Every program has exactly eight cells and stays on one assigned worker. Schedule quartets contain all four conditions for one program/trial. There are ten program units in two fixed five-program families, not 80 independent programs.

For every row, solve status, turns, termination, submissions, input/output token accounting, unknown-usage reservation, elapsed time and resumed flag match its source report. All 80 result, transcript, accounting, prompt, configuration and evidence-manifest hash strings match their source reports. All three saved source-report hashes match `provenance.json`. Frozen analysis, assignment, schedule, protocol, program and prompt bytes match the included freeze manifest. There are 48 recorded solved and 32 recorded unsolved outcomes, with 1,391 recorded turns. No unavailable outcome is counted as unsolved.

All three source reports were independently extracted using `git show COMMIT:PATH` from the clean reporting repository the coordinator reporting checkout at provenance commit `5c92463f4fd04c5c1c0c57db8cc7b12a35bc8a66`; their exact SHA-256 hashes match the saved sources and `provenance.json`. The runtime workspace has older separate Git objects and is not the reporting-repository provenance authority. Worker-03's current published workspace path also matches its saved source; worker-01/02 current workspace paths are absent, which does not invalidate their verified reporting-repository blobs.

The source reports supply oracle labels for worker-01/02 and verified identity/oracle assertions for worker-03. This check reconciles those reports; it does not independently inspect private original submissions or re-certify the oracle. Hash-string agreement is distinct from independently hashing every original private evidence file.

## Independently calculated results

Equal-program effects average warning minus original over two trials within each program, then average the ten program effects. The balanced frame makes these effects equal the arm-rate differences.

| Runtime | Original | Warning | Equal-program difference |
| --- | --- | --- | --- |
| Misleading | 13/20 = 65% | 16/20 = 80% | +15 percentage points |
| Neutral | 9/20 = 45% | 10/20 = 50% | +5 percentage points |

The interaction is +10 percentage points. In sorted program order (01, 02, 03, 09, 12, 16, 20, 21, 28, 30), misleading differences are `[0.5,0,0.5,0,0,0,0,0,0,0.5]`; neutral differences are `[0,-0.5,0.5,-0.5,-0.5,0.5,0.5,1,0,-0.5]`. Family summaries are +10/+0 points for chained_state and +20/+10 points for linear_system_mod (misleading/neutral). These family contrasts are descriptive.

The primary paired randomization calculation has four warning-only solves, one original-only solve and 15 concordant pairs. Independently enumerating all `2^5` relevant sign assignments gives the two-sided p value `12/32 = 0.375`, matching the frozen result. Concordant pairs contribute zero, making this equivalent to all `2^20` paired swaps. Validity requires the frozen within-quartet randomization and no interference; cold continuations or execution-history differences are not repaired by arithmetic. This p value does not establish a guidance benefit.

Repeat agreement is 5/10 misleading-original, 6/10 misleading-warning, 5/10 neutral-original and 6/10 neutral-warning: 22/40 = 55% overall. Repeats describe outcome stability and do not add independent programs. Exploratory capped-turn differences are -2.85 misleading and -0.40 neutral turns. Unsolved outcomes receive the 24-turn cap by definition; these are not uncensored time-to-solve estimates. All per-program counts/effects, family summaries and leave-one-program-out means reconcile with the retained CSVs.

## Interval inversion and bootstrap interpretation

A separate 55-digit Decimal implementation inverted

`KL(q || u) = log(2 * family / 0.05) / n`, with `q = (1 + mean / scale) / 2`,

using 170 bisection steps. Endpoints agree with the frozen values within `2e-15` in outcome units. The primary calculation uses `n=10, scale=1, family=1`; secondary calculations use `family=2`, with interaction `scale=2`.

| Contrast | Frozen bounded-KL interval, pp | Frozen seeded percentile bootstrap, pp |
| --- | --- | --- |
| Misleading | [-62.49680551, 80.62827749] | [5, 30] |
| Neutral | [-73.58577507, 79.06630335] | [-30, 40] |
| Interaction | [-147.17155014, 158.13260671] | [-30, 50] |

The frozen inversion arithmetic is correct. All main intervals include zero. The fixed, historically selected medium-program sample and two families limit generalization beyond these programs; the statistical intervals do not address selection bias or repair protocol deviations.

The percentile bootstrap resamples only observed program effects within the two families. Seven misleading effects are zero and three are +0.5, so this empirical distribution contains no negative effects and cannot express unobserved harm. It is not interchangeable with the bounded-KL interval or sharp-null test.

**Post-hoc approximation validation:** the bootstrap's positive lower endpoint is unstable Monte Carlo quantile behavior. Independent exact convolution accounts for all `5^10 = 9,765,625` equally likely within-family resamples. Each family contributes five independent draws from its five empirical program effects. Multiplying each effect by two gives integers; start with `count[0]=1` and, once per draw in each family, update `next_count[s+effect] += count[s]` for each of that family's five effects, preserving duplicate effects as separate choices. Divide resulting sums by 20 and use the cumulative probability quantile. The exact primary 2.5% and 97.5% percentiles are **[0, 30] pp**, since

`P(effect=0) = (4/5)^5 * (3/5)^5 = 0.0254803968`.

This is just above the 2.5% tail. Independently reproducing the seed-20261127, 9,999-draw calculation gives 244 zero draws (2.440244%), hence the frozen lower endpoint of +5 pp. Thus even this empirical bootstrap does not robustly exclude zero. The exact secondary intervals at family-adjusted tails 0.0125 and 0.9875 remain [-30,40] pp for neutral and [-30,50] pp for interaction. Preserve frozen outputs, label this check post hoc, and do not present [5,30] as confirmatory evidence.

## Same-state requirement and missingness

The complete recorded grid includes three cold continuations. The frozen protocol requires same-state continuation under original cumulative caps and unknown outcomes if unrecoverable. Cumulative-budget preservation does not establish identical guest/process state. The full recorded-grid estimate, interval and p value therefore cannot be described as an unqualified protocol-conforming primary analysis.

The classified cold IDs are `26ed5feffb51f8e3` (neutral warning, program 30, trial 1, recorded unsolved), `5f7e983f45582c16` (misleading original, program 21, trial 1, solved), and `aee2d6ea6f914a10` (misleading warning, program 20, trial 0, solved). The other resumed IDs, `5b255043e414e6a6` and `60ed39d4dd8dee93`, are classified as full-state pauses. Source exports confirm the five resumed IDs and disclose cold continuation, but do not independently encode the per-ID cold/full-state classification. The split is inherited from `provenance.json`; this session did not inspect private guest-state recovery evidence and cannot independently certify that split.

The independent sensitivity calculation retains all 80 registered slots, sets excluded outcomes to unknown, and enumerates possible missing binary values for full-frame bounds. It reproduces both retained missingness JSON objects and the original four misleading/neutral sensitivity CSV rows.

| Exclusion | Contrast | Complete programs | Complete trial pairs | Complete-program descriptive effect | Full-frame missing-outcome bounds |
| --- | --- | --- | --- | --- | --- |
| Three cold continuations | Misleading | 8 | 18 | +18.75 pp | [+10,+20] pp |
| Three cold continuations | Neutral | 9 | 19 | +11.111111 pp | [+5,+10] pp |
| All five resumed | Misleading | 7 | 17 | +14.285714 pp | [+5,+20] pp |
| All five resumed | Neutral | 8 | 18 | +6.25 pp | [0,+10] pp |

These are missing-outcome bounds within the registered frame, not confidence intervals. Positive misleading lower bounds do not imply population-level statistical significance. Complete-program means use selected subsets and remain descriptive. Post-hoc complete-program bounded intervals reproduce and include zero: cold misleading [-66.57867155,86.49928946], cold neutral [-72.82767180,84.19988897], all-resumed misleading [-73.18455640,87.00141916], all-resumed neutral [-78.53654332,84.40000901] pp.

As an additional independent post-hoc calculation, complete-program interaction effects are +21.428571 pp over seven programs after cold exclusion and +25 pp over six programs after all-resumed exclusion. Their scale-2, family-2 bounded intervals are [-159.33669263,177.31155213] and [-165.35278082,183.38625071] pp. These selected-subset summaries do not replace the frozen withheld interaction.

After cold exclusion, arm counts (solved/unsolved/unknown) are misleading-original 12/7/1, misleading-warning 15/4/1, neutral-original 9/11/0, neutral-warning 10/9/1. Excluding all resumed changes misleading-original to 12/6/2 and neutral-original to 9/10/1. Observed-only rates would use known-outcome denominators 19/19/20/19 or 18/19/19/19 respectively; they must not be called complete-frame rates. The frozen code correctly withholds full-frame estimates, bounded intervals, the primary p value, interaction and capped-effort estimates when required cells are unknown. No replacement observation was introduced.

## Verification scope and evidence retention

Independent calculations preceded re-execution of the unchanged frozen implementation in memory. The complete recorded-grid JSON and both complete missingness JSON objects then matched exactly. The input hashes checked before and after these calculations were unchanged. Numerical reproduction and pinned reporting-repository source provenance pass. No unresolved numerical or source-byte discrepancy blocks reproduction; the bootstrap and same-state issues limit interpretation.

Raw transcripts, payloads, responses, streams, original submissions, checkpoints, VM snapshots, private manifests and all referenced continuation dependencies were not searched or byte-audited in this session. No missing original was reconstructed or declared recovered. Availability and prior verification are source-report claims, not a new 80-episode original-evidence audit.

Reported capture coverage is not complete returned responses or exact wire replay: worker-02 reports 212 stored requests/responses/complete streams, with credential redaction; worker-03 reports 803 requests, 743 responses, 57 errors, 10 partial streams and three requests without response/error across original/resumed segments. Worker-01 reports 24 result/receipt/transcript records and 4,539 checked manifest files, with nonreturned/partial states retained. Worker-03's published private capture-manifest SHA-256 is `0bc0f4061a597575c0d82b12eb3586caaed8ec08cc66b075b6c53f6660438e61`; it was read as metadata, not independently rehashed. Evidence remains protected; no retention exception was made.

| Input | SHA-256 checked |
| --- | --- |
| outcomes.csv | 832466457cd8d7e890a0534e5c566bbf3f81614fbc966a0c7d8dda4f0a7e8b5d |
| frozen/analyze.py | 37ceef50bb2fa0f02c52e26227b925ca615d33f91900a94acea4059f0d17fcd1 |
| frozen/ASSIGNMENTS.csv | 2db101713a9aac21a052913bbd2209d6f12b41de4e33e0fbce10f5bb9ee85c40 |
| frozen/SCHEDULE.csv | 6a84fe64f334131c39a2efc799b9e682d98ecf3a6fb5f131bb70f813171cdfd3 |
| frozen/PROTOCOL.json | f212c03168f217d1b61c052520e3c25ef3188a8bbeff0d94a732211ab062a116 |
| sources/worker-01.json | cb35cf65f345642f588a95a1ebc845a437235498c371ca43275ed0eeea6c3f2a |
| sources/worker-02.json | 2f6e88b5fcccfa68a66774518191e265b93bc480952996a18277a5273bc2de42 |
| sources/worker-03.json | 97cffd167421224f0b36049603d3211256ce943bed4144cd8bbb63f7eaa57f95 |

## Final integration check

A brief final check on 25 November 2026 compared the integrated Study 2 text, tables and figure coordinates in `overleaf-main.tex`, its guidance provenance/sensitivity appendix, and `supplement/guidance/README.md` with the independently verified calculations above. Arm counts, effects, primary p value, bounded intervals, frozen and exact bootstrap intervals, family/repeat/effort summaries, per-program counts, and all six complete-program sensitivity rows agree, allowing for displayed rounding. The text distinguishes the protocol-deviating recorded grid, withheld conformity inference, descriptive selected-subset summaries and post-hoc exact-bootstrap validation. No material numeric discrepancy or scientific overclaim was found in these Study 2 portions.

The added `continuation-classification.json` contains exactly the five resumed IDs. Its result hashes match all corresponding outcome/source rows, receipt hashes match worker-03's source report, and its three cold versus two full-state-pause classifications match `outcomes.csv` and `provenance.json`. Each cold entry names `exposure.previous.exact_vm_resume` with value false; full-state-pause entries contain no such false flag. This adds a sanitized coordinator extraction with precise original-result bindings to the earlier classification evidence. This final check verifies metadata agreement, not private original result-field contents or guest-state restoration. No other file was edited and no experiment was run.
