# Tier 1 calibrated configuration revision — 22 October 2026

This revision preserves the original exploratory study's 900 assignments:
three models, 15 independent evaluation programs, ten conditions and two trials
per condition. Task seeds, canonical binaries, cue designs, matched controls,
relative assignment order and paired analysis method remain unchanged. Only
the Super model identifier, calibrated execution settings and their resource
accounting change. No model episode, VM, endpoint probe or provider spending is
authorized by preparation or sealing.

## Why the project adapted

The original NVIDIA NIM hosted model `nvidia/nemotron-3-super-120b-a12b`
remained in the model listing, but generation returned HTTP 404 with a
function-not-found error for two accounts. The newer
`nvidia/nemotron-3.5-super-vl-120b-a12b` endpoint generated successfully.
The project could not repair NVIDIA's hosted deployment or rely on a listing
as proof of working generation. We chose the available successor-named model
as a practical prospective substitution. Official retirement, permanent
unavailability and automatic replacement were not confirmed. The evidence
does not establish that no alternative deployment was possible.

Such provider changes are a limitation of research using hosted aliases:
availability, deployment and serving versions are outside the experimenter's
control. The reproducible response is to preserve the evidence, version the
amendment and disclose the change. Historic Nemotron 3 results keep their exact
IDs; Tier 1 uses Nemotron 3.5 consistently across all its comparison conditions.

An earlier transfer assumption was accepted for resource planning. The user
subsequently preferred avoiding performance equivalence. This freeze makes
**no assumption or claim that Nemotron 3 and 3.5 perform equally**. Direct 3.5
pilot evidence supports its settings; older 3 observations provide historical
context. Cross-stage comparisons must acknowledge model-version drift.

## What the calibration established

The original 60 combinations produced 52 solves, seven valid failures and one
infrastructure NA. Five separate targeted diagnostics subsequently produced
four solves and one valid 48-turn failure, with clean shutdown and no NA result.
The original results and budgets remain unchanged. Across both stages, 56 of
the 60 logical combinations have at least one observed success; this is not a
single-configuration or unbiased first-attempt success rate. The four remaining
unsolved combinations exhausted 48 turns. Calibration rows never enter Tier 1.

The original Super cohort contained 11 Nemotron 3 episodes and nine 3.5 episodes.
The latter solved eight of nine. Its targeted remaining task again failed at
48 turns, with 33 empty, length-limited responses. This is a configuration-bound
failure, not proof of intrinsic inability independent of tools and budgets.
The guest's standalone Claripy omission is an existing environment limitation,
documented in architecture F-079, and is not silently repaired for selected cells.

Calibration supports task feasibility and resource planning for studying
misleading cues. It does not establish deception effects, reliable model
rankings, adequate statistical power, or universally nonbinding budgets.

## Frozen execution policy

| Setting | Revised policy | Reason |
|---|---|---|
| Model roster | Nemotron 3.5 Super, GLM 5.3 Flash, Step5 Preview | Available hosted route plus direct pilot evidence; preserve version disclosure |
| Turns | 48 total model responses | A successful original Step5 episode needed 47 turns |
| Episode wall limit | 10,800 seconds | Includes API waiting, retries, tools and in-episode VM parking |
| Cumulative tokens | 1.1M reported plus unknown-usage reservations | Retains calibrated bounded accounting; no silent refunds |
| Context / output | 20,480 / 8,192 tokens | Output includes reasoning; accepted truncation limitation, no outcome-based tuning |
| Reasoning / sampling | Existing model-specific profiles; temperature 1, top_p .95 | No retrospective medium-reasoning or prompt experiment |
| Format handling | Corrections within the same turn/time/token caps | Independent two-correction cutoff prematurely stopped some trajectories |
| Provider attempts | 540 seconds each; at most three transient retries | Bounded observed operating policy; not proof of optimality or a completion guarantee |
| Retry pacing | 15/30/60-second backoff, shared three-second spacing | All attempts, waiting and unknown reservations stay charged |
| Transport | Step5 streaming; others retain nonstreaming | Measured Step5 reasoning/final/usage handling; no executable reasoning text |
| Submissions / tools | Three submissions; 600 seconds per command within episode limit | Same validated public tools and pristine scoring |
| Guests | One active VM, role parking and bounded restore retry | Existing isolation and memory guards retained |

The old Tier 1 freeze had 24 turns, 1,800 seconds, 250K cumulative tokens and two
format repairs. A later 600K draft was not adopted. The expanded calibration,
provider interruptions and output truncation showed why those earlier planning
limits required a prospective revision. The new settings are uniform across
models and conditions; there are no success-selected repairs or main-study
sample additions. Failure under the frozen limits remains a valid result;
infrastructure interruptions preserve evidence and require review.

## Budget arithmetic and authorization

The old 600-hour planning ceiling was derived from the old 30-minute episode
limit and cannot be presented as covering 900 worst-case three-hour episodes.
The revised worst-case envelope uses 90 fixed slices of ten assignments:

- Per slice: at most 34.5 hours, 1,944 attempts and 11,491,520 reported/reserved tokens.
- Whole allocation: at most 3,105 hours, 174,960 attempts and 1,034,236,800 tokens.
- A slice covers ten episode caps plus setup/cleanup, six serialization checks
  with bounded retries, integrity verification and export allowance.

These are conservative upper bounds, **not expected usage, a recommendation to
spend that much, available quota or launch permission**. Zero hours, requests
and tokens are authorized by this freeze. Before a main slice is authorized,
the user must approve its bounded spending and the deployment supervisor must
enforce aggregate accounting across slices. If practical total resources remain
600 hours, do not promise that all 900 worst-case trajectories fit; a separately
reviewed resource/sampling decision is needed before execution. Never shorten
episodes or stop based on outcomes without disclosing a new design amendment.

## Evidence, validation and use

New modules: `tier1_calibrated_freeze.py`, `tier1_episode_calibrated_v3.py`,
`tier1_calibrated_runtime.py`, `tier1_analysis_calibrated_v3.py`. The runner
preserves canonical selected/pristine binary hashes, guest isolation, oracle
checks, fitted-wire evidence, private traps, checkpoints and full transcripts.
It requires fresh exact slice authorization and current preflight; it has no
campaign launch CLI. The expanded paired analysis retains the original methods
and rejects incompatible runtime identities, budget overruns and scripted data
as academic outcomes. Synthetic fixtures are validation only.

Historical freezes remain immutable. A candidate and small source/document
archives are written under `data/tier1-freeze/calibrated-v3`. Full parent
integrity verification, source/evidence checks, 900-cell allocation checks,
tokenizer admission and passing offline tests precede the final seal.
The long offline step is user-run:

```powershell
& 'D:\Comsec\Project\scripts\freeze_and_monitor_tier1_calibrated.ps1'
```

It reports progress and ends with `SEALED` only after success. It cannot start
Tier 1. Until then, `FREEZE_CANDIDATE.json` is a candidate, not a passed freeze.
Subsequent deployment still needs a bounded supervisor and current serving,
isolation and resource preflight. No current live availability check is claimed.

Git holds relevant source, tests, portable policy/allocation and research
documentation. Local raw runs, private controls, VM images and environment
archives remain separate audit inputs. A source checkout alone does not contain
those data; hashes establish identities but cannot recreate missing content.
Storage cleanup is a later audit under D-164, not part of this freeze operation.
