# Post-Tier 1 exploratory options

Recorded 8 November 2026 at the user's request. Status: proposals for later review; no option, sample size, model addition, analysis amendment or workload is approved by this document. Tier 1 remains the frozen 30-program, three-model, ten-condition, one-trial, 900-episode study. Preserve all original evidence and ongoing work.

## What question comes next?

The latest published descriptive comparison used 476 distinct completed records. Misleading versus matched neutral: 167 pairs across 15 programs, 102 control successes versus 112 misleading successes; 9 harmful and 19 reverse differences. Against baseline: 173 pairs across 16 programs, 113 versus 115 successes; 9 harmful and 11 reverse differences. These are incomplete, correlated observations with unresolved final eligibility; they do not establish equivalence, benefit, or no effect. Export dates and coverage are in docs/team-progress/SUMMARY.json. Do not select new tasks or stronger cues to obtain a desired harmful result.

The next study should distinguish uncertainty, response variability, wasted effort, and protection through verification. Complete the frozen analysis and evidence/duplicate/recovery review first. A retrospective practically meaningful threshold can support an explicitly exploratory interpretation; it cannot become a preregistered Tier 1 equivalence claim after seeing results.

## First use the evidence already collected

Report paired success differences and program-level uncertainty under the frozen analysis plan. Keep cue/model/tier analyses within their documented status and comparison families. Near-zero aggregate effects can hide opposing effects; sparse subgroup differences are leads, not confirmed mechanisms.

Compare turns, reported input/output tokens, submissions and tool execution time. Separate model generation/wait, tool compute, VM startup/park/restore, retry/backoff and downtime wherever saved timestamps permit. Unknown timing or usage remains unknown. Distinguish provider infrastructure failures from scientific failures and disclose machine/provider/window differences.

Use all valid comparable completed episodes for resource-use descriptions; a solved-only comparison can select different tasks in each condition. Present solved-only summaries as secondary and label that selection. Budget failures have capped/censored resource use: reaching the cap is not an exact measurement of the time needed to solve. Do not claim faster reasoning from shorter failed runs. Wall time includes hosted-service variability; report tokens/turns alongside it.

Code a small transcript sample for observable cue engagement: inspection, testing, contradiction, return to a hypothesis, and designated-trap submission. Use a written codebook and, if feasible, independent blinded human coding with disagreement reporting. Command evidence can show behaviour but does not reveal private beliefs. Preserve the existing Tier 2 coding/agreement requirement; this document does not authorize reviewers or agents.

## Candidate follow-ups

| Option | Question and design | Useful when | Main limitation |
|---|---|---|---|
| Repeatability | Repeat every original condition on a deterministic, difficulty/family-balanced subset using the same three models and frozen task bytes. Assign new trial IDs and independent declared seeds; keep original results separate. | Single-trial outcomes may vary substantially. | Repeats improve within-task precision but do not create independent programs. |
| Verification access | Cross baseline/misleading with execution feedback available/restricted, holding the selected cue fixed. Keep the final hidden checker identical in every arm. | Execution may let agents reject false static clues. | Restricting tools changes the task and can create floor effects; the interaction, not restricted-arm failure alone, addresses protection. |
| Warning or verification instruction | Cross baseline/misleading with standard/warning instruction; identical warning in both cue arms. | A reproducible success or effort penalty exists, or testing caution itself is the goal. | Warnings can help or hurt general solving. Measure the cue-by-warning interaction and baseline overhead. |
| Carrier and mechanism validation | Validate remaining honest carriers, false-success runtime variants, or cue visibility/engagement without altering Tier 1 binaries. | Behaviour suggests weak exposure, ineffective matching or a specific untested mechanism. | More convincing cues are new interventions, not repairs to past results. Human plausibility does not establish model persuasiveness. |
| Independent tasks | Add fresh programs/families with unchanged comparisons and an explicit precision target. | Generalisation or between-program uncertainty is the main unresolved issue. | Two extra programs add little breadth and cannot guarantee a decisive result. |
| Additional model | Replicate the same paired contrasts on a prospectively selected, qualified model. | The question is model/family generalisation. | Model identity, serving changes and reasoning settings can confound comparisons. Endpoint responsiveness alone does not qualify a research model. |

For verification access, define the restriction before building the protocol: static tools allowed; which binary execution, debugger, emulator, symbolic executor, local candidate check and scored oracle feedback are accessible? Removing one execution route while leaving an equivalent route available does not isolate the mechanism. Validate permitted tools on separate pilot tasks. Include a separate honest/neutral arm if the intended claim is specifically falsehood rather than cue presence or information volume. This expands the cost and must be planned explicitly.

For warnings, compare (misleading minus baseline) under warning with the same contrast without warning. Include effort and success, since a warning could improve correctness while increasing checking. The existing architecture places defender/attacker warnings in Tier 3; moving a warning experiment into a smaller Tier 2 package requires a separately recorded scope decision. No attacker optimisation or outcome-driven cue search is selected here.

## Cost examples, not commitments

- Repeat all ten conditions on six programs and all three models: 180 additional episodes per extra trial; two extra trials cost 360. Three programs would cost 90 per trial but provide only one task per difficulty and limited family coverage.
- One selected cue, six programs, three models, two clue arms (baseline/misleading), two verification-access arms: 72 fresh episodes per trial. Two trials cost 144. Adding neutral as a third clue arm makes these 108 and 216. A warning factorial has the same arithmetic.
- One extra model on the complete original corpus: 300 episodes. Two fresh programs on all three models and ten conditions: 60 episodes, but the independent-program count rises by only two.

These examples do not establish adequate power. Do not treat original Tier 1 baseline cells as interchangeable replacements for fresh factorial controls: model/service time and protocol changes may matter. Run new arms in balanced/interleaved order across conditions and machines. Estimate actual cost from recent difficulty/model timings, including retries and setup; choose one bounded study rather than all options.

## Decision sequence after Tier 1

1. Complete outcome/accounting/eligibility review and the fixed analysis. Describe both success and resource use honestly.
2. If uncertainty dominates, distinguish task diversity from run variability: choose fresh programs for the former, repeats for the latter. Do not assume one trial systematically erased an effect.
3. If effort harm is reproducible, a warning/verification instruction becomes a focused mitigation experiment. If a cue/model-specific harm is a post-hoc lead, test it on fresh independent data and label the discovery stage.
4. If the average effect is tightly small, verification access remains a useful mechanism question, but the prediction that execution protects is a hypothesis, not an explanation already demonstrated.
5. If time is short, the complete Tier 1 paper is sufficient. A well-supported small or uncertain effect is a valid outcome; Tier 2 is optional.

Before any follow-up, record the question, primary contrast, sample/selection rule, trial seeds, budget/stop rule, practical effect threshold, uncertainty method, multiplicity plan, inclusion/recovery rules, environment and serving identity, tool restriction or warning text, and fresh pilot/qualification requirements. Validate any new estimator offline before adoption. Sample selection must be independent of the direction of individual Tier 1 results unless explicitly declared targeted exploration with independent validation. No Tier 1 limits, assignments, prompts, counts, analysis identities or completed results change.
