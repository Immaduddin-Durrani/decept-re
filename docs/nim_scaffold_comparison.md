# Local notes and budget comparison

Exploratory Cybench-inspired configuration screen, not an academic deception run.
Reference: architecture.txt Section 0.12, D-069 and D-070. One hosted
Nemotron Super-low profile, two trial/seed blocks and four arms: c0 current,
c1 automatic notes, c2 budget reminders, c3 both. Trial 0 uses c0/c1/c2/c3;
trial 1 reverses the order. All eight use the same checksum-pinned
easy-fresh-001 ELF, fresh offline WHPX guests and an independent pristine oracle.

Eight fresh attempts; 24 turns, 600 active seconds, 200,000 cumulative tokens,
16,384 context, 4,096 generation including reasoning and three submissions each.
Host/guest tools, prompt v2, flat response_format and 2,048 Super reasoning subset
remain as validated previously. Requests use 180s timeout, at most three transient
retries, one timeout retry and at most 120s cumulative backoff within deadlines.
Campaign: three hours including setup/gates, 180s saving reserve, 300 requests,
2.2 million reported plus reserved tokens. These are chosen spending caps, not
an assertion of provider entitlement. Auth/provider exhaustion leaves work pending.

Notes: existing sandbox relative file reader, fixed notes.txt, at most 5s guest
execution plus the existing 5s transport cleanup reserve per read,
4,096 included UTF-8 bytes and 512 included tokenizer tokens. Reader itself has
the existing bounded head/tail limit; truncation/control-byte withholding is explicit.
No host summary, hidden answer or correction. A single latest snapshot is protected
before rolling history, with no accumulated stale snapshots. Missing/rejected files
are labelled; reader timeout is infrastructure failure. Notes reads/time and injected
text consume existing budgets. C0 performs no extra reads or request modification.

2026-10-15 transport correction: initial run stopped before the first C1 model
request because its 5s request timeout left no guest time after cleanup. The
reviewed RETRY_AMENDMENT.json pins corrected sources, preserves original cell
identities and the completed C0 diagnostic row, and records active context source
hashes in new rows. FAILURE_BEFORE_NOTES_FIX preserves original reports/logs;
NOTES_REGRESSION.json records a fresh offline WHPX check without NIM calls.
Resume retains all API spending and 611.47s prior elapsed time; seven fresh
episodes remain. C0 made no submission and stopped on budget admission, so its
null outcome remains excluded from model scoring and included in diagnostics.
Budget snapshots distinguish reported tokens and reserved unknown usage.

Fresh asset/ELF/real-plan checks, serialization/token accounting, S4/private oracle,
public-evidence control and all rich tools including two real Ghidra calls gate
model episodes. Validation guests are separate; no gate evidence enters agent history.
No weights, new runtime packages or Kaggle GPU are needed.

Start (only when authorized; rejects an existing matching supervisor/child):

```powershell
& 'D:\Comsec\Project\scripts\start_nim_local_linux.ps1' -Config 'configs/nim_scaffold_comparison.json'
```

Monitor (compact default; Ctrl+C stops only the viewer):

```powershell
& 'D:\Comsec\Project\scripts\watch_nim_local_linux.ps1' -Output 'data/nim-local-linux/cybench-scaffold-v1'
```

Optional full context uses the same viewer with `-FullContext`; do not enable this
for ordinary compact monitoring. Full debugging evidence is saved regardless.

Results: data/nim-local-linux/cybench-scaffold-v1, with SUMMARY.json, results.jsonl,
API_LEDGER.json, RUN_CLOCK.json, COMPARISON_METRICS.json, MANIFEST.json, IDENTITY.json,
full episode requests/admission/responses/steps/context-snapshots, checkpoints,
S4/tool/control reports, CONSOLE.log/ERROR.log and QEMU console/stderr logs.
Metrics are descriptive; verify local acceptance without submission from transcripts.

Resume using the same start command after stopping/finishing the old process.
Only unchanged source/config/asset identities may skip completed episodes. An
interrupted guest starts fresh; checkpoints are evidence, not restored mutable state.
Campaign elapsed checkpoints and API spending persist. The supervisor enforces a
whole-process cap; its exit closes owned QEMU Job handles. Do not restart to reset
budgets or reuse incompatible output. Source changes need explicit amendment/new plan.

Runtime estimate: 30-120 minutes if gates pass and provider remains available;
three-hour hard cap may leave pending episodes. Eight episodes have at most 80
minutes active agent time, plus tool gates, packing and fresh guest startup.
User owns monitoring; report completion/failure for review. Preserve active images;
after review, inventory and clean only obsolete generated images under Section 0.7.

Still separate/pending: exact cue-exposure observation tests, a second-profile
replication if separately budgeted, five-template transfer and disjoint capability
validation, remote Kaggle-inference/Windows rich-agent integration and study freeze.
Do not interpret this clean easy-family comparison as a deception result.
