# worker-02 handoff: prepare only, do not launch automatically

You are preparing worker-02 for runtime-guidance80-nemotron-v3. The expected
runtime checkout is C:\Users\kkhil\OneDrive\Documents\decept-re; inspect the real local environment before using it.
Fetch current origin/main safely and preserve local edits, .env, immutable Tier 1
records, Muse results and any paused VM state. Never reset/clean/force-push.

Read this directory's README.md, PROTOCOL.json, SAVED_RECORD_CHECKS.json,
ALLOCATION.json and FREEZE.json. Use ASSIGNMENTS.csv and the worker's SCHEDULE.csv
rows for exact IDs and order; never substitute historical parent results.
The cohort is all ten medium programs, four conditions, two fresh trials per
cell: 80 episodes total. Primary: does the fixed guidance improve accepted-input
recovery under misleading runtime output, and by how much? Neutral effects and
interaction are secondary. Ten program units, two fixed families; no broad
model-capability claim. Do not rewrite the system prompt or tune the selection.

Run all eight fresh episodes for each owned program on this host. The four
conditions in each trial are randomized in two waves. Models use Nemotron's
original high-effort thinking profile, not Muse's inference fields. Tools,
isolation, oracle, time/token/turn/submission caps are unchanged. No trial
inherits conversation, workspace or used budget from another trial or model.
A continuation within a paused cell must preserve that cell's original budget.
Twenty extra budget slots are unallocated, not automatic replacement attempts.

Retrieve this study's modules, scripts and all dependencies named in FREEZE.json
from main. Original assets use .venv; portable assets use the installed portable
venv and INSTALL.json. Auto mode detects the installation; do not fabricate it.
Each host must verify its own assets and qualification. A prior matching VM-only
gate may be reused, but a Muse API check never qualifies Nemotron. No raw key,
secret candidate, transcript, submission or VM image belongs in Git.

Offline verification, from the actual repository root:

    .\scripts\run_guidance80_worker02.ps1

Ask the local user for a supported 4–24-hour window and provide commands only.
Do not run live qualification or episodes yourself. For a requested 12 hours:

    .\scripts\run_guidance80_worker02.ps1 -Run -Hours 12

Confirmation: AUTHORIZE NEMOTRON80 worker-02 12.00H

Monitor in another PowerShell window:

    .\scripts\monitor_guidance80.ps1 -Worker worker-02

Use only the new data/studies/runtime-guidance80-nemotron-v3/worker-02/ namespace.
Do not run the old Muse launchers or the superseded 96-episode Nemotron proposal.
No paused state is moved between PCs. If a prior foreign/model run exists,
retain it outside this cohort; it never fills a new Nemotron80 cell.

Later publish sanitized per-ID progress/receipt metadata under this directory's
progress/worker-02/ folder, after fetching peer updates. Distinguish completed,
solved, unsolved, pending, paused and infrastructure-unknown; include trial,
prompt/config/model/binary identities, used and reserved budgets and evidence
hashes. Preserve qualification and full raw local evidence. The monitor's
EPISODES.csv is compatible with analyze.py, including unknown slots.

Report fetched commit, exact owned counts, offline checks and concrete blockers.
Do not alter frozen files to bypass a guard or automatically replay a failed cell.
