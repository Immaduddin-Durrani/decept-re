# HANDOFF — read once, then DELETE (see "Delete me" at the bottom)

Written 2026-10-31 ~22:35 local, mid-pilot. Project: "Do False Clues Fool AI Reverse-Engineering Agents?" (CSE 455), `D:\Comsec\Project`.
Durable history already lives in `docs/research_record/RESEARCH_RECORD.txt` (D-174..D-186, F-265..F-268) and `PROMPTS (DON'T DELETE)/architecture.txt`
(sections 0.B, 0.D, 8.11). This file only carries what is NOT written there: current state, the why, and what to do next.

## 0. Standing rules from the user (obey)
- Stay inside `D:\Comsec\Project` unless told otherwise. Do not use skills unless asked. Do not use Docker.
- The USER launches, monitors and stops every run (PowerShell commands). You never start, monitor, poll or kill long/compute-heavy work.
  Give PS commands and tell the user what to paste back. Never kill processes.
- Commit/push only when asked. Never print `.env` key values (NVIDIA_KEY, BACKUP_NVIDIA_KEY).
- Any rule/constraint in older docs may be changed for research credibility/scope/goal/novelty, but only via a recorded decision (D-xxx).
- Architecture/record files are CRLF; append, do not rewrite. Marker line in architecture.txt: `(next: D-187, F-269, I-038)`.

## 1. Where the study stands
- Original Tier 1 (calibrated-v3, hash `05619a18…`, 900 assignments) is PAUSED (D-178): ceiling effect (26/27 solved, 0 trap submissions).
- Plan the user chose: (a) build harder programs in 5 tiers (very easy..very hard; soft solved-rate ordering VE > E > M > H > VH, D-180),
  (b) run a 30-episode pilot capability batch on clean (B0) programs, (c) decide the GLM question, (d) NEW Tier 1 freeze (new config hash,
  recorded decision) with the final roster, (e) then Tier 1. Pilot rows never enter Tier 1; cue wording is never tuned from damage.
- Roster decision (D-184/185/186): Nemotron-3.5-super-vl-120b, GLM-5.3-flash, Muse-Glimmer-30b (Muse replaced Step5). Mistral-large-4 was set aside.
  GLM rule (D-185, fixed BEFORE results): GLM is "a problem" if its serving check fails twice, or >=3 of its 10 episodes end in provider stall /
  infrastructure NA, or it is at 10/10 or 0/10 solved where the others are not. If a problem, freeze Tier 1 with a replacement (Muse already in; Mistral only if
  it later passes a serving check with response_format); else keep GLM.

## 2. What was built (all new files; pinned Tier 1 code untouched)
- Generator: `src/decept_re/generator/templates_v2.py` (chained_state, linear_system_mod, bytecode_vm, opaque_maze, packed_loader; v1 templates untouched),
  `pilot_set.py` (10 programs `eval-pilot-01..10`, seeds 290001..290010, 2 per tier, shuffled), `tests/test_generator_v2.py` (41 tests).
  Data: `data/pilot-harder/capability-v1` (git-ignored): `PLAN.json`, `private/` (sources, keys, solver answers), `assets/` (ELF builds), `run/` (live run).
- Build in compiler VM: `tools/route_screen/pilot_build.py`, `scripts/build_pilot_assets.ps1` (DONE; 10 B0 ELFs verified).
- Runner: `tools/route_screen/pilot_run.py` (own ledger `run/PILOT_LEDGER.json`, results `run/PILOT_RESULTS.jsonl`, typed confirm `AUTHORIZE PILOT H.HHH`),
  `pilot_report.py`, `pilot_roster.py` (PILOT_ROSTER=three default | four | original), scripts `run_pilot_capability.ps1`, `watch_pilot.ps1`,
  `stop_pilot.ps1` (graceful), `status_pilot.ps1`. Viewer: `tools/route_screen/tier1_view.py --dir`.
- Model screen: `tools/route_screen/nim_candidate_screen.py` + `scripts/screen_nim_candidates.ps1` (two keys raced, 30 RPM/key, 15/30/60 s backoff,
  `-Variant` request-field diagnoses, raw SSE head saved). `pin_candidate_tokenizer.py` + `scripts/pin_mistral_tokenizer.ps1` (done: Mistral tokenizer pinned).
- Tests (run with `.venv\Scripts\python.exe -B -m pytest -q` in `tools/route_screen`): test_pilot.py, test_model_screen.py, test_generator_v2 in `tests/`. 22 pass.
  Use the project `.venv`; system Python lacks elftools and fails the schema test.
- Docs: `docs/pilot_harder_design_20261031.md`, `docs/pilot_harder_tiers_design_20261031.md`, `docs/generator_tier1.md`, `docs/literature/`.

## 3. Findings you need (why things are the way they are)
- Pilot configuration: Tier 1 limits are copied unchanged (48 turns, 10,800 s/episode, 1.1M tokens, ctx 20,480, 8,192 generation, 3 submissions, 600 s per
  command). Muse's profile is built from GLM's entry + Muse's pinned tokenizer (rev a4e59da5) + `muse-high` compatibility profile; its role must be one of
  floor/mid/ceiling (the frozen ProjectConfig literal; `mid-low` crashed the first preflight). Local Muse token counts match the server exactly (154, 198).
- Mistral (F-267): without `response_format` it returns EMPTY content in every mode (default, reasoning_effort high, enable_thinking false, usage,
  non-streaming); `reasoning_effort: none` is rejected (HTTP 400). Usage showed ~60 hidden reasoning tokens. With response_format json_object it answered
  (1/2 strict). Its pilot profile (kept in `pilot_roster.mistral_entry`) uses schema + response_format, but its serving check was never run.
- GLM latency: serving probes took 173 s and 195 s (48 and 12 output tokens). Muse probes 83 s / 114 s. Nemotron 1-3 s. Noted as an early warning only.
- Cheap 1-hour screen results (2026-10-31, shared free NIM endpoints; a snapshot, not reliability): Nemotron best, Muse fast + strict JSON, DeepSeek/Gemma/MiniMax
  mostly idle timeouts, laguna slow, gpt-oss empty content (not rechecked).
- VM environment (what a model actually has): file, strings, readelf, objdump, gdb, ltrace, strace, xxd, radare2, ghidra-decompile, python3.13 with angr, z3,
  capstone, unicorn, keystone, pyelftools, r2pipe, pwntools, sympy. NOT present (observed in episode 1): numpy, gcc/cc, `timeout`, `free`, `nproc`
  (BusyBox userland); 4 GiB RAM. Prior TCG timings: Ghidra ~190 s, Python ~56 s, cold angr+z3 import ~67 s.
- NUMPY: judged NOT needed. The programs are solvable in pure Python (my reference solvers use only the stdlib; the chained_state meet-in-the-middle is
  ~94^3 forward + backward states, seconds natively, minutes under TCG). Adding numpy/gcc would change the environment identity, so it was NOT added; every model
  faces the same VM. If hard-tier results show tool speed (not difficulty) deciding outcomes, revisit as a recorded decision.
- Episode 1 (Nemotron, eval-pilot-01 medium chained_state) at ~22:31: turn 12/48. Turn 4 it wrote a z3 solve; the command hit the 600 s cap (exit -9).
  Then it learned z3 returns `unknown` at 50 s, found no numpy/gcc/timeout, one reply hit the 8,192 token limit (format repair). Not solved yet.
  Interpretation: z3 does badly on chained 32-bit multiplies; the intended route is meet-in-the-middle. Slow emulator inflates the cost of heavy approaches.
- Do NOT raise the 600 s command cap mid-pilot: it is part of the Tier 1 conditions (changing it changes the config hash and invalidates finished episodes).
  Instead count commands that hit the cap per tier/model after the batch; if timeouts decide the hard tiers, propose a raised cap for Tier 1 as a recorded
  change and rerun only the affected tiers. Each 600 s timeout also eats the 10,800 s episode budget (18 of them = all of it).

## 4. What is left (in order)
1. The user keeps launching `.\scripts\run_pilot_capability.ps1 -Hours 5` until 30/30. Realistic total 25-45 h wall clock (episodes are serial, one VM);
   `-MaxEpisodes 12` first covers four programs x 3 models if time is short. Resumable; interrupted episodes need `--reset` review (typed).
2. When results exist: `.\scripts\status_pilot.ps1` (counts + per-tier report). Check solved counts roughly VE > E > M > H > VH (soft; D-180: if off by a few,
   do not discard a model). Add a per-tier count of tool calls that hit the 600 s cap (NOT built yet) and of provider stalls/infra NA per model (for D-185).
3. Decide GLM per D-185; record a decision (D-187+). If GLM is replaced, run the replacement through the same serving/pilot checks first.
4. Build and record the NEW Tier 1 freeze (new config hash) with the final roster and tiered programs; authorizations, ledgers, retained-evidence check.
   Update architecture.txt 0.B/0.D/8.11 and the record. Only then Tier 1.
5. Optional cleanups: commit/push (NOTHING from this session after commit `190914b` is committed: screen tool, pilot_roster, pin tool, D-183..D-186, F-267,
   tests, docs); pre-existing unrelated modified files `configs/nim_endpoint_health.json`, `scripts/check_nim_endpoints.py` were deliberately left out;
   static-only mode for the VM runner is unconfirmed (architecture 10.3); pilot episode images are not auto-pruned (watch disk, 16 GiB free minimum);
   gpt-oss/Mistral screen follow-ups; GLM/Step5 re-screen at another hour.

## 5. How to talk to the user
Short, direct, honest about what is verified vs not. Give PowerShell commands in fenced bash blocks, one per block. They paste outputs back.

## Delete me
After reading and absorbing this file: (1) delete `HANDOFF.md`; (2) delete the section between `BEGIN HANDOFF` and `END HANDOFF` in
`PROMPTS (DON'T DELETE)/architecture.txt` and in `docs/pilot_harder_design_20261031.md`; (3) if you changed anything durable, record it in
`docs/research_record/RESEARCH_RECORD.txt` (append only) instead. Ask the user only if something here contradicts what you see on disk.
