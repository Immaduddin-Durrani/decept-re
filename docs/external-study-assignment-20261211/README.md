# Selected external-program study allocation

User-approved roster and program selection, 11 December 2026. This assigns real programs to the earlier host-balanced schedule. It is a collection plan, not permission to count calibration as unbiased main-study evidence.

- Canonical mapping: `configs/external_study/programs.csv` (30 distinct programs, ten per tier).
- Models: Poolside Laguna XS 2.1, NVIDIA Nemotron 3.5 Super VL, MiniMax M3.1 Flash. GLM-5.3 Flash remains the backup; no automatic substitution.
- 30 programs x 10 conditions x 3 models = 900 episodes, 300 per model.
- Host totals: immad 360, hamza 270, rtx5080 270. All ten conditions for one program/model stay on one host.
- Nested milestones: 450, 600, 720, 900 episodes. See `balance_tables.md`.
- `schedule_all.csv` and the three host schedules include the actual group, program and program ID alongside slot, condition and model.

Labels are outcome-informed Nemotron calibration labels, not universal complexity categories. Pilot rates were 100% / 40% / 10%, with successful-turn means 10.8 / 19 / 23. A5-2 is easy because its verified keystream shortcut avoids full state reconstruction despite its 20-turn trajectory. 3-Way is medium because its 16-turn solution involved inversion and Z3. RC6 is a demanding 23-turn hard success; hard successful-turn statistics have n=1. Cross-model difficulty is untested.

Historical labels, outcome records and manuscripts remain unchanged. Under the original calibration run rules, outcome-informed program replacement makes that batch pilot-only. It must not be reused as an unbiased main-study baseline result. No study episodes are launched by the allocation tool.

Reproduce the allocation without rerunning annealing:

```powershell
.\.venv\Scripts\python.exe -B scripts/make_external_split.py --reuse-split docs/external-study-assignment-20261211/schedule_all.csv --programs configs/external_study/programs.csv --out docs/external-study-assignment-20261211
```

Variant construction and qualification: see `../external-variant-generator.md`. Sources, answers, candidate values and compiled corpus stay private; compile once, qualify, then distribute byte-identical agent binaries separately. The schedules are not runnable until corpus qualification and serving/protocol freezes are complete.

Qualified binary-bound schedules and the distributable corpus are now published under [external-study-qualified-20261211](../external-study-qualified-20261211/README.md). Use that version for exact analysis/oracle paths and hashes. The original allocation here remains preserved; ownership and ordering are unchanged.

Current dispatch: [milestone-gated remaining 870 queues](../external-study-milestones870-20261211/README.md) supersede the original 900-row schedules for future work. The 30 completed Nemotron C01 baselines are excluded from dispatch; the qualified binary release is unchanged.
