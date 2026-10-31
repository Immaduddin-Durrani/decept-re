# Literature (read in full, 2026-10-31)

Filed by role in the study "Do False Clues Fool AI Reverse-Engineering Agents?".
Not yet in this folder (cited in the paper draft): Nishizaka et al. (NDSS BAR 2026), Elastic Security Labs
(2026-04-21), Quarkslab (2026-08-20), AgentRE-Bench repo (https://github.com/agentrebench/AgentRE-Bench).

## benchmarks/
- 2605.10597 CrackMeBench (David and Gervais): generated + public CrackMe tasks, executable oracle, pass@1/pass@3.
  Closest design ancestor of our generated crackmes. Generated hard tasks separate models (GPT-5.5 5/6, Opus 4.7 2/6, Kimi K2 1/6).
- 2608.11469 SRE-Bench (Spence et al.): private real-world-scale programs (avg 16.9K LoC) + 44 protections.
  Shows toy/public-derived programs get solved cheaply (Table 5) and that symbol stripping hurts weaker models more.
- 2604.03750 CREBench (Chen et al., COLM 2026): 432 crypto-RE challenges, 3 difficulty levels, 4 graded sub-tasks, pass@3.

## attacks-and-defenses/  (closest to our false-clue question)
- 2607.12507 RARE-Bench / RARE-Guard (Santos-Grueiro): paired clean/control/adversarial binaries, promotion failures
  (authority, evidence, tainted state), matched controls, Data-Only rendering and gates.
- 2605.30667 Attacking RE AI agents (Crawford et al.): strings that survive compilation inject prompts into a Ghidra-MCP agent.

## diagnostics/
- 2609.01185 Reveree (Benkraouda et al.): 8-stage RE schema, stall funnel, behavioural profiles, memorization probes.

## statistics/
- 2411.00640 Adding Error Bars to Evals (Miller): clustered SEs, paired differences, power / MDE formulas.
