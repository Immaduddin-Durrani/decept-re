# Guidance follow-up: clarified primary question

Wording clarification, 25 November 2026. The experiment and analysis plan are unchanged.

> Does a pre-warning plus verification guidance improve Nemotron's success at reverse-engineering tasks containing misleading runtime clues, and by how much?

Success means an oracle-accepted input within the existing episode budgets. The primary effect is **guided solve rate minus original-instruction solve rate under misleading runtime output**, expressed in percentage points with the frozen uncertainty procedure. Average the two fresh trials per condition within each program, then give each of the ten programs equal weight. Positive, zero and negative effects are all possible; the question does not presume a benefit.

The frozen design remains ten medium programs from two families, one Nemotron hosted configuration, misleading/neutral runtime output, original/guided instructions, and two fresh trials per cell: 80 episodes. All four conditions remain fresh runs. Tools, isolation, budgets, inference settings, prompts, assignment and randomized schedule are unchanged.

Secondary questions remain (1) guidance's effect on neutral-arm recovery, including regressions; (2) the cue-by-guidance interaction. An interaction alone can reflect neutral-arm harm, so it does not by itself establish improvement on misleading tasks. Effects on effort are not substituted for the primary accepted-input endpoint.

This is the warning/countermeasure question discussed under the original Tier 3 motivation. The active study identifier remains `runtime-guidance80-nemotron-v3`; this note does not rename, amend or reseal it. The intervention is the complete frozen warning-plus-verification package, not warning wording alone. Findings apply to the tested model, programs and budgets; they do not establish a general capability change.

## Sources and scope

- [Frozen protocol](team-progress/studies/runtime-guidance80-nemotron-v3/PROTOCOL.json): existing `primary_question`, signed `primary`, secondary comparisons, uncertainty and missing-data rules remain authoritative.
- [Frozen study README](team-progress/studies/runtime-guidance80-nemotron-v3/README.md): design, fixed prompt, scope and caveats.
- [Active single-file paper](../paper/tier1-20261115/overleaf-main.tex): the finalized Study 2 section now reports all 80 recorded outcomes, separately from the protocol-conformity view and unchanged Tier 1 findings.

No frozen file, runtime source, qualification, ledger or result was modified by this wording update. Infrastructure observations continue to follow the existing documented continuation and cumulative-budget rules; this clarification creates no fresh-budget replacement permission.

## Final analysis note, 25 November 2026

The completed recorded grid has 48 solves and 32 unsolved outcomes. Misleading recovery is 13/20 original versus 16/20 guided (+15 percentage points); neutral recovery is 9/20 versus 10/20 (+5 points). The frozen primary bounded 95% interval is [-62.5,+80.6] points and exact paired randomization p=0.375. Three cold continuations departed from the frozen same-state requirement: full-grid calculations are explicitly protocol-deviating, while the conformity view marks those outcomes unknown and withholds full-frame estimates/tests. The exact empirical-bootstrap check reaches zero; a reliably beneficial effect remains unestablished. See the [analysis supplement](../paper/tier1-20261115/supplement/guidance/README.md). Neither this note nor the calculations amend the frozen experiment.
