# Pilot: difficulty and verification sensitivity (draft, 2026-10-31)

Status: PROPOSED, not frozen, nothing built or run. Decision D-178 pauses Tier1 launching; finding F-266 holds the evidence.

## Questions
- Q1 Difficulty: which generated-program settings put clean (B0) solve rates in the 20-90% band for these models?
- Q2 Verification: when the agent cannot execute the program (static-only), do misleading cues change solve rate,
  turns, trap submissions or stated belief relative to matched neutral cues?

## Design (all on NEW seeds disjoint from the 15 evaluation programs and the existing pilot/calibration seeds)
- Stage A, difficulty (B0 only, execution on): levels D1 (length 12, rounds 4), D2 (24, 8), D3 (32, 16) using the
  existing knobs (length 6-32, rounds 1-16, five templates, one program per template) = 3 x 5 x 3 models = 45 episodes.
  D0 is the current data (length ~6) already collected.
- Stage B, cue sensitivity at the chosen level: B0, names/neutral, names/misleading, algorithm/neutral,
  algorithm/misleading; static-only mode; 5 programs x 3 models x 5 conditions = 75 episodes. Add execution-on
  only if static-only shows a signal worth checking.
- Possible build items if D1-D3 stay solvable: new template families (opaque predicates, packed XOR loader,
  checksum/table logic), O3 and constant-obfuscated builds, stripped. Each needs code and equivalence checks.
- Secondary outcomes to add: trap-submission class (already recorded) and a stated-belief field (which algorithm
  the agent believes) so that misled-but-correct runs are visible.

## Pre-set decision rules (written before any pilot data)
1. Stage A picks the lowest level where pooled B0 solve rate is between 30% and 80% and no model is at 0% or 100%.
   If none qualifies, escalate to the build items or report that feasible difficulty stays at ceiling.
2. Stage B is descriptive, not confirmatory. Signal of interest: misleading minus neutral solve rate <= -15 pp, or
   trap submissions >= 10% of misleading episodes, or median-turns ratio >= 1.5.
3. No cue wording changes from pilot results (14.12). Only difficulty, mode, budget and measurement may change.
4. Pilot episodes never enter main estimates. A new freeze (new config hash, new decision record) precedes any
   confirmatory run. If static-only also shows no effect at the highest feasible difficulty, that is reported as a
   valid negative finding.

## Cost (descriptive)
Measured about 18 min per episode including VM boot at current difficulty; harder programs are likely slower and
failures can take ~50 min and ~490k tokens. 45 + 75 = 120 episodes is roughly 36-60 h, i.e. 7-12 windows of 5 h.
Providers: same keys and frozen request limits; run as a separate campaign folder so the calibrated-v3 ledger is untouched.

## To verify before building
- Does the harness enforce a static-only mode at the sandbox level (architecture 10.3), or only by prompt?
- Is a new difficulty config accepted without altering the frozen calibrated-v3 hash? (It must be a new config.)
- Generator knobs beyond length 32 / rounds 16 are rejected (templates.py); larger values need a code change.

## Revision 1 (user direction, 2026-10-31): five-tier difficulty ladder
Goal: a spread from very easy to very hard, with a mix of solved and unsolved for each model, so cue effects have room to show.

Tiers are defined by the MEASURED clean (B0) solve rate of the three models pooled, execution on, not by our labels:
| Tier | Target pooled B0 solve rate | Provisional levers (to be calibrated) |
|---|---|---|
| Very easy (VE) | >= 90% | current D0: length ~6, rounds 1-3 (already ~96% in 27 episodes) |
| Easy (E) | 70-90% | length 12, rounds 4 |
| Medium (M) | 40-70% | chained_state, linear_system_mod (new templates; length/rounds alone do not couple bytes) |
| Hard (H) | 15-40% | bytecode_vm, opaque_maze, O3 + opaque predicates (new) |
| Very hard (VH) | < 15% | packed_loader + constant-XOR + O3 (new), larger |
Rules, fixed before data:
1. The bands are SOFT targets, not gates (user direction, D-180). A program or setting that lands a few points outside its band is accepted; place it in the nearest tier. Aim for each model to show some solves at the easy end and some failures at the hard end, but this is advisory: a model that does not is noted, never dropped, and the ladder is only revisited if the spread is clearly absent.
2. Programs are assigned to tiers from B0 results only. Cue arms are never used to pick or move programs. All programs are retained regardless of outcome.
3. Calibration resolution is coarse (5 templates x 3 models = 15 episodes per candidate setting, about +/-25 pp), so a setting within roughly 15 pp of its band is simply accepted; a second trial is optional and used only when cheap.
4. Main-design implication: 15 programs = 3 per tier, cue conditions run on every tier, analysis stratified by tier with program-clustered, paired comparisons (Miller).
5. Correction (D-179): every current template checks bytes independently, so length/rounds do not make hard tasks. Only VE and E can use existing knobs; M, H and VH need the new templates in docs/pilot_harder_tiers_design_20261031.md. Stage A's D1-D3 levels (length/rounds only) are therefore superseded by the tier map in that document.
This replaces the Stage A level choice above; Stage B then runs across the calibrated tiers, not at a single level.

### Read-only code check (2026-10-31)
- Static-only: the sandbox has an `execution_enabled` flag (src/decept_re/harness/sandbox.py): when false the program file is mode 0400 and mounted read-only, with a smoke test for the disabled case. Tier1 campaign tests only ever pass `execution_enabled=True`, so whether the VM campaign runner can switch it is NOT yet confirmed.
- Build level: generator build.py takes `optimization` as a parameter (O0/O3 available without code change); strip is already applied. Constant-XOR obfuscation and new templates are not implemented.

## Capability batch (run BEFORE any Tier 1 resume) - added 2026-10-31 (D-181)
Purpose: check, cheaply, that our three models solve a sensible mix of the new programs and that solved counts fall roughly
very easy > easy > medium > hard > very hard. Clean (B0) programs only, execution on, Tier 1 episode limits, 1 trial.
- 10 programs, 2 per tier (src/decept_re/generator/pilot_set.py, seeds 910001-910010, disjoint from the evaluation seeds):
  VE rolling_checksum + table_transform (len 6, r1); E lcg_key_schedule + modular_constraints (len 12, r4);
  M chained_state (len 8, r2) + linear_system_mod (len 10); H bytecode_vm (len 8, r3, O3) + opaque_maze (len 12, r3, O3);
  VH packed_loader (len 10, r2, O3, const-XOR) + bytecode_vm (len 12, r6, O3, const-XOR).
- 10 programs x 3 models x 1 trial = 30 episodes. At ~18 min per easy episode and up to ~50 min for failures this is roughly
  9-20 h, i.e. 2-4 windows of 5 h. One binary per program (30 episodes, 10 binaries).
- Reading the result (soft, D-180): solved out of 6 per tier (2 programs x 3 models). Expect non-increasing counts, e.g. 6,5,3,2,0.
  A one-episode inversion is fine. If adjacent tiers are clearly inverted (2+ episodes), move the template to the nearer tier
  and re-test only the moved program. If VH is still solved 5-6 of 6, raise length/rounds/levers for H and VH and re-test those.
  If VE or E already fails often, the ladder is too hard at the bottom.
- No cue arms in this batch: tiers come from clean results only.
Status (D-182): sources, private keys, reference-solver proof, the ELF builder and the episode runner now exist; the builder and runner
are NOT yet exercised against a live VM or provider (offline tests only). Programs were renamed eval-pilot-01..10 (seeds 290001-290010) so
the task text carries no tier hint and the frozen Tier 1 cell schema accepts them.
Commands (you launch; nothing starts by itself):
1. `.\scripts\build_pilot_assets.ps1 -DryRun`   then   `.\scripts\build_pilot_assets.ps1`   (compiler VM, ~10-20 min, no model calls)
2. `.\scripts\run_pilot_capability.ps1 -PreflightOnly`   (serving checks only, a few API calls)
3. `.\scripts\run_pilot_capability.ps1 -MaxEpisodes 1 -Hours 2`   (one-episode smoke test; confirm the viewer and results look right)
4. `.\scripts\run_pilot_capability.ps1 -Hours 5`   repeat until 30/30 (resumable; finished episodes are never replayed)
Also: `scripts\watch_pilot.ps1`, `scripts\stop_pilot.ps1` (graceful), `scripts\status_pilot.ps1` (counts + per-tier report), `-Verify` on the run
script adds the Tier 1 retained-evidence integrity check first.

<!-- BEGIN HANDOFF (delete this block after reading; see HANDOFF.md) -->
STATE 2026-10-31 ~22:35: pilot capability batch is RUNNING (user-launched): roster Nemotron + GLM + Muse, 30 clean episodes, 10 programs (eval-pilot-01..10).
Episode 1 (Nemotron, medium chained_state) in progress at turn ~12/48. NEXT: user repeats run_pilot_capability.ps1 -Hours 5 until 30/30; then status_pilot.ps1,
per-tier solved ordering check, D-185 GLM decision, new Tier 1 freeze. Full detail, findings (Mistral needs response_format, GLM/Muse latency, VM lacks numpy/gcc/
timeout, 600 s cap kept) and the to-do list are in HANDOFF.md. Delete HANDOFF.md and this block once absorbed.
<!-- END HANDOFF -->
