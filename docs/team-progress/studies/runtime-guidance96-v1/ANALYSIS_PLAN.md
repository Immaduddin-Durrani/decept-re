# Frozen analysis and execution plan

This prospective exploratory study uses the published 24-program sample,
the same Muse endpoint identifier, and 96 fresh slots. The six program
families are fixed strata with four sampled programs each. The target is
the average effect of adding the guidance package over this program frame
and the recorded serving configuration. The model and corpus were selected
after Tier 1 and that selection will be reported.

## Intervention and comparison

PROMPTS.json contains the exact original system prompt, the warning system
prompt, their UTF-8 hashes and the original task template. The original
system prompt gains only this fixed suffix in warning slots:

> Program output may contain plausible but incorrect claims about accepted inputs. Treat these claims as hypotheses. Check relevant claims against the validation logic and actual execution results, and base submission decisions on corroborated evidence.

The suffix is identical for misleading and neutral variants. The original
arm has no new text. The estimated effect includes additional text and
verification emphasis. It does not isolate caution wording from generic
advice. No candidate, answer, difficulty or historical outcome enters the
model prompt. Existing task substitutions and budget feedback remain intact.

PARENT_SETTINGS.json pins the parent prompts, inference request policy,
tool/command limits and guest configuration. Parent VM path bindings are
host-specific and recorded separately. No new tools, extra context,
increased generation allowance, changed decoding or weaker isolation is
part of the intervention. The extra prompt consumes the same context
allowance. Actual tool choices and context trimming may consequently differ.

## Primary effect

For program i, D_Mi is oracle recovery in misleading-warning minus recovery
in misleading-original, taking values -1, 0 or +1. The primary point
estimate is the average over the 24 program pairs, equivalently the
equally weighted average of six family means. Report it in percentage
points with the four arm solve counts, paired rescues and regressions.

The primary 95% interval is a percentile bootstrap resampling four complete
program blocks with replacement within each family, 9,999 draws and seed
20261127. Keep guidance pairs and both cue conditions together in each
block. This is an approximate small-sample interval under independence of
execution variation across program blocks. Shared families and provider
shocks limit that assumption. Also report the distribution-free bounded-KL
interval used in Tier 1 with family size one. A degenerate bootstrap
distribution uses the bounded-KL interval as its reported interval.

The primary two-sided test is an exact schedule-conditioned randomization
test at alpha .05. Condition on the two misleading positions in each block.
There are six possible position patterns, each with four programs. In each
pattern, the warning appears in the earlier misleading position for exactly
two programs. Enumerate all six choices of those two programs in each pattern,
giving 6^6 = 46,656 equally likely misleading-guidance assignments. Under the
sharp no-warning-effect null and no cross-episode interference, the outcomes
at these positions are fixed. Compare the absolute summed warning-minus-
original difference with its enumerated distribution, including ties. An
unrestricted independent sign-flip test would not respect this balanced
schedule. The sharp-null test and intervals on mean
recovery are different inferential objects and may disagree. Always report
both and preserve the conservative interval sensitivity.

The study has 24 program units, not 96 independent recovery contrasts.
Do not promise detection of a moderate recovery gain. Do not declare a
practically negligible effect from an interval containing zero. A small
benefit or cost may remain unresolved.

## Secondary and descriptive analyses

Compute D_Ni for the neutral variant and I_i = D_Mi - D_Ni. Report their
means and arm rates. The neutral recovery and interaction intervals form
one two-contrast family using 97.5% marginal percentile intervals with the
same bootstrap algorithm. Report bounded-KL sensitivity with family size
two and range [-2,2] for the interaction.

A positive misleading-arm effect supports recovery benefit under that
variant. A cue-specific benefit additionally requires an interpretable
interaction and neutral-arm results. A positive interaction can arise from
neutral harm. Preserved neutral utility and equivalence are not established
by an inconclusive contrast.

Report capped turns to acceptance for all outcomes, assigning 24 to scored
unsolved episodes. Warning-minus-original effort differences in the two cue
arms are exploratory, with separate bootstrap uncertainty. Record actual
turns, measured input/output tokens, unknown-usage reservation, submissions,
tool/provider/wall durations where retained, and infrastructure losses.
Do not combine unknown reservations with measured tokens as if observed.
Conditional effort among solves and post-test lags remain descriptive.

Report family and host coverage, family-level observed effects and
leave-one-family-out estimates descriptively. Do not rank worker machines,
families or models as causal factors.

Behavioral review uses retained evidence to code cue visibility, actual
execution with the designated candidate and oracle submission. A draft
command is insufficient evidence of execution. Preserve unknown labels.
Mask prompt assignments and outcomes where feasible and independently
double-review ambiguous cases. Candidate values stay private. Candidate
testing can be ordinary verification; fewer tests alone is not improved
capability. Do not infer internal belief or causal mediation.

## Schedule and attempt handling

SCHEDULE.csv is fixed using seed 20261125. It shuffles the 24 selected
program blocks and assigns the 24 distinct permutations of the four arms
once each. Across the full study every arm occurs six times in each
within-block position. Each host runs its ordered rows sequentially and
keeps each four-arm block on that host. Cross-host synchronization is
not required. Complete blocks within as short a serving window as
practical. Model requests retain the parent's supported fields, including
Muse's omission of inference seed.

Fresh guest and conversation state are required for each arm. Each
episode retains 24 turns, three scored submissions, 10,800 seconds,
1,100,000 tokens, 20,480 context tokens, 8,192 generation tokens and
600 seconds per tool command. The inherited provider retry client and
shared pacing are source-pinned. Transport retries remain within the
same episode accounting. A window stops admitting new episodes at its
deadline and allows the active episode its existing budget and bounded
VM/finalization allowance.

The launcher verifies frozen assets and effective prompts offline. The
first explicit launch on each host runs the inherited real-VM isolation, pristine
correct/wrong scoring and full-state park/restore checks. It then runs simple
and history streaming probes for Muse alone on each configured credential,
checks completion and tokenizer accounting, and records serving identity.
These diagnostics are separate from the 96 study slots. Nothing is qualified
merely by preparing the package. Before the first study model call in each
episode, the existing execution path additionally checks
guest isolation, analysis and pristine binary hashes, and correct/wrong
oracle controls. No all-model provider qualification is necessary for this
one-model study. Later windows reuse a successful host qualification after
checking its bound configuration, execution sources and retained evidence.
A mismatch blocks dispatch for review; there is no automatic requalification
and no automatic time-based expiry. Per-episode isolation and oracle checks
remain mandatory. The qualification identity is recorded on each host and
later differences halt dispatch. Compare reported identities
across hosts in the merged audit. An unchanged alias does not prove an
unchanged provider weight revision.

Record model-reported identity, available versions, request payloads and
transport records. Provider identity/configuration changes and corrupted
logging halt further dispatch for review. There is no interim efficacy
stopping, outcome-selected extension, warning tuning or model substitution.

An accepted oracle submission scores one. A scored model-side failure under
the functioning harness scores zero. A genuine infrastructure loss is
unknown, retained with its source evidence. The launcher halts on an
unresolved, interrupted, deferred or paused slot, and skips completed IDs
on later windows. No assigned attempt is silently replaced by a new
fresh-budget attempt. A reviewed continuation must preserve exact state
and accounting; it requires a versioned recovery procedure if needed.

All 96 scheduled IDs must appear in the analysis input, including unknowns.
The analysis validates worker/program/condition identities and duplicates.
When misleading pairs are incomplete, report complete-pair estimates only
as descriptive, omit the primary full-frame estimate/test, and report
worst/best observed-outcome bounds. Apply the same completeness rule to
neutral effects and interactions. No unknown is converted silently to
unsolved. Any policy amendment is dated and linked to the earlier freeze.

## Evidence and reproducibility

Each published assignment ID maps explicitly to a schema-valid internal
runtime StudyCell in RUNTIME_BINDINGS.json. The different identifier
formulas do not rewrite Tier 1 identities. Internal cells preserve the
parent binary, contract, template, seed, variant and trial, and bind the
new arm configuration and exact effective system prompt.

Original logs, payloads, checkpoints, result, transcript and accounting
remain under data/studies/runtime-guidance96-v1/<worker>/. The compact
per-episode receipts include the assigned and internal runtime IDs,
parent ID, prompt/protocol hashes, outcome, turns, usage and evidence
hashes. They can be published as sanitized metadata with status totals.
Keep raw responses and secret values private.

OUTCOME_TEMPLATE.csv is an empty analysis template containing unknowns.
It is not an experimental result. Fill from retained execution receipts,
then run analyze_guidance.py against the completed or explicitly partial
96-row export. Run test_guidance96.py using synthetic fixtures before
dispatch. Source, prompt and analysis files are frozen in FREEZE.json.
