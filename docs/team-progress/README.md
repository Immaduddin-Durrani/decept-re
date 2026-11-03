# Team progress snapshots

Ownership is fixed in the original worker assignments and MILESTONES.json:Immad540,
Hamza360,disjoint whole programs. Progress comes from each PC's local ledger; Git is
an exchange of dated snapshots, never a live lock or source of executable claims.
Do not change runtime ledgers or assignments from these reports.

After each finished, paused or interrupted window, the local agent should export:

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
python -B .\scripts\tier1_team_progress.py --assignment '<existing worker assignment>' --ledger '<local CAMPAIGN_LEDGER.json>' --output ".\docs\team-progress\worker-02\$stamp.json"
```

Use worker-01 for Immad. Use each PC's configured Python interpreter. The export
contains episode IDs/statuses,assignment identity,counts,ledger hash and timestamp;
no API keys,prompts,answers or VM images. Completed,paused,claimed,infra_na,
interrupted_unknown and pending remain distinct; a claimed cell is not proof of a
recoverable checkpoint. Missing local ledger membership is marked unknown.

Pull between windows after preserving local changes. Select the latest dated export
for each worker and generate the combined shared file:

```powershell
python -B .\scripts\tier1_team_progress.py --merge '<latest worker-01 export>' '<latest worker-02 export>' --output .\docs\team-progress\SUMMARY.json --replace-summary
```

The merge rejects overlapping episode ownership and mismatched configs/duplicate
workers. SUMMARY.json remains a dated snapshot; stale or absent teammate evidence
must never be reported as current. Both workers' statuses must be available before
claiming a combined450/600/750/900 milestone. Stage only progress snapshots and their
summary to main; never include .env,raw evidence,large assets or local ledger files.
Review and preserve interrupted episodes; publishing progress does not authorize
replaying them or bypassing qualification. Never pull code into an active window.
