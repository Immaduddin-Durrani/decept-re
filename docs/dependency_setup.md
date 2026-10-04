# Dependency setup and proposal comparison

Reviewed 2026-10-04: all seven pages of Comsec_Project_Proposal.pdf, all sections
of architecture.txt, and the user's team allocation. Baseline: requirements-v1.

## Agreement and open questions

The PDF and architecture agree on the core method: five seeded C templates,
gcc -O2 x86-64 ELF, four cue types, hidden oracle, uniform budgets, open-weight
models, program-level bootstrap intervals and the tier sequence. The PDF adds
candidate model names, not tested selections or required Python packages.

Both documents have a model-count ambiguity: Tier 2 says 4-5 models while the
overall model section targets 6-7. The team allocation has five distinct models
(two shared hosted and three separately served). Recommendation: plan for five
for that allocation and revisit the target after the pilot. No model count was
frozen or rewritten during dependency setup.

The allocation of 24 programs and 11 variants is a Tier 2 target. Eleven counts
B0, two names, three messages, two algorithm cues and three runtime variants,
including optional false-success. Tier 1 starts smaller. Recommendation: keep the
allocation as the eventual target and follow pilot -> Tier 1 -> Tier 2.

Kaggle experiment execution and local source/configuration development fit the
architecture's repository-first workflow. The PDF does not require Kaggle-only
code authoring.

## Shared baseline

| Direct packages | Purpose |
| --- | --- |
| kaggle, requests | Dataset/notebook API and bounded token identity verification |
| python-dotenv, PyYAML | Local credentials and layered configuration |
| pydantic | Validated schemas and configuration |
| openai | OpenAI-compatible agent client |
| pyelftools | ELF section/metadata checks |
| numpy, pandas, scipy | Metrics and program-level bootstrap calculations |
| matplotlib | Script-generated figures |
| statsmodels | Holm correction and statistics utilities |

Neither document pins versions. pip resolved stable releases compatible with
Python 3.11; requirements.txt records exact direct and transitive pins before
installation. Windows installation is checked locally; the pinned runtime/dev
installation and pip check also passed in the Kaggle CPU bootstrap (F-006).
PDF-inspection libraries belong to the bundled assistant
runtime and are not added to the experiment dependencies.

statsmodels binomial mixed-effects routines use Bayesian estimation. Installation
does not settle the Tier 2 estimator or contrasts. Validate and freeze the chosen
method before Tier 1; ordinary logistic regression or Gaussian mixed models must
not silently replace it. Reference:
https://www.statsmodels.org/stable/mixed_glm.html

## Separate setup still required

- Probe/pin torch, vLLM or llama.cpp, and quantization libraries in Kaggle hardware
  and model profiles; backend choices are not yet settled.
- Add radare2, gdb, ltrace/strace and sandbox tools through the Linux runtime/tool
  bundle; gcc/binutils already passed the CPU build. Optional Ghidra needs separate Java/system setup.
- A1, the A2 mock walking skeleton, and the pinned Kaggle CPU installation have
  passed. gcc/binutils are verified; the remaining analysis/sandbox tools and T4
  serving still need probes. See continuation.md for the current work order.
- The project-only launcher has a verified private CPU path. GPU/hosted launch
  gates still require the quota protocol.
- Follow architecture section 6.14 before GPU launches: fresh quota information,
  computed budget, and user confirmation. No GPU launch occurred here.

## Local verification

Python 3.11.9; Kaggle 2.2.4. pip check found no conflicts. All 64 installed
versions matched requirements.txt. Import/configuration/schema/client checks,
a seeded synthetic bootstrap, known Holm-adjusted values and PNG plotting passed.
No credentials were loaded and no API/model/GPU request occurred in these checks.

requirements.txt SHA-256: `8be9f1c997c94666f6ef5c832d2ddd8d9e26bf60e09b7e1237eadc1a9b04a34c`.

## Launcher verification (2026-10-04)

The project .env token was active and matched its configured username in a live
read-only introspection request. Kaggle CLI 2.2.4 ran inside the isolated child.
Global credential files remained unchanged; 12 offline isolation/failure tests
passed. Generic notebook push is blocked by policy; the later narrow CPU exception
is recorded in D-013/F-006. No GPU session was launched.

requests was promoted from a transitive pin to a direct pin; package versions
remain unchanged. The launcher uses the pinned SDK's production introspection
RPC route, with a configurable timeout, TLS verification and redirects disabled.
It does not log request bodies, raw provider errors, credentials or tokens.
