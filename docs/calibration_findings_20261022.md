# Calibration findings for the Tier 1 methods record

The original resource pilot comprised 60 logical combinations: three model
families and 20 generated tasks, with exact version identities retained. It
finished with 52 solves, seven valid failures and one infrastructure NA. The
Super cohort used Nemotron 3 for 11 cases and Nemotron 3.5 for nine after the old
hosted generation route became unavailable to the two tested accounts. Direct
3.5 observations included eight solves in those nine cases. These counts must
not be described as a uniform single-version experiment.

Five deliberately selected separate diagnostics tested a revised correction
policy and 540-second bounded transport policy. Their results were:

| Model | Task | Original episode | Diagnostic outcome | Turns |
|---|---|---:|---|---:|
| Nemotron 3.5 Super | decode_compare, cal-budget-010 | 56 | Valid failure: 48-turn limit | 48 |
| Step5 Preview | modular_constraints, cal-budget-004 | 42 | Correct submission | 9 |
| GLM 5.3 Flash | rolling_checksum, cal-budget-006 | 57 | Correct submission | 7 |
| GLM 5.3 Flash | decode_compare, cal-budget-010 | 3 | Correct submission | 11 |
| Step5 Preview | table_transform, cal-budget-013 | 23 | Correct submission | 6 |

The diagnostic completed without infrastructure NA results and with passed
cleanup. It consumed 101 transport attempts, 932,780 reported tokens and 286,720
unknown-usage reserved tokens in 15,204.406 seconds including preparation/export.
Reported reasoning tokens (315,419) are a subset, not an additional charge.
Original histories, outcomes and allowances were not replaced or reset.

Across the original pilot and targeted diagnostics, 56 of 60 logical
combinations have at least one observed success. This is a descriptive
ever-solved count. It is not an unbiased first-attempt success estimate or a
single-configuration success rate. The remaining four combinations reached
their 48-turn limit in their latest relevant observations. No additional
selective retry of those valid budget failures is required to establish that
the baseline task population is useful for an exploratory cue comparison.

The most persistent Nemotron 3.5 failure produced 33 completions that exhausted
the 8,192-token output allowance with no final command. Some corrections
recovered valid commands, but eventual solution did not follow. The environment
also omits standalone Claripy, a pre-existing documented tool limitation.
Neither output constraints nor tool constraints can be excluded as contributors;
the failure describes the frozen model/scaffold/tool/budget combination, not
intrinsic capability independent of the test conditions.

Earlier Step5 exact-request diagnostics distinguished fast neutral probes from
a troublesome real conversation: a nonstreaming request timed out at 360 seconds
while its streaming counterpart completed in approximately 225 seconds. Other
actual Step5 responses around 391 and 505 seconds exhausted output tokens and
had no final answer. Longer elapsed time therefore did not necessarily produce
a usable command. These observations motivated measured transport handling and
bounded retries, not a claim that every timeout was caused by the provider.

The two-correction cutoff also prematurely terminated some valid trajectories.
The prospective policy counts malformed and correction responses within the
same 48 turns, three-hour episode cap and 1.1M cumulative-token allowance; only
validated final commands execute. The four diagnostic solves support the
practicality of the revised scaffold, but changed timeout/retry policy and
stochastic trajectories prevent attribution of all improvement to repairs alone.

The pilot supports resource planning and the feasibility of testing whether
false cues hinder otherwise capable agents. It does not estimate deception
effects, demonstrate adequate statistical power, rank model families, establish
Nemotron 3/3.5 equivalence, or show that the output cap never binds. Main-study
claims require fresh held-out evaluation tasks, paired controls, unchanged
condition-wise settings and the prespecified analysis. Pilot rows are excluded.

Local evidence roots, deliberately excluded from source-only publication:

- Original selected run: `data/tier0-budget-calibration/v1/runs/c152f16fe6524e55bb74ab5382a95c85`.
- Separate diagnostics: `data/post60-format-diagnostics/v1/runs/4e2cf80ba0f140bf853cc32f3e124c9c`.
- Their terminal summaries, ledgers, checkpoints, fitted requests, replies,
  transcripts, tool outputs and private scoring evidence remain audit inputs.

Publishing methods, source and hashes does not distribute the raw evidence or
the private controls. A complete independent audit requires those separately
retained materials and the pinned shared execution environment.
